#!/usr/bin/env python3
"""T1／T2／T4 單元測試（只用合成資料；MON-B 1）。
執行：TMPDIR=<暫存資料夾> python3 -I -B -W ignore agents/mix05/tools/test_govadd.py -v
資料紀律：不讀 live_tracking、NEW-06*、MIX-07 序列、被排除資料夾、MIX-05 前推序列；不讀 nav_hist 真實內容（D-020 配套欄以合成淨值檔測試）；
          所有合成報酬的日期都 ≤ 2026-11-30（不計算 2026-12 之後的任何報酬）。測試輸出一律寫在 TMPDIR 下的 gov_addendum/，不寫 agents/mix05/。
MON-A2 三點提醒的測試：TestMonA2_N2_1_GateSet、TestMonA2_N2_2_OldBenchlib、TestMonA2_N2_3_ErrorPriority。
"""
import sys
sys.pycache_prefix = '/nonexistent/govadd_test_no_pyc'
import json
import math
import os
import shutil
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import govadd_common as C  # noqa: E402
import govadd_t1_export as T1  # noqa: E402
import govadd_t2_calc as T2  # noqa: E402
import govadd_t4_manifest as T4  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

LAST_SYNTH_DATE = pd.Timestamp('2026-11-30')
_STACK = {}


def stack():
    if not _STACK:
        F, LD, FE0 = T1.load_forward_stack()
        _STACK.update(F=F, LD=LD, FE0=FE0, B=C.load_benchlib(), MT=C.load_mtlib())
    return _STACK


def tmpdir(tag):
    d = Path(tempfile.mkdtemp(prefix=f'govadd_{tag}_'))
    assert not str(d.resolve()).startswith(str(C.MIX5.resolve()))
    return d


def synth_D(end, seed=5):
    S = stack()
    F, FE0 = S['F'], S['FE0']
    MX, L = FE0.MX, FE0.L
    MX.END = MX.SL.END = pd.Timestamp('2026-10-22')
    D0 = L.make_synth(seed=seed)
    D = F.truncate_synth(D0, pd.Timestamp(end))
    MX.END = MX.SL.END = pd.Timestamp(end)
    return D


def bench_cal():
    return stack()['B'].Data('2007-12-31').IDX


def synth_returns(start, end, seed, mu=0.0004, sd=0.01, cal=None):
    cal = bench_cal() if cal is None else cal
    idx = cal[(cal >= pd.Timestamp(start)) & (cal <= pd.Timestamp(end))]
    assert idx[-1] <= LAST_SYNTH_DATE
    rng = np.random.default_rng(seed)
    r = pd.Series(rng.normal(mu, sd, len(idx)), index=idx)
    base = cal[cal.get_loc(idx[0]) - 1]
    return base, r


def series_entry(B, base, r):
    nav = pd.concat([pd.Series([1e7], index=[base]), 1e7 * (1 + r).cumprod()])
    return dict(base=base, nav=nav, r=r, sha=B.series_sha256(r))


def synth_J(E, cells_final='settled', window=None):
    return dict(eval_key=E, mode='synthetic', window=window or dict(start='x', end='x', n_days=0),
                cells={c: dict(verdict='無法評估', strict={}, n_switch=0) for c in C.CELLS},
                final={c: dict(status=cells_final, verdict='中期檢視：只描述，不判定' if cells_final == 'interim' else '無法評估',
                               settled_on=E if cells_final != 'pending' else '') for c in C.CELLS},
                overall='合成', interim=(cells_final == 'interim'), inputs=dict(set_id='SYN-1', manifest_sha256='0' * 64))


TEST_PARAMS = dict(train_start='2007-12-31', train_end={'TRAIN': '2016-12-30', 'PRE': '2022-12-30'},
                   sigma={('M3', 'TRAIN'): 0.15859703531989602, ('M3', 'PRE'): 0.1673450263083397,
                          ('M4', 'TRAIN'): 0.24121800427210255, ('M4', 'PRE'): 0.22426143186981407},
                   spa_B=1000, label='synthetic-test（訓練窗 PRE 改 2022-12-30、B＝1,000；非正式）')


