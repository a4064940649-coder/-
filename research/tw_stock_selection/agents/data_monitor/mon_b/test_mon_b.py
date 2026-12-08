#!/usr/bin/env python3
"""MON-B：MIX-05 附帶報告工具 T1／T2／T4 獨立稽核測試（只用合成資料）。
執行：TMPDIR=<scratchpad> python3 -I -B -W ignore agents/data_monitor/mon_b/test_mon_b.py -v
資料紀律：不讀 live_tracking、NEW-06*、MIX-07 序列、任何真實前推報酬、nav_hist 內容；合成報酬日期全部 ≤ 2026-11-30。
          只 import 受測工具（唯讀），不修改任何工具、帳本或 governance 檔；輸出只寫 TMPDIR。
獨立重算（第四組）：S1～S5、S6-r／S6-d DSR（N＝14、2、全帳 N／N_upper、4,766、4,759）、LW 原始 p、p_B、p_B2、p_A、p_SPA_L1
  一律以本檔自寫公式計算（numpy＋statistics.NormalDist），不呼叫 benchlib.metrics、mtlib.dsr／moments、benchlib.sharpe_diff_lw；
  SPA 只借用鎖定的 mtlib.spa／block_length 作拔靴引擎，欄位組裝（候選／他格三基準／本格其他 variant）由本檔依 Q9 自行組。
"""
import sys
sys.pycache_prefix = '/nonexistent/monb_no_pyc'
import copy
import hashlib
import json
import math
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from statistics import NormalDist

RS = Path('/home/user/-/research/tw_stock_selection')
TOOLS = RS / 'agents' / 'mix05' / 'tools'
sys.path.insert(0, str(TOOLS))
import govadd_common as C  # noqa: E402
import govadd_t1_export as T1  # noqa: E402
import govadd_t2_calc as T2  # noqa: E402
import govadd_t4_manifest as T4  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ND = NormalDist()
LAST = pd.Timestamp('2026-11-30')
_S = {}
NUMLOG = []          # 數值核對表（寫入 TMPDIR/numcheck.tsv）


def stack():
    if not _S:
        F, LD, FE0 = T1.load_forward_stack()
        _S.update(F=F, LD=LD, FE0=FE0, B=C.load_benchlib(), MT=C.load_mtlib())
    return _S


_TMPS = []


def tmp(tag):
    d = Path(tempfile.mkdtemp(prefix=f'monb_{tag}_'))
    _TMPS.append(d)
    assert not str(d.resolve()).startswith(str(C.MIX5.resolve()))
    return d


def synth_D(end, seed=5):
    S = stack()
    MX, L = S['FE0'].MX, S['FE0'].L
    MX.END = MX.SL.END = pd.Timestamp('2026-10-22')
    D0 = L.make_synth(seed=seed)
    D = S['F'].truncate_synth(D0, pd.Timestamp(end))
    MX.END = MX.SL.END = pd.Timestamp(end)
    return D


def synth_r(start, end, seed, mu, sd):
    cal = stack()['B'].Data('2007-12-31').IDX
    idx = cal[(cal >= pd.Timestamp(start)) & (cal <= pd.Timestamp(end))]
    assert idx[-1] <= LAST
    r = pd.Series(np.random.default_rng(seed).normal(mu, sd, len(idx)), index=idx)
    return cal[cal.get_loc(idx[0]) - 1], r


def entry(B, base, r):
    nav = pd.concat([pd.Series([1e7], index=[base]), 1e7 * (1 + r).cumprod()])
    return dict(base=base, nav=nav, r=r, sha=B.series_sha256(r))


def J_pending(E):
    return dict(eval_key=E, mode='synthetic', window=dict(start='x', end='x', n_days=0),
                cells={c: dict(verdict='無法評估', strict={}, n_switch=0) for c in C.CELLS},
                final={c: dict(status='pending', verdict='無法評估', settled_on='') for c in C.CELLS}, overall='合成', interim=False,
                inputs=dict(set_id='SYN-1', manifest_sha256='0' * 64))


PARAMS = dict(train_start='2007-12-31', train_end={'TRAIN': '2016-12-30', 'PRE': '2022-12-30'}, sigma=dict(C.SIGMA_STAR), spa_B=400,
              label='MON-B 合成（PRE 訓練窗改 2022-12-30、B＝400；非正式）')


# ====================================================================== 0. sha 核對
class T0_Sha(unittest.TestCase):
    def test_tool_files_match_test_log(self):
        log = (TOOLS / 'TEST_LOG.txt').read_bytes()
        self.assertEqual(hashlib.sha256(log).hexdigest(), '8d0caaf1bb7f35bc3f353aa60a56b17d3d0d158998dea1d6bf39fd8229abcc45')   # MON-B7：D-068 版
        listed = {}
        for ln in log.decode('utf-8').splitlines():
            p = ln.split()
            if len(p) == 2 and len(p[0]) == 64:
                listed[p[1]] = p[0]
        self.assertEqual(len(listed), 7)
        for fn, h in listed.items():
            self.assertEqual(C.sha_file(TOOLS / fn), h, fn)
        stray = {'__pycache__', 'nonexistent'}                               # 執行時產生的快取目錄（未納管）不算
        self.assertEqual(sorted(set(os.listdir(TOOLS)) - stray), sorted(list(listed) + ['TEST_LOG.txt']))

    def test_addendum(self):
        self.assertEqual(C.sha_file(C.ADDENDUM), '8a3b32d361e77841b8237d6d7b51ced46e2a82cf495063acff89795e085ea67b')
        self.assertEqual(C.check_locks(), [])


# ====================================================================== 1. 阻擋候選：只追加檔與「只准新建一次」規則衝突
def _fake_fwd_json(fwd, E):
    J = dict(eval_key=E, mode='real', window=dict(start='2026-12-31', end=E, n_days=1), cells={}, inputs={})
    b = json.dumps(J).encode()
    (fwd / f'forward_eval_v7_{E}.json').write_bytes(b)
    return b


class T1_AppendOnlyVsOnce(unittest.TestCase):
    """3.4 FREEZE_GOVADD.txt 只追加（每評估日追加列）；T2.run_real 第 682 行以 require_committed_and_pushed 要求「git 歷史中從未改過」。
    第二個評估日起 FREEZE 檔必然在歷史中有不同版本 → T2 永遠拒跑。以 run_real 實際路徑驗證（monkeypatch 路徑常數到暫存區）。"""

    @classmethod
    def setUpClass(cls):
        S = stack()
        cls.d = tmp('b1')
        cls.out = C.OutDir(cls.d / 'gov_addendum', official=False)
        si = dict(set_id='SYN-1', manifest_sha256='0' * 64, e50='s', e50_sha256='s')
        code = C.verify_code_govadd(False)
        D1 = synth_D('2023-12-29')
        J1, _ = T1.synthetic_json(S['FE0'], D1, '2021-12-31', '2023-12-29', '2027-12-31')
        cls.fwd = cls.d / 'fwd'
        cls.fwd.mkdir()
        cls.j27 = _fake_fwd_json(cls.fwd, '2027-12-31')
        T1.export(J1, C.sha_bytes(cls.j27), D1, S['FE0'], S['B'], cls.out, '2027-12-31', si, code, '2028-01-05T00:00:00Z')
        cls.freeze_v1 = (cls.out.root / C.FREEZE_NAME).read_bytes()
        D2 = synth_D('2024-12-31')
        J2, _ = T1.synthetic_json(S['FE0'], D2, '2021-12-31', '2024-12-31', '2028-12-31')
        cls.j28 = _fake_fwd_json(cls.fwd, '2028-12-31')
        T1.export(J2, C.sha_bytes(cls.j28), D2, S['FE0'], S['B'], cls.out, '2028-12-31', si, code, '2029-01-05T00:00:00Z')
        cls.freeze_v2 = (cls.out.root / C.FREEZE_NAME).read_bytes()

    def _run_real(self, E, hist, pushed):
        code_file = self.out.root / 'CODE_GOVADD.sha256'
        if not code_file.exists():
            code_file.write_text('\n'.join(f'{C.sha_file(p)}  {p.name}' for p in C.tool_files()) + '\n', encoding='utf-8')
        git = C.SimGit(self.d, hist, pushed)
        sv = (C.GOVADD, C.FWD)
        C.GOVADD, C.FWD = self.out.root, self.fwd
        try:
            with self.assertRaises(C.Refused) as cm:
                T2.run_real(E, git=git, now_utc='2029-01-20T00:00:00Z')
        finally:
            C.GOVADD, C.FWD = sv
        return str(cm.exception)

    def _hist(self, E, freeze_versions):
        rec = (self.out.root / T1.record_name(E)).read_bytes()
        jb = self.j27 if E.startswith('2027') else self.j28
        h = {f'fwd/forward_eval_v7_{E}.json': [('cj', jb)], f'gov_addendum/{T1.record_name(E)}': [('cr', rec)],
             f'gov_addendum/{C.FREEZE_NAME}': freeze_versions}
        return h

    def test_first_eval_date_passes_freeze_gate(self):
        # 2027：FREEZE 只 commit 過一次 → 通過 FREEZE 關卡，停在下一關（收件檔不存在）
        (self.out.root / C.FREEZE_NAME).write_bytes(self.freeze_v1)
        try:
            msg = self._run_real('2027-12-31', self._hist('2027-12-31', [('c1', self.freeze_v1)]), ('cj', 'cr', 'c1'))
        finally:
            (self.out.root / C.FREEZE_NAME).write_bytes(self.freeze_v2)
        self.assertIn('FREEZE_RECEIPT', msg)

    def test_second_eval_date_passes_freeze_gate(self):
        # MON-B2（D-062 B1）：2028 FREEZE 依 3.4 追加後再 commit（歷史 v1→v2）→ 通過只追加核對，停在下一關（收件檔）
        msg = self._run_real('2028-12-31', self._hist('2028-12-31', [('c2', self.freeze_v2), ('c1', self.freeze_v1)]), ('cj', 'cr', 'c1', 'c2'))
        self.assertIn('FREEZE_RECEIPT_2028-12-31_v<k>', msg)
        self.assertNotIn('被改過', msg)

    def test_append_only_negatives(self):
        # MON-B2：B1 的反例——歷史中改寫前一版、最後一版未推送、本日凍結列只在未推送版本 → 一律拒跑
        E = '2028-12-31'
        tampered = self.freeze_v1.replace(b'2027-12-31', b'2027-12-30', 1)
        v2t = tampered + self.freeze_v2[len(self.freeze_v1):]
        (self.out.root / C.FREEZE_NAME).write_bytes(v2t)
        try:
            msg = self._run_real(E, self._hist(E, [('c2', v2t), ('c1', self.freeze_v1)]), ('cj', 'cr', 'c1', 'c2'))
        finally:
            (self.out.root / C.FREEZE_NAME).write_bytes(self.freeze_v2)
        self.assertIn('只追加', msg)
        msg = self._run_real(E, self._hist(E, [('c2', self.freeze_v2), ('c1', self.freeze_v1)]), ('cj', 'cr', 'c1'))
        self.assertIn('尚未在 origin', msg)
        msg = self._run_real(E, self._hist(E, [('c3', self.freeze_v2), ('c2', self.freeze_v2), ('c1', self.freeze_v1)]), ('cj', 'cr', 'c1', 'c3'))
        self.assertIn('FREEZE_RECEIPT', msg)                                 # 同內容重 commit 仍屬前綴（合法）
        hist = self._hist(E, [('c2', self.freeze_v2), ('c1', self.freeze_v1)])
        (self.out.root / C.FREEZE_NAME).write_bytes(self.freeze_v2 + b'x')
        try:
            msg = self._run_real(E, hist, ('cj', 'cr', 'c1', 'c2'))
        finally:
            (self.out.root / C.FREEZE_NAME).write_bytes(self.freeze_v2)
        self.assertIn('工作目錄內容與 git HEAD 不同', msg)


