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
import subprocess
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
        """已定案格不報告；D-061 Q10 的 SPA 競爭欄重算須有先前凍結列可核對，沒有 → 未完成（序列不一致），且不寫任何檔。"""
        J = self._tampered(lambda J: J['cells'].__setitem__('M4', dict(locked=True, note='已定案')))
        out = self._out('t1lock')
        with self.assertRaises(C.IncompleteSeries) as cm:
            T1.export(J, 'x', self.D, self.FE0, self.B, out, '2028-12-31', self.set_info, self.code, 'u')
        self.assertIn('SPA 競爭欄', str(cm.exception))
        self.assertIsNone(out.read_text(C.FREEZE_NAME))
        self.assertEqual(sorted(p.name for p in out.root.iterdir()) if out.root.exists() else [], [])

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
        v = T4.build(out, '2027-12-31', td, (), rec, B, rev=1)
        self.assertTrue(v['ok'], v)
        m = json.loads(out.read_text(T4.manifest_name('2027-12-31', 1)))
        self.assertEqual(set(m), T4.MANIFEST_KEYS)
        self.assertEqual(m['version'], 'MIX05GOVADD_2027-12-31')
        with self.assertRaises(C.Refused):
            T4.build(out, '2027-12-31', td, (), rec, B, rev=1)        # 只新建、不覆寫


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
        mp = d / T4.manifest_name('2028-12-31', 1)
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


# ================================================================ D-061 裁決（Q4、Q5、Q10、Q11、Q16、Q17）
def _receipt_text(E, rec, recb, mon='MON-C', utc='2029-01-20T00:00:00Z', drop=None, extra=''):
    lines = ['# MON 收件檔（合成）', f'receipt\t{C.RECEIPT_TAG}\t{E}', f't1_record_sha256\t{C.sha_bytes(recb)}']
    lines += [f'series\t{c}\t{rec["series"][c]["series_sha256"]}' for c in rec['cells'] if c != drop]
    lines += [f'spa_only\t{c}\t{v["series_sha256"]}' for c, v in (rec.get('spa_only') or {}).items() if c != drop]
    lines += [f'mon\t{mon}', f'utc\t{utc}']
    return '\n'.join(lines) + '\n' + extra