# ================================================================ 共用層
class TestCommon(unittest.TestCase):
    def test_locks_all_match(self):
        self.assertEqual(C.check_locks(), [], '第一節凍結檔 sha 須全部相符')

    def test_addendum_sha(self):
        self.assertEqual(C.sha_file(C.ADDENDUM), C.ADDENDUM_SHA)

    def test_constants_literal(self):
        self.assertEqual(C.V_ANN / 252, C.V_PER)
        self.assertEqual(C.EVAL_DATES, ('2027-12-31', '2028-12-31', '2029-12-31', '2030-12-31'))
        self.assertEqual(C.SIGMA_STAR[('M4', 'PRE')], 0.22426143186981407)
        self.assertEqual((C.N_B, C.N_B_SENS, C.N_HIST, C.N_PREREG), (14, 2, 4766, 4759))
        self.assertEqual((C.SPA_B, C.SPA_SEED), (10000, 20261231))
        self.assertIn('口徑 B', C.S6_RULING)
        self.assertIn('D-051', C.S6_RULING)
        self.assertTrue(T2.Params().is_official())
        self.assertFalse(T2.Params(**TEST_PARAMS).is_official())

    def test_f64_equal(self):
        self.assertTrue(C.f64_equal(float('nan'), float('nan')))
        self.assertFalse(C.f64_equal(0.1, 0.1 + 1e-17 + 2 ** -55))
        self.assertTrue(C.f64_equal(3, 3))
        self.assertFalse(C.f64_equal(True, 1))

    def test_outdir_guards(self):
        d = tmpdir('out')
        with self.assertRaises(C.Refused):
            C.OutDir(d / 'other', official=False)
        with self.assertRaises(C.Refused):
            C.OutDir(d / 'gov_addendum', official=True)                 # 正式只准 agents/mix05/gov_addendum
        with self.assertRaises(C.Refused):
            C.OutDir(C.MIX5 / 'tools' / 'gov_addendum', official=False)  # 合成不得寫在 agents/mix05 之下
        o = C.OutDir(d / 'gov_addendum', official=False)
        for bad in ('__init__.py', 'x.py', 'json.txt', '../x.txt', 'sub/__init__.py', 'benchlib.csv'):
            with self.assertRaises(C.Refused, msg=bad):
                o.write_new(bad, 'x')
        o.write_new('a_2027.txt', 'x')
        with self.assertRaises(C.Refused):
            o.write_new('a_2027.txt', 'y')
        self.assertFalse(C.GOVADD.exists(), '測試不得建立正式 gov_addendum/')

    def test_git_rules(self):
        d = tmpdir('git')
        f = d / 'x.json'
        f.write_bytes(b'{}')
        g = C.SimGit(d, {}, ())
        with self.assertRaises(C.Refused):
            C.require_committed_and_pushed(g, f, 'x')                  # 未 commit
        g = C.SimGit(d, {'x.json': [('c1', b'{}')]}, ())
        with self.assertRaises(C.Refused):
            C.require_committed_and_pushed(g, f, 'x')                  # 未推送
        g = C.SimGit(d, {'x.json': [('c2', b'{"a":1}'), ('c1', b'{}')]}, ('c1', 'c2'))
        with self.assertRaises(C.Refused):
            C.require_committed_and_pushed(g, f, 'x')                  # HEAD 與工作目錄不同
        g = C.SimGit(d, {'x.json': [('c1', b'{}')]}, ('c1',))
        self.assertEqual(C.require_committed_and_pushed(g, f, 'x'), (b'{}', 'c1'))


# ================================================================ MON-A2 N2-1
class FakeF:
    class Refused(Exception):
        pass

    class DataError(Exception):
        pass

    RELEASES_USED = []

    def set_operator(self, accept):
        pass

    def make_anchor(self, *a, **k):
        return 'anchor'

    def load_hist_ref(self):
        return {}


class FakeLD:
    def __init__(self, set_id, manifest):
        self.row = dict(set_id=set_id, manifest_sha256=manifest, panel_cache='p', e50='e')
        self.calls = []

    def real_gate(self, out, anchor, tE, ref):
        self.calls.append('real_gate')
        return self.row, dict(json_file='acc.json'), {}, {}

    def load(self, *a, **k):
        self.calls.append('load')
        return {'IDX': None}, dict(manifest=dict(manifest_sha256=self.row['manifest_sha256']))

    def verify_loaded_set(self, meta, row):
        self.calls.append('verify_loaded_set')

    def verify_hist(self, *a):
        self.calls.append('verify_hist')


class TestMonA2_N2_1_GateSet(unittest.TestCase):
    J = dict(window=dict(start='2026-12-31', end='2027-12-31', n_days=244), inputs=dict(set_id='3', manifest_sha256='a' * 64), releases=[])

    def test_same_set_ok_and_load_order(self):
        LD = FakeLD('3', 'a' * 64)
        T1.gate_and_load(FakeF(), LD, self.J)
        self.assertEqual(LD.calls, ['real_gate', 'load', 'verify_loaded_set', 'verify_hist', 'load', 'verify_loaded_set'])

    def test_other_set_id_is_incomplete_series_before_load(self):
        LD = FakeLD('4', 'a' * 64)                                     # 事後有新組登錄，real_gate 選到別組
        with self.assertRaises(C.IncompleteSeries) as cm:
            T1.gate_and_load(FakeF(), LD, self.J)
        self.assertEqual(cm.exception.status, C.ST_INC_SERIES)
        self.assertEqual(LD.calls, ['real_gate'], '組號不符時不得載入任何資料')

    def test_other_manifest_is_incomplete_series(self):
        with self.assertRaises(C.IncompleteSeries):
            T1.gate_and_load(FakeF(), FakeLD('3', 'b' * 64), self.J)

    def test_missing_inputs(self):
        with self.assertRaises(C.IncompleteSeries):
            C.check_gate_set(dict(set_id='3', manifest_sha256='a' * 64), None)
        with self.assertRaises(C.IncompleteSeries):
            C.check_gate_set(dict(set_id='3', manifest_sha256='a' * 64), dict(set_id='3'))

    def test_loader_refusal_is_incomplete_input(self):
        class LD2(FakeLD):
            def real_gate(self, *a):
                raise FakeF.Refused('輸入組尚未驗收')
        with self.assertRaises(C.IncompleteInput):
            T1.gate_and_load(FakeF(), LD2('3', 'a' * 64), self.J)

    def test_release_mismatch(self):
        F = FakeF()
        F.RELEASES_USED = [dict(kind='TSD-LATE', id='ab' * 32)]
        with self.assertRaises(C.IncompleteInput):
            T1.gate_and_load(F, FakeLD('3', 'a' * 64), self.J)