# ====================================================================== 2. MON-B2：D-062 B2 版本化（_v<k>）的重發路徑
class T2_NoReissuePath(unittest.TestCase):
    """原 MON-B 測「固定檔名＋只准新建 → 無重發路徑」；D-062 改為 _v<k> 後改測：新版可用、舊版改動或消失一律拒跑。"""
    E = '2027-12-31'

    def _mk(self):
        d = tmp('b2')
        root = d / 'gov_addendum'
        root.mkdir()
        return d, root, C.OutDir(root, official=False)

    def _check(self, root, k, mk, mbytes, result):
        txt = (f'check\t{C.MCHECK_TAG}\t{self.E}\nmanifest_file\t{C.manifest_version_name(self.E, mk)}\nmanifest_sha256\t{C.sha_bytes(mbytes)}\n'
               f'result\t{result}\nmon\tMON-C\nutc\t2028-01-1{k}T00:00:00Z\n').encode()
        (root / C.manifest_check_name(self.E, k)).write_bytes(txt)
        return txt

    def test_fail_check_then_new_version(self):
        d, root, out = self._mk()
        m1 = b'{"v": 1}\n'
        M1, K1, K2 = C.manifest_version_name(self.E, 1), C.manifest_check_name(self.E, 1), C.manifest_check_name(self.E, 2)
        (root / M1).write_bytes(m1)
        fail = self._check(root, 1, 1, m1, 'FAIL')
        h = {f'gov_addendum/{M1}': [('m1', m1)], f'gov_addendum/{K1}': [('k1', fail)]}
        with self.assertRaises(C.IncompleteInput):
            C.check_manifest_mon(C.SimGit(d, h, ('m1', 'k1')), out, self.E)
        ok = self._check(root, 2, 1, m1, 'PASS')
        with self.assertRaises(C.IncompleteInput):                        # v2 只在工作目錄（未 commit）→ 仍取 v1＝FAIL
            C.check_manifest_mon(C.SimGit(d, h, ('m1', 'k1')), out, self.E)
        h[f'gov_addendum/{K2}'] = [('k2', ok)]
        with self.assertRaises(C.Refused):                                # MON-B3（D-063 阻擋 1、D-064 Q19）：v2 已 commit 未推送 → 拒跑
            C.check_manifest_mon(C.SimGit(d, h, ('m1', 'k1')), out, self.E)
        info = C.check_manifest_mon(C.SimGit(d, h, ('m1', 'k1', 'k2')), out, self.E)
        self.assertEqual((info['k'], info['manifest_k']), (2, 1))
        self.assertEqual([v['k'] for v in info['check_versions']], [1, 2])
        h[f'gov_addendum/{K1}'] = [('k1b', ok), ('k1', fail)]               # 舊版在歷史中被改 → 拒跑
        (root / K1).write_bytes(ok)
        with self.assertRaises(C.Refused) as cm:
            C.check_manifest_mon(C.SimGit(d, h, ('m1', 'k1', 'k1b', 'k2')), out, self.E)
        self.assertIn('被改過', str(cm.exception))

    def test_new_manifest_version(self):
        d, root, out = self._mk()
        m1, m2 = b'{"v": 1}\n', b'{"v": 2}\n'
        M1, M2 = C.manifest_version_name(self.E, 1), C.manifest_version_name(self.E, 2)
        K1, K2 = C.manifest_check_name(self.E, 1), C.manifest_check_name(self.E, 2)
        (root / M1).write_bytes(m1)
        (root / M2).write_bytes(m2)
        c1 = self._check(root, 1, 1, m1, 'FAIL')
        c2 = self._check(root, 2, 2, m2, 'PASS')
        h = {f'gov_addendum/{M1}': [('m1', m1)], f'gov_addendum/{M2}': [('m2', m2)],
             f'gov_addendum/{K1}': [('k1', c1)], f'gov_addendum/{K2}': [('k2', c2)]}
        P = ('m1', 'm2', 'k1', 'k2')
        info = C.check_manifest_mon(C.SimGit(d, h, P), out, self.E)
        self.assertEqual((info['k'], info['manifest_k'], info['manifest_sha256']), (2, 2, C.sha_bytes(m2)))
        self.assertTrue(info['manifest_path'].endswith(M2))
        with self.assertRaises(C.Refused):                                # MON-B3（D-064 Q19）：所指清單已 commit 未推送 → 拒跑
            C.check_manifest_mon(C.SimGit(d, h, ('m1', 'k1', 'k2')), out, self.E)
        bad = self._check(root, 2, 2, m1, 'PASS')                          # sha 不符
        h[f'gov_addendum/{K2}'] = [('k2', bad)]
        with self.assertRaises(C.IncompleteInput):
            C.check_manifest_mon(C.SimGit(d, h, P), out, self.E)
        h[f'gov_addendum/{K2}'] = [('k2', c2)]
        (root / K2).write_bytes(c2)
        (root / M1).unlink()                                               # 舊版清單從工作目錄消失（歷史有）→ 拒跑
        with self.assertRaises(C.Refused):
            C.check_manifest_mon(C.SimGit(d, h, P), out, self.E)
        (root / M1).write_bytes(m1)
        (root / C.manifest_check_name(self.E, 4)).write_bytes(c2)           # 序號跳號 → 拒跑
        with self.assertRaises(C.Refused):
            C.check_manifest_mon(C.SimGit(d, h, P), out, self.E)
        with self.assertRaises(C.Refused):                                 # 已存在的版本不覆寫
            out.write_new(M2, '{}')

    def test_receipt_typo_then_v2(self):
        d, root, out = self._mk()
        R1, R2 = C.receipt_name(self.E, 1), C.receipt_name(self.E, 2)
        bad = f'receipt\t{C.RECEIPT_TAG}\t{self.E}\nt1_record_sha256\t{"0" * 64}\nseries\tM3\t{"1" * 64}\nmon\tMON-C\nutc\t2028-01-10T00:00:00Z\n'.encode()
        good = bad.replace(b'0' * 64, C.sha_bytes(b'rec').encode())
        (root / R1).write_bytes(bad)
        rec = dict(cells=['M3'], series={'M3': dict(series_sha256='1' * 64)}, run_utc='2028-01-05T00:00:00Z')
        h = {f'gov_addendum/{R1}': [('r1', bad)]}
        e = C.check_freeze_receipt_refusing(C.SimGit(d, h, ('r1',)), out, self.E, rec, b'rec')
        self.assertIsInstance(e, C.IncompleteSeries)                       # 誤植 → 未完成（由 T2 寫紀錄）
        (root / R2).write_bytes(good)
        h[f'gov_addendum/{R2}'] = [('r2', good)]
        info = C.check_freeze_receipt_refusing(C.SimGit(d, h, ('r1', 'r2')), out, self.E, rec, b'rec')
        self.assertEqual((info['k'], [v['k'] for v in info['versions']]), (2, [1, 2]))


# ====================================================================== 3. MON-A2 三點提醒（自寫補強）
class T3_MonA2(unittest.TestCase):
    def test_n21_gate_set_blocks_before_load(self):
        class LD:
            calls = []

            def real_gate(self, *a):
                LD.calls.append('gate')
                return dict(set_id='7', manifest_sha256='a' * 64, panel_cache='p', e50='e'), {}, {}, {}

            def load(self, *a, **k):
                LD.calls.append('load')
                raise AssertionError('不得載入')

        class F:
            Refused = type('R', (Exception,), {})
            DataError = type('D', (Exception,), {})
            RELEASES_USED = []

            def set_operator(self, a): pass

            def make_anchor(self, *a, **k): return None

            def load_hist_ref(self): return {}
        J = dict(window=dict(end='2027-12-31'), inputs=dict(set_id='6', manifest_sha256='a' * 64), releases=[])
        with self.assertRaises(C.IncompleteSeries):
            T1.gate_and_load(F(), LD(), J)
        self.assertEqual(LD.calls, ['gate'])
        J['inputs'] = dict(set_id='7', manifest_sha256='b' * 64)                         # 同組號、不同 manifest
        with self.assertRaises(C.IncompleteSeries):
            T1.gate_and_load(F(), LD(), J)
        with self.assertRaises(C.IncompleteSeries):
            C.check_gate_set(dict(set_id=7, manifest_sha256='a' * 64), dict(set_id='07', manifest_sha256='a' * 64))

    def test_n22_floor_error_is_incomplete(self):
        """MON-A2 N2-2 原意：底線（舊版）本身報錯 → 該格「未完成」，不得當樣本不足或略過。以凍結 v1.4 底線拋例外模擬。"""
        S = stack()
        B = S['B']
        base, r = synth_r('2023-01-03', '2023-06-30', 1, 0.0005, 0.01)
        ctx = T2.Ctx(cells=['M3'], series={'M3': entry(B, base, r)}, p=T2.Params(**PARAMS), manifest=None, B=B)
        orig = B._load_frozen

        def boom(tag, ext=None):
            m = orig(tag, ext)

            def j(*a, **k):
                raise ZeroDivisionError('舊版底線內部錯誤')
            m.judge = j
            return m
        B._load_frozen = boom
        try:
            res = T2.run_judges(ctx)
        finally:
            B._load_frozen = orig
        for k in C.DECLS:
            self.assertEqual(res[('M3', k)]['status'], C.ST_INC_INPUT)
            self.assertIn('v1.4 底線無法執行', res[('M3', k)]['error'])

    def test_n22_altered_lock_files(self):
        d = tmp('bench')
        for f in ('benchlib.py', 'benchlib_v14.py', 'benchlib_v13.py', 'benchlib_v12.py'):
            shutil.copyfile(C.BENCH_DIR / f, d / f)
        with open(d / 'benchlib_v12.py', 'ab') as fh:
            fh.write(b'\n')                                                         # 一個位元組差異
        with self.assertRaises(C.BenchVersionError):
            C.load_benchlib(d)
        bad = dict(spec_version='v1.5', sha256=dict(C.BENCHLIB_LOCK, **{'benchlib_v13.py': '0' * 64}), floors={'v1.4': 1, 'v1.3': 1, 'v1.2': 1})
        with self.assertRaises(C.BenchVersionError):
            C.check_judge_versions(bad)

    def test_n23_priority(self):
        BIE = stack()['B'].BenchInputError
        self.assertEqual(C.classify_bench_error(BIE('評估窗內策略資料過少'))[0], C.ST_SAMPLE)
        for m in ('評估窗內策略資料過少 ', '評估窗內策略資料過少；另 rf 缺值', 'v1.4 底線無法執行（ValueError: 評估窗內策略資料過少）'):
            self.assertEqual(C.classify_bench_error(BIE(m))[0], C.ST_INC_INPUT, m)
        self.assertEqual(C.classify_bench_error(ValueError('評估窗內策略資料過少'))[0], C.ST_INC_INPUT)
        # judge 層：一格 sample、另一格輸入錯 → 整份未完成（不得以 sample 吸收）
        ctx = T2.Ctx(cells=['M3', 'M4'])
        jres = {('M3', 'TRAIN'): dict(ok=False, status=C.ST_SAMPLE, error='x'), ('M3', 'PRE'): dict(ok=False, status=C.ST_SAMPLE, error='x'),
                ('M4', 'TRAIN'): dict(ok=False, status=C.ST_INC_INPUT, error='y'), ('M4', 'PRE'): dict(ok=False, status=C.ST_INC_INPUT, error='y')}
        sv = T2.run_judges
        T2.run_judges = lambda c, cells=None: jres
        try:
            with self.assertRaises(C.IncompleteInput):
                T2.compute(ctx)
        finally:
            T2.run_judges = sv