class TestD061(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        S = stack()
        cls.FE0, cls.B, cls.MT = S['FE0'], S['B'], S['MT']
        cls.set_info = dict(set_id='SYN-1', manifest_sha256='0' * 64, e50='synthetic', e50_sha256='e' * 64)
        cls.code = C.verify_code_govadd(official=False)
        # 2027：兩格都報告並凍結；2028：M4 已定案（locked）→ 只重算供 SPA 競爭欄
        cls.d = tmpdir('d061')
        cls.out = C.OutDir(cls.d / 'gov_addendum', official=False)
        D1 = synth_D('2023-12-29')
        J1, _ = T1.synthetic_json(cls.FE0, D1, '2021-12-31', '2023-12-29', '2027-12-31')
        T1.export(J1, 'x', D1, cls.FE0, cls.B, cls.out, '2027-12-31', cls.set_info, cls.code, '2028-01-05T00:00:00Z')
        cls.D2 = synth_D('2024-12-31')
        J2, _ = T1.synthetic_json(cls.FE0, cls.D2, '2021-12-31', '2024-12-31', '2028-12-31')
        J2['cells']['M4'] = dict(locked=True, note='2027 已定案')
        cls.J2 = J2
        cls.rec = T1.export(J2, 'x', cls.D2, cls.FE0, cls.B, cls.out, '2028-12-31', cls.set_info, cls.code, '2029-01-05T00:00:00Z')
        cls.recb = (cls.out.root / T1.record_name('2028-12-31')).read_bytes()

    # ---------------- Q10（T1）
    def test_q10_t1_spa_only_series(self):
        rec = self.rec
        self.assertEqual(rec['cells'], ['M3'])
        self.assertEqual(rec['skipped_locked'], ['M4'])
        self.assertEqual(sorted(rec['spa_only']), ['M4'])
        x = rec['spa_only']['M4']
        self.assertEqual(x['use'], T1.SPA_ONLY_USE)
        self.assertTrue(x['prefix_check']['same'])
        self.assertEqual(x['prefix_check']['against_eval_date'], '2027-12-31')
        rows = [r for r in C.parse_freeze(self.out.read_text(C.FREEZE_NAME)) if r['eval_date'] == '2028-12-31']
        self.assertEqual([r['cell'] for r in rows], ['M3'], '已定案格不得寫凍結列')
        self.assertIsNone(self.out.read_text(T1.series_name('2028-12-31', 'M4')))
        ser = T2.load_spa_series(self.out, '2028-12-31', rec, self.B)
        self.assertEqual(ser['M4']['sha'], x['series_sha256'])
        rep = T2.load_series(self.out, '2028-12-31', rec, self.B)
        self.assertEqual(sorted(rep), ['M3'])

    def test_q10_t1_prefix_mismatch_refuses(self):
        d = tmpdir('d061pre')
        shutil.copytree(self.d / 'gov_addendum', d / 'gov_addendum')
        out = C.OutDir(d / 'gov_addendum', official=False)
        for n in (C.FREEZE_NAME,):
            lines = (out.root / n).read_text(encoding='utf-8').splitlines()
            lines = [ln for ln in lines if '\t2028-12-31\t' not in ln]
            lines = [ln.replace(ln.split('\t')[6], 'f' * 64) if '\t2027-12-31\tM4\t' in ln else ln for ln in lines]
            (out.root / n).write_text('\n'.join(lines) + '\n', encoding='utf-8')
        for p in out.root.iterdir():
            if '2028-12-31' in p.name:
                p.unlink()
        with self.assertRaises(C.IncompleteSeries) as cm:
            T1.export(self.J2, 'x', self.D2, self.FE0, self.B, out, '2028-12-31', self.set_info, self.code, 'u')
        self.assertIn('前綴', str(cm.exception))
        self.assertFalse(any('2028-12-31' in p.name for p in out.root.iterdir()), '核對不符時不得寫任何 2028 檔')

    def test_q10_t2_load_spa_tamper(self):
        rec = json.loads(json.dumps(self.rec))
        rec['spa_only']['M4']['series_sha256'] = '0' * 64
        with self.assertRaises(C.IncompleteSeries):
            T2.load_spa_series(self.out, '2028-12-31', rec, self.B)
        rec = json.loads(json.dumps(self.rec))
        rec['spa_only']['M3'] = rec['spa_only']['M4']
        with self.assertRaises(C.IncompleteSeries):
            T2.load_spa_series(self.out, '2028-12-31', rec, self.B)

    # ---------------- Q10（T2）
    def test_q10_t2_spa_layer1_competitor(self):
        MT = self.MT
        rng = np.random.default_rng(1)
        idx = pd.bdate_range('2025-01-01', periods=300)
        mk = lambda: pd.Series(rng.normal(0.0002, 0.01, 300), index=idx)   # noqa: E731
        dd = {(c, 'TRAIN'): {(v, X): dict(d=mk(), dt=mk()) for v in ('declared', 'ex_post') for X in C.BENCH_KEYS} for c in C.CELLS}
        ctx = T2.Ctx(MT=MT, cells=['M3'], spa_cells=['M4'], p=T2.Params(spa_B=200))
        p, info = T2.spa_layer1(ctx, 'M3', 'TRAIN', 'declared', 'BVOL', dd)
        self.assertEqual(info['family'], ['M3', 'M4'])
        self.assertEqual(info['spa_only_competitors'], ['M4'])
        self.assertEqual(info['n_runs'], 2 * 3 * 3)
        ctx2 = T2.Ctx(MT=MT, cells=['M3'], p=T2.Params(spa_B=200))
        p2, info2 = T2.spa_layer1(ctx2, 'M3', 'TRAIN', 'declared', 'BVOL', {k: v for k, v in dd.items() if k[0] == 'M3'})
        self.assertEqual(info2['family'], ['M3'])
        self.assertEqual(info2['n_runs'], 2 * 3)

    def test_q10_t2_report_excludes_spa_cell(self):
        S = stack()
        base, r3 = synth_returns('2026-10-23', '2026-11-20', seed=21)
        _, r4 = synth_returns('2026-10-23', '2026-11-20', seed=22)
        rep, jf, ef = T2.run_synthetic(tmpdir('q10'), '2029-12-31', synth_J('2029-12-31', 'pending'), 'j', {'M3': series_entry(S['B'], base, r3)},
                                       6350, 11745, T2.Params(spa_B=200), spa_series={'M4': series_entry(S['B'], base, r4)},
                                       write=True, B=S['B'], MT=S['MT'])
        self.assertEqual([row['cell'] for row in rep['summary']], ['M3'])
        self.assertEqual(sorted(jf), [f'judge_M3_{k}_2029-12-31.json' for k in sorted(C.DECLS)])
        self.assertTrue(all('/M3_' in n for n in ef))
        self.assertEqual(sorted(rep['cells']), ['M3'])
        self.assertEqual(sorted(rep['spa_competitors_q10']), ['M4'])
        self.assertEqual(sorted(rep['bvol']['judges']), ['M3_PRE', 'M3_TRAIN'])
        for row in rep['descriptive_p_5_1_e']:
            self.assertEqual(row['cell'], 'M3')
            self.assertIn('M4', row['spa']['family'])
            self.assertEqual(row['spa']['spa_only_competitors'], ['M4'])

    # ---------------- Q4
    def _with_receipt(self, texts, tag):
        """texts：{k: 內容}；寫 FREEZE_RECEIPT_<D>_v<k>.txt（D-062 B2）。"""
        d = tmpdir(tag)
        shutil.copytree(self.d / 'gov_addendum', d / 'gov_addendum')
        out = C.OutDir(d / 'gov_addendum', official=False)
        for k, text in texts.items():
            (out.root / C.receipt_name('2028-12-31', k)).write_text(text, encoding='utf-8')
        return d, out

    def _git_for(self, d, out, names, pushed=True):
        hist = {f'gov_addendum/{n}': [(f'c_{n}', (out.root / n).read_bytes())] for n in names}
        return C.SimGit(d, hist, tuple(f'c_{n}' for n in names) if pushed else ())

    def test_q4_freeze_receipt(self):
        E, rec, recb = '2028-12-31', self.rec, self.recb
        RN = C.receipt_name(E, 1)
        self.assertEqual(RN, 'FREEZE_RECEIPT_2028-12-31_v1.txt')
        d, out = self._with_receipt({1: _receipt_text(E, rec, recb)}, 'q4ok')
        info = C.check_freeze_receipt(self._git_for(d, out, [RN]), out, E, rec, recb)
        self.assertEqual((info['mon'], info['k']), ('MON-C', 1))
        with self.assertRaises(C.Refused):                                    # 未 commit
            C.check_freeze_receipt(C.SimGit(d, {}, ()), out, E, rec, recb)
        with self.assertRaises(C.Refused):                                    # 未推到 origin
            C.check_freeze_receipt(self._git_for(d, out, [RN], pushed=False), out, E, rec, recb)
        with self.assertRaises(C.Refused):                                    # 沒有任何版本
            C.check_freeze_receipt_refusing(C.SimGit(self.d, {}, ()), self.out, E, rec, recb)
        bad = {
            'q4drop': (_receipt_text(E, rec, recb, drop='M4'), C.IncompleteSeries),            # 少 spa_only 列
            'q4sha': (_receipt_text(E, rec, b'other'), C.IncompleteSeries),                    # T1 紀錄 sha 不同
            'q4key': (_receipt_text(E, rec, recb, extra='note\tx\n'), C.IncompleteInput),     # 未定義鍵
            'q4mon': (_receipt_text(E, rec, recb, mon='mon-c'), C.IncompleteInput),            # MON 代號格式
            'q4utc': (_receipt_text(E, rec, recb, utc='2029-01-01T00:00:00Z'), C.IncompleteInput),   # 早於 T1 紀錄
            'q4sp': (_receipt_text(E, rec, recb).replace('mon\tMON-C', 'mon\t MON-C'), C.IncompleteInput),
            'q4hdr': (_receipt_text(E, rec, recb).replace(E, '2027-12-31', 1), C.IncompleteInput),
        }
        for tag, (text, exc) in bad.items():
            d, out = self._with_receipt({1: text}, tag)
            with self.assertRaises(exc, msg=tag):
                C.check_freeze_receipt(self._git_for(d, out, [RN]), out, E, rec, recb)
            got = C.check_freeze_receipt_refusing(self._git_for(d, out, [RN]), out, E, rec, recb)
            self.assertIsInstance(got, exc, tag)
            self.assertEqual([v['k'] for v in got.versions], [1])
        txt = _receipt_text(E, rec, recb).replace(rec['spa_only']['M4']['series_sha256'], 'a' * 64)
        d, out = self._with_receipt({1: txt}, 'q4spa')
        with self.assertRaises(C.IncompleteSeries):
            C.check_freeze_receipt(self._git_for(d, out, [RN]), out, E, rec, recb)

    def test_b2_receipt_reissue(self):
        """D-062 B2：v1 誤植（已推送）→ 未完成；MON 交 v2（已推送）→ 取 v2 通過，v1 保留並揭露；v3 未推送 → 不採用但揭露。"""
        E, rec, recb = '2028-12-31', self.rec, self.recb
        typo = _receipt_text(E, rec, b'typo')
        good = _receipt_text(E, rec, recb)
        d, out = self._with_receipt({1: typo}, 'b2r1')
        R = [C.receipt_name(E, k) for k in (1, 2, 3)]
        self.assertIsInstance(C.check_freeze_receipt_refusing(self._git_for(d, out, R[:1]), out, E, rec, recb), C.IncompleteSeries)
        (out.root / R[1]).write_text(good, encoding='utf-8')
        info = C.check_freeze_receipt(self._git_for(d, out, R[:2]), out, E, rec, recb)
        self.assertEqual(info['k'], 2)
        self.assertEqual([(v['k'], v['status']) for v in info['versions']], [(1, 'pushed'), (2, 'pushed')])
        (out.root / R[2]).write_text(typo, encoding='utf-8')                  # v3 尚未 commit → 不採用
        info = C.check_freeze_receipt(self._git_for(d, out, R[:2]), out, E, rec, recb)
        self.assertEqual(info['k'], 2)
        self.assertEqual(info['versions'][2]['status'], 'not_pushed')
        # 舊版被刪（git 歷史曾有 v1，工作目錄沒有）→ 拒跑
        (out.root / R[0]).unlink()
        with self.assertRaises(C.Refused) as cm:
            C.check_freeze_receipt(C.SimGit(d, {f'gov_addendum/{R[0]}': [('x1', typo.encode())], f'gov_addendum/{R[1]}': [('x2', good.encode())]},
                                            ('x1', 'x2')), out, E, rec, recb)
        self.assertIn('舊版全部保留', str(cm.exception))
        # 序號不連續（只有 v2、v3）→ 拒跑
        with self.assertRaises(C.Refused) as cm:
            C.check_freeze_receipt(self._git_for(d, out, R[1:2]), out, E, rec, recb)
        self.assertIn('連續', str(cm.exception))
        # 已推送的版本在 git 歷史中被改過 → 拒跑（不可略過）
        (out.root / R[0]).write_text(good, encoding='utf-8')
        g = C.SimGit(d, {f'gov_addendum/{R[0]}': [('y2', good.encode()), ('y1', typo.encode())]}, ('y1', 'y2'))
        with self.assertRaises(C.Refused) as cm:
            C.list_versions(g, out, 'receipt', E)
        self.assertIn('被改過', str(cm.exception))

    # ---------------- Q5／B2
    def test_q5_manifest_check(self):
        E = '2028-12-31'
        MN = [C.manifest_version_name(E, k) for k in (1, 2)]
        CN = [C.manifest_check_name(E, k) for k in (1, 2)]
        self.assertEqual((MN[0], CN[0]), ('MANIFEST_MIX05GOVADD_2028-12-31_v1.json', 'MANIFEST_CHECK_2028-12-31_v1.txt'))
        self.assertEqual(T4.manifest_name(E, 1), MN[0])

        def lines(mf, msha, result='PASS'):
            return '\n'.join([f'check\t{C.MCHECK_TAG}\t{E}', f'manifest_file\t{mf}', f'manifest_sha256\t{msha}', f'result\t{result}',
                              'mon\tMON-B', 'utc\t2029-01-10T00:00:00Z']) + '\n'
        d = tmpdir('q5')
        root = d / 'gov_addendum'
        root.mkdir()
        out = C.OutDir(root, official=False)
        m1, m2 = b'{"v": 1}\n', b'{"v": 2}\n'
        (root / MN[0]).write_bytes(m1)
        (root / CN[0]).write_text(lines(MN[0], C.sha_bytes(m1), 'FAIL'), encoding='utf-8')
        G = lambda names, pushed=True: self._git_for(d, out, names, pushed)   # noqa: E731
        with self.assertRaises(C.IncompleteInput):                            # v1 核對 FAIL → 未完成
            C.check_manifest_mon(G([MN[0], CN[0]]), out, E)
        with self.assertRaises(C.Refused):                                    # 核對檔未推 → 拒跑
            C.check_manifest_mon(G([MN[0], CN[0]], pushed=False), out, E)
        # 資料組交新版清單 v2，MON 核對 v2 PASS → 可用；v1 全部保留並揭露
        (root / MN[1]).write_bytes(m2)
        (root / CN[1]).write_text(lines(MN[1], C.sha_bytes(m2)), encoding='utf-8')
        info = C.check_manifest_mon(G(MN + CN), out, E)
        self.assertEqual((info['k'], info['manifest_k'], info['manifest_sha256']), (2, 2, C.sha_bytes(m2)))
        self.assertEqual([v['k'] for v in info['check_versions']], [1, 2])
        self.assertEqual([v['k'] for v in info['manifest_versions']], [1, 2])
        with self.assertRaises(C.IncompleteInput):                            # 所指清單版本未推
            C.check_manifest_mon(G([MN[0]] + CN), out, E)
        for tag, txt in (('sha', lines(MN[1], 'c' * 64)), ('file', lines('other.json', C.sha_bytes(m2))),
                         ('dup', lines(MN[1], C.sha_bytes(m2)) + 'result\tPASS\n'), ('old', lines(MN[0], C.sha_bytes(m2)))):
            (root / CN[1]).write_text(txt, encoding='utf-8')
            with self.assertRaises(C.IncompleteInput, msg=tag):
                C.check_manifest_mon(G(MN + CN), out, E)

    def test_b2_t4_rev(self):
        B = stack()['B']
        d = tmpdir('t4rev')
        e50, td, days = T4._synthetic_files(B, d / 'src')
        out = C.OutDir(d / 'gov_addendum', official=False)
        rec = dict(g_d=dict(e50=str(e50), e50_sha256=C.sha_file(e50)), engine_idx_ext=dict(dates=days), oos_end=T4.DRILL_END)
        with self.assertRaises(C.Refused):
            T4.build(out, '2027-12-31', td, (), rec, B, rev=2)               # 須自 1 起
        self.assertTrue(T4.build(out, '2027-12-31', td, (), rec, B, rev=1)['ok'])
        with self.assertRaises(C.Refused):
            T4.build(out, '2027-12-31', td, (), rec, B, rev=1)               # 只新建
        with self.assertRaises(C.Refused):
            T4.build(out, '2027-12-31', td, (), rec, B, rev=3)               # 不得跳號
        v = T4.build(out, '2027-12-31', td, ('2026-11-25',), rec, B, rev=2)
        self.assertEqual(v['manifest_file'], 'MANIFEST_MIX05GOVADD_2027-12-31_v2.json')
        m = json.loads(out.read_text(v['manifest_file']))
        self.assertEqual(m['version'], 'MIX05GOVADD_2027-12-31')            # 清單內 version 不帶版本序號（7.2）
        self.assertEqual(T4.existing_revs(out, '2027-12-31'), [1, 2])

    # ---------------- Q17
    def test_q17_t5_audit_rows(self):
        L = C.BENCHLIB_LOCK
        row = lambda res='PASS', date='2027-06-30', sha=None: ('T5-AUDIT ' + ' '.join(   # noqa: E731
            f'{f}={(sha or L[f]) if f == "benchlib.py" else L[f]}' for f in C.T5_FILES) + f' result={res} auditor=MON-T5 date={date}')
        hdr = '| 日期 | 編號 | 事項 |\n|---|---|---|\n| 2026-12-08 | D-061 | 提到 T5-AUDIT 的表格列不算 |\n'
        st = C.t5_audit_status(hdr + row() + '\n', '2027-12-31')
        self.assertTrue(st['audited'], st)
        self.assertEqual(st['row']['auditor'], 'MON-T5')
        self.assertFalse(C.t5_audit_status(hdr, '2027-12-31')['audited'])                                  # 沒有稽核列
        self.assertFalse(C.t5_audit_status(row() + '\n' + row('FAIL', '2027-07-01'), '2027-12-31')['audited'])   # 最後一列 FAIL
        self.assertTrue(C.t5_audit_status(row('FAIL', '2027-06-01') + '\n' + row(), '2027-12-31')['audited'])
        self.assertFalse(C.t5_audit_status(row(sha='0' * 64), '2027-12-31')['audited'])                    # 不是鎖定的 v1.5
        self.assertFalse(C.t5_audit_status(row(date='2028-01-02'), '2027-12-31')['audited'])               # 日期晚於執行日
        for bad in (row() + ' ', ' ' + row(), row().replace(' result', '  result'), row().replace('MON-T5', 'mon'),
                    'T5-AUDIT benchlib.py=PASS'):
            st = C.t5_audit_status(row() + '\n' + bad, '2027-12-31')
            self.assertFalse(st['audited'], bad)
            self.assertTrue(st['malformed'], bad)
        # 正式讀檔：DECISIONS 須工作目錄＝HEAD 且最後修改已推
        d = tmpdir('q17')
        p = d / 'governance' / 'DECISIONS.md'
        p.parent.mkdir()
        p.write_text(hdr + row() + '\n', encoding='utf-8')
        g = C.SimGit(d, {'governance/DECISIONS.md': [('c9', p.read_bytes()), ('c8', b'old')]}, ('c9',))
        self.assertTrue(C.t5_audit_from_decisions(g, '2027-12-31', p)['audited'])
        g2 = C.SimGit(d, {'governance/DECISIONS.md': [('c9', p.read_bytes())]}, ())
        self.assertFalse(C.t5_audit_from_decisions(g2, '2027-12-31', p)['audited'])
        g3 = C.SimGit(d, {'governance/DECISIONS.md': [('c9', b'other')]}, ('c9',))
        self.assertFalse(C.t5_audit_from_decisions(g3, '2027-12-31', p)['audited'])
        self.assertFalse(C.t5_audit_status(C.DECISIONS_PATH.read_text(encoding='utf-8'), '2026-12-08')['audited'])   # 現行 DECISIONS 尚無 T5 列
        self.assertNotIn('benchlib-mon-audited', Path(T2.__file__).read_text(encoding='utf-8').split('def main')[1])    # 命令列旗標已移除

    def test_q17_synthetic_decisions_drives_status(self):
        S = stack()
        base, r = synth_returns('2026-10-23', '2026-11-20', seed=31)
        series = {c: series_entry(S['B'], base, r) for c in C.CELLS}
        rep, _, _ = T2.run_synthetic(tmpdir('q17s'), '2028-12-31', synth_J('2028-12-31', 'pending'), 'j', series, 6350, 11745, T2.Params(spa_B=200),
                                     write=False, B=S['B'], MT=S['MT'], benchlib_audited=True, decisions_text='沒有稽核列\n')
        self.assertFalse(rep['bvol']['benchlib_v15_mon_audited'])
        self.assertIn('T5-AUDIT', rep['bvol']['t5_audit']['reason'])

    # ---------------- Q11
    def test_q11_cross_declaration_min(self):
        S = stack()
        rng = np.random.default_rng(3)
        idx = pd.bdate_range('2025-01-01', periods=300)
        dd = {}
        for k, mu in (('TRAIN', 0.002), ('PRE', -0.001)):
            dd[('M3', k)] = {(v, X): dict(d=pd.Series(rng.normal(mu, 0.01, 300), index=idx), dt=pd.Series(rng.normal(mu, 0.01, 300), index=idx))
                             for v in ('declared',) for X in C.BENCH_KEYS}
        ctx = T2.Ctx(MT=S['MT'], N=6350, N_upper=11745, series={'M3': dict(r=pd.Series(rng.normal(0.001, 0.01, 300), index=idx))})
        out = T2.s6(ctx, 'M3', pd.Series(0.0, index=idx), dd)
        mn = out['S6_d']['DSR_B']['min']
        allv = [q for q in out['S6_d_all']['DSR_B'] if q['dsr'] is not None]
        self.assertEqual(mn['dsr'], min(q['dsr'] for q in allv))
        self.assertTrue(mn['key'].startswith('PRE/'), mn['key'])                  # 最小值落在另一宣告 → 必須跨宣告取
        self.assertEqual({q['key'].split('/')[0] for q in allv}, {'TRAIN', 'PRE'})
        self.assertIn('D-061 Q11', out['S6_d']['DSR_B']['scope'])

    # ---------------- Q16
    def test_q16_incomplete_beats_interim(self):
        ctx = T2.Ctx(E=C.INTERIM_DATE, J=synth_J(C.INTERIM_DATE, 'interim'), benchlib_audited=True)
        comp = {k: C.ST_PASS for k in T2.GOV_COLS}
        st, _ = T2.statuses(ctx, 'M3', comp, sample=False)
        self.assertEqual(set(st.values()), {C.ST_INTERIM})
        comp['S2'] = C.ST_INC_INPUT
        st, note = T2.statuses(ctx, 'M3', comp, sample=True)
        self.assertEqual(set(st.values()), {C.ST_INC_INPUT})
        self.assertIn('Q16', note)
        S = stack()
        base, r = synth_returns('2026-10-23', '2026-11-20', seed=2)
        series = {c: series_entry(S['B'], base, r) for c in C.CELLS}
        rep, jf, _ = T2.run_synthetic(tmpdir('q16'), C.INTERIM_DATE, synth_J(C.INTERIM_DATE, 'interim'), 'x', series, 6350, 11745, T2.Params(),
                                      manifest='/nonexistent/MANIFEST.json', write=True, B=S['B'], MT=S['MT'])
        self.assertIsNone(jf)
        self.assertEqual({row[k] for row in rep['summary'] for k in T2.GOV_COLS}, {C.ST_INC_INPUT})


# ================================================================ D-062（MON-B 阻擋項 B1、B2 與 I1～I3、m1～m5）
class SimRepo:
    """多版本 SimGit 歷史：commit(檔案…) 把目前工作目錄位元組記成新版本（內容沒變的檔不記）；push＝True 表示該 commit 已在 origin。"""

    def __init__(self, root):
        self.root, self.hist, self.pushed, self.n = Path(root), {}, set(), 0

    def commit(self, paths, push=True):
        self.n += 1
        cid = f'sim{self.n:03d}'
        for p in paths:
            rel = str(Path(p).relative_to(self.root))
            b = Path(p).read_bytes()
            h = self.hist.setdefault(rel, [])
            if not h or h[0][1] != b:
                h.insert(0, (cid, b))
        if push:
            self.pushed.add(cid)
        return cid

    def commit_dir(self, d, push=True):
        return self.commit(sorted(p for p in Path(d).rglob('*') if p.is_file()), push)

    def git(self):
        tip = max(self.pushed) if self.pushed else None                     # 主線最新 commit（D-065 START 核對用）
        g = C.SimGit(self.root, self.hist, self.pushed, tip=tip)
        g.parallel = dict(getattr(self, 'parallel', {}))                    # D-067：{START commit: [平行 commit]}
        g.times = dict(getattr(self, 'times', {}))                          # D-068 b：非 sim commit 的時間
        return g


class TestD062Units(unittest.TestCase):
    def test_b1_append_only(self):
        d = tmpdir('b1')
        root = d / 'gov_addendum'
        root.mkdir()
        f = root / C.FREEZE_NAME
        repo = SimRepo(d)
        f.write_bytes(b'h\na\n')
        repo.commit([f])
        f.write_bytes(b'h\na\nb\n')
        repo.commit([f])
        w, c, n = C.require_append_only(repo.git(), f, 'F', contains=lambda b: b'b\n' in b)
        self.assertEqual(n, 2)
        with self.assertRaises(C.Refused):                                   # 本日列不在任何已推送 commit
            C.require_append_only(repo.git(), f, 'F', contains=lambda b: b'zz' in b)
        f.write_bytes(b'h\na\nb\nc\n')
        repo.commit([f], push=False)
        with self.assertRaises(C.Refused):                                   # 最後修改未推
            C.require_append_only(repo.git(), f, 'F')
        f.write_bytes(b'h\nX\nb\nc\n')                                        # 刪改既有列
        repo.commit([f])
        with self.assertRaises(C.Refused) as cm:
            C.require_append_only(repo.git(), f, 'F')
        self.assertIn('只追加', str(cm.exception))
        f.write_bytes(b'h\nX\nb\nc\nd\n')                                     # 工作目錄＝HEAD 不同
        with self.assertRaises(C.Refused):
            C.require_append_only(repo.git(), f, 'F')

    def test_i1_guard_mid_run(self):
        d = tmpdir('g')
        (d / 'lock.txt').write_text('x')
        (d / 'ledger.csv').write_text('a\n')
        g = C.Guard02([d / 'ledger.csv', d / 'absent.csv'], root=d, locks={'lock.txt': C.sha_file(d / 'lock.txt')})
        g.check('計算後')
        (d / 'lock.txt').write_text('y')                                     # 執行中途改動鎖定檔
        with self.assertRaises(C.Refused) as cm:
            g.check('寫檔後')
        self.assertIn('lock.txt', str(cm.exception))
        (d / 'lock.txt').write_text('x')
        (d / 'absent.csv').write_text('new')                                 # 帳本（原本不存在）被建立
        with self.assertRaises(C.Refused):
            g.check('寫檔後')
        with self.assertRaises(C.Refused):
            C.Guard02([], root=d, locks={'lock.txt': '0' * 64})

    def test_i3_spa_index_mismatch_is_incomplete(self):
        rng = np.random.default_rng(4)
        idx = pd.bdate_range('2025-01-01', periods=300)
        mk = lambda ix: pd.Series(rng.normal(0.0003, 0.01, len(ix)), index=ix)   # noqa: E731
        dd = {('M3', 'TRAIN'): {(v, X): dict(d=mk(idx), dt=mk(idx)) for v in ('declared', 'ex_post') for X in C.BENCH_KEYS},
              ('M4', 'TRAIN'): {(v, X): dict(d=mk(idx[1:]), dt=mk(idx[1:])) for v in ('declared', 'ex_post') for X in C.BENCH_KEYS}}
        ctx = T2.Ctx(MT=stack()['MT'], cells=['M3', 'M4'], spa_cells=[], p=T2.Params(spa_B=100))
        with self.assertRaises(C.IncompleteSeries):
            T2.spa_layer1(ctx, 'M3', 'TRAIN', 'declared', 'BVOL', dd)
        del dd[('M4', 'TRAIN')][('declared', 'B0050')]
        dd[('M4', 'TRAIN')] = {k: dict(d=v['d'].reindex(idx).fillna(0.0), dt=v['dt'].reindex(idx).fillna(0.0)) for k, v in dd[('M4', 'TRAIN')].items()}
        with self.assertRaises(C.IncompleteSeries) as cm:                    # 缺競爭欄
            T2.spa_layer1(ctx, 'M3', 'TRAIN', 'declared', 'BVOL', dd)
        self.assertIn('缺', str(cm.exception))

    def test_m1_provisional_note(self):
        ctx = T2.Ctx(E='2028-12-31', J=synth_J('2028-12-31', 'pending'), benchlib_audited=False)
        comp = {k: C.ST_FAIL for k in T2.GOV_COLS}
        st, note = T2.statuses(ctx, 'M3', comp, False)
        self.assertEqual((st['BVOL'], st['DESC_A'], st['DESC_B']), (C.ST_PROV,) * 3)
        self.assertIn('未經 T5 稽核', note)
        self.assertIn(f'B-VOL {C.ST_FAIL}', note)

    def test_m3_code_file_format(self):
        d = tmpdir('code')
        cf = d / 'CODE_GOVADD.sha256'
        for txt in ('justone\n', f'{"0" * 64} {C.tool_files()[0].name}\n', '\n'.join(f'{C.sha_file(p)}  {p.name}' for p in C.tool_files()) + '\n' +
                    f'{C.sha_file(C.tool_files()[0])}  {C.tool_files()[0].name}\n', b'\xff'.decode('latin-1')):
            cf.write_text(txt, encoding='utf-8')
            with self.assertRaises(C.Refused, msg=txt[:20]):
                C.verify_code_govadd(True, cf)
        cf.write_text('# MON-B\n' + '\n'.join(f'{C.sha_file(p)}  {p.name}' for p in C.tool_files()) + '\n', encoding='utf-8')
        self.assertTrue(C.verify_code_govadd(True, cf)['registered'])

    def test_m4_nonfinite(self):
        MT = stack()['MT']
        x = np.random.default_rng(0).normal(0.001, 0.01, 500)
        for bad in (np.nan, np.inf):
            q = T2.dsr_safe(MT, np.append(x, bad), 14)
            self.assertEqual(q['status'], C.ST_NUMERIC)
            self.assertIsNone(q['dsr'])
        self.assertEqual(T2.caliber_status([dict(dsr=float('nan'))]), C.ST_NUMERIC)
        self.assertEqual(T2.caliber_status([dict(dsr=float('nan')), dict(dsr=0.5)]), C.ST_FAIL)
        self.assertEqual(T2.caliber_status([dict(dsr=float('inf'))]), C.ST_NUMERIC)

    def test_m5_series_file_sha(self):
        S = stack()
        d = tmpdir('m5')
        out = C.OutDir(d / 'gov_addendum', official=False)
        D = synth_D('2023-12-29')
        J, jsha = T1.synthetic_json(S['FE0'], D, '2021-12-31', '2023-12-29', '2028-12-31')
        rec = T1.export(J, jsha, D, S['FE0'], S['B'], out, '2028-12-31', dict(set_id='SYN-1', manifest_sha256='0' * 64, e50='s', e50_sha256='s'),
                        C.verify_code_govadd(False), 'u')
        p = out.root / T1.series_name('2028-12-31', 'M3')
        lines = p.read_text(encoding='utf-8').splitlines()
        a, b, x = lines[5].split(',')
        lines[5] = f'{a},{float(b) * 2!r},{x}'                                # 只改 nav 欄（報酬 sha 不變）
        p.write_text('\n'.join(lines) + '\n', encoding='utf-8')
        with self.assertRaises(C.IncompleteSeries) as cm:
            T2.load_series(out, '2028-12-31', rec, S['B'])
        self.assertIn('file_sha256', str(cm.exception))


def _make_fix_bench(tag):
    """合成 8.5 修正版：benchlib.py 的副本只改「judge 記錄自身檔案 sha」一處（sha 因而不同），底線檔照抄；
    資料路徑以符號連結指回 research/tw_stock_selection（只讀，與 benchlib 原本讀的資料相同）。"""
    root = tmpdir(tag)
    bd = root / 'benchmark'
    bd.mkdir()
    for x in C.RS.iterdir():
        if x.name != 'benchmark':
            (root / x.name).symlink_to(x)
    src = (C.BENCH_DIR / 'benchlib.py').read_text(encoding='utf-8')
    old = "'benchlib.py': HERE / 'benchlib.py'"
    assert src.count(old) == 1
    (bd / 'benchlib_v15fix.py').write_text(src.replace(old, "'benchlib.py': Path(__file__).resolve()"), encoding='utf-8')
    for fn in ('benchlib.py', 'benchlib_v14.py', 'benchlib_v13.py', 'benchlib_v12.py'):    # 正式時修正版與原 v1.5、底線同在 benchmark/
        shutil.copyfile(C.BENCH_DIR / fn, bd / fn)
    return bd


class TestD062BenchFix(unittest.TestCase):
    """D-062 I2（MON-A2 N2-2 原意、8.5／A-N8）：DECISIONS 宣告修正版 → judge 用修正版，舊 sha 版同跑作附加底線，兩者取嚴；任一報錯即未完成。"""

    @classmethod
    def setUpClass(cls):
        cls.bd = _make_fix_bench('fix')
        sha = C.sha_file(cls.bd / 'benchlib_v15fix.py')
        cls.row = f'BENCHLIB-FIX file=benchlib_v15fix.py sha256={sha} replaces={C.BENCHLIB_LOCK["benchlib.py"]} decision=D-099 date=2027-06-30'
        cls.fix = C.benchlib_fix_status('| 表格 |\n' + cls.row + '\n', '2027-12-31')

    def test_rows(self):
        self.assertEqual(self.fix['file'], 'benchlib_v15fix.py')
        self.assertIsNone(C.benchlib_fix_status('沒有修正列\n', '2027-12-31'))
        self.assertIsNone(C.benchlib_fix_status(self.row, '2027-06-29'))                 # 日期晚於執行日 → 不適用
        for bad in (self.row + ' ', self.row.replace('D-099', 'D-9'), self.row.replace(C.BENCHLIB_LOCK['benchlib.py'], '0' * 64),
                    self.row.replace('benchlib_v15fix.py', 'benchlib.py')):
            with self.assertRaises(C.IncompleteInput, msg=bad[-30:]):
                C.benchlib_fix_status(bad, '2027-12-31')
        lk = C.effective_lock(self.fix)
        self.assertEqual(lk['benchlib.py'], self.fix['sha256'])
        t5 = 'T5-AUDIT ' + ' '.join(f'{f}={lk[f]}' for f in C.T5_FILES) + ' result=PASS auditor=MON-T5 date=2027-11-30'
        self.assertTrue(C.t5_audit_status(t5, '2027-12-31', lock=lk)['audited'])
        self.assertFalse(C.t5_audit_status(t5, '2027-12-31')['audited'])                # 稽核的是修正版，不是原鎖

    def test_load_fix_guards(self):
        Bf = C.load_benchlib_fix(self.fix, self.bd)
        self.assertEqual(Path(Bf.__file__).name, 'benchlib_v15fix.py')
        with self.assertRaises(C.BenchVersionError):
            C.load_benchlib_fix(dict(self.fix, sha256='0' * 64), self.bd)
        bd2 = _make_fix_bench('fix2')
        with open(bd2 / 'benchlib_v13.py', 'ab') as fh:
            fh.write(b'\n')
        with self.assertRaises(C.BenchVersionError):
            C.load_benchlib_fix(dict(self.fix, sha256=C.sha_file(bd2 / 'benchlib_v15fix.py')), bd2)

    def test_fix_runs_with_extra_floor(self):
        S = stack()
        Bf = C.load_benchlib_fix(self.fix, self.bd)
        base, r = synth_returns('2026-10-23', '2026-11-20', seed=41)
        series = {c: series_entry(S['B'], base, r) for c in C.CELLS}
        rep, jf, _ = T2.run_synthetic(tmpdir('fixrun'), '2028-12-31', synth_J('2028-12-31', 'pending'), 'j', series, 6350, 11745,
                                      T2.Params(spa_B=200), write=True, B=Bf, MT=S['MT'], bench_fix=self.fix, B_extra=S['B'])
        self.assertIsNotNone(jf, rep.get('error'))
        extra = sorted(n for n in jf if '_extra_floor_' in n)
        self.assertEqual(len(extra), 4)
        self.assertTrue(all(n.endswith(f'_extra_floor_{C.BENCHLIB_LOCK["benchlib.py"][:8]}.json') for n in extra))
        self.assertEqual(sorted(rep['bvol']['extra_floor_judges']), sorted(f'{c}_{k}' for c in C.CELLS for k in C.DECLS))
        self.assertEqual(rep['bvol']['benchlib_fix_8_5']['sha256'], self.fix['sha256'])
        o = json.loads(jf['judge_M3_TRAIN_2028-12-31.json'])
        self.assertIn(self.fix['sha256'], o['sha256'].values())

    def test_extra_floor_error_is_incomplete(self):
        S = stack()
        Bf = C.load_benchlib_fix(self.fix, self.bd)

        class Boom:
            @staticmethod
            def judge(*a, **k):
                raise ZeroDivisionError('舊版附加底線內部錯誤')
        base, r = synth_returns('2026-10-23', '2026-11-20', seed=42)
        series = {c: series_entry(S['B'], base, r) for c in C.CELLS}
        rep, jf, _ = T2.run_synthetic(tmpdir('fixboom'), '2028-12-31', synth_J('2028-12-31', 'pending'), 'j', series, 6350, 11745,
                                      T2.Params(spa_B=200), write=False, B=Bf, MT=S['MT'], bench_fix=self.fix, B_extra=Boom)
        self.assertIsNone(jf)
        self.assertEqual(rep['status'], C.ST_INC_INPUT)
        self.assertIn('附加底線', rep['error'])


# ================================================================ D-063（MON-B2 阻擋 1、2，重要 1、2，次要）
_CLOCK = [1830000000]


def _git(d, *a):
    """真 git（只在 TMPDIR 的暫存 repo 與 bare origin 上）；不碰研究 repo。"""
    _CLOCK[0] += 60                                                                   # commit 時間依建立順序嚴格遞增（D-068 b 測試用）
    t = f'@{_CLOCK[0]} +0000'
    env = dict(PATH='/usr/bin:/bin', HOME=str(d), GIT_CONFIG_NOSYSTEM='1', LC_ALL='C', GIT_TERMINAL_PROMPT='0',
               GIT_COMMITTER_DATE=t, GIT_AUTHOR_DATE=t)
    r = subprocess.run(['/usr/bin/git', '-C', str(d), '-c', 'user.name=govadd-test', '-c', 'user.email=govadd@invalid',
                        '-c', 'commit.gpgsign=false', '-c', 'init.defaultBranch=main', *a], capture_output=True, env=env)
    assert r.returncode == 0, r.stderr
    return r.stdout.decode().strip()


def _real_repo(tag):
    d = tmpdir(tag)
    origin, wd = d / 'origin.git', d / 'wd'
    _git(d, 'init', '--bare', '-q', str(origin))
    _git(d, 'clone', '-q', str(origin), str(wd))
    root = wd / 'gov_addendum'
    root.mkdir()
    return d, wd, root, C.OutDir(root, official=False)


def _push(wd, msg):
    _git(wd, 'add', '-A')
    _git(wd, 'commit', '-qm', msg)
    _git(wd, 'push', '-q', 'origin', 'HEAD:' + ML)
    _git(wd, 'fetch', '-q', 'origin')
    return _git(wd, 'rev-parse', 'HEAD')


E63 = '2027-12-31'
ML = C.MAINLINE_REF[len('refs/remotes/origin/'):]           # D-064 固定主線分支名


def _chk_text(k, res, M1, m1, mon='MON-C'):
    return (f'check\t{C.MCHECK_TAG}\t{E63}\nmanifest_file\t{M1}\nmanifest_sha256\t{C.sha_bytes(m1)}\nresult\t{res}\n'
            f'mon\t{mon}\nutc\t2028-01-1{k}T00:00:00Z\n').encode()


class TestD063Sim(unittest.TestCase):
    """SimGit：阻擋 1（曾進過 git 的版本不得被略過）、重要 1、次要（MON-APPROVE）、RUNLOG 只追加、origin 祖先。"""

    def _setup(self):
        d = tmpdir('d063')
        root = d / 'gov_addendum'
        root.mkdir()
        out = C.OutDir(root, official=False)
        m1 = b'{"v": 1}\n'
        M1 = C.manifest_version_name(E63, 1)
        (root / M1).write_bytes(m1)
        cs = []
        for k, res in ((1, 'PASS'), (2, 'FAIL')):
            cs.append(_chk_text(k, res, M1, m1))
            (root / C.manifest_check_name(E63, k)).write_bytes(cs[-1])
        h = {f'gov_addendum/{M1}': [('m1', m1)], f'gov_addendum/{C.manifest_check_name(E63, 1)}': [('k1', cs[0])],
             f'gov_addendum/{C.manifest_check_name(E63, 2)}': [('k2', cs[1])]}
        return d, root, out, h, cs

    def test_b1_dirty_deleted_unpushed_all_refuse(self):
        d, root, out, h, cs = self._setup()
        K2 = C.manifest_check_name(E63, 2)
        with self.assertRaises(C.IncompleteInput):                                   # 基準：v2＝FAIL 擋下
            C.check_manifest_mon(C.SimGit(d, h, ('m1', 'k1', 'k2')), out, E63)
        (root / K2).write_bytes(cs[1] + b'\n')                                      # (a) 弄髒已推送的 v2
        with self.assertRaises(C.Refused) as cm:
            C.check_manifest_mon(C.SimGit(d, h, ('m1', 'k1', 'k2')), out, E63)
        self.assertIn('阻擋 1', str(cm.exception))
        (root / K2).write_bytes(cs[1])
        h2 = dict(h)
        h2[f'gov_addendum/{K2}'] = [('k2rm', None), ('k2', cs[1])]                 # (b) HEAD 刪除後以未追蹤檔放回
        with self.assertRaises(C.Refused):
            C.check_manifest_mon(C.SimGit(d, h2, ('m1', 'k1', 'k2', 'k2rm')), out, E63)
        with self.assertRaises(C.Refused):                                          # 已 commit 未推送 → 也拒跑（D-063：只有從未進過 git 才算 not_pushed）
            C.check_manifest_mon(C.SimGit(d, h, ('m1', 'k1')), out, E63)
        h3 = {k: v for k, v in h.items() if not k.endswith(K2)}                     # (d) 只在其他 ref 有（HEAD 看不到）→ 工作目錄有也拒跑
        with self.assertRaises(C.Refused):
            C.check_manifest_mon(C.SimGit(d, h3, ('m1', 'k1'), removed={f'gov_addendum/{K2}': [('k2', cs[1])]}), out, E63)
        (root / K2).unlink()                                                        # 其他 ref 有、工作目錄沒有 → 舊版全部保留，拒跑
        with self.assertRaises(C.Refused):
            C.check_manifest_mon(C.SimGit(d, h3, ('m1', 'k1'), removed={f'gov_addendum/{K2}': [('k2', cs[1])]}), out, E63)

    def test_b1_receipt_dirty(self):
        d, root, out, _, _ = self._setup()
        R1, R2 = C.receipt_name(E63, 1), C.receipt_name(E63, 2)
        b1 = f'receipt\t{C.RECEIPT_TAG}\t{E63}\nt1_record_sha256\t{C.sha_bytes(b"rec")}\nseries\tM3\t{"1" * 64}\nmon\tMON-C\nutc\t2028-01-10T00:00:00Z\n'.encode()
        b2 = b1.replace(b'1' * 64, b'2' * 64)
        (root / R1).write_bytes(b1)
        (root / R2).write_bytes(b2 + b'#\n')
        rec = dict(cells=['M3'], series={'M3': dict(series_sha256='1' * 64)}, run_utc='2028-01-05T00:00:00Z')
        g = C.SimGit(d, {f'gov_addendum/{R1}': [('r1', b1)], f'gov_addendum/{R2}': [('r2', b2)]}, ('r1', 'r2'))
        with self.assertRaises(C.Refused):
            C.check_freeze_receipt_refusing(g, out, E63, rec, b'rec')

    def test_i1_untracked_higher_refuses(self):
        d, root, out, h, cs = self._setup()
        del h[f'gov_addendum/{C.manifest_check_name(E63, 2)}']
        g = C.SimGit(d, h, ('m1', 'k1'))
        info = C.check_manifest_mon(g, out, E63)                                     # 本身只揭露（MON T7 (d)）
        self.assertEqual([v['status'] for v in info['check_versions']], ['pushed', 'not_pushed'])
        self.assertEqual(info['check_versions'][1]['reason'], '從未進過 git（未追蹤）')
        with self.assertRaises(C.Refused) as cm:                                    # T2 用：有更高 k 未推送 → 拒跑
            C.refuse_unpushed_higher(info['check_versions'], 'MANIFEST_CHECK')
        self.assertIn('重要 1', str(cm.exception))
        C.refuse_unpushed_higher(info['manifest_versions'], 'MANIFEST')            # 沒有更高未推送 → 通過

    def test_b2_origin_not_ancestor(self):
        d, root, out, h, cs = self._setup()
        with self.assertRaises(C.Refused) as cm:
            C.check_manifest_mon(C.SimGit(d, h, ('m1', 'k1', 'k2'), origin_is_ancestor=False), out, E63)
        self.assertIn('祖先', str(cm.exception))

    def test_minor_mon_approve(self):
        info = dict(file='MANIFEST_CHECK_2027-12-31_v2.txt', sha256='a' * 64, mon='MON-C', utc='2028-01-12T00:00:00Z')
        row = f'MON-APPROVE file={info["file"]} sha256={"a" * 64} result=PASS auditor=MON-C date=2028-01-12'
        self.assertEqual(C.check_mon_approval('x\n' + row + '\n', info, '2028-01-20', 'L'), row)
        for bad in (row.replace('a' * 64, 'b' * 64), row.replace('MON-C', 'MON-B'), row.replace('_v2', '_v1'),
                    row.replace('2028-01-12', '2028-01-11'), row.replace('2028-01-12', '2028-01-21'), ''):
            with self.assertRaises(C.IncompleteInput):
                C.check_mon_approval(bad + '\n', info, '2028-01-20', 'L')
        with self.assertRaises(C.IncompleteInput):                                 # 有格式不符的 MON-APPROVE 列 → 一律不承認
            C.check_mon_approval(row + '\nMON-APPROVE file=x sha256=zz\n', info, '2028-01-20', 'L')
        with self.assertRaises(C.IncompleteInput):                                 # result 不是 PASS 的列不算
            C.check_mon_approval(row.replace('result=PASS', 'result=FAIL') + '\n', info, '2028-01-20', 'L')

    def test_i2_runlog_append_only(self):
        d = tmpdir('runlog')
        root = d / 'gov_addendum'
        root.mkdir()
        out = C.OutDir(root, official=False)
        repo = SimRepo(d)
        self.assertFalse(C.check_runlog(repo.git(), out)['present'])                 # 首次：不存在
        C.append_runlog(out, '2028-01-09T00:00:00Z', E63, 'REFUSED', f'REFUSED_T2_{E63}_x.json', 'f' * 64, '收件檔未交')
        with self.assertRaises(C.Refused) as cm:                                    # 未 commit → 拒跑
            C.check_runlog(repo.git(), out)
        self.assertIn('尚未 commit', str(cm.exception))
        f = root / C.RUNLOG_NAME
        repo.commit([f])
        r = C.check_runlog(repo.git(), out)
        self.assertEqual((r['present'], len(r['rows']), r['rows'][0]['outcome']), (True, 1, 'REFUSED'))
        C.append_runlog(out, '2028-01-10T00:00:00Z', E63, 'INCOMPLETE', 'REPORT_INCOMPLETE_2027-12-31_x.json', 'e' * 64, 'x')
        with self.assertRaises(C.Refused):                                          # 新列未 commit → 拒跑
            C.check_runlog(repo.git(), out)
        repo.commit([f], push=False)
        with self.assertRaises(C.Refused):                                          # 未推送 → 拒跑
            C.check_runlog(repo.git(), out)
        repo.pushed.add(repo.hist[f'gov_addendum/{C.RUNLOG_NAME}'][0][0])
        r = C.check_runlog(repo.git(), out)
        pr = C.count_prior_runs(out, E63, git=repo.git(), runlog=r)                 # 檔案已刪（未 commit）仍由 RUNLOG 計入
        self.assertEqual(pr['n_prior_runs'], 2)
        lines = f.read_bytes().splitlines(keepends=True)
        f.write_bytes(lines[0] + lines[2])                                          # 刪掉一列再 commit → 不是只追加
        repo.commit([f])
        with self.assertRaises(C.Refused) as cm:
            C.check_runlog(repo.git(), out)
        self.assertIn('只追加', str(cm.exception))
        g = tmpdir('runlog2')
        (g / 'gov_addendum').mkdir()
        with self.assertRaises(C.Refused):                                          # 工作目錄沒有、但 git 有 → 拒跑
            C.check_runlog(C.SimGit(g, {f'gov_addendum/{C.RUNLOG_NAME}': [('z', b'x')]}, ('z',)),
                           C.OutDir(g / 'gov_addendum', official=False))


class TestD063RealGit(unittest.TestCase):
    """真 git（暫存 repo＋bare origin）：reset 藏不住已推送的版本與 REPORT；origin 主線須是 HEAD 的祖先；只推到其他分支不算。"""

    def test_reset_hides_version_refused(self):
        d, wd, root, out = _real_repo('rg1')
        m1 = b'{"v": 1}\n'
        M1 = C.manifest_version_name(E63, 1)
        (root / M1).write_bytes(m1)
        (root / C.manifest_check_name(E63, 1)).write_bytes(_chk_text(1, 'PASS', M1, m1))
        c1 = _push(wd, 'v1')
        (root / C.manifest_check_name(E63, 2)).write_bytes(_chk_text(2, 'FAIL', M1, m1))
        _push(wd, 'v2')
        g = C.GitRepo(wd)
        with self.assertRaises(C.IncompleteInput):
            C.check_manifest_mon(g, out, E63)
        _git(wd, 'reset', '-q', '--hard', c1)
        self.assertNotIn(C.manifest_check_name(E63, 2), g.ever_added(root))          # HEAD 歷史看不到
        self.assertIn(C.manifest_check_name(E63, 2), g.ever_added_all(root))        # 所有 ref 看得到
        with self.assertRaises(C.Refused):
            C.check_manifest_mon(g, out, E63)
        with self.assertRaises(C.Refused) as cm:
            C.require_head_on_origin(g)
        self.assertIn('祖先', str(cm.exception))
        _git(wd, 'merge', '-q', '--ff-only', 'origin/' + ML)                         # 跟上 origin → v2＝FAIL 擋下（未完成）
        with self.assertRaises(C.IncompleteInput):
            C.check_manifest_mon(g, out, E63)

    def test_reset_hides_report_refused(self):
        d, wd, root, out = _real_repo('rg2')
        (root / 'README').write_text('x')
        c0 = _push(wd, 'base')
        (root / f'REPORT_INCOMPLETE_{E63}_20280110T000000Z.json').write_text('{}')
        (root / f'REFUSED_T2_{E63}_20280109T000000Z.json').write_text('{}')
        (root / f'REPORT_{E63}.json').write_text('{}')
        _push(wd, 'report')
        g = C.GitRepo(wd)
        _git(wd, 'reset', '-q', '--hard', c0)
        sv = C.FWD
        C.FWD = d / 'nofwd'
        try:
            with self.assertRaises(C.Refused) as cm:
                T2._run_real_registered(E63, out, g, '2028-02-01T00:00:00Z', {})
        finally:
            C.FWD = sv
        self.assertIn('已產出過', str(cm.exception))
        self.assertEqual(C.count_prior_runs(out, E63)['n_prior_runs'], 0)            # 只看工作目錄（舊行為）會歸零
        self.assertEqual(C.count_prior_runs(out, E63, git=g)['n_prior_runs'], 2)     # 所有 ref → 仍計 2

    def test_pushed_only_to_side_branch_is_not_pushed(self):
        d, wd, root, out = _real_repo('rg3')
        (root / 'README').write_text('x')
        _push(wd, 'base')
        f = root / C.receipt_name(E63, 1)
        f.write_text('r\n')
        _git(wd, 'add', '-A')
        _git(wd, 'commit', '-qm', 'side')
        _git(wd, 'push', '-q', 'origin', 'HEAD:side')
        _git(wd, 'fetch', '-q', 'origin')
        g = C.GitRepo(wd)
        self.assertTrue(g.remote_contains(g.head_commit()))                         # 在某遠端分支上
        with self.assertRaises(C.Refused) as cm:                                    # 但不在 origin 主線 → 拒跑
            C.require_committed_and_pushed(g, f, f.name)
        self.assertIn('origin 主線', str(cm.exception))
        with self.assertRaises(C.Refused):
            C.list_versions(g, out, 'receipt', E63)
        _git(wd, 'push', '-q', 'origin', 'HEAD:' + ML)
        _git(wd, 'fetch', '-q', 'origin')
        self.assertEqual([v['status'] for v in C.list_versions(g, out, 'receipt', E63)], ['pushed'])

    def test_mainline_ref_missing_refused(self):
        """D-064：設定的主線 ref 不存在 → 拒跑（即使已推到其他分支）。"""
        d, wd, root, out = _real_repo('rg5')
        (root / 'README').write_text('x')
        _git(wd, 'add', '-A')
        _git(wd, 'commit', '-qm', 'x')
        _git(wd, 'push', '-q', 'origin', 'HEAD:other')
        _git(wd, 'fetch', '-q', 'origin')
        g = C.GitRepo(wd)
        self.assertIsNone(g.origin_main())
        with self.assertRaises(C.Refused) as cm:
            C.require_head_on_origin(g)
        self.assertIn(C.MAINLINE_REF, str(cm.exception))

    def test_origin_main_not_used(self):
        """D-064：有 origin/main 但不是設定的 ref → 不得採用（不遞補）。"""
        d, wd, root, out = _real_repo('rg6')
        f = root / C.receipt_name(E63, 1)
        f.write_text('r\n')
        _git(wd, 'add', '-A')
        _git(wd, 'commit', '-qm', 'x')
        _git(wd, 'push', '-q', 'origin', 'HEAD:main')
        _git(wd, 'fetch', '-q', 'origin')
        g = C.GitRepo(wd)
        self.assertIsNone(g.origin_main())
        self.assertFalse(g.on_origin_main(g.head_commit()))
        with self.assertRaises(C.Refused):
            C.require_head_on_origin(g)
        with self.assertRaises(C.Refused):
            C.require_committed_and_pushed(g, f, f.name)
        _git(wd, 'push', '-q', 'origin', 'HEAD:' + ML)                               # 推到設定的主線後才算
        _git(wd, 'fetch', '-q', 'origin')
        self.assertEqual(g.origin_main(), g.head_commit())
        C.require_committed_and_pushed(g, f, f.name)

    def test_no_origin_refused(self):
        d = tmpdir('rg4')
        wd = d / 'wd'
        _git(d, 'init', '-q', str(wd))
        (wd / 'x').write_text('x')
        _git(wd, 'add', '-A')
        _git(wd, 'commit', '-qm', 'x')
        with self.assertRaises(C.Refused) as cm:
            C.require_head_on_origin(C.GitRepo(wd))
        self.assertIn('origin 主線', str(cm.exception))


# ================================================================ D-065（MON-B3 阻擋 1：本機可偽造主線 ref；重要 1 兩段式 START；次要）
class TestD065(unittest.TestCase):
    def _two_versions(self, tag):
        d, wd, root, out = _real_repo(tag)
        m1 = b'{"v": 1}\n'
        M1 = C.manifest_version_name(E63, 1)
        (root / M1).write_bytes(m1)
        cs = []
        for k, res in ((1, 'PASS'), (2, 'FAIL')):
            (root / C.manifest_check_name(E63, k)).write_bytes(_chk_text(k, res, M1, m1))
            _git(wd, 'add', '-A')
            _git(wd, 'commit', '-qm', f'v{k}')
            cs.append(_git(wd, 'rev-parse', 'HEAD'))
        _git(wd, 'push', '-q', 'origin', 'HEAD:' + ML)
        _git(wd, 'fetch', '-q', 'origin')
        return d, wd, root, out, cs, M1, m1

    def test_f1_forge_backward_refused(self):
        """本機 update-ref 把主線改回 v1，再 reset → ls-remote 比對不符 → 拒跑（不得採用 v1）。"""
        d, wd, root, out, cs, M1, m1 = self._two_versions('f1')
        g = C.GitRepo(wd)
        with self.assertRaises(C.IncompleteInput):                                   # 正常：v2＝FAIL 擋下
            C.check_manifest_mon(g, out, E63)
        _git(wd, 'update-ref', C.MAINLINE_REF, cs[0])
        _git(wd, 'reset', '-q', '--hard', cs[0])
        with self.assertRaises(C.Refused) as cm:
            C.check_manifest_mon(C.GitRepo(wd), out, E63)
        self.assertIn('遠端研究分支', str(cm.exception))
        with self.assertRaises(C.Refused):                                          # 同一物件（已快取舊值）也重新比對
            C.check_manifest_mon(g, out, E63)

    def test_f2_forge_forward_refused(self):
        """本機自寫 v3＝PASS 並 commit（不推送），再把主線指到 HEAD → 拒跑；同法偽造的 DECISIONS 也一樣。"""
        d, wd, root, out, cs, M1, m1 = self._two_versions('f2')
        (root / C.manifest_check_name(E63, 3)).write_bytes(_chk_text(3, 'PASS', M1, m1))
        _git(wd, 'add', '-A')
        _git(wd, 'commit', '-qm', 'v3 local')
        _git(wd, 'update-ref', C.MAINLINE_REF, 'HEAD')
        g = C.GitRepo(wd)
        with self.assertRaises(C.Refused) as cm:
            C.check_manifest_mon(g, out, E63)
        self.assertIn('與遠端研究分支', str(cm.exception))
        with self.assertRaises(C.Refused):
            C.require_committed_pushed_mutable(g, root / C.manifest_check_name(E63, 3), 'x')

    def test_constant_url_fake_ls_remote(self):
        """研究 repo 模式（remote_url＝常數）：以可注入的假 ls-remote 測各拒跑條件（不連網）。"""
        d, wd, root, out, cs, M1, m1 = self._two_versions('url')
        calls = []

        def fake(ans):
            def f(url, ref):
                calls.append((url, ref))
                return ans
            return f
        g = C.GitRepo(wd, remote_url=C.REMOTE_URL, ls_remote=fake(cs[1]))
        with self.assertRaises(C.Refused) as cm:                                    # remote.origin.url 是本機 bare 路徑 ≠ 常數
            C.require_head_on_origin(g)
        self.assertIn('remote.origin.url', str(cm.exception))
        _git(wd, 'remote', 'set-url', 'origin', C.REMOTE_URL)                       # 只改設定，不連網（fetch 已完成）
        self.assertEqual(C.require_head_on_origin(g), (cs[1], cs[1]))
        self.assertEqual(calls[-1], (C.REMOTE_URL, 'refs/heads/' + C.MAINLINE_BRANCH))
        self.assertEqual(g.last_remote['commit'], cs[1])
        for ans, msg in ((None, '查不到遠端'), (cs[0], '與遠端研究分支')):
            with self.assertRaises(C.Refused) as cm:
                C.require_head_on_origin(C.GitRepo(wd, remote_url=C.REMOTE_URL, ls_remote=fake(ans)))
            self.assertIn(msg, str(cm.exception))
        for key in ('url.https://evil.invalid/.insteadOf', 'url.https://evil.invalid/.pushInsteadOf'):
            _git(wd, 'config', key, C.REMOTE_URL)
            with self.assertRaises(C.Refused) as cm:
                C.require_head_on_origin(C.GitRepo(wd, remote_url=C.REMOTE_URL, ls_remote=fake(cs[1])))
            self.assertIn('insteadOf', str(cm.exception))
            _git(wd, 'config', '--unset', key)
        self.assertEqual(C.GitRepo(C.REPO).remote_url, C.REMOTE_URL)                 # 研究 repo 預設用常數
        self.assertEqual(C._git_env()['GIT_CONFIG_GLOBAL'], '/dev/null')

    def test_start_discarded_and_open(self):
        """D-065 重要 1：START 後接結果＝已完成；接著別的列＝被丟棄（計入）；最後一列＝open。require_open_start 的各拒跑條件。"""
        R = lambda u, E, o, f='-', det='-': dict(run_utc=u, eval_date=E, outcome=o, file=f, sha256='-', detail=det)
        det = f'decisions_sha256={"a" * 64} origin_main=sim004'
        rows = [R('1', E63, 'START', det=det), R('2', E63, 'REFUSED', f'REFUSED_T2_{E63}_2.json'), R('3', E63, 'START', det=det),
                R('4', '2028-12-31', 'START', det=det), R('5', E63, 'START', det=det)]
        op, disc = C.runlog_starts(rows, E63)
        self.assertEqual((op['run_utc'], [r['run_utc'] for r in disc]), ('5', ['3']))
        d = tmpdir('st')
        (d / 'gov_addendum').mkdir()
        out = C.OutDir(d / 'gov_addendum', official=False)
        pr = C.count_prior_runs(out, E63, runlog=dict(rows=rows))
        self.assertEqual((pr['n_prior_runs'], pr['discarded_starts']), (2, ['(RUNLOG START 3 無結果)']))
        rl = dict(present=True, rows=rows, last_commit='sim005')
        g = C.SimGit(d, {}, (), tip='sim005')
        self.assertIs(C.require_open_start(g, rl, E63, 'a' * 64, '6'), rows[-1])
        with self.assertRaises(C.Refused) as cm:                                     # D-067 b：START 的 origin_main ≠ START commit 的第一個 parent
            C.require_open_start(g, dict(rl, rows=rows[:-1] + [R('5', E63, 'START', det=det.replace('sim004', 'sim003'))]), E63, 'a' * 64, '6')
        self.assertIn('D-067 b', str(cm.exception))
        with self.assertRaises(C.Refused):                                           # DECISIONS 變動
            C.require_open_start(g, rl, E63, 'b' * 64, '6')
        with self.assertRaises(C.Refused):                                           # START 後主線又有推送
            C.require_open_start(C.SimGit(d, {}, (), tip='sim006'), rl, E63, 'a' * 64, '6')
        with self.assertRaises(C.Refused):                                           # 最後一列已是結果（START 已用過）
            C.require_open_start(g, dict(rl, rows=rows + [R('6', E63, 'INCOMPLETE')]), E63, 'a' * 64, '7')
        with self.assertRaises(C.Refused):                                           # 他日的 START 不算
            C.require_open_start(g, dict(rl, rows=rows[:4]), E63, 'a' * 64, '6')
        with self.assertRaises(C.Refused):                                           # RUNLOG 不存在
            C.require_open_start(g, dict(present=False, rows=[], last_commit=None), E63, 'a' * 64, '6')

    def test_runlog_discard_uncommitted_run_counted(self):
        """MON-B3 重要 1 情境：已推送的 START 之後跑出結果、未 commit 就丟棄（checkout RUNLOG、刪檔）→ 下次須重新 START，
        舊 START 因後面接著新 START 而計為被丟棄的執行。"""
        d, wd, root, out = _real_repo('disc')
        (root / 'README').write_text('x')
        _push(wd, 'base')
        g = lambda: C.GitRepo(wd)
        C.append_runlog(out, '2028-01-20T00:00:00Z', E63, 'START', None, None, f'decisions_sha256={"a" * 64} origin_main={_git(wd, "rev-parse", "HEAD")}')
        _push(wd, 'start')
        rl = C.check_runlog(g(), out)
        self.assertEqual(C.require_open_start(g(), rl, E63, 'a' * 64, '2028-01-20T00:01:00Z')['run_utc'], '2028-01-20T00:00:00Z')
        inc = root / f'REPORT_INCOMPLETE_{E63}_20280120T000100Z.json'
        inc.write_text('{}')
        C.append_runlog(out, '2028-01-20T00:01:00Z', E63, 'INCOMPLETE', inc.name, C.sha_file(inc), 'x')
        _git(wd, 'checkout', '-q', '--', f'gov_addendum/{C.RUNLOG_NAME}')                # 丟棄
        inc.unlink()
        C.append_runlog(out, '2028-01-21T00:00:00Z', E63, 'START', None, None, f'decisions_sha256={"a" * 64} origin_main={_git(wd, "rev-parse", "HEAD")}')
        _push(wd, 'start2')
        rl = C.check_runlog(g(), out)
        pr = C.count_prior_runs(out, E63, git=g(), runlog=rl)
        self.assertEqual((pr['n_prior_runs'], pr['discarded_starts']), (1, ['(RUNLOG START 2028-01-20T00:00:00Z 無結果)']))

    def test_minor2_refusal_same_utc(self):
        d = tmpdir('m2')
        (d / 'gov_addendum').mkdir()
        out = C.OutDir(d / 'gov_addendum', official=False)
        n = [C.write_refusal(out, 'T2', E63, '2028-01-01T00:00:00Z', C.Refused('x')) for _ in range(3)]
        self.assertEqual(n, [f'REFUSED_T2_{E63}_20280101T000000Z{s}.json' for s in ('', '_2', '_3')])
        self.assertEqual(C.count_prior_runs(out, E63)['n_prior_runs'], 3)


# ================================================================ D-066（MON-B4 阻擋 1：verify_clone a、b；第一層 1、2；重要 2、3）
def _l2_scenario(mode, E):
    """真 git（file://，不連網）的第二層情境。遠端 R：c1（收件 v1、清單 v1、核對 v1＝PASS、RUNLOG 表頭、DECISIONS）→ c2（MON 推送核對 v2）。
    mode：
      honest      START（S，第一個 parent＝c2）推送後 REPORT 推送；版本表 v1、v2，採用 v2（PASS）。
      merge       c2＝FAIL；執行者 reset 回 c1、START、REPORT（只揭露 v1、採用 v1），merge 遠端後一般推送（工具照實記 start＝S）。
      fake_start  同 merge，但 REPORT 的 start_commit、origin_main_commit 手改為 c1（MON-B5 阻擋 1）。
      used_v1     不 reset、不平行；c2＝FAIL；版本表照實列 v1、v2，但 REPORT 標示採用 v1（D-067 c）。
      force       honest 推送後 force-push 改寫歷史（舊 origin_main_commit 不再是祖先）。
      parallel    honest，但另一代理人以 c2 為基底的無關 commit 在 REPORT 之後合併推送（D-067 重要 1）。
      rerun       parallel 之後總監在 DECISIONS 加 DIRECTOR-RERUN 列並推送；VOID＋新 START（S2）推送；REPORT_<D>_v2 推送。
      rerun_noauth  同 rerun，但沒有授權列。
    回傳 dict(verify＝verify_clone 結果, next_auth／next_noauth＝工具端 next_report 結果或拒跑訊息)。"""
    d = tmpdir('l2_' + mode)
    R = d / 'R.git'
    _git(d, 'init', '--bare', '-q', str(R))
    w = d / 'w'
    _git(d, 'clone', '-q', str(R), str(w))
    gov = w / 'gov_addendum'
    gov.mkdir()
    (w / 'governance').mkdir()
    dec = w / 'governance' / 'DECISIONS.md'
    dec.write_text('# DECISIONS（合成）\n', encoding='utf-8')
    commit_of, res = {}, {}

    def put(name, b):
        (gov / name).write_bytes(b)

    def commit(msg, push=True):
        _git(w, 'add', '-A')
        _git(w, 'commit', '-qm', msg)
        c = _git(w, 'rev-parse', 'HEAD')
        for n in os.listdir(gov):
            commit_of.setdefault(n, c)
        if push:
            _git(w, 'push', '-q', 'origin', 'HEAD:' + ML)
        return c

    def mcheck(k, result):
        mf = C.manifest_version_name(E, 1)
        return (f'check\t{C.MCHECK_TAG}\t{E}\nmanifest_file\t{mf}\nmanifest_sha256\t{C.sha_file(gov / mf)}\nresult\t{result}\n'
                f'mon\tMON-B\nutc\t2028-01-1{k}T00:00:00Z\n').encode()

    def vt(n, k):
        return dict(k=k, file=n, sha256=C.sha_file(gov / n), status='pushed', commit=commit_of[n])

    def runlog(*cols):
        with open(gov / C.RUNLOG_NAME, 'a', encoding='utf-8') as f:
            f.write('\t'.join(cols) + '\n')

    def report(name, S, start_utc, run_utc, used_k, ks, voided=()):
        rn, mn = C.receipt_name(E, 1), C.manifest_version_name(E, 1)
        cn = C.manifest_check_name(E, used_k)
        rep = dict(run_utc=run_utc, inputs=dict(
            git_d063=dict(origin_main_commit=S, head_commit=S), start_d065=dict(start_run_utc=start_utc, start_commit=S),
            freeze_receipt_q4=dict(k=1, file=rn, sha256=C.sha_file(gov / rn), versions=[vt(rn, 1)]),
            manifest_check_q5=dict(k=used_k, file=cn, sha256=C.sha_file(gov / cn), manifest_file=mn,
                                   check_versions=[vt(C.manifest_check_name(E, k), k) for k in ks], manifest_versions=[vt(mn, 1)]),
            prior_runs_8_4=dict(incomplete=[], refused=[], discarded_starts=[], voided_reports=list(voided), n_prior_runs=len(voided))))
        rb = json.dumps(rep).encode()
        (gov / name).write_bytes(rb)
        runlog(run_utc, E, 'REPORT', name, C.sha_bytes(rb), '已寫 REPORT')
        return rb

    honest = mode not in ('merge', 'fake_start')
    put(C.receipt_name(E, 1), b'receipt v1\n')
    put(C.manifest_version_name(E, 1), b'{"v": 1}\n')
    put(C.manifest_check_name(E, 1), mcheck(1, 'PASS'))
    put(C.RUNLOG_NAME, ('\t'.join(C.RUNLOG_COLS) + '\n').encode())
    c1 = commit('c1')
    put(C.manifest_check_name(E, 2), mcheck(2, 'FAIL' if mode in ('merge', 'fake_start', 'used_v1') else 'PASS'))
    c2 = commit('c2 MON')
    par = mode in ('parallel', 'rerun', 'rerun_noauth', 'rerun_after_pass', 'rerun_posthoc')
    rerun = mode.startswith('rerun')
    if par and mode != 'rerun_posthoc':
        w2 = d / 'w2'
        _git(d, 'clone', '-q', '--branch', ML, str(R), str(w2))
        (w2 / 'other.txt').write_text('unrelated research note\n')
        _git(w2, 'add', '-A')
        _git(w2, 'commit', '-qm', 'other agent')
        res['interrupt'] = _git(w2, 'rev-parse', 'HEAD')
    if not honest:
        _git(w, 'reset', '-q', '--hard', c1)
        os.remove(gov / C.manifest_check_name(E, 2)) if (gov / C.manifest_check_name(E, 2)).exists() else None
    base = c2 if honest else c1
    runlog('2028-01-31T00:00:00Z', E, 'START', '-', '-', f'decisions_sha256={"0" * 64} origin_main={base}')
    S = commit('START', push=honest)
    if mode == 'freeze_fail':                                                      # D-068 3d：凍結期間 MON 推送核對 v3＝FAIL（S 的後代）
        put(C.manifest_check_name(E, 3), mcheck(3, 'FAIL'))
        commit('MON v3 FAIL during freeze')
    if mode == 'freeze_other':                                                     # 凍結期間他人推送無關檔
        (w / 'other.txt').write_text('note\n')
        commit('other agent during freeze')
    claim = c1 if mode == 'fake_start' else S
    report(f'REPORT_{E}.json', claim, '2028-01-31T00:00:00Z', '2028-02-01T00:00:00Z', 1 if mode in ('merge', 'fake_start', 'used_v1') else 2,
           (1,) if not honest else (1, 2))
    commit('REPORT', push=honest)
    if not honest:
        _git(w, 'fetch', '-q', 'origin')
        _git(w, 'merge', '-q', '--no-edit', 'origin/' + ML)
        _git(w, 'push', '-q', 'origin', 'HEAD:' + ML)                           # 一般推送，非 force-push
    if mode == 'force':
        keep = {n: (gov / n).read_bytes() for n in os.listdir(gov)}
        _git(w, 'reset', '-q', '--hard', c2)
        for n, b in keep.items():
            (gov / n).write_bytes(b)
        _git(w, 'add', '-A')
        _git(w, 'commit', '-qm', 'rewritten')
        _git(w, 'push', '-q', '--force', 'origin', 'HEAD:' + ML)
    if mode == 'rerun_posthoc':                                                    # REPORT 推送後才以舊 commit 為基底製造平行 commit
        w2 = d / 'w2'
        _git(d, 'clone', '-q', '--branch', ML, str(R), str(w2))
        _git(w2, 'reset', '-q', '--hard', c2)
        (w2 / 'other.txt').write_text('made after the fact\n')
        _git(w2, 'add', '-A')
        _git(w2, 'commit', '-qm', 'post-hoc parallel')
        res['interrupt'] = _git(w2, 'rev-parse', 'HEAD')
    if par:
        _git(w2, 'pull', '-q', '--no-rebase', '--no-edit', 'origin', ML)
        _git(w2, 'push', '-q', 'origin', 'HEAD:' + ML)
    if rerun:
        _git(w, 'pull', '-q', '--no-rebase', '--no-edit', 'origin', ML)
        v1 = f'REPORT_{E}.json'
        if mode != 'rerun_noauth':
            with open(dec, 'a', encoding='utf-8') as f:
                f.write('| 日期 | 編號 |\n|---|---|\n| 2028-02-03 | D-067 | 平行推送打斷，授權重跑 |\n')
                if mode == 'rerun_after_pass':
                    f.write(f'MON-VERIFY report={v1} sha256={C.sha_file(gov / v1)} report_commit={"0" * 40} mainline={"0" * 40} '
                            f'result=PASS auditor=MON-C date=2028-02-02\n')
                f.write(f'DIRECTOR-RERUN eval_date={E} void={v1} sha256={C.sha_file(gov / v1)} interrupt={res["interrupt"]} '
                        f'reason=PARALLEL-PUSH decision=D-067 date=2028-02-03\n')
            commit('director authorizes rerun')
        g = C.GitRepo(w, remote_url=C.ORIGIN_CONFIGURED)
        out = C.OutDir(gov, official=False)
        rows = C.parse_runlog((gov / C.RUNLOG_NAME).read_text(encoding='utf-8'))
        try:
            res['next'] = C.next_report(g, out, E, rows, dec.read_text(encoding='utf-8'), '2028-02-04')
        except C.Refused as e:
            res['next'] = f'Refused：{e}'
        runlog('2028-02-04T00:00:00Z', E, 'VOID', v1, C.sha_file(gov / v1), '未完成（平行推送）')
        runlog('2028-02-04T00:00:00Z', E, 'START', '-', '-', f'decisions_sha256={"0" * 64} origin_main={_git(w, "rev-parse", "HEAD")}')
        S2 = commit('START v2')
        report(f'REPORT_{E}_v2.json', S2, '2028-02-04T00:00:00Z', '2028-02-05T00:00:00Z', 2, (1, 2), voided=[v1])
        commit('REPORT v2')
    clone = d / 'mon_c_clone'
    _git(d, 'clone', '-q', '--branch', ML, f'file://{R}', str(clone))
    res['verify'] = T2.verify_clone(clone, E, git=C.GitRepo(clone, remote_url=C.ORIGIN_CONFIGURED), gov_rel='gov_addendum',
                                    today='2028-02-06', dec_rel='governance/DECISIONS.md', protect=('governance/', 'forward/'))
    return res


class TestD067(unittest.TestCase):
    """MON-B5 阻擋 1（修法 a～d）與重要 1（平行推送打斷後經授權重跑）的回歸測試（真 git，file://）。"""
    E = '2027-12-31'

    def _ng(self, r):
        return [c['check'][:2] for c in r['checks'] if not c['ok']]

    def test_fake_start_commit_fails(self):
        """d：REPORT 手改 start_commit／origin_main_commit＝c1 → S 由 git 推導（START 列首次出現於與 c2 平行的 commit）→ 3b、3a NG。"""
        r = _l2_scenario('fake_start', self.E)['verify']
        self.assertEqual((r['result'], r['verdict']), ('FAIL', 'FAIL'), r['checks'])
        self.assertIn('3b', self._ng(r))
        self.assertIn('3a', self._ng(r))

    def test_full_table_but_used_v1_fails(self):
        """c、d：版本表照實列出 v1、v2（v2＝FAIL），但 REPORT 標示採用 v1 → 4c NG（其餘 OK）。"""
        r = _l2_scenario('used_v1', self.E)['verify']
        self.assertEqual(r['result'], 'FAIL')
        self.assertEqual(self._ng(r), ['4c'], r['checks'])

    def test_start_parent_mismatch_fails(self):
        """b：START 列的 origin_main 不是 S 的第一個 parent → 3c NG（merge 情境中 START 寫 c1，S^1 也是 c1 → OK；改寫為 c2 → NG）。"""
        r = _l2_scenario('merge', self.E)['verify']
        self.assertTrue([c for c in r['checks'] if c['check'].startswith('3c')][0]['ok'], r['checks'])
        d = tmpdir('d067b')
        R = d / 'R.git'
        _git(d, 'init', '--bare', '-q', str(R))
        w = d / 'w'
        _git(d, 'clone', '-q', str(R), str(w))
        (w / 'gov_addendum').mkdir()
        hdr = '\t'.join(C.RUNLOG_COLS) + '\n'
        (w / 'gov_addendum' / C.RUNLOG_NAME).write_text(hdr, encoding='utf-8')
        _git(w, 'add', '-A')
        _git(w, 'commit', '-qm', 'c1')
        c1 = _git(w, 'rev-parse', 'HEAD')
        (w / 'x.txt').write_text('x')
        _git(w, 'add', '-A')
        _git(w, 'commit', '-qm', 'c2 (local, START 不直接接在主線上)')
        with open(w / 'gov_addendum' / C.RUNLOG_NAME, 'a', encoding='utf-8') as f:
            f.write('\t'.join(['2028-01-31T00:00:00Z', self.E, 'START', '-', '-', f'decisions_sha256={"0" * 64} origin_main={c1}']) + '\n')
        _git(w, 'add', '-A')
        _git(w, 'commit', '-qm', 'START')
        _git(w, 'push', '-q', 'origin', 'HEAD:' + ML)
        g = C.GitRepo(w, remote_url=C.ORIGIN_CONFIGURED)
        out = C.OutDir(w / 'gov_addendum', official=False)
        rl = C.check_runlog(g, out)
        with self.assertRaises(C.Refused) as cm:                                     # 工具端也擋：--real 前即拒跑
            C.require_open_start(g, rl, self.E, '0' * 64, '2028-02-01T00:00:00Z')
        self.assertIn('D-067 b', str(cm.exception))

    def test_parallel_commit_incomplete(self):
        """重要 1：平行 commit 在 REPORT 之後合併 → result FAIL、verdict＝未完成（平行推送）（只有 3a NG）。"""
        r = _l2_scenario('parallel', self.E)['verify']
        self.assertEqual((r['result'], r['verdict']), ('FAIL', T2.PARALLEL_VERDICT), r['checks'])
        self.assertIn('result=INCOMPLETE-PARALLEL', r['row'])

    def test_parallel_then_authorized_rerun_passes(self):
        """重要 1：總監授權列 → next_report 給 v2；VOID＋新 START 後的 REPORT_<D>_v2 覆核 PASS（第 7 項 OK，前版保留並計入重跑次數）。"""
        res = _l2_scenario('rerun', self.E)
        self.assertEqual((res['next']['n'], res['next']['file']), (2, f'REPORT_{self.E}_v2.json'), res['next'])
        r = res['verify']
        self.assertEqual((r['result'], r['verdict']), ('PASS', 'PASS'), r['checks'])
        self.assertTrue(r['row'].startswith(f'MON-VERIFY report=REPORT_{self.E}_v2.json '))
        self.assertTrue([c for c in r['checks'] if c['check'].startswith('7')][0]['ok'])

    def test_parallel_rerun_without_authorization_fails(self):
        """重要 1：沒有授權列 → 工具端 next_report 拒跑（已產出過）；硬做的 v2 覆核第 7 項 NG。"""
        res = _l2_scenario('rerun_noauth', self.E)
        self.assertTrue(str(res['next']).startswith('Refused') and '已產出過' in res['next'], res['next'])
        r = res['verify']
        self.assertEqual(r['result'], 'FAIL')
        self.assertEqual(self._ng(r), ['7 '], r['checks'])

    def test_d068_freeze_mon_fail_fails(self):
        """D-068 3d：S 之後、REPORT 之前 MON 推送核對 v3＝FAIL（S 的後代，非平行）；REPORT 以 v2 接在其上 → 3d NG、verdict＝FAIL（不得授權重跑）。"""
        r = _l2_scenario('freeze_fail', self.E)['verify']
        self.assertEqual((r['result'], r['verdict']), ('FAIL', 'FAIL'), r['checks'])
        self.assertEqual(self._ng(r), ['3d'], r['checks'])

    def test_d068_freeze_other_commit_incomplete(self):
        """D-068 3d：S 與 REPORT 之間夾了他人無關 commit → 3d NG、verdict＝未完成（平行推送）。"""
        r = _l2_scenario('freeze_other', self.E)['verify']
        self.assertEqual((r['result'], r['verdict']), ('FAIL', T2.PARALLEL_VERDICT), r['checks'])
        self.assertEqual(self._ng(r), ['3d'])

    def test_d068_void_after_pass_refused(self):
        """D-068 a：前版已有 MON-VERIFY PASS 列 → 工具 next_report 拒跑；硬做的 v2 覆核第 7 項 NG。"""
        res = _l2_scenario('rerun_after_pass', self.E)
        self.assertIn('PASS 即終局', str(res['next']))
        self.assertEqual(self._ng(res['verify']), ['7 '], res['verify']['checks'])
        self.assertIn('PASS 即終局', [c for c in res['verify']['checks'] if c['check'].startswith('7')][0]['detail'])

    def test_d068_posthoc_parallel_rejected(self):
        """D-068 b：REPORT 推送後才以舊 commit 為基底製造平行 commit 並合併 → 前版看似被打斷，但 interrupt commit 時間晚於前版 REPORT → 第 7 項 NG。"""
        res = _l2_scenario('rerun_posthoc', self.E)
        r = res['verify']
        self.assertEqual(self._ng(r), ['7 '], r['checks'])
        self.assertIn('事後製造', [c for c in r['checks'] if c['check'].startswith('7')][0]['detail'])

    def test_rerun_row_format_strict(self):
        E = self.E
        good = (f'DIRECTOR-RERUN eval_date={E} void=REPORT_{E}.json sha256={"a" * 64} interrupt={"b" * 40} reason=PARALLEL-PUSH '
                f'decision=D-067 date=2028-02-03')
        self.assertEqual(len(C.rerun_authorizations(good, E)), 1)
        self.assertFalse(C.rerun_authorizations(good, E)[(f'REPORT_{E}.json', 'a' * 64)]['decision_listed'])
        self.assertTrue(C.rerun_authorizations('| 2028-02-03 | D-067 | x |\n' + good, E)[(f'REPORT_{E}.json', 'a' * 64)]['decision_listed'])
        with self.assertRaises(C.Refused):                                           # D-068 b：舊格式（無 interrupt）不承認
            C.rerun_authorizations(good.replace(f' interrupt={"b" * 40}', ''), E)
        with self.assertRaises(C.Refused):
            C.rerun_authorizations(good + '\n' + good.replace('PARALLEL-PUSH', 'OTHER'), E)
        self.assertEqual(C.rerun_authorizations(good, '2028-12-31'), {})
        self.assertEqual([C.report_version_of(E, n) for n in (f'REPORT_{E}.json', f'REPORT_{E}_v2.json', f'REPORT_{E}_v1.json',
                                                              f'REPORT_{E}_v02.json', f'REPORT_INCOMPLETE_{E}_x.json')], [1, 2, None, None, None])


class TestD066(unittest.TestCase):
    E = '2027-12-31'

    def _scenario(self, mode):
        return _l2_scenario(mode, self.E)['verify']

    def _ok(self, r, prefix):
        return [c['ok'] for c in r['checks'] if c['check'].startswith(prefix)]

    def test_c_merge_push_hidden_v2_fails(self):
        r = self._scenario('merge')
        self.assertEqual(r['result'], 'FAIL')
        self.assertEqual(self._ok(r, '3a'), [False])                                 # a：START 之後有平行推送（c2）

    def test_c_honest_passes_a_b(self):
        r = self._scenario('honest')
        self.assertEqual((r['result'], r['verdict']), ('PASS', 'PASS'), r['checks'])
        self.assertEqual(self._ok(r, '4 版本表'), [True, True, True], r['checks'])

    def test_c_force_push_fails(self):
        r = self._scenario('force')
        self.assertEqual(r['result'], 'FAIL')
        self.assertEqual(self._ok(r, '3 各 REPORT'), [False])                         # 舊 origin_main_commit 已不是祖先

    def test_b_hidden_version_without_parallel(self):
        """b 單獨：START 時已存在的 v2 未揭露（REPORT 表只有 v1）→ 第 4 項 NG（不以 kmax 截斷）。以 SimGit 模擬。"""
        d = tmpdir('b066')
        gov = d / 'gov_addendum'
        gov.mkdir()
        out = C.OutDir(gov, official=False)
        h = {}
        for k in (1, 2):
            n = C.manifest_check_name(self.E, k)
            (gov / n).write_bytes(f'v{k}\n'.encode())
            h[f'gov_addendum/{n}'] = [(f'sim00{k}', f'v{k}\n'.encode())]
        g = C.SimGit(d, h, ('sim001', 'sim002', 'sim003'), tip='sim003')
        need = [v for v in C.list_versions(g, out, 'mcheck', self.E) if g.is_ancestor(v['commit'], 'sim003')]
        self.assertEqual([v['k'] for v in need], [1, 2])
        self.assertEqual([v['k'] for v in C.list_versions(g, out, 'mcheck', self.E) if g.is_ancestor(v['commit'], 'sim001')], [1])

    def test_l1_cwd_repo_insteadof_ignored(self):
        """第一層 1：cwd 落在自建 repo（設 insteadOf 把 REMOTE_URL 改到假遠端）時，ls-remote 不得讀到該設定。不連外網（代理指 127.0.0.1:9）。"""
        d = tmpdir('l1')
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
        cwd, env = os.getcwd(), {k: os.environ.get(k) for k in ('HTTPS_PROXY', 'https_proxy')}
        os.environ['HTTPS_PROXY'] = os.environ['https_proxy'] = 'http://127.0.0.1:9'
        try:
            os.chdir(evil)
            got = C.default_ls_remote('/usr/bin/git', C.REMOTE_URL, 'refs/heads/' + C.MAINLINE_BRANCH, timeout=20)
            ok_local = C.default_ls_remote('/usr/bin/git', f'file://{fake}', 'refs/heads/' + C.MAINLINE_BRANCH, timeout=20)
        finally:
            os.chdir(cwd)
            for k, v in env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        self.assertNotEqual(got, forged)
        self.assertIsNone(got)                                                        # 真遠端連不到（代理指 127.0.0.1:9）→ None＝拒跑
        self.assertEqual(ok_local, forged)                                            # 正常 URL 照常可查

    def test_l1_http_config_refused_and_url_normalized(self):
        d = tmpdir('l1b')
        r = d / 'r'
        _git(d, 'init', '-q', str(r))
        _git(r, 'config', 'remote.origin.url', C.REMOTE_URL + '.git')                 # 重要 2：結尾 .git 視為相同
        g = lambda: C.GitRepo(r, remote_url=C.REMOTE_URL, ls_remote=lambda url, ref: 'f' * 40)   # noqa: E731
        self.assertEqual(g().verify_remote_mainline(), 'f' * 40)
        self.assertEqual(C.norm_url(C.REMOTE_URL + '.git/'), C.REMOTE_URL)
        for key, val in (('http.sslVerify', 'false'), ('http.curloptResolve', 'github.com:443:127.0.0.1'), ('http.proxy', 'http://x'),
                         ('http.https://github.com/.sslCAInfo', '/x'), ('core.gitProxy', 'evil')):
            _git(r, 'config', key, val)
            with self.assertRaises(C.Refused) as cm:
                g().verify_remote_mainline()
            self.assertIn('http.*', str(cm.exception))
            _git(r, 'config', '--unset', key)
        _git(r, 'config', 'remote.origin.url', C.REMOTE_URL + '-other')
        with self.assertRaises(C.Refused):
            g().verify_remote_mainline()

    def test_i3_no_duplicate_rel(self):
        src = (HERE / 'govadd_common.py').read_text(encoding='utf-8')
        cls = src[src.index('class GitRepo:'):src.index('class SimGit:')]
        self.assertEqual(cls.count('    def rel(self, p):'), 1)


class TestD062Chain(unittest.TestCase):
    """D-062 B1／B2 串接：2027（中期）→ 2028（收件檔誤植、核對 FAIL 後補件）→ 2029（M4 已定案，Q10 SPA 競爭欄；中途改帳本被擋後重跑）。
    每一步都走實際路徑：T1.run_real（forward 載入層以合成替身代入，其餘照實）→ T4.run_official → MON 收件／核對檔 → T2.run_real；
    git 以 SimRepo 的多版本歷史模擬（FREEZE_GOVADD.txt 逐年追加）。路徑常數暫時指到暫存區；合成資料日期全部 ≤ 2026-11-30。"""

    START, ENDS = '2024-12-31', {'2027-12-31': '2025-12-31', '2028-12-31': '2026-06-30', '2029-12-31': '2026-11-30'}

    @classmethod
    def setUpClass(cls):
        S = stack()
        cls.S = S
        cls.d = tmpdir('chain3')
        cls.gov = cls.d / 'gov_addendum'
        cls.gov.mkdir()
        cls.fwd = cls.d / 'fwd'
        cls.fwd.mkdir()
        (cls.d / 'governance').mkdir()
        cls.dec = cls.d / 'governance' / 'DECISIONS.md'
        cls.repo = SimRepo(cls.d)
        B = S['B']
        cls.e50, cls.td, _ = T4._synthetic_files(B, cls.d / 'src')
        m = T4.manifest_dict('2029-12-31', cls.e50, cls.td, ())
        mp = cls.d / 'src' / 'probe.json'
        mp.write_text(json.dumps(m), encoding='utf-8')
        IDXe, _, _, _ = B.load_calendar_and_e50(ext=str(mp))
        MX = S['FE0'].MX
        MX.END = MX.SL.END = pd.Timestamp('2026-10-22')
        D0 = S['FE0'].L.make_synth(seed=5)
        D0 = S['F'].truncate_synth(D0, pd.Timestamp('2024-09-30'))
        n = len(D0['IDX'])
        D0['IDX'] = pd.DatetimeIndex(IDXe[IDXe <= pd.Timestamp('2026-11-30')][-n:])   # 合成引擎改用 benchlib 市場日曆（標籤）
        cls.D0 = D0
        cal = bench_cal()
        idx = cal[(cal >= '2007-12-31') & (cal <= '2026-10-22')]
        rng = np.random.default_rng(9)
        cls.navh = cls.d / 'src' / 'nav_hist_synthetic.csv'
        pd.DataFrame({'date': idx, 'M3': 1e7 * np.cumprod(1 + rng.normal(0.0003, 0.008, len(idx))),
                      'M4': 1e7 * np.cumprod(1 + rng.normal(0.0003, 0.012, len(idx)))}).to_csv(cls.navh, index=False)
        L = C.BENCHLIB_LOCK
        cls.dec.write_text('# DECISIONS（合成）\n| 日期 | 編號 |\n|---|---|\n' + 'T5-AUDIT ' + ' '.join(f'{f}={L[f]}' for f in C.T5_FILES)
                           + ' result=PASS auditor=MON-T5 date=2026-12-01\n', encoding='utf-8')
        cls.repo.commit([cls.dec])
        cls.log = {}
        cls.saved = dict(GOVADD=C.GOVADD, FWD=C.FWD, DECISIONS_PATH=C.DECISIONS_PATH, NAV_HIST=C.NAV_HIST, TRAIN_END=C.TRAIN_END, SPA_B=C.SPA_B)
        cls.saved_stack = T1.load_forward_stack
        C.GOVADD, C.FWD, C.DECISIONS_PATH, C.NAV_HIST = cls.gov, cls.fwd, cls.dec, cls.navh
        C.TRAIN_END = {'TRAIN': '2016-12-30', 'PRE': cls.START}           # 測試接縫：正式值 PRE＝2026-10-22，合成窗無法在 2026-11-30 前湊足資料
        C.SPA_B = 200
        (cls.gov / 'CODE_GOVADD.sha256').write_text('\n'.join(f'{C.sha_file(p)}  {p.name}' for p in C.tool_files()) + '\n', encoding='utf-8')
        cls.repo.commit([cls.gov / 'CODE_GOVADD.sha256'])
        cwd = os.getcwd()
        try:
            cls._run_chain()
        finally:
            os.chdir(cwd)
            for k, v in cls.saved.items():
                setattr(C, k, v)
            T1.load_forward_stack = cls.saved_stack

    # ---------------- 合成 forward 載入層（只替換 real_gate／load；其餘 T1 路徑照實）
    @classmethod
    def _fake_stack(cls, end):
        S, D0 = cls.S, cls.D0
        MX = S['FE0'].MX
        e50 = str(cls.e50)

        class FakeF:
            Refused = type('Refused', (Exception,), {})
            DataError = type('DataError', (Exception,), {})
            RELEASES_USED = []

            def set_operator(self, a):
                pass

            def make_anchor(self, *a, **k):
                return None

            def load_hist_ref(self):
                return {}

            def load_calendar(self, x):
                return None

            def trading_lag(self, cal, tE, run_utc):
                return 5

        class FakeLD:
            def real_gate(self, *a):
                return dict(set_id='SYN-1', manifest_sha256='0' * 64, panel_cache='pc', e50=e50), dict(json_file='acc.json'), {}, {}

            def load(self, pc, e50_, end=None):
                D = S['F'].truncate_synth(D0, pd.Timestamp(end))
                MX.END = MX.SL.END = pd.Timestamp(end)
                return D, dict(manifest=dict(manifest_sha256='0' * 64))

            def verify_loaded_set(self, meta, row):
                pass

            def verify_hist(self, *a):
                pass
        return lambda: (FakeF(), FakeLD(), S['FE0'])

    @classmethod
    def _fwd_json(cls, E, locked=()):
        S = cls.S
        end = cls.ENDS[E]
        D = S['F'].truncate_synth(cls.D0, pd.Timestamp(end))
        S['FE0'].MX.END = S['FE0'].MX.SL.END = pd.Timestamp(end)
        J, _ = T1.synthetic_json(S['FE0'], D, cls.START, end, E, interim=(E == C.INTERIM_DATE))
        J['mode'] = 'real'
        for c in locked:
            J['cells'][c] = dict(locked=True, note='已定案（合成）')
            J['final'][c] = dict(status='settled', verdict='合成定案', settled_on='2028-12-31')
        p = cls.fwd / f'forward_eval_v7_{E}.json'
        p.write_text(json.dumps(J, ensure_ascii=False), encoding='utf-8')
        cls.repo.commit([p])
        return J

    @classmethod
    def _t1(cls, E, locked=()):
        cls._fwd_json(E, locked)
        T1.load_forward_stack = cls._fake_stack(cls.ENDS[E])
        rc = T1.run_real(E, git=cls.repo.git(), now_utc=f'{int(E[:4]) + 1}-01-05T00:00:00Z')
        cls.repo.commit_dir(cls.gov)
        return rc, json.loads((cls.gov / T1.record_name(E)).read_text(encoding='utf-8'))

    @classmethod
    def _t4(cls, E, rev):
        rc = T4.run_official(E, rev, True, str(cls.td), (), git=cls.repo.git())
        cls.repo.commit_dir(cls.gov)
        return rc

    @classmethod
    def _mcheck(cls, E, k, mk, result='PASS'):
        mf = C.manifest_version_name(E, mk)
        txt = (f'check\t{C.MCHECK_TAG}\t{E}\nmanifest_file\t{mf}\nmanifest_sha256\t{C.sha_file(cls.gov / mf)}\nresult\t{result}\n'
               f'mon\tMON-B\nutc\t{int(E[:4]) + 1}-01-10T00:00:00Z\n')
        (cls.gov / C.manifest_check_name(E, k)).write_text(txt, encoding='utf-8')
        cls.repo.commit_dir(cls.gov)
        cls._approve(C.manifest_check_name(E, k), 'MON-B', f'{int(E[:4]) + 1}-01-10')

    @classmethod
    def _approve(cls, name, mon, date):
        """D-063 次要：MON 在 DECISIONS 留核可列（合成）。"""
        with open(cls.dec, 'a', encoding='utf-8') as f:
            f.write(f'MON-APPROVE file={name} sha256={C.sha_file(cls.gov / name)} result=PASS auditor={mon} date={date}\n')
        cls.repo.commit([cls.dec])

    @classmethod
    def _receipt(cls, E, k, rec, typo=False):
        recb = (cls.gov / T1.record_name(E)).read_bytes()
        txt = _receipt_text(E, rec, recb if not typo else b'typo', utc=f'{int(E[:4]) + 1}-01-08T00:00:00Z')
        (cls.gov / C.receipt_name(E, k)).write_text(txt, encoding='utf-8')
        cls.repo.commit_dir(cls.gov)
        cls._approve(C.receipt_name(E, k), 'MON-C', f'{int(E[:4]) + 1}-01-08')

    @classmethod
    def _start(cls, E, utc):
        T2.start_real(E, git=cls.repo.git(), now_utc=utc)
        cls.repo.commit([cls.gov / C.RUNLOG_NAME])

    @classmethod
    def _t2(cls, E, utc, skip=(), start=True):
        try:
            if start:
                cls._start(E, utc)
            rc = T2.run_real(E, git=cls.repo.git(), now_utc=utc)
        except C.Refused as e:
            rc = f'refused: {e}'
        cls.repo.commit([p for p in sorted(cls.gov.rglob('*')) if p.is_file() and p not in skip])
        return rc

    @classmethod
    def _t2_after_push(cls, E, utc):
        x = cls.d / 'governance' / 'NOTE.txt'
        x.write_text(utc, encoding='utf-8')
        cls.repo.commit([x])
        return cls._t2(E, utc, start=False)

    @classmethod
    def _run_chain(cls):
        L = cls.log
        # ---- 2027（中期；兩格）
        E = '2027-12-31'
        L['t1_27'], rec = cls._t1(E)
        L['t4_27'] = cls._t4(E, 1)
        cls._mcheck(E, 1, 1)
        L['t2_27_no_receipt'] = cls._t2(E, '2028-01-09T00:00:00Z')          # 收件檔尚未交 → 拒跑（留 REFUSED 紀錄）
        cls._receipt(E, 1, rec)
        v2 = cls.gov / C.manifest_check_name(E, 2)                           # D-063 重要 1：MON 已寫好 v2 但尚未推送 → 拒跑
        v2.write_bytes((cls.gov / C.manifest_check_name(E, 1)).read_bytes())
        L['t2_27_unpushed_v2'] = cls._t2(E, '2028-01-11T00:00:00Z', skip=(v2,))
        v2.unlink()                                                         # 從未進過 git → 可移除
        L['t2_27'] = cls._t2(E, '2028-01-12T00:00:00Z')
        # ---- 2028（FREEZE 追加後第二版；收件檔誤植 → v2；核對 FAIL → 清單 v2＋核對 v2）
        E = '2028-12-31'
        L['t1_28'], rec = cls._t1(E)
        L['t4_28'] = cls._t4(E, 1)
        cls._mcheck(E, 1, 1, result='FAIL')
        cls._receipt(E, 1, rec, typo=True)
        L['t2_28_typo'] = cls._t2(E, '2029-01-12T00:00:00Z')
        cls._receipt(E, 2, rec)
        L['t2_28_fail'] = cls._t2(E, '2029-01-13T00:00:00Z')
        L['t4_28_v2'] = cls._t4(E, 2)
        cls._mcheck(E, 2, 2)
        L['t2_28'] = cls._t2(E, '2029-01-14T00:00:00Z')
        # ---- 2029（M4 已定案 → SPA 競爭欄；中途改帳本 → 拒跑；重跑通過）
        E = '2029-12-31'
        L['t1_29'], rec = cls._t1(E, locked=('M4',))
        L['rec_29'] = rec
        L['t4_29'] = cls._t4(E, 1)
        cls._mcheck(E, 1, 1)
        cls._receipt(E, 1, rec)
        L['t2_29_nostart'] = cls._t2(E, '2030-01-11T00:00:00Z', start=False)    # D-065：沒有 START → 拒跑（結果列不接在 START 後）
        cls._start(E, '2030-01-11T00:01:00Z')                                    # START 後被丟棄（從未計算）
        cls._start(E, '2030-01-11T00:02:00Z')
        L['t2_29_stale'] = cls._t2_after_push(E, '2030-01-11T00:03:00Z')         # START 後主線又有推送 → 拒跑
        tracker = cls.fwd / 'forward_tracker.csv'
        tracker.write_text('a\n', encoding='utf-8')
        orig = T2.compute

        def compute_then_tamper(ctx):
            res = orig(ctx)
            tracker.write_text('a\nb\n', encoding='utf-8')
            return res
        T2.compute = compute_then_tamper
        try:
            L['t2_29_tamper'] = cls._t2(E, '2030-01-12T00:00:00Z')
        finally:
            T2.compute = orig
        L['t2_29'] = cls._t2(E, '2030-01-13T00:00:00Z')
        # ---- D-067 重要 1：2029 的 REPORT 推送後被平行 commit 打斷（SimGit 以 parallel 模擬）→ 未授權不得重跑；總監授權後以新 START 重跑 v2
        s1 = json.loads((cls.gov / f'REPORT_{E}.json').read_text(encoding='utf-8'))['inputs']['start_d065']['start_commit']
        x = 'ab' * 20                                                                # 合成的平行 commit（時間早於前版 REPORT）
        cls.repo.parallel, cls.repo.times = {s1: [x]}, {x: 1}
        L['verify_29_v1'] = T2.verify_clone(cls.d, E, git=cls.repo.git(), gov_rel='gov_addendum', today='2030-01-19',
                                            dec_rel='governance/DECISIONS.md', protect=())
        L['t2_29_rerun_noauth'] = cls._t2(E, '2030-01-20T00:00:00Z')
        with open(cls.dec, 'a', encoding='utf-8') as f:
            f.write(f'| 2030-01-20 | D-067 | 平行推送打斷，授權重跑 |\nDIRECTOR-RERUN eval_date={E} void=REPORT_{E}.json '
                    f'sha256={C.sha_file(cls.gov / f"REPORT_{E}.json")} interrupt={x} reason=PARALLEL-PUSH decision=D-067 date=2030-01-20\n')
        cls.repo.commit([cls.dec])
        L['t2_29_rerun'] = cls._t2(E, '2030-01-21T00:00:00Z')

    def _report(self, E):
        return json.loads((self.gov / f'REPORT_{E}.json').read_text(encoding='utf-8'))

    def test_2027(self):
        L = self.log
        self.assertEqual((L['t1_27'], L['t4_27']), (0, 0))
        self.assertIn('FREEZE_RECEIPT_2027-12-31_v<k>', L['t2_27_no_receipt'])
        self.assertIn('重要 1', L['t2_27_unpushed_v2'])
        self.assertEqual(L['t2_27'], 0)
        rep = self._report('2027-12-31')
        self.assertEqual({row[k] for row in rep['summary'] for k in T2.GOV_COLS}, {C.ST_INTERIM})
        self.assertEqual(rep['inputs']['freeze_append_only_b1']['n_versions'], 1)
        self.assertEqual(rep['inputs']['prior_runs_8_4']['n_prior_runs'], 2)
        self.assertEqual(len(rep['inputs']['prior_runs_8_4']['refused']), 2)
        self.assertTrue(rep['inputs']['t5_audit_q17']['audited'])
        self.assertEqual([g['stage'] for g in rep['inputs']['guard_0_2_1']], ['執行前', '計算後'])
        self.assertIn('hist_s6r_D020', rep)
        self.assertEqual(rep['hist_s6r_D020']['source_sha256'], C.sha_file(self.navh))
        inp = rep['inputs']                                                         # D-063
        self.assertEqual(inp['git_d063']['origin_main_commit'], inp['start_d065']['start_commit'])   # D-066：主線＝START commit
        self.assertEqual(inp['runlog_d063']['n_rows'], 5)                           # 之前兩次（START＋拒跑）與本次 START 已記在 RUNLOG 並 commit
        self.assertEqual(inp['start_d065']['effective_date'], '2028-01-12')
        self.assertTrue(inp['mon_approval_d063']['receipt'].startswith('MON-APPROVE file=FREEZE_RECEIPT_2027-12-31_v1.txt'))
        self.assertTrue(inp['mon_approval_d063']['manifest_check'].startswith('MON-APPROVE file=MANIFEST_CHECK_2027-12-31_v1.txt'))

    def test_verify_clone(self):
        """D-065 修法 2：MON-C 覆核（此處以 SimGit 代替全新 clone）：三年 REPORT 全部 PASS（2029 為授權重跑後的 v2）；
        混入一份早於 REPORT 的拒跑紀錄 → 重跑次數不符 FAIL。"""
        for E, name in (('2027-12-31', 'REPORT_2027-12-31.json'), ('2028-12-31', 'REPORT_2028-12-31.json'),
                        ('2029-12-31', 'REPORT_2029-12-31_v2.json')):
            r = T2.verify_clone(self.d, E, git=self.repo.git(), gov_rel='gov_addendum', today='2030-02-01', dec_rel='governance/DECISIONS.md')
            self.assertEqual(r['result'], 'PASS', r['checks'])
            self.assertEqual(len(r['checks']), 14)
            self.assertTrue(r['row'].startswith(f'MON-VERIFY report={name} sha256='))
        x = self.gov / 'REFUSED_T2_2028-12-31_20290101T000000Z.json'
        x.write_text('{}', encoding='utf-8')
        try:
            r = T2.verify_clone(self.d, '2028-12-31', git=self.repo.git(), gov_rel='gov_addendum')
        finally:
            x.unlink()
        self.assertEqual(r['result'], 'FAIL')
        self.assertFalse([c for c in r['checks'] if c['check'] == '5 重跑次數'][0]['ok'])

    def test_runlog(self):
        """D-063 重要 2：每次 T2 執行都附加一列（含拒跑、未完成），只追加且每版都已 commit。"""
        rows = C.parse_runlog((self.gov / C.RUNLOG_NAME).read_text(encoding='utf-8'))
        S_, R_ = 'START', 'REFUSED'
        self.assertEqual([(r['eval_date'][:4], r['outcome']) for r in rows],
                         [('2027', x) for x in (S_, R_, S_, R_, S_, 'REPORT')] + [('2028', x) for x in (S_, 'INCOMPLETE', S_, 'INCOMPLETE', S_, 'REPORT')]
                         + [('2029', x) for x in (R_, S_, S_, R_, S_, R_, S_, 'REPORT', 'VOID', S_, 'REPORT')])
        for r in rows:
            if r['outcome'] == 'START':
                self.assertRegex(r['detail'], C.START_DETAIL)
                continue                                                            # VOID 列的 file＝被作廢的前版 REPORT（仍保留）
            self.assertTrue((self.gov / r['file']).is_file())
            self.assertEqual(C.sha_file(self.gov / r['file']), r['sha256'])
        hist = self.repo.hist[f'gov_addendum/{C.RUNLOG_NAME}']
        self.assertEqual(len(hist), 22)
        self.assertTrue(all(b1.startswith(b0) for (_, b1), (_, b0) in zip(hist, hist[1:])))

    def test_2028_reissue(self):
        L = self.log
        self.assertEqual(L['t1_28'], 0)
        self.assertEqual((L['t2_28_typo'], L['t2_28_fail'], L['t2_28']), (3, 3, 0))
        rep = self._report('2028-12-31')
        inp = rep['inputs']
        self.assertEqual(inp['freeze_append_only_b1']['n_versions'], 2)            # B1：只追加後的第二版仍可通過
        self.assertEqual(inp['freeze_receipt_q4']['k'], 2)
        self.assertEqual([v['k'] for v in inp['freeze_receipt_q4']['versions']], [1, 2])
        self.assertEqual((inp['manifest_check_q5']['k'], inp['manifest_check_q5']['manifest_k']), (2, 2))
        self.assertEqual([v['k'] for v in inp['manifest_check_q5']['manifest_versions']], [1, 2])
        self.assertEqual(inp['prior_runs_8_4']['n_prior_runs'], 2)
        self.assertEqual(len(inp['prior_runs_8_4']['incomplete']), 2)
        names = sorted(os.listdir(self.gov))
        for n in ('FREEZE_RECEIPT_2028-12-31_v1.txt', 'MANIFEST_CHECK_2028-12-31_v1.txt', 'MANIFEST_MIX05GOVADD_2028-12-31_v1.json'):
            self.assertIn(n, names)                                                 # 舊版全部保留
        inc = [json.loads((self.gov / n).read_text(encoding='utf-8')) for n in inp['prior_runs_8_4']['incomplete']]
        self.assertEqual(sorted(x['status'] for x in inc), sorted([C.ST_INC_SERIES, C.ST_INC_INPUT]))
        self.assertEqual({row['cell'] for row in rep['summary']}, {'M3', 'M4'})

    def test_2029_parallel_rerun(self):
        """D-067 重要 1：被平行推送打斷 → 覆核判「未完成（平行推送）」；未授權 → 拒跑；總監授權後新 START 重跑寫 v2，前版保留並揭露、計入重跑次數。"""
        L, E = self.log, '2029-12-31'
        v1 = L['verify_29_v1']
        self.assertEqual((v1['result'], v1['verdict']), ('FAIL', T2.PARALLEL_VERDICT), v1['checks'])
        self.assertIn('result=INCOMPLETE-PARALLEL', v1['row'])
        self.assertIn('DIRECTOR-RERUN', L['t2_29_rerun_noauth'])
        self.assertEqual(L['t2_29_rerun'], 0)
        rep2 = json.loads((self.gov / f'REPORT_{E}_v2.json').read_text(encoding='utf-8'))
        inp = rep2['inputs']
        self.assertEqual((inp['report_version_d067']['n'], [v['file'] for v in inp['report_version_d067']['voided']]), (2, [f'REPORT_{E}.json']))
        pr = inp['prior_runs_8_4']
        self.assertEqual((pr['voided_reports'], pr['n_prior_runs']), ([f'REPORT_{E}.json'], 5))
        self.assertTrue((self.gov / f'REPORT_{E}.json').is_file())                  # 前版保留
        self.assertTrue(any(k.startswith('judge_') and k.endswith(f'{E}_v2.json') for k in rep2['files']), sorted(rep2['files']))
        rows = C.parse_runlog((self.gov / C.RUNLOG_NAME).read_text(encoding='utf-8'))
        self.assertEqual([r['outcome'] for r in rows[-3:]], ['VOID', 'START', 'REPORT'])
        self.assertEqual(rows[-3]['file'], f'REPORT_{E}.json')

    def test_2029_locked_and_guard(self):
        L = self.log
        self.assertEqual(L['t1_29'], 0)
        self.assertEqual(sorted(L['rec_29']['spa_only']), ['M4'])
        self.assertIsInstance(L['t2_29_tamper'], str)
        self.assertIn('0.2(1)', L['t2_29_tamper'])
        self.assertIn('START', L['t2_29_nostart'])
        self.assertIn('主線已有其他推送', L['t2_29_stale'])
        self.assertEqual(L['t2_29'], 0)
        rep = self._report('2029-12-31')
        self.assertEqual(rep['inputs']['freeze_append_only_b1']['n_versions'], 3)
        self.assertEqual([row['cell'] for row in rep['summary']], ['M3'])
        self.assertEqual(sorted(rep['spa_competitors_q10']), ['M4'])
        pr = rep['inputs']['prior_runs_8_4']
        self.assertEqual((pr['n_prior_runs'], len(pr['refused']), pr['discarded_starts']),
                         (4, 3, ['(RUNLOG START 2030-01-11T00:01:00Z 無結果)']))             # D-065 重要 1 c：被丟棄的 START 計入並揭露
        self.assertTrue(all('M4' in row['spa']['family'] for row in rep['descriptive_p_5_1_e']))
        rows = C.parse_freeze((self.gov / C.FREEZE_NAME).read_text(encoding='utf-8'))
        self.assertEqual([(r['eval_date'], r['cell']) for r in rows],
                         [('2027-12-31', 'M3'), ('2027-12-31', 'M4'), ('2028-12-31', 'M3'), ('2028-12-31', 'M4'), ('2029-12-31', 'M3')])
        hist = self.repo.hist[f'gov_addendum/{C.FREEZE_NAME}']
        self.assertEqual(len(hist), 3)
        self.assertTrue(all(b1.startswith(b0) for (_, b1), (_, b0) in zip(hist, hist[1:])))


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