# ================================================================ MON-A2 N2-2
class TestMonA2_N2_2_OldBenchlib(unittest.TestCase):
    def _fake_bench(self, mapping):
        d = tmpdir('bench')
        for dst, src in mapping.items():
            shutil.copyfile(C.BENCH_DIR / src, d / dst)
        return d

    def test_v14_as_benchlib_rejected(self):
        d = self._fake_bench({'benchlib.py': 'benchlib_v14.py', 'benchlib_v14.py': 'benchlib_v14.py',
                              'benchlib_v13.py': 'benchlib_v13.py', 'benchlib_v12.py': 'benchlib_v12.py'})
        with self.assertRaises(C.BenchVersionError) as cm:
            C.load_benchlib(d)
        self.assertIn('benchlib.py', str(cm.exception))
        st, _ = C.classify_bench_error(cm.exception)
        self.assertEqual(st, C.ST_INC_INPUT)

    def test_swapped_floor_rejected(self):
        d = self._fake_bench({'benchlib.py': 'benchlib.py', 'benchlib_v14.py': 'benchlib_v13.py',
                              'benchlib_v13.py': 'benchlib_v13.py', 'benchlib_v12.py': 'benchlib_v12.py'})
        with self.assertRaises(C.BenchVersionError):
            C.load_benchlib(d)

    def test_missing_floor_rejected(self):
        d = self._fake_bench({'benchlib.py': 'benchlib.py', 'benchlib_v14.py': 'benchlib_v14.py', 'benchlib_v13.py': 'benchlib_v13.py'})
        with self.assertRaises(C.BenchVersionError):
            C.load_benchlib(d)

    def test_locked_loads(self):
        B = C.load_benchlib()
        self.assertEqual(C.sha_file(B.__file__), C.LOCKS['benchmark/benchlib.py'])

    def test_judge_output_version_check(self):
        good = dict(spec_version='v1.5', sha256=dict(C.BENCHLIB_LOCK), floors={'v1.4': {}, 'v1.3': {}, 'v1.2': {}})
        C.check_judge_versions(good)
        for bad in (dict(good, spec_version='v1.4'), dict(good, sha256=dict(C.BENCHLIB_LOCK, **{'benchlib.py': 'x'})),
                    dict(good, floors={'v1.4': {}, 'v1.3': {}})):
            with self.assertRaises(C.BenchVersionError):
                C.check_judge_versions(bad)

    def test_mtlib_lock(self):
        d = tmpdir('mt')
        (d / 'mtlib.py').write_text('# 舊版\n', encoding='utf-8')
        with self.assertRaises(C.BenchVersionError):
            C.load_mtlib(d)
        self.assertEqual(C.sha_file(C.load_mtlib().__file__), C.MTLIB_LOCK)


# ================================================================ MON-A2 N2-3
class TestMonA2_N2_3_ErrorPriority(unittest.TestCase):
    def test_classify(self):
        BIE = stack()['B'].BenchInputError
        self.assertEqual(C.classify_bench_error(BIE('評估窗內策略資料過少'))[0], C.ST_SAMPLE)
        self.assertEqual(C.classify_bench_error(BIE('v1.4 底線無法執行（BenchInputError: 評估窗內策略資料過少）'))[0], C.ST_SAMPLE)
        for msg in ('策略與基準日期不一致（…）；不得取交集，退件', '延伸 e50 漏交易日 2026-11-25（共 1 日）；停牌須在清單 halt_days 明列',
                    'rf 在評估窗缺 3 日', '策略序列過短', '前綴：評估窗內策略資料過少（夾帶）'):
            self.assertEqual(C.classify_bench_error(BIE(msg))[0], C.ST_INC_INPUT, msg)
        self.assertEqual(C.classify_bench_error(AssertionError('基期必須是市場交易日'))[0], C.ST_INC_INPUT)
        self.assertEqual(C.classify_bench_error(FileNotFoundError('x'))[0], C.ST_INC_INPUT)

    def test_real_judge_calendar_error_is_incomplete(self):
        """策略序列含非市場交易日 → benchlib 報 BenchInputError（日曆不符）→ 未完成（輸入不符），不是樣本不足。"""
        S = stack()
        base, r = synth_returns('2026-10-23', '2026-11-20', seed=1)
        r = pd.concat([r, pd.Series([0.001], index=[pd.Timestamp('2026-11-22')])]).sort_index()      # 週日
        ctx = T2.Ctx(cells=['M3'], series={'M3': series_entry(S['B'], base, r)}, p=T2.Params(), manifest=None, B=S['B'])
        res = T2.run_judges(ctx)
        for k in C.DECLS:
            self.assertFalse(res[('M3', k)]['ok'])
            self.assertEqual(res[('M3', k)]['status'], C.ST_INC_INPUT)

    def test_incomplete_beats_sample(self):
        """n＜400（8.1(a) 樣本不足）且 judge 報輸入錯誤 → 整份報告「未完成（輸入不符）」（8.4 fail-closed 優先）。"""
        S = stack()
        base, r = synth_returns('2026-10-23', '2026-11-20', seed=2)
        series = {c: series_entry(S['B'], base, r) for c in C.CELLS}
        rep, jf, ef = T2.run_synthetic(tmpdir('inc'), '2028-12-31', synth_J('2028-12-31'), 'x', series, 6350, 11745, T2.Params(),
                                       manifest='/nonexistent/MANIFEST.json', write=True, B=S['B'], MT=S['MT'])
        self.assertIsNone(jf)
        self.assertEqual(rep['status'], C.ST_INC_INPUT)
        for row in rep['summary']:
            for k in T2.GOV_COLS:
                self.assertEqual(row[k], C.ST_INC_INPUT)
            self.assertEqual(row['S1_S5_all'], '未全部達標')