# ====================================================================== 4. 反例：無法評估／未完成 → 免檢或通過？
class T4_Counterexamples(unittest.TestCase):
    def test_statuses_priority_matrix(self):
        J = J_pending('2028-12-31')
        ctx = T2.Ctx(E='2028-12-31', J=J, benchlib_audited=True)
        allpass = {k: C.ST_PASS for k in T2.GOV_COLS}
        for inc in (C.ST_INC_INPUT, C.ST_INC_SERIES):
            comp = dict(allpass, S4=inc)
            for sample in (False, True):
                st, _ = T2.statuses(ctx, 'M3', comp, sample)
                self.assertEqual(set(st.values()), {inc})
        # 中期＋未完成 → 未完成（Q16）
        ctxI = T2.Ctx(E=C.INTERIM_DATE, J=dict(J, final={c: dict(status='interim') for c in C.CELLS}), benchlib_audited=True)
        st, _ = T2.statuses(ctxI, 'M3', dict(allpass, S6_B=C.ST_INC_INPUT), False)
        self.assertEqual(set(st.values()), {C.ST_INC_INPUT})
        # 最終報告仍樣本不足 → 未能驗證（8.7），不得是達標
        Jf = dict(J, final={c: dict(status='closed_unverified', settled_on='2030-12-31') for c in C.CELLS})
        st, _ = T2.statuses(T2.Ctx(E='2030-12-31', J=Jf, benchlib_audited=True), 'M3', allpass, True)
        self.assertEqual(set(st.values()), {C.ST_UNVERIFIED})
        # s15_all：未完成不得落入「無法全部評估」
        self.assertEqual(T2.s15_all(dict(S1=C.ST_PASS, S2=C.ST_PASS, S3=C.ST_SAMPLE, S4=C.ST_INC_INPUT, S5=C.ST_PASS)), '未全部達標')
        self.assertEqual(T2.s15_all(dict(S1=C.ST_PASS, S2=C.ST_PASS, S3=C.ST_SAMPLE, S4=C.ST_SAMPLE, S5=C.ST_PASS)), '無法全部評估')
        # incomplete_report：整份未完成時摘要每欄＝未完成、S1_S5_all＝未全部達標
        rep = T2.incomplete_report(T2.Ctx(E='2028-12-31', run_utc='u', cells=['M3']), C.IncompleteSeries('x'))
        self.assertEqual({rep['summary'][0][k] for k in T2.GOV_COLS}, {C.ST_INC_SERIES})

    def test_q17_override_turns_definite_fail_into_provisional(self):
        """記錄（照字面，非放寬）：benchlib 未稽核時「未打贏（確定）」的欄狀態被改寫為「暫定」——「暫定」在 5.1(d) 的定義是「原始 p 下全部成立」。"""
        ctx = T2.Ctx(E='2028-12-31', J=J_pending('2028-12-31'), benchlib_audited=False)
        comp = {k: C.ST_FAIL for k in T2.GOV_COLS}
        st, _ = T2.statuses(ctx, 'M3', comp, False)
        self.assertEqual((st['BVOL'], st['DESC_A'], st['DESC_B']), (C.ST_PROV,) * 3)
        self.assertEqual(st['S1'], C.ST_FAIL)

    def test_caliber_numeric_does_not_pass(self):
        e = lambda v: dict(dsr=v)   # noqa: E731
        self.assertEqual(T2.caliber_status([e(0.99), e(None)]), C.ST_NUMERIC)
        self.assertEqual(T2.caliber_status([e(0.5), e(None)]), C.ST_FAIL)
        self.assertEqual(T2.caliber_status([e(0.95), e(0.95)]), C.ST_PASS)
        self.assertEqual(T2.caliber_status([e(float('nan'))]), C.ST_NUMERIC)        # MON-B2：m4 已修
        self.assertEqual(T2.caliber_status([e(float('inf')), e(0.99)]), C.ST_NUMERIC)

    def test_dsr_safe_nan(self):
        MT = stack()['MT']
        x = np.random.default_rng(0).normal(0.001, 0.01, 500)
        q = T2.dsr_safe(MT, x, 14)
        x2 = np.append(x, np.nan)
        q2 = T2.dsr_safe(MT, x2, 14)
        self.assertEqual(q['status'], 'ok')
        self.assertEqual((q2['status'], q2['dsr']), (C.ST_NUMERIC, None))           # MON-B2：m4 已修
        self.assertEqual(T2.dsr_safe(MT, np.append(x, np.inf), 14)['status'], C.ST_NUMERIC)

    def test_nonfinite_series_judge_incomplete(self):
        S = stack()
        base, r = synth_r('2023-01-03', '2023-06-30', 2, 0.0005, 0.01)
        for bad in (np.inf, np.nan):
            r2 = r.copy()
            r2.iloc[10] = bad
            ctx = T2.Ctx(cells=['M3'], series={'M3': entry(S['B'], base, r2)}, p=T2.Params(**PARAMS), manifest=None, B=S['B'])
            res = T2.run_judges(ctx)
            self.assertTrue(all(res[('M3', k)]['status'] == C.ST_INC_INPUT for k in C.DECLS))

    def test_q14_nonfinite_s1_s5_fail(self):
        S = stack()
        base, r = synth_r('2023-01-03', '2026-11-20', 3, 0.0005, 0.01)
        B = S['B']

        class BB:
            Data = B.Data

            @staticmethod
            def metrics(rr, rf, b):
                m = B.metrics(rr, rf, b)
                m.update(cagr=float('nan'), mdd_monthend=float('-inf'), sharpe=float('nan'), pos12_share=float('nan'), worst_year=float('nan'))
                return m
        ctx = T2.Ctx(series={'M3': entry(B, base, r)}, B=BB, manifest=None, end_is_year_end=False)
        out, _ = T2.s1_s5(ctx, 'M3')
        self.assertEqual({out['status'][k] for k in ('S1', 'S2', 'S3', 'S4', 'S5')}, {C.ST_FAIL})

    def test_spa_competitor_index_mismatch_raises(self):
        """MON-B2（I3 已修）：他格 d 序列的日期與本格不同 → IncompleteSeries，不得靜默略過。"""
        MT = stack()['MT']
        rng = np.random.default_rng(4)
        idx = pd.bdate_range('2025-01-01', periods=300)
        mk = lambda ix: pd.Series(rng.normal(0.0003, 0.01, len(ix)), index=ix)   # noqa: E731
        dd = {('M3', 'TRAIN'): {(v, X): dict(d=mk(idx), dt=mk(idx)) for v in ('declared', 'ex_post') for X in C.BENCH_KEYS},
              ('M4', 'TRAIN'): {(v, X): dict(d=mk(idx[1:]), dt=mk(idx[1:])) for v in ('declared', 'ex_post') for X in C.BENCH_KEYS}}
        ctx = T2.Ctx(MT=MT, cells=['M3', 'M4'], spa_cells=[], p=T2.Params(spa_B=100))
        with self.assertRaises(C.IncompleteSeries):
            T2.spa_layer1(ctx, 'M3', 'TRAIN', 'declared', 'BVOL', dd)

    def test_receipt_uncommitted_refuses(self):
        d = tmp('rc')
        root = d / 'gov_addendum'
        root.mkdir()
        out = C.OutDir(root, official=False)
        E = '2027-12-31'
        RN = C.receipt_name(E)
        b = f'receipt\t{C.RECEIPT_TAG}\t{E}\n'.encode()
        (root / RN).write_bytes(b)
        rec = dict(cells=['M3'], series={'M3': dict(series_sha256='1' * 64)}, run_utc='u')
        for g in (C.SimGit(d, {}, ()), C.SimGit(d, {f'gov_addendum/{RN}': [('r1', b)]}, ()),
                  C.SimGit(d, {f'gov_addendum/{RN}': [('r1', b + b'x')]}, ('r1',))):
            with self.assertRaises(C.Refused):
                C.check_freeze_receipt_refusing(g, out, E, rec, b'rec')
        (root / RN).unlink()
        with self.assertRaises(C.Refused):
            C.check_freeze_receipt_refusing(C.SimGit(d, {}, ()), out, E, rec, b'rec')

    def test_version_sha_mismatch_paths(self):
        d = tmp('lock')
        locks = {'x.txt': 'a' * 64}
        (d / 'x.txt').write_text('x')
        self.assertEqual(len(C.check_locks(d, locks)), 1)
        cf = d / 'CODE_GOVADD.sha256'
        cf.write_text('\n'.join(f'{"0" * 64}  {p.name}' for p in C.tool_files()) + '\n')
        with self.assertRaises(C.Refused):
            C.verify_code_govadd(True, cf)
        cf.write_text('justone\n')
        with self.assertRaises(C.Refused):                                   # MON-B2：m3 已修（格式錯 → 拒跑）
            C.verify_code_govadd(True, cf)
        (d / 'mtlib.py').write_bytes((C.GOV_DIR / 'mtlib.py').read_bytes() + b'#')
        with self.assertRaises(C.BenchVersionError):
            C.load_mtlib(d)

    def test_t5_audit_requires_exact_lock(self):
        L = C.BENCHLIB_LOCK
        row = 'T5-AUDIT ' + ' '.join(f'{f}={L[f]}' for f in C.T5_FILES) + ' result=PASS auditor=MON-T5 date=2027-11-30'
        self.assertTrue(C.t5_audit_status(row, '2027-12-31')['audited'])
        self.assertFalse(C.t5_audit_status(row.replace(L['benchlib_v12.py'], '0' * 64), '2027-12-31')['audited'])
        self.assertFalse(C.t5_audit_status(row + '\n\tT5-AUDIT x', '2027-12-31')['audited'])


# ====================================================================== 5. 獨立重算（S1～S6、DSR、p）與 Q10 捨棄
def my_moments(x):
    x = np.asarray(x, float)
    T = len(x)
    m = x.mean()
    sd1 = math.sqrt(((x - m) ** 2).sum() / (T - 1))
    m2 = ((x - m) ** 2).mean()
    g3 = ((x - m) ** 3).mean() / m2 ** 1.5
    g4 = ((x - m) ** 4).mean() / m2 ** 2
    return m / sd1, g3, g4, T


