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


def tmp(tag):
    d = Path(tempfile.mkdtemp(prefix=f'monb_{tag}_'))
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
        self.assertTrue(hashlib.sha256(log).hexdigest().startswith('3bdc8479'))
        listed = {}
        for ln in log.decode('utf-8').splitlines():
            p = ln.split()
            if len(p) == 2 and len(p[0]) == 64:
                listed[p[1]] = p[0]
        self.assertEqual(len(listed), 7)
        for fn, h in listed.items():
            self.assertEqual(C.sha_file(TOOLS / fn), h, fn)
        self.assertEqual(sorted(os.listdir(TOOLS)), sorted(list(listed) + ['TEST_LOG.txt']))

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

    def test_second_eval_date_always_refused(self):
        # 2028：FREEZE 依 3.4 追加後再 commit（歷史 v1→v2）→ T2 以「被改過」拒跑；無合法操作可通過
        msg = self._run_real('2028-12-31', self._hist('2028-12-31', [('c2', self.freeze_v2), ('c1', self.freeze_v1)]), ('cj', 'cr', 'c1', 'c2'))
        self.assertIn('FREEZE_GOVADD.txt', msg)
        self.assertIn('被改過', msg)


# ====================================================================== 2. 阻擋候選：固定檔名＋只准新建 → 8.4「交新版 MANIFEST／修正後重跑」無路可走
class T2_NoReissuePath(unittest.TestCase):
    E = '2027-12-31'

    def _mk(self, check_result):
        d = tmp('b2')
        root = d / 'gov_addendum'
        root.mkdir()
        MN, CN = T4.manifest_name(self.E), C.manifest_check_name(self.E)
        m = b'{"v": 1}\n'
        (root / MN).write_bytes(m)
        txt = (f'check\t{C.MCHECK_TAG}\t{self.E}\nmanifest_file\t{MN}\nmanifest_sha256\t{C.sha_bytes(m)}\nresult\t{check_result}\n'
               f'mon\tMON-C\nutc\t2028-01-10T00:00:00Z\n').encode()
        (root / CN).write_bytes(txt)
        return d, C.OutDir(root, official=False), MN, CN, m, txt

    def test_fail_check_is_permanent(self):
        d, out, MN, CN, m, fail = self._mk('FAIL')
        g = C.SimGit(d, {f'gov_addendum/{MN}': [('m1', m)], f'gov_addendum/{CN}': [('k1', fail)]}, ('m1', 'k1'))
        with self.assertRaises(C.IncompleteInput):
            C.check_manifest_mon(g, out, self.E, MN, C.sha_bytes(m))
        # MON 重新核對後改為 PASS 並 commit → 歷史中有兩版 → 永遠拒跑
        ok = fail.replace(b'FAIL', b'PASS')
        (out.root / CN).write_bytes(ok)
        g = C.SimGit(d, {f'gov_addendum/{MN}': [('m1', m)], f'gov_addendum/{CN}': [('k2', ok), ('k1', fail)]}, ('m1', 'k1', 'k2'))
        with self.assertRaises(C.Refused) as cm:
            C.check_manifest_mon(g, out, self.E, MN, C.sha_bytes(m))
        self.assertIn('被改過', str(cm.exception))

    def test_new_manifest_version_impossible(self):
        d, out, MN, CN, m, ok = self._mk('PASS')
        m2 = b'{"v": 2}\n'
        (out.root / MN).write_bytes(m2)
        ok2 = ok.replace(C.sha_bytes(m).encode(), C.sha_bytes(m2).encode())
        (out.root / CN).write_bytes(ok2)
        g = C.SimGit(d, {f'gov_addendum/{MN}': [('m2', m2), ('m1', m)], f'gov_addendum/{CN}': [('k2', ok2), ('k1', ok)]}, ('m1', 'm2', 'k1', 'k2'))
        with self.assertRaises(C.Refused):
            C.check_manifest_mon(g, out, self.E, MN, C.sha_bytes(m2))
        with self.assertRaises(C.Refused):                       # T4 --build 亦不覆寫
            out.write_new(MN, '{}')

    def test_receipt_typo_is_permanent(self):
        # MON 收件檔誤植 → 未完成（序列不一致）；更正後 commit → 歷史兩版 → 永遠拒跑
        d = tmp('b2r')
        root = d / 'gov_addendum'
        root.mkdir()
        out = C.OutDir(root, official=False)
        RN = C.receipt_name(self.E)
        bad = f'receipt\t{C.RECEIPT_TAG}\t{self.E}\nt1_record_sha256\t{"0" * 64}\nseries\tM3\t{"1" * 64}\nmon\tMON-C\nutc\t2028-01-10T00:00:00Z\n'.encode()
        good = bad.replace(b'0' * 64, C.sha_bytes(b'rec').encode())
        (root / RN).write_bytes(good)
        rec = dict(cells=['M3'], series={'M3': dict(series_sha256='1' * 64)}, run_utc='2028-01-05T00:00:00Z')
        g = C.SimGit(d, {f'gov_addendum/{RN}': [('r2', good), ('r1', bad)]}, ('r1', 'r2'))
        with self.assertRaises(C.Refused):
            C.check_freeze_receipt_refusing(g, out, self.E, rec, b'rec')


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
        self.assertEqual(T2.caliber_status([e(float('nan'))]), C.ST_PASS, '已知：NaN 不 < 門檻 → 被當達標（dsr_safe 先擋，見 test_dsr_safe_nan）')

    def test_dsr_safe_nan(self):
        MT = stack()['MT']
        x = np.random.default_rng(0).normal(0.001, 0.01, 500)
        q = T2.dsr_safe(MT, x, 14)
        x2 = np.append(x, np.nan)
        q2 = T2.dsr_safe(MT, x2, 14)
        self.assertEqual(q2['status'], 'ok', 'mtlib.moments 靜默丟棄非有限值；T2 沒有自行擋 → 以 T−1 筆計算（目前上游不可達）')
        self.assertEqual(q2['T'], 500)
        self.assertEqual(q['dsr'], q2['dsr'])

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

    def test_spa_competitor_silently_dropped_on_index_mismatch(self):
        """若他格 d 序列的日期與本格不同，spa_layer1 靜默略過該競爭欄（p 只會變小＝較寬），不報錯。"""
        MT = stack()['MT']
        rng = np.random.default_rng(4)
        idx = pd.bdate_range('2025-01-01', periods=300)
        mk = lambda ix: pd.Series(rng.normal(0.0003, 0.01, len(ix)), index=ix)   # noqa: E731
        dd = {('M3', 'TRAIN'): {(v, X): dict(d=mk(idx), dt=mk(idx)) for v in ('declared', 'ex_post') for X in C.BENCH_KEYS},
              ('M4', 'TRAIN'): {(v, X): dict(d=mk(idx[1:]), dt=mk(idx[1:])) for v in ('declared', 'ex_post') for X in C.BENCH_KEYS}}
        ctx = T2.Ctx(MT=MT, cells=['M3', 'M4'], spa_cells=[], p=T2.Params(spa_B=100))
        p, info = T2.spa_layer1(ctx, 'M3', 'TRAIN', 'declared', 'BVOL', dd)
        self.assertEqual(info['family'], ['M3', 'M4'])                       # 名義上族群含 M4
        self.assertEqual(info['argmax']['competitor'], '（無他格序列）')       # 實際沒有任何 M4 競爭欄
        self.assertEqual(info['n_runs'], 2 * 3)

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
        with self.assertRaises(ValueError):                                  # 未捕捉：格式錯的 CODE 檔 → 例外未分類（次要）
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


def tearDownModule():
    p = Path(os.environ.get('TMPDIR', '/tmp')) / 'monb_numcheck.tsv'
    with open(p, 'w', encoding='utf-8') as f:
        f.write('item\tMON-B\ttool\tresult\tabs_diff\n')
        for row in NUMLOG:
            f.write('\t'.join(row) + '\n')
    print(f'\n數值核對表：{p}（{len(NUMLOG)} 列，DIFF {sum(r[3] != "OK" for r in NUMLOG)}）')


if __name__ == '__main__':
    unittest.main(verbosity=2)