# ================================================================ T1
class TestT1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        S = stack()
        cls.FE0, cls.B = S['FE0'], S['B']
        cls.D = synth_D('2023-12-29')
        cls.J, cls.jsha = T1.synthetic_json(cls.FE0, cls.D, '2021-12-31', '2023-12-29', '2028-12-31')
        cls.set_info = dict(set_id='SYN-1', manifest_sha256='0' * 64, e50='synthetic', e50_sha256='e' * 64)
        cls.code = C.verify_code_govadd(official=False)

    def _out(self, tag):
        return C.OutDir(tmpdir(tag) / 'gov_addendum', official=False)

    def test_export_and_freeze(self):
        out = self._out('t1')
        rec = T1.export(self.J, self.jsha, self.D, self.FE0, self.B, out, '2028-12-31', self.set_info, self.code, '2029-01-05T00:00:00Z')
        self.assertEqual(rec['cells'], ['M3', 'M4'])
        self.assertTrue(all(x['equal'] for x in rec['identity_check']))
        rows = C.parse_freeze(out.read_text(C.FREEZE_NAME))
        self.assertEqual([r['cell'] for r in rows], ['M3', 'M4'])
        for c in C.CELLS:
            base, nav, r = T1.read_series_csv(out.read_text(T1.series_name('2028-12-31', c)))
            self.assertEqual(self.B.series_sha256(r), rows[C.CELLS.index(c)]['series_sha256'])
            self.assertEqual(str(base.date()), '2021-12-31')
            self.assertEqual(str(r.index[0].date()), rec['strategy_start'])
            s = self.FE0.st(nav)
            for k in T1.STRICT_KEYS:
                self.assertTrue(C.f64_equal(s[k], self.J['cells'][c]['strict'][k]))
            self.assertEqual(len(r), self.J['window']['n_days'])
        with self.assertRaises(C.Refused):
            T1.refuse_if_written(out, '2028-12-31')                    # 同一評估日只寫一次

    def _tampered(self, fn):
        J = json.loads(json.dumps(self.J))
        fn(J)
        return J

    def test_identity_mismatch_one_ulp(self):
        out = self._out('t1ulp')
        J = self._tampered(lambda J: J['cells']['M3']['strict'].__setitem__('sharpe', float(np.nextafter(J['cells']['M3']['strict']['sharpe'], 9))))
        with self.assertRaises(C.IncompleteSeries) as cm:
            T1.export(J, 'x', self.D, self.FE0, self.B, out, '2028-12-31', self.set_info, self.code, 'u')
        self.assertIn('M3.strict.sharpe', str(cm.exception))
        self.assertIsNone(out.read_text(C.FREEZE_NAME), '核對不符時不得寫凍結列')
        name, rec = T1.write_incomplete(out, '2028-12-31', '2029-01-05T00:00:00Z', cm.exception)
        self.assertEqual(set(rec['status'].values()), {C.ST_INC_SERIES})

    def test_n_switch_and_window_mismatch(self):
        for fn, key in ((lambda J: J['cells']['M4'].__setitem__('n_switch', J['cells']['M4']['n_switch'] + 1), 'M4.n_switch'),
                        (lambda J: J['window'].__setitem__('n_days', J['window']['n_days'] + 1), 'window.n_days')):
            with self.assertRaises(C.IncompleteSeries) as cm:
                T1.export(self._tampered(fn), 'x', self.D, self.FE0, self.B, self._out('t1m'), '2028-12-31', self.set_info, self.code, 'u')
            self.assertIn(key, str(cm.exception))
        with self.assertRaises(C.IncompleteSeries):                    # W_start 不在引擎日曆（週六）
            T1.export(self._tampered(lambda J: J['window'].__setitem__('start', '2022-01-01')), 'x', self.D, self.FE0, self.B,
                      self._out('t1w'), '2028-12-31', self.set_info, self.code, 'u')

    def test_locked_cell_skipped(self):
        J = self._tampered(lambda J: J['cells'].__setitem__('M4', dict(locked=True, note='已定案')))
        rec = T1.export(J, 'x', self.D, self.FE0, self.B, self._out('t1lock'), '2028-12-31', self.set_info, self.code, 'u')
        self.assertEqual(rec['cells'], ['M3'])
        self.assertEqual(rec['skipped_locked'], ['M4'])

    def test_prefix_check(self):
        out = self._out('t1pre')
        J1, _ = T1.synthetic_json(self.FE0, self.D, '2021-12-31', '2023-12-29', '2027-12-31')
        T1.export(J1, 'x', self.D, self.FE0, self.B, out, '2027-12-31', self.set_info, self.code, 'u1')
        D2 = synth_D('2024-12-31')
        J2, _ = T1.synthetic_json(self.FE0, D2, '2021-12-31', '2024-12-31', '2028-12-31')
        rec = T1.export(J2, 'x', D2, self.FE0, self.B, out, '2028-12-31', self.set_info, self.code, 'u2')
        for c in C.CELLS:
            self.assertTrue(rec['prefix_check'][c]['same'], rec['prefix_check'][c])

    def test_refusals(self):
        with self.assertRaises(C.Refused):
            T1.run_real('2027-06-30')
        out = self._out('t1ref')
        with self.assertRaises(C.Refused):
            T1.require_prev_report(out, '2028-12-31', None)            # 前一評估日報告未 commit
        g = C.SimGit(out.root.parent, {'gov_addendum/REPORT_2027-12-31.json': [('c1', b'{}')]}, ('c1',))
        self.assertIsNotNone(T1.require_prev_report(out, '2028-12-31', g))
        self.assertIsNone(T1.require_prev_report(out, '2027-12-31', g))
        hist = C.freeze_line(dict(utc='u', eval_date='2028-12-31', cell='M3', strategy_start='s', end='e', n=1, series_sha256='x',
                                  set_id='1', manifest_sha256='m', code_sha256='c'))
        g2 = C.SimGit(out.root.parent, {'gov_addendum/FREEZE_GOVADD.txt': [('c2', ('\t'.join(C.FREEZE_COLS) + '\n' + hist + '\n').encode())]}, ('c2',))
        with self.assertRaises(C.Refused):
            T1.refuse_if_written(out, '2028-12-31', g2)               # 刪列後重跑：git 歷史曾有該日
        T1.refuse_if_written(out, '2029-12-31', g2)

    def test_synthetic_demo(self):
        rec = T1.run_synthetic_demo(tmpdir('demo'))
        self.assertEqual(len(rec['series']), 2)