def my_dsr(x, N, V=C.V_ANN / 252):
    sr, g3, g4, T = my_moments(x)
    g = 0.5772156649015329
    sr0 = 0.0 if N == 1 else math.sqrt(V) * ((1 - g) * ND.inv_cdf(1 - 1 / N) + g * ND.inv_cdf(1 - 1 / (N * math.e)))
    z = (sr - sr0) * math.sqrt(T - 1) / math.sqrt(1 - g3 * sr + (g4 - 1) / 4 * sr * sr)
    return ND.cdf(z), sr * math.sqrt(252), sr0 * math.sqrt(252)


def my_lw_p(a, b):
    T = len(a)
    m1, m2, g1, g2 = a.mean(), b.mean(), (a * a).mean(), (b * b).mean()
    s1, s2 = math.sqrt(g1 - m1 * m1), math.sqrt(g2 - m2 * m2)
    d = m1 / s1 - m2 / s2
    gr = np.array([g1 / s1 ** 3, -g2 / s2 ** 3, -m1 / (2 * s1 ** 3), m2 / (2 * s2 ** 3)])
    Y = np.column_stack([a - m1, b - m2, a * a - g1, b * b - g2])
    q = int(math.floor(4 * (T / 100.0) ** (2.0 / 9.0)))
    S = Y.T @ Y / T
    for j in range(1, q + 1):
        G = Y[j:].T @ Y[:-j] / T
        S = S + (1 - j / (q + 1)) * (G + G.T)
    se = math.sqrt(float(gr @ S @ gr) / T)
    return 1 - ND.cdf(d / se)


def my_metrics(r, rf, base):
    nav = np.cumprod(1 + r.to_numpy())
    navs = pd.Series(np.concatenate([[1.0], nav]), index=pd.DatetimeIndex([base]).append(r.index))
    yrs = (r.index[-1] - base).days / 365.25
    cagr = nav[-1] ** (1 / yrs) - 1
    ex = (r - rf).to_numpy()
    sh = ex.mean() / ex.std(ddof=1) * math.sqrt(252)
    me = navs.groupby([navs.index.year, navs.index.month]).last()
    mdd_m = float((me / me.cummax() - 1).min())
    r12 = (me / me.shift(12) - 1).dropna()
    ye = navs.groupby(navs.index.year).last()
    yr = (ye / ye.shift(1) - 1).dropna()
    return dict(cagr=cagr, sharpe=sh, mdd_m=mdd_m, pos12=float((r12 > 0).mean()), n12=len(r12), n_loss=int((yr < 0).sum()), worst=float(yr.min()),
                years=sorted(set(r.index.year)))


def _status_ge(v, th):
    return C.ST_PASS if (math.isfinite(v) and v >= th) else C.ST_FAIL