# ================================================================ T4
class TestT4(unittest.TestCase):
    def test_drill(self):
        res = T4.drill(tmpdir('drill'), stack()['B'])
        for x in res:
            self.assertTrue(x['pass_'], x)
        self.assertEqual(len(res), 9)

    def test_build_and_keys(self):
        B = stack()['B']
        d = tmpdir('t4')
        e50, td, days = T4._synthetic_files(B, d / 'src')
        out = C.OutDir(d / 'gov_addendum', official=False)
        rec = dict(g_d=dict(e50=str(e50), e50_sha256=C.sha_file(e50)), engine_idx_ext=dict(dates=days), oos_end=T4.DRILL_END)
        v = T4.build(out, '2027-12-31', td, (), rec, B)
        self.assertTrue(v['ok'], v)
        m = json.loads(out.read_text(T4.manifest_name('2027-12-31')))
        self.assertEqual(set(m), T4.MANIFEST_KEYS)
        self.assertEqual(m['version'], 'MIX05GOVADD_2027-12-31')
        with self.assertRaises(C.Refused):
            T4.build(out, '2027-12-31', td, (), rec, B)               # 只新建、不覆寫


# ================================================================ T2
class TestT2Full(unittest.TestCase):
    """合成策略序列 2023-01-03～2026-11-20（n≈940）、兩格、測試用訓練窗；跑完整 4 次 judge、excess、描述性 p、S1～S6。"""

    @classmethod
    def setUpClass(cls):
        S = stack()
        cls.B, cls.MT = S['B'], S['MT']
        cls.dir = tmpdir('t2')
        cls.series = {}
        for i, c in enumerate(C.CELLS):
            base, r = synth_returns('2023-01-03', '2026-11-20', seed=11 + i, mu=0.0006, sd=0.009)
            cls.series[c] = series_entry(cls.B, base, r)
        cls.E = '2028-12-31'
        cls.rep, cls.jf, cls.ef = T2.run_synthetic(cls.dir, cls.E, synth_J(cls.E), 'jsha', cls.series, 6350, 11745, T2.Params(**TEST_PARAMS),
                                                   end_is_year_end=False, write=True, B=cls.B, MT=cls.MT)

    def test_files(self):
        out = self.dir / 'gov_addendum'
        self.assertEqual(sorted(self.jf), sorted(f'judge_{c}_{k}_{self.E}.json' for c in C.CELLS for k in C.DECLS))
        self.assertEqual(len(self.ef), 2 * 2 * 2 * 3)
        for name in self.ef:
            self.assertTrue((out / name).is_file())
            self.assertRegex(Path(name).name, r'^excess_MIX05-M[34]_(BVOL|B0050|BVOLREF)_oosF2028\.csv$')
        self.assertTrue((out / f'REPORT_{self.E}.json').is_file())
        rep = json.loads((out / f'REPORT_{self.E}.json').read_text(encoding='utf-8'))
        self.assertEqual(rep['header'], C.SUMMARY_HEADER)

    def test_statuses_closed_list(self):
        for row in self.rep['summary']:
            for k in T2.GOV_COLS:
                self.assertIn(row[k], C.STATUSES, (row['cell'], k, row[k]))
            self.assertEqual(row['S6'], row['S6_B'], 'D-051：S6 以口徑 B 為準')
            for k in ('BVOL', 'DESC_A', 'DESC_B'):
                self.assertEqual(row[k], C.ST_PROV, f'benchlib 未經 MON 稽核 → B-VOL 相關欄一律暫定（8.5）：{k}')

    def test_bvol_reading_literal(self):
        outs = [json.loads(t) for t in self.jf.values()]
        want = T2.R_NOT_BEAT if any(not o['beat_provisional'] for o in outs) else T2.R_PROV
        self.assertEqual(self.rep['bvol']['reading_5_1_d'], want)
        for o in outs:
            self.assertFalse(o['final'])                               # p_adj 無定版來源 → final＝False（13.1）
            self.assertEqual(o['declared_sigma'] in C.SIGMA_STAR.values(), True)

    def test_descriptive_p_formulas(self):
        rows = self.rep['descriptive_p_5_1_e']
        self.assertEqual(len(rows), 2 * 2 * 2 * 3)
        for x in rows:
            self.assertEqual(x['p_B'], min(1.0, 14 * x['p_raw']))
            self.assertEqual(x['p_B2'], min(1.0, 2 * x['p_raw']))
            self.assertEqual(x['N_missing'], max(6350 - 2, 11745 - 2))
            if x['p_A'] is not None:
                dmin = min(x['dsr_A'].values())
                self.assertEqual(x['p_A'], max(x['p_raw'], min(1.0, x['N_missing'] * x['p_raw'] + x['p_spa_l1']), 1 - dmin))
            self.assertGreaterEqual(x['spa']['n_runs'], 2 * 3 * 3)
            self.assertEqual(x['w1_B'], max(x['p_raw'], x['p_B']) < 0.05)

    def test_required_keys_union(self):
        B = self.B
        for name, txt in self.jf.items():
            o = json.loads(txt)
            for lab in o['variants']:
                ks, info = T2.required_w1_keys(B, o, lab)
                if lab == 'ex_post':
                    self.assertEqual(ks, set(C.BENCH_KEYS))           # v1.3 底線沒有 ex_post 分支 → 三鍵全要求
                    self.assertIn('v1.3', info['missing'])
                else:
                    self.assertTrue(ks >= T2.w1_keys(B, o['variants'][lab]['branch']))

    def test_s6_independent(self):
        c = 'M3'
        rf, _ = T2.rf_for(T2.Ctx(B=self.B, manifest=None), self.series[c]['base'], self.series[c]['r'].index)
        x = (self.series[c]['r'] - rf).to_numpy()
        sr, g3, g4, T = self.MT.moments(x)
        want = self.MT.dsr(sr, T, 14, C.V_PER, g3, g4)['dsr']
        got = self.rep['cells'][c]['S6']['S6_r']['DSR_B']['dsr']
        self.assertEqual(got, want)
        s6 = self.rep['cells'][c]['S6']
        dB = [s6['S6_r']['DSR_B']['dsr'], s6['S6_d']['DSR_B']['min']['dsr']]
        self.assertEqual(s6['status_B'], C.ST_PASS if min(dB) >= 0.95 else C.ST_FAIL)
        self.assertEqual(s6['S6_r']['DSR_A_full']['N'], 6350.0)
        self.assertEqual(s6['S6_r']['DSR_A_upper']['N'], 11745.0)
        self.assertEqual(s6['S6_r']['DSR_A_hist']['N'], 4766.0)
        self.assertEqual(s6['S6_r']['DSR_A_prereg']['N'], 4759.0)
        self.assertEqual(s6['S6_d']['DSR_B']['n_series'], 2 * 2 * 3 * 2)

    def test_s3_s4_partial_last_year(self):
        st = self.rep['cells']['M3']['S1_S5']
        self.assertEqual(st['values']['S3']['complete_years'], [2023, 2024, 2025])   # 2026 未到年底（end_is_year_end＝False）
        self.assertEqual(st['values']['S3']['Y'], 4)
        self.assertEqual(st['values']['S3']['allowed_loss_years'], 0)
        self.assertGreaterEqual(st['values']['S4']['n_windows'], 12)

    def test_audited_flag(self):
        ctx = T2.Ctx(E=self.E, J=synth_J(self.E), benchlib_audited=True)
        comp = dict(BVOL=C.ST_FAIL, DESC_A=C.ST_FAIL, DESC_B=C.ST_PROV, S1=C.ST_PASS, S2=C.ST_PASS, S3=C.ST_PASS, S4=C.ST_PASS, S5=C.ST_FAIL,
                    S6_A=C.ST_FAIL, S6_B=C.ST_FAIL)
        st, _ = T2.statuses(ctx, 'M3', comp, sample=False)
        self.assertEqual(st, comp)
        ctx.benchlib_audited = False
        st, _ = T2.statuses(ctx, 'M3', comp, sample=False)
        self.assertEqual((st['BVOL'], st['DESC_A'], st['DESC_B']), (C.ST_PROV,) * 3)
        self.assertEqual(st['S5'], C.ST_FAIL)
        self.assertEqual(T2.s15_all({k: comp[k] for k in ('S1', 'S2', 'S3', 'S4', 'S5')}), '未全部達標')


class TestT2Statuses(unittest.TestCase):
    def test_interim_and_sample_and_unverified(self):
        S = stack()
        B, MT = S['B'], S['MT']
        base, r = synth_returns('2026-10-23', '2026-11-20', seed=3)
        series = {c: series_entry(B, base, r) for c in C.CELLS}
        nav_dir = tmpdir('navhist')
        cal = bench_cal()
        idx = cal[(cal >= '2007-12-31') & (cal <= '2026-10-22')]
        rng = np.random.default_rng(7)
        nh = pd.DataFrame({'date': idx, 'M3': 1e7 * np.cumprod(1 + rng.normal(0.0003, 0.008, len(idx))),
                           'M4': 1e7 * np.cumprod(1 + rng.normal(0.0003, 0.012, len(idx)))})
        nh.to_csv(nav_dir / 'nav_hist_synthetic.csv', index=False)
        # 中期（官方參數；n＝20）
        rep, jf, _ = T2.run_synthetic(tmpdir('int'), '2027-12-31', synth_J('2027-12-31', 'interim'), 'j', series, 6350, 11745, T2.Params(),
                                      nav_hist=nav_dir / 'nav_hist_synthetic.csv', write=True, B=B, MT=MT)
        self.assertIsNotNone(jf)
        for row in rep['summary']:
            for k in T2.GOV_COLS:
                self.assertEqual(row[k], C.ST_INTERIM)
            self.assertEqual(row['S1_S5_all'], C.ST_INTERIM)
        self.assertIn('hist_s6r_D020', rep)
        self.assertEqual(rep['hist_s6r_D020']['label'], '非盲、描述（D-020 配套；只報告）')
        self.assertTrue(rep['official_params'])
        # 主評估、未定案（pending）且 n＜400 → 無法評估（樣本不足）
        rep, _, _ = T2.run_synthetic(tmpdir('smp'), '2028-12-31', synth_J('2028-12-31', 'pending'), 'j', series, 6350, 11745, T2.Params(),
                                     write=False, B=B, MT=MT)
        self.assertEqual({row[k] for row in rep['summary'] for k in T2.GOV_COLS}, {C.ST_SAMPLE})
        # 最終報告仍樣本不足 → 未能驗證（8.7）
        rep, _, _ = T2.run_synthetic(tmpdir('unv'), '2030-12-31', synth_J('2030-12-31', 'closed_unverified'), 'j', series, 6350, 11745,
                                     T2.Params(), write=False, B=B, MT=MT)
        self.assertEqual({row[k] for row in rep['summary'] for k in T2.GOV_COLS}, {C.ST_UNVERIFIED})

    def test_with_synthetic_manifest(self):
        """官方參數＋合成 MANIFEST_D（延伸至 2026-11-30）：judge 經 data_ext 執行，rf 依 A-B2(a) 建構。"""
        S = stack()
        B, MT = S['B'], S['MT']
        d = tmpdir('ext')
        e50, td, days = T4._synthetic_files(B, d)
        m = T4.manifest_dict('2028-12-31', e50, td, ())
        mp = d / T4.manifest_name('2028-12-31')
        mp.write_text(json.dumps(m), encoding='utf-8')
        IDX, _, _, _ = B.load_calendar_and_e50(ext=str(mp))
        base, r = synth_returns('2026-10-23', '2026-11-30', seed=4, cal=IDX)
        series = {c: series_entry(B, base, r) for c in C.CELLS}
        rep, jf, ef = T2.run_synthetic(tmpdir('extrun'), '2028-12-31', synth_J('2028-12-31', 'pending'), 'j', series, 6350, 11745, T2.Params(),
                                       manifest=str(mp), write=True, B=B, MT=MT)
        self.assertIsNotNone(jf)
        o = json.loads(next(iter(jf.values())))
        self.assertEqual(o['data_ext']['manifest_sha256'], C.sha_file(mp))
        self.assertEqual({row['S1'] for row in rep['summary']}, {C.ST_SAMPLE})

    def test_s1_s5_rules(self):
        S = stack()
        B = S['B']
        cal = bench_cal()
        idx = cal[(cal > '2023-12-29') & (cal <= '2025-12-31')]
        base = pd.Timestamp('2023-12-29')
        r = pd.Series(0.0004, index=idx)
        ctx = T2.Ctx(B=B, manifest=None, end_is_year_end=True, series={'M3': series_entry(B, base, r)})
        s, _ = T2.s1_s5(ctx, 'M3')
        self.assertEqual(s['status'], dict(S1=C.ST_PASS, S2=C.ST_PASS, S3=C.ST_PASS, S4=C.ST_PASS, S5=C.ST_PASS))
        self.assertEqual(s['values']['S3']['complete_years'], [2024, 2025])
        # 一年虧損 → S3 未達標（Y＝2 → 容許 0 年）
        r2 = r.copy()
        r2[r2.index.year == 2025] = -0.0002
        ctx.series = {'M3': series_entry(B, base, r2)}
        s, _ = T2.s1_s5(ctx, 'M3')
        self.assertEqual(s['status']['S3'], C.ST_FAIL)
        # 首年不完整年度補計（A-B2(b)）：基期在 y1 年中，y1 虧損 → n_loss_years* ＋1
        idx3 = cal[(cal > '2024-06-28') & (cal <= '2025-12-31')]
        r3 = pd.Series(0.0004, index=idx3)
        r3[r3.index.year == 2024] = -0.0003
        ctx.series = {'M3': series_entry(B, pd.Timestamp('2024-06-28'), r3)}
        s, _ = T2.s1_s5(ctx, 'M3')
        v = s['values']['S3']
        self.assertFalse(v['y1_in_yearly'])
        self.assertEqual(v['n_loss_years_star'], s['metrics']['n_loss_years'] + 1)
        self.assertAlmostEqual(v['worst_year_star'], v['NAV1'] - 1)
        self.assertEqual(v['complete_years'], [2025])
        self.assertEqual(s['status']['S3'], C.ST_FAIL)
        # S4：滾動窗 < 12 → 無法評估（樣本不足）
        idx4 = cal[(cal > '2024-12-31') & (cal <= '2025-12-31')]
        ctx.series = {'M3': series_entry(B, pd.Timestamp('2024-12-31'), pd.Series(0.0004, index=idx4))}
        s, _ = T2.s1_s5(ctx, 'M3')
        self.assertEqual(s['status']['S4'], C.ST_SAMPLE)
        # rf 缺值（序列含非交易日）→ 未完成（輸入不符）
        r5 = pd.concat([r, pd.Series([0.0], index=[pd.Timestamp('2025-01-05')])]).sort_index()
        ctx.series = {'M3': series_entry(B, base, r5)}
        with self.assertRaises(C.IncompleteInput):
            T2.s1_s5(ctx, 'M3')

    def test_dsr_numeric(self):
        MT = stack()['MT']
        self.assertEqual(T2.dsr_safe(MT, np.array([0.01]), 14)['status'], C.ST_NUMERIC)        # T ≤ 1
        self.assertEqual(T2.dsr_safe(MT, np.full(30, 0.001), 14)['status'], C.ST_NUMERIC)     # 常數序列：SR 非有限

        class FakeMT:                                    # 分母 ≤ 0（真實序列依 Pearson 不等式 γ4 ≥ γ3²＋1 幾乎不會發生，故注入動差）
            moments = staticmethod(lambda x: (1.0, 3.0, 1.0, 100))
            dsr = MT.dsr
        q = T2.dsr_safe(FakeMT, np.zeros(100), 14)
        self.assertEqual(q['status'], C.ST_NUMERIC, q)
        self.assertIn('分母', q['why'])
        self.assertEqual(T2.caliber_status([dict(dsr=None), dict(dsr=0.97)]), C.ST_NUMERIC)
        self.assertEqual(T2.caliber_status([dict(dsr=None), dict(dsr=0.5)]), C.ST_FAIL)
        self.assertEqual(T2.caliber_status([dict(dsr=0.95), dict(dsr=0.99)]), C.ST_PASS)       # 含等號

    def test_spa_official_B(self):
        """4.5：官方 B＝10,000、種子 20261231、T＜1,000 取 max(p_c, p_u)、三檔區塊長度取最大。"""
        MT = stack()['MT']
        rng = np.random.default_rng(0)
        idx = pd.bdate_range('2025-01-01', periods=490)
        mk = lambda: pd.Series(rng.normal(0.0002, 0.01, 490), index=idx)   # noqa: E731
        dd = {(c, 'TRAIN'): {(v, X): dict(d=mk(), dt=mk()) for v in ('declared', 'ex_post') for X in C.BENCH_KEYS} for c in C.CELLS}
        ctx = T2.Ctx(MT=MT, cells=list(C.CELLS), p=T2.Params())
        p, info = T2.spa_layer1(ctx, 'M3', 'TRAIN', 'declared', 'BVOL', dd)
        self.assertEqual(info['n_runs'], 2 * 3 * 3)
        self.assertEqual(p, max(x for x in [info['argmax']['p_used']]))
        D_ = np.column_stack([dd[('M3', 'TRAIN')][('declared', 'BVOL')]['d'], dd[('M4', 'TRAIN')][('declared', 'BVOL')]['d'],
                              dd[('M3', 'TRAIN')][('ex_post', 'BVOL')]['d']])
        L0 = MT.block_length(D_, cand_col=0)
        r = MT.spa(D_, B=10000, mean_block=max(1.0, L0), seed=20261231, chunk=2000)
        self.assertGreaterEqual(p, max(r['p_c'], r['p_u']))