class T5_Numeric(unittest.TestCase):
    E = '2028-12-31'
    SPEC = (('M3', 0.0007, 0.008), ('M4', 0.0004, 0.012))      # 弱策略：p 多半飽和、S6 未達標
    SEED = 101
    TAG = 'weak'

    @classmethod
    def setUpClass(cls):
        S = stack()
        cls.B, cls.MT = S['B'], S['MT']
        cls.N, cls.NU = 6353, 11748            # 現行帳尾（gov03_registry.tail()，2026-12-08）
        cls.series = {}
        for i, (c, mu, sd) in enumerate(cls.SPEC):
            base, r = synth_r('2023-01-03', '2026-11-20', cls.SEED + i, mu, sd)
            cls.series[c] = entry(cls.B, base, r)
        cls.dir = tmp('num')
        cls.rep, cls.jf, cls.ef = T2.run_synthetic(cls.dir, cls.E, J_pending(cls.E), 'j', cls.series, cls.N, cls.NU, T2.Params(**PARAMS),
                                                   end_is_year_end=False, write=True, B=cls.B, MT=cls.MT, benchlib_audited=True)
        cls.outs = {tuple(k.split('_')[1:3]): json.loads(v) for k, v in cls.jf.items()}
        cls.rf = {}
        for c in C.CELLS:
            D0 = cls.B.Data(cls.series[c]['base'])
            cls.rf[c] = pd.Series(D0.rf, index=D0.IDX).reindex(cls.series[c]['r'].index)
        # 由 excess 檔自建 d、d̃
        cls.dd = {}
        root = cls.dir / 'gov_addendum'
        for (c, k), o in cls.outs.items():
            for lab, v in o['variants'].items():
                for X in C.BENCH_KEYS:
                    fn = root / f'excess_{cls.E}' / f'{c}_{k}_{lab}' / cls.B.excess_filename(C.STRATEGY_CODE[c], C.BENCH_FILE_CODE[X], 'oosF2028')
                    df = pd.read_csv(fn, index_col=0, parse_dates=True, float_precision='round_trip')
                    s, b, rf = df['strategy_ret'], df['benchmark_ret'], df['rf']
                    assert (s.to_numpy() == cls.series[c]['r'].to_numpy()).all()
                    assert (rf.to_numpy() == cls.rf[c].to_numpy()).all()
                    h = (v.get('detail') or {}).get(X, {}).get('h')
                    if h is None:
                        h = (v.get('h') or {}).get(X)
                    d = (s - b).to_numpy()
                    dt = ((s - rf) - h * (b - rf)).to_numpy() if h is not None else d
                    cls.dd[(c, k, lab, X)] = dict(d=d, dt=dt, a=(s - rf).to_numpy(), bb=(b - rf).to_numpy())

    def log(self, item, mine, tool):
        eq = (mine == tool) if not (isinstance(mine, float) and isinstance(tool, float)) else (mine == tool or abs(mine - tool) <= 1e-12 * max(1, abs(mine)))
        item = f'[{self.TAG}] {item}'
        NUMLOG.append((item, repr(mine), repr(tool), 'OK' if eq else 'DIFF', '' if mine == tool else f'{abs(float(mine) - float(tool)):.2e}'))
        return eq

    def test_s1_s5(self):
        for c in C.CELLS:
            r, base = self.series[c]['r'], self.series[c]['base']
            m = my_metrics(r, self.rf[c], base)
            tv = self.rep['cells'][c]['S1_S5']['values']
            ts = self.rep['cells'][c]['S1_S5']['status']
            self.assertTrue(self.log(f'{c} S1 cagr', m['cagr'], tv['S1']))
            self.assertTrue(self.log(f'{c} S2 mdd_monthend', m['mdd_m'], tv['S2']))
            self.assertTrue(self.log(f'{c} S3 n_loss*', m['n_loss'], tv['S3']['n_loss_years_star']))
            self.assertTrue(self.log(f'{c} S3 worst*', m['worst'], tv['S3']['worst_year_star']))
            Y = len(m['years'])
            self.assertTrue(self.log(f'{c} S3 allowed floor(3Y/19)', (3 * Y) // 19, tv['S3']['allowed_loss_years']))
            self.assertTrue(self.log(f'{c} S4 pos12', m['pos12'], tv['S4']['pos12_share']))
            self.assertTrue(self.log(f'{c} S4 n_windows', m['n12'], tv['S4']['n_windows']))
            self.assertTrue(self.log(f'{c} S5 sharpe', m['sharpe'], tv['S5']))
            want = dict(S1=_status_ge(m['cagr'], 0.06), S2=_status_ge(m['mdd_m'], -0.20),
                        S3=(C.ST_PASS if m['n_loss'] <= (3 * Y) // 19 and m['worst'] >= -0.10 else C.ST_FAIL),
                        S4=(C.ST_SAMPLE if m['n12'] < 12 else _status_ge(m['pos12'], 0.8)), S5=_status_ge(m['sharpe'], 0.8))
            for k, v in want.items():
                self.assertTrue(self.log(f'{c} {k} 狀態', v, ts[k]))

    def test_s6(self):
        Ns = dict(DSR_A_full=self.N, DSR_A_upper=self.NU, DSR_A_hist=4766, DSR_A_prereg=4759, DSR_B=14, DSR_B_sens=2)
        for c in C.CELLS:
            x = (self.series[c]['r'] - self.rf[c]).to_numpy()
            s6 = self.rep['cells'][c]['S6']
            mins = {}
            for col, n in Ns.items():
                dsr, sra, sr0a = my_dsr(x, n)
                t = s6['S6_r'][col]
                self.assertTrue(self.log(f'{c} S6-r {col} (N={n}) DSR', dsr, t['dsr']))
                self.assertTrue(self.log(f'{c} S6-r {col} SR0 年化', sr0a, t['sr0_ann']))
                self.assertTrue(self.log(f'{c} S6-r {col} SR 年化', sra, t['sr_ann']))
                allv = [(my_dsr(e[t2], n)[0], f'{k}/{lab}/{X}/{t2}') for (cc, k, lab, X), e in self.dd.items() if cc == c for t2 in ('d', 'dt')]
                mn = min(allv)
                mins[col] = (dsr, mn[0])
                self.assertTrue(self.log(f'{c} S6-d {col} 跨宣告最小 DSR', mn[0], s6['S6_d'][col]['min']['dsr']))
                tk = s6['S6_d'][col]['min']['key']                       # 同值並列（B0050 的 d 與 σ*／宣告無關）時鍵名可不同，比對該鍵的 DSR
                kd, kv, kX, kt = tk.split('/')
                self.assertTrue(self.log(f'{c} S6-d {col} 工具最小所在 {tk} 之 DSR', my_dsr(self.dd[(c, kd, kv, kX)][kt], n)[0], mn[0]))
                self.assertEqual(s6['S6_d'][col]['n_series'], 2 * 2 * 3 * 2)
            stA = C.ST_PASS if min(mins['DSR_A_full'] + mins['DSR_A_upper']) >= 0.95 else C.ST_FAIL
            stB = C.ST_PASS if min(mins['DSR_B']) >= 0.95 else C.ST_FAIL
            self.assertTrue(self.log(f'{c} S6 口徑 A 狀態', stA, s6['status_A']))
            self.assertTrue(self.log(f'{c} S6 口徑 B 狀態（D-051 為準）', stB, s6['status_B']))
            self.assertEqual(self.rep['summary'][C.CELLS.index(c)]['S6'], stB)

    def test_p_values(self):
        NM = max(self.N - 2, self.NU - 2)
        rows = {(x['cell'], x['decl'], x['variant'], x['bench']): x for x in self.rep['descriptive_p_5_1_e']}
        self.assertEqual(len(rows), 24)
        for key, x in rows.items():
            c, k, lab, X = key
            e = self.dd[key]
            p_raw = my_lw_p(e['a'], e['bb'])
            self.assertTrue(self.log(f'{c}/{k}/{lab}/{X} p_raw(LW)', p_raw, x['p_raw']))
            self.assertTrue(self.log(f'{c}/{k}/{lab}/{X} p_B(14)', min(1.0, 14 * p_raw), x['p_B']))
            self.assertTrue(self.log(f'{c}/{k}/{lab}/{X} p_B2(2)', min(1.0, 2 * p_raw), x['p_B2']))
            # SPA 層一：自行組欄
            p_spa = self.my_spa(c, k, lab, X)
            self.assertTrue(self.log(f'{c}/{k}/{lab}/{X} p_SPA_L1', p_spa, x['p_spa_l1']))
            dmin = min(my_dsr(e[t], n)[0] for t in ('d', 'dt') for n in (self.N, self.NU))
            pA = max(p_raw, min(1.0, NM * p_raw + p_spa), 1 - dmin)
            self.assertTrue(self.log(f'{c}/{k}/{lab}/{X} p_A', pA, x['p_A']))

    def my_spa(self, c, k, lab, X):
        o = 'M4' if c == 'M3' else 'M3'
        best = 0.0
        for t in ('d', 'dt'):
            cand = self.dd[(c, k, lab, X)][t]
            sib = [self.dd[(c, k, v2, X)][t] for v2 in self.outs[(c, k)]['variants'] if v2 != lab]
            for cv in C.BENCH_KEYS:
                comp = self.dd[(o, k, lab, cv)][t]
                Dm = np.column_stack([cand, comp] + sib)
                L0 = self.MT.block_length(Dm, cand_col=0)
                for mult in (0.5, 1.0, 2.0):
                    r = self.MT.spa(Dm, B=PARAMS['spa_B'], mean_block=max(1.0, mult * L0), seed=20261231, chunk=2000)
                    p = max(r['p_c'], r['p_u']) if len(cand) < 1000 else r['p_c']
                    best = max(best, p)
        return best

    def test_bvol_reading(self):
        outs = list(self.outs.values())
        want = T2.R_NOT_BEAT if any(not o['beat_provisional'] for o in outs) else T2.R_PROV
        self.assertTrue(self.log('B-VOL 判讀（4 次 judge 合併）', want, self.rep['bvol']['reading_5_1_d']))


    def test_descriptive_conclusion(self):
        rows = {(x['cell'], x['decl'], x['variant'], x['bench']): x for x in self.rep['descriptive_p_5_1_e']}
        reading = self.rep['bvol']['reading_5_1_d']
        for c in C.CELLS:
            dc = self.rep['cells'][c]['descriptive_conclusion']
            for cal in ('A', 'B', 'B2'):
                ok = reading == T2.R_PROV
                for (cc, k), o in self.outs.items():
                    if cc != c:
                        continue
                    for lab in o['variants']:
                        fl = o['floors']
                        brs = [o['variants'][lab]['branch'], (fl['v1.4'].get('branches') or {}).get(lab), (fl['v1.3'].get('branches') or {}).get(lab),
                               fl['v1.2'].get('branch') if fl['v1.2'].get('sigma_star_v12') == o['variants'][lab]['sigma_star'] else None]
                        keys = set(C.BENCH_KEYS) if any(b is None for b in brs) else set().union(
                            *[{X for X, cs in self.B._REQ[b].items() if 'W1' in cs} for b in brs])
                        for X in keys:
                            x = rows[(c, k, lab, X)]
                            pX = {'A': x['p_A'], 'B': min(1.0, 14 * x['p_raw']), 'B2': min(1.0, 2 * x['p_raw'])}[cal]
                            if pX is None or not (max(x['p_raw'], pX) < 0.05):
                                ok = False
                self.assertTrue(self.log(f'{c} 口徑 {cal} 描述性結論 holds', ok, dc[cal]['holds']))


class T5_NumericStrong(T5_Numeric):
    SPEC = (('M3', 0.0022, 0.007), ('M4', 0.0016, 0.010))      # 強策略：p_raw 很小、SPA 未飽和、S6 口徑 B 可能達標
    SEED = 301
    TAG = 'strong'


class T6_Q10Discard(unittest.TestCase):
    """Q10：已定案格的內部 judge 輸出只用於重建 d、d̃；任意改寫其判讀欄位（verdict、beat、final、floors、failed、branch、p_raw）不得改變報告任何位元組
    （run_utc 除外）；且報告與檔案中不得出現該格的 judge／excess／判讀。"""

    def test_discard(self):
        S = stack()
        B, MT = S['B'], S['MT']
        base, r3 = synth_r('2023-01-03', '2026-11-20', 201, 0.0006, 0.009)
        _, r4 = synth_r('2023-01-03', '2026-11-20', 202, 0.0002, 0.011)
        s3, s4 = entry(B, base, r3), entry(B, base, r4)
        orig = B.judge

        def run(mutate):
            def j(r, *a, **k):
                out = orig(r, *a, **k)
                if mutate and k.get('strategy_sha256') == s4['sha']:
                    out = copy.deepcopy(out)
                    out.update(verdict='打贏', final=True, beat=True, beat_provisional=not out['beat_provisional'], beat_v15_rules=True)
                    for f in ('v1.4', 'v1.3', 'v1.2'):
                        if isinstance(out['floors'].get(f), dict):
                            out['floors'][f]['beat'] = not out['floors'][f].get('beat')
                    for v in out['variants'].values():
                        v['failed'] = ['X']
                        v['branch'] = 'L'
                        v['p_raw'] = {x: 0.0 for x in v['p_raw']}
                return out
            B.judge = j
            try:
                return T2.run_synthetic(tmp('q10'), '2029-12-31', J_pending('2029-12-31'), 'j', {'M3': s3}, 6353, 11748, T2.Params(**PARAMS),
                                        spa_series={'M4': s4}, end_is_year_end=False, write=True, B=B, MT=MT, benchlib_audited=True)
            finally:
                B.judge = orig
        a = run(False)
        b = run(True)
        ra, rb = copy.deepcopy(a[0]), copy.deepcopy(b[0])
        for x in (ra, rb):
            x.pop('run_utc')
            x.pop('files', None)
        self.assertEqual(C.dumps(ra), C.dumps(rb))
        self.assertEqual(a[1], b[1])
        self.assertEqual(a[2], b[2])
        self.assertTrue(all('M4' not in n for n in list(a[1]) + list(a[2])))
        txt = C.dumps(ra)
        self.assertNotIn('M4_TRAIN', txt)
        self.assertNotIn('M4_PRE', txt)
        self.assertEqual([row['cell'] for row in ra['summary']], ['M3'])
        self.assertEqual(sorted(ra['cells']), ['M3'])
        NUMLOG.append(('Q10 已定案格 judge 判讀欄改寫前後報告', 'bytes 相同', 'bytes 相同', 'OK', ''))


# ====================================================================== 7. MON-B2：版本化後的新漏洞（挑版本 k、藏舊版、用未推送版本）
import subprocess  # noqa: E402


def _git(d, *a):
    env = dict(PATH='/usr/bin:/bin', HOME=str(d), GIT_CONFIG_NOSYSTEM='1', LC_ALL='C', GIT_TERMINAL_PROMPT='0')
    r = subprocess.run(['/usr/bin/git', '-C', str(d), '-c', 'user.name=monb', '-c', 'user.email=monb@invalid', '-c', 'commit.gpgsign=false',
                        '-c', 'init.defaultBranch=main', *a], capture_output=True, env=env)
    assert r.returncode == 0, r.stderr
    return r.stdout.decode().strip()


MAIN_BRANCH = C.MAINLINE_REF[len('refs/remotes/origin/'):]


class T7_VersionHoles(unittest.TestCase):
    """情境：MON 先核 v1＝PASS，後發現問題改核 v2＝FAIL（已 commit 並推到 origin）。執行者想讓 T2 改用對自己有利的 v1。
    期望（安全行為）：凡 git 歷史或 origin 上存在的版本，只要不是「已推送且工作目錄＝HEAD」，一律拒跑，不得退回較小的 k。
    以下 test_hole_* 斷言的是安全行為；失敗＝漏洞成立（MON-B2 阻擋項）。"""
    E = '2027-12-31'

    def _setup(self):
        d = tmp('hole')
        root = d / 'gov_addendum'
        root.mkdir()
        out = C.OutDir(root, official=False)
        m1 = b'{"v": 1}\n'
        M1 = C.manifest_version_name(self.E, 1)
        (root / M1).write_bytes(m1)
        cs = []
        for k, res in ((1, 'PASS'), (2, 'FAIL')):
            t = (f'check\t{C.MCHECK_TAG}\t{self.E}\nmanifest_file\t{M1}\nmanifest_sha256\t{C.sha_bytes(m1)}\nresult\t{res}\n'
                 f'mon\tMON-C\nutc\t2028-01-1{k}T00:00:00Z\n').encode()
            (root / C.manifest_check_name(self.E, k)).write_bytes(t)
            cs.append(t)
        h = {f'gov_addendum/{M1}': [('m1', m1)], f'gov_addendum/{C.manifest_check_name(self.E, 1)}': [('k1', cs[0])],
             f'gov_addendum/{C.manifest_check_name(self.E, 2)}': [('k2', cs[1])]}
        return d, root, out, h, cs

    def test_baseline_fail_v2_blocks(self):
        d, root, out, h, cs = self._setup()
        with self.assertRaises(C.IncompleteInput):
            C.check_manifest_mon(C.SimGit(d, h, ('m1', 'k1', 'k2')), out, self.E)

    def _try(self, git, out):
        try:
            info = C.check_manifest_mon(git, out, self.E)
            return f'採用 v{info["k"]}（PASS）；版本表 {[(v["k"], v["status"]) for v in info["check_versions"]]}'
        except C.Refused as e:
            return f'Refused：{e}'
        except C.IncompleteInput as e:
            return f'IncompleteInput：{e}'

    def test_hole_a_dirty_working_copy(self):
        """(a) 已推送的 v2 在工作目錄多加一個位元組（不 commit）→ file_git_state 把它當 not_pushed 略過，改取 v1＝PASS。"""
        d, root, out, h, cs = self._setup()
        (root / C.manifest_check_name(self.E, 2)).write_bytes(cs[1] + b'\n')
        r = self._try(C.SimGit(d, h, ('m1', 'k1', 'k2')), out)
        HOLES['a_dirty'] = r
        self.assertTrue(r.startswith('Refused'), r)

    def test_hole_b_deleted_in_head(self):
        """(b) commit 刪除已推送的 v2，再以未追蹤檔放回工作目錄 → head_blob 為 None → 「尚未 commit」→ 略過，改取 v1。"""
        d, root, out, h, cs = self._setup()
        h[f'gov_addendum/{C.manifest_check_name(self.E, 2)}'] = [('k2rm', None), ('k2', cs[1])]
        r = self._try(C.SimGit(d, h, ('m1', 'k1', 'k2', 'k2rm')), out)
        HOLES['b_deleted'] = r
        self.assertTrue(r.startswith('Refused'), r)

    def test_hole_b2_receipt_same_path(self):
        """(b′) 收件檔同理：已推送的 v2（正確）與 v1（誤植）— 弄髒 v2 → 退回 v1。此方向對執行者不利（變未完成），僅示範機制一致。"""
        d, root, out, _, _ = self._setup()
        R1, R2 = C.receipt_name(self.E, 1), C.receipt_name(self.E, 2)
        b1 = f'receipt\t{C.RECEIPT_TAG}\t{self.E}\nt1_record_sha256\t{C.sha_bytes(b"rec")}\nseries\tM3\t{"1" * 64}\nmon\tMON-C\nutc\t2028-01-10T00:00:00Z\n'.encode()
        b2 = b1.replace(b'1' * 64, b'2' * 64)
        (root / R1).write_bytes(b1)
        (root / R2).write_bytes(b2 + b'#\n')
        rec = dict(cells=['M3'], series={'M3': dict(series_sha256='1' * 64)}, run_utc='2028-01-05T00:00:00Z')
        try:
            info = C.check_freeze_receipt_refusing(C.SimGit(d, {f'gov_addendum/{R1}': [('r1', b1)], f'gov_addendum/{R2}': [('r2', b2)]},
                                                            ('r1', 'r2')), out, self.E, rec, b'rec')
            r = f'採用 v{info["k"]}' if isinstance(info, dict) else f'{type(info).__name__}'
        except C.Refused as e:
            r = f'Refused：{e}'
        HOLES['b2_receipt'] = r
        self.assertTrue(r.startswith('Refused'), r)

    def test_hole_c_real_git_reset(self):
        """(c) 真 git：v1 PASS、v2 FAIL 都已推到 origin；本機 git reset --hard 回 v1 的 commit（HEAD 不再含 v2，工作目錄也沒有 v2）。
        ever_added 只看 HEAD 歷史 → 看不到 v2；require_committed_and_pushed 只問加入 commit 是否在 origin，不要求 HEAD 在 origin 主線上 → 採用 v1。"""
        d = tmp('realgit')
        origin, wd = d / 'origin.git', d / 'wd'
        _git(d, 'init', '--bare', '-q', str(origin))
        _git(d, 'clone', '-q', str(origin), str(wd))
        root = wd / 'gov_addendum'
        root.mkdir()
        m1 = b'{"v": 1}\n'
        M1 = C.manifest_version_name(self.E, 1)
        (root / M1).write_bytes(m1)

        def chk(k, res):
            t = (f'check\t{C.MCHECK_TAG}\t{self.E}\nmanifest_file\t{M1}\nmanifest_sha256\t{C.sha_bytes(m1)}\nresult\t{res}\n'
                 f'mon\tMON-C\nutc\t2028-01-1{k}T00:00:00Z\n').encode()
            (root / C.manifest_check_name(self.E, k)).write_bytes(t)
        chk(1, 'PASS')
        _git(wd, 'add', '-A')
        _git(wd, 'commit', '-qm', 'v1')
        c1 = _git(wd, 'rev-parse', 'HEAD')
        chk(2, 'FAIL')
        _git(wd, 'add', '-A')
        _git(wd, 'commit', '-qm', 'v2')
        _git(wd, 'push', '-q', 'origin', 'HEAD:' + MAIN_BRANCH)
        _git(wd, 'fetch', '-q', 'origin')
        out = C.OutDir(root, official=False)
        g = C.GitRepo(wd)
        self.assertTrue(self._try(g, out).startswith('IncompleteInput'))   # 正常：v2＝FAIL 擋下
        _git(wd, 'reset', '-q', '--hard', c1)
        self.assertNotEqual(g.origin_main(), c1)                            # 主線仍在 v2
        self.assertIn('origin/' + MAIN_BRANCH, g.remote_contains(c1))
        self.assertNotIn(C.manifest_check_name(self.E, 2), g.ever_added(root))
        r = self._try(g, out)
        HOLES['c_reset'] = r
        self.assertTrue(r.startswith('Refused'), r)

    def test_hole_c2_real_git_reset_hides_report(self):
        """(c′) 同一機制也藏得住已推送的 REPORT／未完成／拒跑紀錄：T2 的「REPORT 已產出過」只看工作目錄與 HEAD 歷史，
        count_prior_runs 只看工作目錄。本機 reset 回 REPORT 之前 → 不再拒跑（可重跑），8.4 重跑次數歸零。"""
        d = tmp('realgit2')
        origin, wd = d / 'origin.git', d / 'wd'
        _git(d, 'init', '--bare', '-q', str(origin))
        _git(d, 'clone', '-q', str(origin), str(wd))
        root = wd / 'gov_addendum'
        root.mkdir()
        (root / 'README').write_text('x')
        _git(wd, 'add', '-A')
        _git(wd, 'commit', '-qm', 'base')
        c0 = _git(wd, 'rev-parse', 'HEAD')
        (root / f'REPORT_INCOMPLETE_{self.E}_20280110T000000Z.json').write_text('{}')
        (root / f'REPORT_{self.E}.json').write_text('{}')
        _git(wd, 'add', '-A')
        _git(wd, 'commit', '-qm', 'report')
        _git(wd, 'push', '-q', 'origin', 'HEAD:' + MAIN_BRANCH)
        _git(wd, 'fetch', '-q', 'origin')
        out = C.OutDir(root, official=False)
        g = C.GitRepo(wd)
        sv = C.FWD
        C.FWD = d / 'nofwd'
        try:
            with self.assertRaises(C.Refused) as cm:
                T2._run_real_registered(self.E, out, g, '2028-02-01T00:00:00Z', {})
            self.assertIn('已產出過', str(cm.exception))
            self.assertEqual(C.count_prior_runs(out, self.E, git=g)['n_prior_runs'], 1)
            _git(wd, 'reset', '-q', '--hard', c0)
            with self.assertRaises(C.Refused) as cm:
                T2._run_real_registered(self.E, out, g, '2028-02-01T00:00:00Z', {})
        finally:
            C.FWD = sv
        HOLES['c2_report'] = f'reset 後：{str(cm.exception)[:60]}；prior_runs＝{C.count_prior_runs(out, self.E, git=g)["n_prior_runs"]}'
        self.assertEqual(C.count_prior_runs(out, self.E, git=g)['n_prior_runs'], 1)
        self.assertIn('已產出過', str(cm.exception), HOLES['c2_report'])

    def test_untracked_higher_version_never_adopted(self):
        """(d) 未 commit／未推送的版本本身不會被採用（正面確認）；但其存在只揭露、不拒跑。"""
        d, root, out, h, cs = self._setup()
        del h[f'gov_addendum/{C.manifest_check_name(self.E, 2)}']
        info = C.check_manifest_mon(C.SimGit(d, h, ('m1', 'k1')), out, self.E)   # v2＝FAIL 未 commit：採用 v1，v2 列為 not_pushed
        self.assertEqual(info['k'], 1)
        self.assertEqual([v['status'] for v in info['check_versions']], ['pushed', 'not_pushed'])
        (root / C.manifest_check_name(self.E, 1)).unlink()
        (root / C.manifest_check_name(self.E, 2)).rename(root / C.manifest_check_name(self.E, 1))
        with self.assertRaises(C.Refused):                                  # 只有未推送版本 → 拒跑
            C.check_manifest_mon(C.SimGit(d, {f'gov_addendum/{C.manifest_version_name(self.E, 1)}': h[f'gov_addendum/{C.manifest_version_name(self.E, 1)}']}, ('m1',)), out, self.E)


HOLES = {}

# ====================================================================== 8. MON-B3：D-064 固定主線 ref 與本機偽造
class T8_Mainline(unittest.TestCase):
    """主線 ref＝C.MAINLINE_REF（refs/remotes/origin/<研究分支>）。檢查：不遞補、不存在即拒跑；
    以及該 ref 是本機可寫的 remote-tracking ref——git update-ref 不需網路即可改。test_forge_* 斷言安全行為，失敗＝漏洞成立。"""
    E = '2027-12-31'

    def _repo(self, branch):
        d = tmp('ml')
        origin, wd = d / 'origin.git', d / 'wd'
        _git(d, 'init', '--bare', '-q', str(origin))
        _git(d, 'clone', '-q', str(origin), str(wd))
        root = wd / 'gov_addendum'
        root.mkdir()
        m1 = b'{"v": 1}\n'
        self.M1 = C.manifest_version_name(self.E, 1)
        (root / self.M1).write_bytes(m1)
        self.m1 = m1
        cs = []
        for k, res in ((1, 'PASS'), (2, 'FAIL')):
            self._chk(root, k, res)
            _git(wd, 'add', '-A')
            _git(wd, 'commit', '-qm', f'v{k}')
            cs.append(_git(wd, 'rev-parse', 'HEAD'))
        _git(wd, 'push', '-q', 'origin', 'HEAD:' + branch)
        _git(wd, 'fetch', '-q', 'origin')
        return d, wd, root, C.OutDir(root, official=False), C.GitRepo(wd), cs

    def _chk(self, root, k, res):
        t = (f'check\t{C.MCHECK_TAG}\t{self.E}\nmanifest_file\t{self.M1}\nmanifest_sha256\t{C.sha_bytes(self.m1)}\nresult\t{res}\n'
             f'mon\tMON-C\nutc\t2028-01-1{k}T00:00:00Z\n').encode()
        (root / C.manifest_check_name(self.E, k)).write_bytes(t)

    def _try(self, g, out):
        try:
            info = C.check_manifest_mon(g, out, self.E)
            return f'採用 v{info["k"]}（PASS）；版本表 {[(v["k"], v["status"]) for v in info["check_versions"]]}'
        except C.Refused as e:
            return f'Refused：{e}'
        except C.IncompleteInput as e:
            return f'IncompleteInput：{e}'

    def test_configured_ref_normal(self):
        d, wd, root, out, g, cs = self._repo(MAIN_BRANCH)
        self.assertEqual(g.origin_main(), cs[1])
        self.assertTrue(self._try(g, out).startswith('IncompleteInput'))     # v2＝FAIL 正確擋下

    def test_no_fallback_to_main_master(self):
        d, wd, root, out, g, cs = self._repo('main')
        _git(wd, 'push', '-q', 'origin', 'HEAD:master')
        _git(wd, 'fetch', '-q', 'origin')
        self.assertIsNone(g.origin_main())
        r = self._try(g, out)
        self.assertTrue(r.startswith('Refused') and C.MAINLINE_REF in r, r)
        with self.assertRaises(C.Refused):
            C.require_head_on_origin(g)

    def test_d063_important1_and_minor(self):
        """D-063 重要 1：有更高 k 未推送 → 拒跑；次要：MON-APPROVE 列須逐值相符，格式錯的列使全部核可失效。"""
        vs = [dict(k=1, file='a_v1', status='pushed'), dict(k=2, file='a_v2', status='not_pushed')]
        with self.assertRaises(C.Refused):
            C.refuse_unpushed_higher(vs, 'x')
        C.refuse_unpushed_higher(vs[:1], 'x')
        info = dict(file='MANIFEST_CHECK_2027-12-31_v2.txt', sha256='a' * 64, mon='MON-C', utc='2028-01-12T00:00:00Z')
        row = f'MON-APPROVE file={info["file"]} sha256={"a" * 64} result=PASS auditor=MON-C date=2028-01-13'
        self.assertEqual(C.check_mon_approval(row, info, '2028-01-20', 'x'), row)
        for bad in (row.replace('a' * 64, 'b' * 64), row.replace('MON-C', 'MON-B'), row.replace('2028-01-13', '2028-01-11'),
                    row.replace('2028-01-13', '2028-01-21'), row + '\nMON-APPROVE file=x', row.replace('_v2', '_v1')):
            with self.assertRaises(C.IncompleteInput):
                C.check_mon_approval(bad, info, '2028-01-20', 'x')

    def test_forge_backward_ref_hides_v2(self):
        """本機把主線 ref 改回 v1 的 commit（git update-ref），再 reset --hard → --all 看不到 v2，主線是 HEAD 的祖先 → 採用 v1。"""
        d, wd, root, out, g, cs = self._repo(MAIN_BRANCH)
        _git(wd, 'update-ref', C.MAINLINE_REF, cs[0])
        _git(wd, 'reset', '-q', '--hard', cs[0])
        r = self._try(g, out)
        HOLES['f_backward'] = r
        self.assertTrue(r.startswith('Refused'), r)

    def test_forge_forward_ref_adopts_unpushed(self):
        """本機自寫核對檔 v3＝PASS 並 commit（不推送），再把主線 ref 指到 HEAD → 被當成「已在 origin 主線」而採用。"""
        d, wd, root, out, g, cs = self._repo(MAIN_BRANCH)
        self._chk(root, 3, 'PASS')
        _git(wd, 'add', '-A')
        _git(wd, 'commit', '-qm', 'v3 local')
        _git(wd, 'update-ref', C.MAINLINE_REF, 'HEAD')
        r = self._try(g, out)
        HOLES['f_forward'] = r
        self.assertNotIn(_git(wd, 'rev-parse', 'HEAD'), _git(d, '--git-dir', str(d / 'origin.git'), 'rev-list', '--all'))   # origin 確實沒有
        self.assertTrue(r.startswith('Refused'), r)

    def test_runlog_discard_uncommitted_run(self):
        """（重要，記錄現況）T2 跑完後尚未 commit：git checkout RUNLOG_T2.txt、刪掉 REPORT_INCOMPLETE → 工作目錄回到跑前，
        check_runlog 通過、重跑次數不含被丟棄的那次。斷言現況（通過＝現況如此）。"""
        d, wd, root, out, g, cs = self._repo(MAIN_BRANCH)
        rl = root / C.RUNLOG_NAME
        rl.write_text('\t'.join(C.RUNLOG_COLS) + '\n', encoding='utf-8')
        _git(wd, 'add', '-A')
        _git(wd, 'commit', '-qm', 'runlog')
        _git(wd, 'push', '-q', 'origin', 'HEAD:' + MAIN_BRANCH)
        _git(wd, 'fetch', '-q', 'origin')
        self.assertTrue(C.check_runlog(g, out)['present'])
        inc = f'REPORT_INCOMPLETE_{self.E}_20280120T000000Z.json'
        (root / inc).write_text('{}')
        C.append_runlog(out, '2028-01-20T00:00:00Z', self.E, 'INCOMPLETE', inc, C.sha_file(root / inc), 'x')
        with self.assertRaises(C.Refused):                                  # 未 commit 時不得再跑（Q21）
            C.check_runlog(g, out)
        _git(wd, 'checkout', '-q', '--', f'gov_addendum/{C.RUNLOG_NAME}')
        (root / inc).unlink()
        rlog = C.check_runlog(g, out)
        n = C.count_prior_runs(out, self.E, git=g, runlog=rlog)['n_prior_runs']
        HOLES['g_runlog_discard'] = f'丟棄後 check_runlog 通過，n_prior_runs＝{n}'
        self.assertEqual(n, 0)




# ====================================================================== 9. MON-B4：D-065 兩層修法（ls-remote 比對、MON-C 全新 clone 覆核）
class T9_D065(unittest.TestCase):
    """第一層：工具在執行者環境內以 ls-remote 比對遠端；第二層：MON-C 在全新 clone 上 verify_clone。
    test_l1_* 測第一層能否在本機被偽造（全部不連外網：遠端改寫到本機 file:// repo，另把 HTTPS_PROXY 指到 127.0.0.1:9 保證不外連）。
    test_l2_* 測第二層是否擋得住第一層被繞過後的情境。斷言安全行為；失敗＝漏洞成立。"""
    E = '2027-12-31'

    def setUp(self):
        self._env = {k: os.environ.get(k) for k in ('HTTPS_PROXY', 'https_proxy')}
        os.environ['HTTPS_PROXY'] = os.environ['https_proxy'] = 'http://127.0.0.1:9'
        self._cwd = os.getcwd()

    def tearDown(self):
        os.chdir(self._cwd)
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_l1_cwd_repo_insteadof_forges_ls_remote(self):
        """ls-remote 以 subprocess 執行時沒有指定 cwd／-C：git 讀取「目前目錄所在 repo」的 .git/config。
        工具只檢查受審 repo 的 insteadOf；執行者 cd 到另一個自建 repo（設 url.<假遠端>.insteadOf＝固定 REMOTE_URL）再執行，
        ls-remote 便回報假遠端的 commit。"""
        d = tmp('l1')
        fake = d / 'fake.git'
        _git(d, 'init', '--bare', '-q', str(fake))
        w = d / 'w'
        _git(d, 'init', '-q', str(w))
        (w / 'x').write_text('forged')
        _git(w, 'add', '-A')
        _git(w, 'commit', '-qm', 'forged')
        forged = _git(w, 'rev-parse', 'HEAD')
        _git(w, 'push', '-q', str(fake), 'HEAD:refs/heads/' + C.MAINLINE_BRANCH)
        evil = d / 'evil'
        _git(d, 'init', '-q', str(evil))
        _git(evil, 'config', f'url.file://{fake}.insteadOf', C.REMOTE_URL)
        os.chdir(evil)
        got = C.default_ls_remote('/usr/bin/git', C.REMOTE_URL, 'refs/heads/' + C.MAINLINE_BRANCH, timeout=20)
        HOLES['l1_cwd_insteadof'] = f'ls-remote({C.REMOTE_URL}) 在 cwd＝自建 repo 時回傳 {got}（偽造 commit {forged[:12]}）'
        self.assertNotEqual(got, forged, HOLES['l1_cwd_insteadof'])

    def test_l1_repo_http_config_not_checked(self):
        """受審 repo 的 .git/config 只檢查 insteadOf 與 remote.origin.url；http.proxy、http.sslVerify、http.sslCAInfo、http.curloptResolve
        等可把連線導到本機假伺服器的設定不在檢查範圍（是否被 ls-remote 讀到取決於 cwd）。此處只記錄檢查範圍，不實際連線。"""
        d = tmp('l1b')
        _git(d, 'init', '-q', str(d / 'r'))
        r = d / 'r'
        _git(r, 'config', 'remote.origin.url', C.REMOTE_URL)
        _git(r, 'config', 'http.sslVerify', 'false')
        _git(r, 'config', 'http.curloptResolve', 'github.com:443:127.0.0.1')
        g = C.GitRepo(r, remote_url=C.REMOTE_URL, ls_remote=lambda url, ref: 'f' * 40)
        try:
            g.verify_remote_mainline()
            res = '通過（未檢查 http.* 設定）'
        except C.Refused as e:
            res = f'Refused：{e}'
        HOLES['l1_http_config'] = res
        self.assertTrue(res.startswith('Refused'), res)

    def test_l1_env_passthrough(self):
        """net＝True 時把執行者環境的 HTTPS_PROXY 與 CA 變數（GIT_SSL_CAINFO、SSL_CERT_FILE、CURL_CA_BUNDLE）原樣帶給 ls-remote：
        執行者可指定自己的 TLS 攔截代理與信任根。記錄現況（本環境的對外連線本來就經由代理與自訂 CA，屬環境信任根，工具端無法根除）。"""
        os.environ['GIT_SSL_CAINFO'] = '/nonexistent/evil-ca.pem'
        try:
            env = C._git_env(net=True)
        finally:
            os.environ.pop('GIT_SSL_CAINFO', None)
        self.assertEqual((env.get('GIT_SSL_CAINFO'), env.get('HTTPS_PROXY')), ('/nonexistent/evil-ca.pem', 'http://127.0.0.1:9'))
        self.assertNotIn('GIT_CONFIG_PARAMETERS', C._git_env(net=True))

    # ---------------------------------------------------------------- 第二層
    def _l2_scenario(self, mode):
        """真遠端 R（file://）：c1＝收件 v1、清單 v1、核對 v1＝PASS、RUNLOG 表頭；c2＝MON 推送核對 v2（FAIL；honest／parallel 情境為 PASS）。
        mode：
          'unpushed'    執行者 reset 回 c1、START（c3）、REPORT（c4），不推送；
          'merge'       同上，以一般合併推上遠端；REPORT 照工具寫法 start_commit＝c3；
          'fake_start'  同 merge，但 REPORT 的 start_commit 與 origin_main_commit 手改為 c1（REPORT 是可手寫的文字檔）；
          'honest'      不 reset；START（c3，c2 之後）推送後，REPORT（c4）推送；版本表含 v1、v2；
          'parallel'    honest，但另一位代理人以 c2 為基底推了一個無關檔案的 commit，於 REPORT 之後合併推送。"""
        d = tmp('l2')
        R = d / 'R.git'
        _git(d, 'init', '--bare', '-q', str(R))
        w = d / 'w'
        _git(d, 'clone', '-q', str(R), str(w))
        gov = w / 'gov_addendum'
        gov.mkdir()
        E = self.E
        files, commit_of = {}, {}

        def put(name, b):
            (gov / name).write_bytes(b)
            files[name] = b

        def commit(msg, names=()):
            _git(w, 'add', '-A')
            _git(w, 'commit', '-qm', msg)
            c = _git(w, 'rev-parse', 'HEAD')
            for n in names:
                commit_of[n] = c
            return c
        honest = mode in ('honest', 'parallel', 'post_start')
        M1 = C.manifest_version_name(E, 1)

        def chk(res):                                                      # MON-B6：核對檔改用正式格式（D-067 4c 會解析）
            return (f'check\t{C.MCHECK_TAG}\t{E}\nmanifest_file\t{M1}\nmanifest_sha256\t{C.sha_bytes(files[M1])}\n'
                    f'result\t{res}\nmon\tMON-C\nutc\t2028-01-10T00:00:00Z\n').encode()
        put(C.receipt_name(E, 1), b'receipt v1\n')
        put(C.manifest_version_name(E, 1), b'{"v": 1}\n')
        put(C.manifest_check_name(E, 1), chk('PASS'))
        put(C.RUNLOG_NAME, ('\t'.join(C.RUNLOG_COLS) + '\n').encode())
        c1 = commit('c1', [C.receipt_name(E, 1), C.manifest_version_name(E, 1), C.manifest_check_name(E, 1)])
        _git(w, 'push', '-q', 'origin', 'HEAD:' + C.MAINLINE_BRANCH)
        put(C.manifest_check_name(E, 2), chk('PASS' if honest else 'FAIL'))
        c2 = commit('c2 MON', [C.manifest_check_name(E, 2)])
        _git(w, 'push', '-q', 'origin', 'HEAD:' + C.MAINLINE_BRANCH)
        if mode == 'parallel':
            w2 = d / 'w2'
            _git(d, 'clone', '-q', '--branch', C.MAINLINE_BRANCH, str(R), str(w2))
            (w2 / 'other.txt').write_text('unrelated research note\n')
            _git(w2, 'add', '-A')
            _git(w2, 'commit', '-qm', 'other agent')
            if mode == 'parallel':                                         # MON-B7：事後製造的平行 commit，committer 時間回填到 2000 年
                r_ = subprocess.run(['/usr/bin/git', '-C', str(w2), '-c', 'user.name=monb', '-c', 'user.email=monb@invalid',
                                     'commit', '-q', '--amend', '--no-edit', '--date=2000-01-01T00:00:00Z'], capture_output=True,
                                    env=dict(PATH='/usr/bin:/bin', HOME=str(d), GIT_COMMITTER_DATE='2000-01-01T00:00:00Z', LC_ALL='C'))
                assert r_.returncode == 0, r_.stderr
            self._P = _git(w2, 'rev-parse', 'HEAD')
        if not honest:
            _git(w, 'reset', '-q', '--hard', c1)                              # 執行者藏起 v2（第一層已被繞過或直接手寫）
        base = c2 if honest else c1
        run_utc = '2028-02-01T00:00:00Z'
        with open(gov / C.RUNLOG_NAME, 'a', encoding='utf-8') as f:
            f.write('\t'.join(['2028-01-31T00:00:00Z', E, 'START', '-', '-', f'decisions_sha256={"0" * 64} origin_main={base}']) + '\n')
        c3 = commit('c3 START')
        if honest:
            _git(w, 'push', '-q', 'origin', 'HEAD:' + C.MAINLINE_BRANCH)
        if mode == 'post_start':                                           # START 推送後、REPORT 推送前，MON 推送核對 v3＝FAIL（凍結期間）
            put(C.manifest_check_name(E, 3), chk('FAIL'))
            commit('c3b MON v3 FAIL during freeze', [C.manifest_check_name(E, 3)])
            _git(w, 'push', '-q', 'origin', 'HEAD:' + C.MAINLINE_BRANCH)
        start = c1 if mode == 'fake_start' else c3
        vt = lambda n, k: dict(k=k, file=n, sha256=C.sha_bytes(files[n]), status='pushed', commit=commit_of[n])   # noqa: E731
        checks = [vt(C.manifest_check_name(E, 1), 1)] + ([vt(C.manifest_check_name(E, 2), 2)] if honest else [])
        rep = dict(run_utc=run_utc, inputs=dict(
            git_d063=dict(origin_main_commit=start, head_commit=c3),
            start_d065=dict(start_run_utc='2028-01-31T00:00:00Z', start_commit=start),
            freeze_receipt_q4=dict(k=1, file=C.receipt_name(E, 1), sha256=C.sha_bytes(files[C.receipt_name(E, 1)]),
                                   versions=[vt(C.receipt_name(E, 1), 1)]),
            manifest_check_q5=dict(k=len(checks), file=checks[-1]['file'], sha256=checks[-1]['sha256'], manifest_file=M1,
                                   check_versions=checks, manifest_versions=[vt(C.manifest_version_name(E, 1), 1)]),
            prior_runs_8_4=dict(incomplete=[], refused=[], discarded_starts=[], n_prior_runs=0)))
        rb = json.dumps(rep).encode()
        (gov / f'REPORT_{E}.json').write_bytes(rb)
        with open(gov / C.RUNLOG_NAME, 'a', encoding='utf-8') as f:
            f.write('\t'.join([run_utc, E, 'REPORT', f'REPORT_{E}.json', C.sha_bytes(rb), '已寫 REPORT']) + '\n')
        commit('c4 REPORT')
        if mode != 'unpushed':
            if not honest:
                _git(w, 'fetch', '-q', 'origin')
                _git(w, 'merge', '-q', '--no-edit', 'origin/' + C.MAINLINE_BRANCH)
            _git(w, 'push', '-q', 'origin', 'HEAD:' + C.MAINLINE_BRANCH)       # 一般推送，非 force-push
        if mode == 'parallel':
            _git(w2, 'pull', '-q', '--no-rebase', '--no-edit', 'origin', C.MAINLINE_BRANCH)
            _git(w2, 'push', '-q', 'origin', 'HEAD:' + C.MAINLINE_BRANCH)
        clone = d / 'mon_c_clone'
        _git(d, 'clone', '-q', '--branch', C.MAINLINE_BRANCH, f'file://{R}', str(clone))
        g = C.GitRepo(clone, remote_url=C.ORIGIN_CONFIGURED)                     # 第二層的 ls-remote 指向真遠端 R
        r = T2.verify_clone(clone, E, git=g, gov_rel='gov_addendum', today='2028-02-02', protect=())
        self._g, self._clone, self._gov = g, clone, C.OutDir(clone / 'gov_addendum', official=False)
        HOLES['l2_' + mode] = f'verify_clone → {r["result"]}；' + '；'.join(('OK ' if c['ok'] else 'NG ') + c['check'][:24] for c in r['checks'])
        return r

    def test_l2_unpushed_report_fails(self):
        self.assertEqual(self._l2_scenario('unpushed')['result'], 'FAIL')

    def test_l2_hidden_v2_via_merge(self):
        """MON-B4 阻擋 1 的回歸：工具照實記錄 start_commit＝c3（與 c2 平行）→ 3a 擋下。"""
        self.assertEqual(self._l2_scenario('merge')['result'], 'FAIL', HOLES.get('l2_merge'))

    def test_l2_honest_passes(self):
        """正面：誠實流程（START 在 c2 之後、版本表完整）→ PASS（覆核不是一律 FAIL）。"""
        self.assertEqual(self._l2_scenario('honest')['result'], 'PASS', HOLES.get('l2_honest'))

    def test_l2_fake_start_commit(self):
        """MON-B5 新漏洞：REPORT 是可手寫的文字檔，verify_clone 直接採信 REPORT 自報的 start_commit。
        把 start_commit 與 origin_main_commit 改寫成 c1（c2＝FAIL 是 c1 的後代，不算平行；START 時已存在的版本只剩 v1）
        → 3a、4 都通過；RUNLOG 中真正的 START 列是在 c3 加入的（與 c2 平行），verify 沒有從 git 歷史自行推導。"""
        r = self._l2_scenario('fake_start')
        self.assertEqual(r['result'], 'FAIL', HOLES.get('l2_fake_start'))

    def test_l2_post_start_push_before_report(self):
        """MON-B6：START（S）推送後、REPORT 推送前，主線又有 MON 的核對 v3＝FAIL（S 的後代，不算平行）。
        誠實的工具在 --real 時會因「主線最新 commit ≠ START commit」拒跑；手算者把 REPORT 接在 v3 之上推送。
        verify 只看 S 時的版本（v3 在 S 之後 → 忽略）、不檢查 S 與 REPORT commit 之間是否有他人 commit → 期望 FAIL。"""
        r = self._l2_scenario('post_start')
        self.assertEqual(r['result'], 'FAIL', HOLES.get('l2_post_start'))
        self.assertEqual(r['verdict'], 'FAIL')                               # D-068 3d：改到 MON 檔 → FAIL（不得授權重跑）

    def test_l2_parallel_unrelated_commit(self):
        """（重要，記錄現況）共用研究分支上，其他代理人與 START 平行、只改無關檔案的 commit 也會使 3a NG；
        而 REPORT 已推送後不能重產 → 該評估日卡死。斷言現況＝FAIL。"""
        r = self._l2_scenario('parallel')
        self.assertEqual(r['result'], 'FAIL', HOLES.get('l2_parallel'))
        self.assertEqual(r.get('verdict'), T2.PARALLEL_VERDICT)              # D-067：可經總監授權重跑
        HOLES['l2_parallel'] += f'；verdict＝{r.get("verdict")}（平行 commit 是在 REPORT 推送「之後」才合併）'
        # D-068 (b) 以 committer 時間判斷「早於前版 REPORT 結束 commit」：時間可由 GIT_COMMITTER_DATE 任意回填
        rows = C.check_runlog(self._g, self._gov)['rows']
        it = T2.interruption(self._g, self._gov, self.E, rows, f'REPORT_{self.E}.json', self._g.origin_main(), self._clone, ())
        tp, te = self._g.commit_time(self._P), self._g.commit_time(it['end'])
        HOLES['l2_backdate'] = f'事後製造的平行 commit {self._P[:12]} 在 par 中＝{self._P in (it["par"] or [])}；committer 時間 {tp} < REPORT 結束 {te}＝{tp < te}'
        self.assertIn(self._P, it['par'])
        self.assertLess(tp, te)                                               # 記錄現況：時間檢查可被回填繞過（屬共用身分殘餘風險）


    def test_verify_cli_on_small_synthetic_clone(self):
        """題 3（MON-B5 改用小型合成 repo，不 clone 實際 repo）：file:// 全新 clone 上執行 CLI --verify（子程序，唯讀）。
        clone 的 remote.origin.url 是 file://，與固定 REMOTE_URL 不同 → rc 4、不崩潰、不寫檔、不連網。"""
        d = tmp('vc')
        R = d / 'R.git'
        _git(d, 'init', '--bare', '-q', str(R))
        w = d / 'w'
        _git(d, 'clone', '-q', str(R), str(w))
        (w / 'README').write_text('x')
        _git(w, 'add', '-A')
        _git(w, 'commit', '-qm', 'c')
        _git(w, 'push', '-q', 'origin', 'HEAD:' + C.MAINLINE_BRANCH)
        clone = d / 'clone'
        _git(d, 'clone', '-q', '--branch', C.MAINLINE_BRANCH, f'file://{R}', str(clone))
        before = sorted(str(x) for x in clone.rglob('*') if '.git' not in x.parts)
        env = dict(PATH='/usr/bin:/bin', HOME=str(d), LC_ALL='C.UTF-8', HTTPS_PROXY='http://127.0.0.1:9', https_proxy='http://127.0.0.1:9')
        r = subprocess.run([sys.executable, '-I', '-B', '-W', 'ignore', str(TOOLS / 'govadd_t2_calc.py'), '--verify', str(clone),
                            '--eval-date', self.E], capture_output=True, env=env, timeout=120, cwd=str(d))
        HOLES['verify_cli'] = f'rc={r.returncode}；' + ' | '.join(ln for ln in r.stdout.decode('utf-8', 'replace').splitlines()
                                                              if ln.startswith(('OK', 'NG')))[:200]
        self.assertEqual(r.returncode, 4)
        self.assertEqual(before, sorted(str(x) for x in clone.rglob('*') if '.git' not in x.parts))
        res = T2.verify_clone(clone, self.E, git=C.GitRepo(clone, remote_url=C.ORIGIN_CONFIGURED), today='2026-12-08')
        self.assertTrue(res['checks'][0]['ok'], res)
        self.assertEqual(res['result'], 'FAIL')                                # 無 REPORT


def tearDownModule():
    p = Path(os.environ.get('TMPDIR', '/tmp')) / 'monb_numcheck.tsv'
    with open(p, 'w', encoding='utf-8') as f:
        f.write('item\tMON-B\ttool\tresult\tabs_diff\n')
        for row in NUMLOG:
            f.write('\t'.join(row) + '\n')
    print(f'\n數值核對表：{p}（{len(NUMLOG)} 列，DIFF {sum(r[3] != "OK" for r in NUMLOG)}）')
    for k, v in sorted(HOLES.items()):
        print(f'HOLE {k}: {v}')
    for d in _TMPS:                                                     # MON-B5：測試結束刪除暫存
        shutil.rmtree(d, ignore_errors=True)


if __name__ == '__main__':
    unittest.main(verbosity=2)