class TestChain(unittest.TestCase):
    def test_t1_to_t4_to_t2_calendar_mismatch(self):
        """合成引擎日曆（工作日）與 benchlib 市場日曆不同 → T4 核對與 T2 judge 都必須得到「未完成（輸入不符）」（13.7），不得取交集。"""
        S = stack()
        d = tmpdir('chain')
        out = C.OutDir(d / 'gov_addendum', official=False)
        D = synth_D('2023-12-29')
        J, jsha = T1.synthetic_json(S['FE0'], D, '2021-12-31', '2023-12-29', '2028-12-31')
        rec = T1.export(J, jsha, D, S['FE0'], S['B'], out, '2028-12-31', dict(set_id='SYN-1', manifest_sha256='0' * 64, e50='s', e50_sha256='s'),
                        C.verify_code_govadd(False), 'u')
        series = T2.load_series(out, '2028-12-31', rec, S['B'])
        rep, jf, _ = T2.run_synthetic(d / 'r', '2028-12-31', J, jsha, series, 6350, 11745,
                                      T2.Params(train_end={'TRAIN': '2016-12-30', 'PRE': '2020-12-31'}, spa_B=1000, label='chain'),
                                      write=False, B=S['B'], MT=S['MT'])
        self.assertIsNone(jf)
        self.assertEqual(rep['status'], C.ST_INC_INPUT)
        self.assertIn('日曆', rep['error'])

    def test_load_series_tamper(self):
        S = stack()
        d = tmpdir('tamper')
        out = C.OutDir(d / 'gov_addendum', official=False)
        D = synth_D('2023-12-29')
        J, jsha = T1.synthetic_json(S['FE0'], D, '2021-12-31', '2023-12-29', '2028-12-31')
        rec = T1.export(J, jsha, D, S['FE0'], S['B'], out, '2028-12-31', dict(set_id='SYN-1', manifest_sha256='0' * 64, e50='s', e50_sha256='s'),
                        C.verify_code_govadd(False), 'u')
        p = out.root / T1.series_name('2028-12-31', 'M3')
        lines = p.read_text(encoding='utf-8').splitlines()
        a, b, x = lines[5].split(',')
        lines[5] = f'{a},{b},{float(x) + 1e-12!r}'
        p.write_text('\n'.join(lines) + '\n', encoding='utf-8')
        with self.assertRaises(C.IncompleteSeries):
            T2.load_series(out, '2028-12-31', rec, S['B'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
