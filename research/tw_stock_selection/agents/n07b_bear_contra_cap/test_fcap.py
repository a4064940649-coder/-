#!/usr/bin/env python3
"""N07b F-CAP 單元測試（不讀任何真實資料、不算任何報酬）。用法：python3 -I -B test_fcap.py"""
import sys, json, unittest, datetime as dt
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fcaplib as F      # noqa: E402
import fcap as X         # noqa: E402


def arr(*v):
    return np.array(v, float)


class TestFill(unittest.TestCase):
    def base(self, **kw):
        d = dict(C_e=arr(60, 120, 40, 30, 250), LIM_e=arr(66, 132, 44, 33, 275), AMT_e=arr(1e9, 1e9, 1e9, 1e9, 1e9),
                 HAS_e=np.ones(5, bool), cand=np.arange(5), tgt_total=500_000.0)
        d.update(kw); return d

    def test_lots_floor(self):
        b = F.fill_basket(**self.base())                     # 每檔 10 萬：1 張、0 張、2 張、3 張、0 張
        self.assertAlmostEqual(b['bought'], 60_000 + 0 + 80_000 + 90_000 + 0)
        self.assertEqual(b['n_bought'], 3)
        self.assertAlmostEqual(b['ratio'], 230_000 / 500_000)
        self.assertAlmostEqual(b['bought'] + b['loss_lots'] + b['loss_limit_or_notrade'] + b['loss_cap'], 500_000, places=6)

    def test_limit_up_and_notrade_count_as_zero(self):
        C = arr(60, 120, 40, 30, 250); L = C * 1.1; L[0] = 60.0     # 第 0 檔收盤＝漲停
        H = np.ones(5, bool); H[2] = False                          # 第 2 檔無成交
        b = F.fill_basket(**self.base(LIM_e=L, HAS_e=H))
        self.assertAlmostEqual(b['loss_limit_or_notrade'], 200_000)
        self.assertEqual(b['n_tradable'], 3)
        self.assertAlmostEqual(b['ratio'], 90_000 / 500_000)
        self.assertAlmostEqual(b['ratio_ex_untradable'], 90_000 / 300_000)   # 報告用口徑：分母只含可成交的檔

    def test_cap_5pct_and_strict(self):
        A = arr(1e9, 1e9, 1e6, 1e9, 1e9)                           # 第 2 檔成交值 100 萬：5% 上限 5 萬→1 張（4 萬）
        b = F.fill_basket(**self.base(AMT_e=A))
        self.assertAlmostEqual(b['loss_cap'], 40_000)
        bs = F.fill_basket(**self.base(AMT_e=A), strict=True)     # 嚴格：成交值 < 1,000 萬記 0
        self.assertAlmostEqual(bs['bought'], 60_000 + 90_000)
        self.assertAlmostEqual(bs['bought'] + bs['loss_lots'] + bs['loss_limit_or_notrade'] + bs['loss_cap'], 500_000, places=6)
        A2 = arr(5e8, 1e9, 1e9, 1e9, 1e9)                          # 嚴格 1% 上限：500 萬 → 1 張（6 萬）仍可
        self.assertAlmostEqual(F.fill_basket(**self.base(AMT_e=A2), strict=True)['bought'], 60_000 + 80_000 + 90_000)

    def test_nan_amt(self):
        A = arr(np.nan, 1e9, 1e9, 1e9, 1e9)
        b = F.fill_basket(**self.base(AMT_e=A))
        self.assertAlmostEqual(b['bought'], 80_000 + 90_000)

    def test_zero_target(self):
        b = F.fill_basket(**self.base(tgt_total=0.0))
        self.assertEqual(b['ratio'], 0.0)

    def test_n_bought_only_counts_list(self):
        b = F.fill_basket(**self.base(cand=np.arange(5)))
        self.assertLessEqual(b['n_bought'], F.K)


class TestPick(unittest.TestCase):
    def test_lowest_and_ties(self):
        s = arr(0.1, -0.5, -0.5, 0.3, -0.2, -0.9, 0.0)
        ok = np.ones(7, bool); ok[5] = False
        order = np.arange(7)
        self.assertEqual(list(F.pick(s, ok, order, 3)), [1, 2, 4])

    def test_eligible(self):
        ok = F.eligible(np.array([1, 1, 1, 0], bool), arr(4e7, 2e7, 4e7, 4e7), np.array([300, 300, 100, 300]), arr(1, 1, 1, 1), arr(1, 1, 1, 1), arr(1, 1, 1, np.nan))
        self.assertEqual(list(ok), [True, False, False, False])

    def test_scores(self):
        s = F.scores(arr(1.1), arr(1.0), arr(2.0))
        self.assertAlmostEqual(s['CT12_HALF'][0], -0.5); self.assertAlmostEqual(s['CT1_HALF'][0], 0.1)


class TestDays(unittest.TestCase):
    def test_exec_and_segments(self):
        ON = np.ones(60, bool); ON[10:30] = False; ON[40:50] = False
        me = np.zeros(60, bool); me[[14, 24, 34, 44]] = True
        EX = F.exec_days(ON, me, 5, 55)
        self.assertEqual(EX, [10, 15, 25, 40, 45])
        seg = F.off_segment_ids(ON, EX)
        self.assertEqual([seg[e] for e in EX], [0, 0, 0, 1, 1])

    def test_segment_started_before_window(self):
        ON = np.ones(60, bool); ON[0:20] = False
        me = np.zeros(60, bool); me[[9, 14]] = True
        EX = F.exec_days(ON, me, 5, 55)
        self.assertEqual(EX, [10, 15]); self.assertEqual(set(F.off_segment_ids(ON, EX).values()), {0})


class TestCstar(unittest.TestCase):
    def med(self, passing):
        return {(c, s, x): (0.7 if c in passing else 0.5) for c in F.GRID for s in F.SHIFTS for x in F.CELLS}

    def test_monotone(self):
        self.assertEqual(F.cstar(self.med({c for c in F.GRID if c >= 1_300_000})), 1_300_000)

    def test_isolated_point_skipped(self):
        p = {1_000_000} | {c for c in F.GRID if c >= 1_800_000}
        self.assertEqual(F.cstar(self.med(p)), 1_800_000)

    def test_gap_inside_span(self):
        p = {c for c in F.GRID if c >= 1_200_000} - {1_400_000}
        self.assertEqual(F.cstar(self.med(p)), 1_500_000)

    def test_upper_boundary(self):
        self.assertEqual(F.cstar(self.med({4_700_000, 4_800_000, 4_900_000, 5_000_000})), 4_700_000)
        self.assertIsNone(F.cstar(self.med({4_800_000, 4_900_000, 5_000_000})))

    def test_one_shift_one_cell_fail(self):
        m = self.med({c for c in F.GRID if c >= 1_000_000})
        m[(1_200_000, 3, 'CT1_HALF')] = 0.59
        self.assertEqual(F.cstar(m), 1_300_000)
        self.assertEqual(F.cstar(m, cells=('CT12_HALF',)), 1_000_000)

    def test_none_is_fail(self):
        m = self.med(set(F.GRID)); m[(500_000, 0, 'CT12_HALF')] = None
        self.assertEqual(F.cstar(m), 600_000)

    def test_gate_inclusive(self):
        m = {(c, s, x): 0.60 for c in F.GRID for s in F.SHIFTS for x in F.CELLS}
        self.assertEqual(F.cstar(m), 500_000)

    def test_grid(self):
        self.assertEqual(len(F.GRID), 46); self.assertEqual(F.GRID[0], 500_000); self.assertEqual(F.GRID[-1], 5_000_000)


class TestGuards(unittest.TestCase):
    def test_k8(self):
        bad = 'open("agents/' + 'n04_regime_base' + '/results.json")'
        self.assertEqual(F.k8_scan({'a': bad, 'b': 'agents/long_timing/results.json'}), ['a'])
        texts = {n: (HERE / n).read_text(encoding='utf-8') for n in X.CODE_FILES}
        self.assertEqual(F.k8_scan(texts), [])

    def test_ledger_tail_strict(self):
        rows = [dict(序='275', 累計N='9', 對帳備註='無箭頭也可（序 276 之前不核）'),
                dict(序='276', 累計N='10', 對帳備註='N_upper：1,000→1,002（x）'),
                dict(序='277', 累計N='6,547', 對帳備註='N +2；N_upper：1,002→12,401（2 格）；另 N_upper：5→6')]
        self.assertEqual(F.ledger_tail(rows), (277, 6547, 12401))           # 每列取第一個箭頭
        with self.assertRaises(ValueError):                                  # 讀不到箭頭 → 拒跑（不得默默退回前一列）
            F.ledger_tail(rows + [dict(序='278', 累計N='6547', 對帳備註='無')])
        with self.assertRaises(ValueError):                                  # 不相接 → 拒跑
            F.ledger_tail(rows + [dict(序='278', 累計N='6547', 對帳備註='N_upper：12,400→12,402')])

    def test_ledger_real_file_reads(self):
        import csv
        rows = list(csv.DictReader(open(X.LEDGER, encoding='utf-8')))
        seq, n, nu = F.ledger_tail(rows)                                     # 現行帳本須可用嚴格讀法讀出
        self.assertGreater(nu, n)

    def test_leaks(self):
        self.assertEqual(F.leaks_codes('{"a": 2330, "b": 0.23301}', ['2330', '2317']), ['2330'])
        self.assertEqual(F.leaks_codes('{"1500000萬": 0.5}', ['1500']), [])

    def test_leaks_in_obj(self):
        codes = ['2015', '2330', '3125']
        ok = dict(meta=dict(before='2015-01-01 以前未排除', path='raw/tsd_extra/2015/x', h='3125abcdef0123456789'), result=dict(r=0.3125, k={'100萬|+0': 1}))
        self.assertEqual(F.leaks_in_obj(ok, codes), [])                     # 小數、日期、雜湊、路徑不誤判
        self.assertEqual(F.leaks_in_obj(dict(a=['名單 2330']), codes), ['2330'])
        self.assertEqual(F.leaks_in_obj({'2330': 1}, codes), ['2330'])

    def test_fixed_texts_no_code_like_years(self):
        """D-348 R1：1000～9999 全部當代號，掃寫死的欄名、說明文字、門禁鍵名與帳本讀數，須為空。"""
        self.assertEqual(len(X.ALL4), 9000)
        self.assertEqual(F.leaks_in_obj(X.fixed_texts(), X.ALL4), [])
        lm = X.ledger_meta()
        self.assertEqual(F.leaks_in_obj(lm, X.ALL4), [])
        g = {k: 'a' * 64 for k in X.GATE_KEYS}; g.update({k: 'b' * 64 for k in X.DATA_SHA})
        self.assertEqual(F.leaks_in_obj(g, X.ALL4), [])
        self.assertEqual(F.leaks_in_obj(dict(bad='名單自 2015 年起'), X.ALL4), ['2015'])   # 舊寫法會被抓到

    def test_dry_output_with_all4(self):
        D, meta, _ = X.build_dry(268)
        out = dict(meta=dict(meta, lists=X.LISTS_TEXT, P0=dict(T=2876, N=2145, end='2026-10-22')), result=X.scan(D))
        self.assertEqual(F.leaks_in_obj(out, X.ALL4), [])

    def test_blocked_time(self):
        T = lambda h, m: dt.datetime(2026, 12, 24, h, m, tzinfo=X.TPE)
        self.assertTrue(X.blocked_time(T(8, 0))); self.assertTrue(X.blocked_time(T(8, 49))); self.assertFalse(X.blocked_time(T(8, 50)))
        self.assertTrue(X.blocked_time(T(18, 15))); self.assertFalse(X.blocked_time(T(19, 10))); self.assertFalse(X.blocked_time(T(7, 59)))
        self.assertTrue(X.blocked_time(T(6, 25))); self.assertFalse(X.blocked_time(T(6, 55))); self.assertTrue(X.blocked_time(T(21, 30)))
        self.assertFalse(X.blocked_time(T(21, 45))); self.assertFalse(X.blocked_time(T(13, 0)))


class TestFormalRefusals(unittest.TestCase):
    """正式路徑的拒跑門禁（在暫存目錄中模擬，不讀真實資料）。"""
    def setUp(self):
        import tempfile
        self.tmp = Path(tempfile.mkdtemp(prefix='n07b_fcap_test_', dir=str(X.SCR.parent)))
        self.old = X.HERE; X.HERE = self.tmp
        for n in X.CODE_FILES:
            (self.tmp / n).write_text((self.old / n).read_text(encoding='utf-8'), encoding='utf-8')

    def tearDown(self):
        for f in self.tmp.iterdir():
            f.unlink()
        self.tmp.rmdir(); X.HERE = self.old

    def test_result_exists_refuses(self):
        (self.tmp / X.OUT_JSON).write_text('{}')
        sys.argv = ['fcap.py']
        with self.assertRaises(SystemExit):
            X.main()
        self.assertIn('已存在', (self.tmp / X.RUN_LOG).read_text(encoding='utf-8'))

    def test_unfinished_run_refuses(self):
        (self.tmp / X.RUN_LOG).write_text('2026-12-25 10:00:00 台北｜正式開始：CODE x\n', encoding='utf-8')
        self.assertTrue(X.unfinished_formal_run())
        sys.argv = ['fcap.py']
        with self.assertRaises(SystemExit):
            X.main()
        (self.tmp / X.RUN_LOG).write_text('a｜正式開始：x\nb｜正式完成：y\n', encoding='utf-8')
        self.assertFalse(X.unfinished_formal_run())

    def test_not_committed(self):
        self.assertFalse(X.committed(self.tmp / 'fcap.py'))                 # 暫存目錄不在版本庫內 → 不算已 commit
        self.assertTrue(X.committed(self.old / 'PREREG.txt'))

    def test_code_mismatch(self):
        (self.tmp / 'CODE.sha256').write_text('\n'.join(f'{"0" * 64}  {n}' for n in X.CODE_FILES) + '\n')
        ok, _ = X.code_ok(); self.assertFalse(ok)
        (self.tmp / 'CODE.sha256').write_text('\n'.join(f'{X.sha(self.tmp / n)}  {n}' for n in X.CODE_FILES) + '\n')
        ok, _ = X.code_ok(); self.assertTrue(ok)


class TestScanDry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.D, cls.meta, cls.codes = X.build_dry(268)
        cls.R = X.scan(cls.D)

    def test_shape(self):
        self.assertEqual(len(self.R['grid']), 46 * 4)
        for v in self.R['grid'].values():
            self.assertEqual(set(v), set(F.CELLS))

    def test_counts_consistent(self):
        for v in self.R['grid'].values():
            for c in F.CELLS:
                m = v[c]['main']
                if m['n_builds']:
                    self.assertEqual(sum(m['n_bought_dist'].values()), m['n_builds'])
                    self.assertEqual(sum(x['n_builds'] for x in m['by_off_segment'].values()), m['n_builds'])
                    self.assertEqual(len(m['ratios_in_order']), m['n_builds'])
                    self.assertLessEqual(sum(m['loss_share'].values()), 1 + 1e-9)
                    self.assertTrue(all(0 <= r <= 1 + 1e-9 for r in m['ratios_in_order']))
                self.assertEqual(m['n_builds'] + m['n_skipped_pool_lt20'], self.R['summary']['n_exec_days_train'])

    def test_losses_per_build(self):
        for v in self.R['grid'].values():
            for c in F.CELLS:
                m = v[c]['main']
                if not m['n_builds']:
                    continue
                self.assertEqual(len(m['losses_in_order']), m['n_builds'])
                for r, L in zip(m['ratios_in_order'], m['losses_in_order']):
                    self.assertAlmostEqual(r + L['lots'] + L['limit_or_notrade'] + L['cap'], 1.0, places=9)

    def test_list_hits(self):
        m = self.R['grid']['100萬|+0']['CT12_HALF']['main']['list_hits']
        self.assertEqual(set(m), {'disposal_in_list', 'disposal_bought', 'fulldelivery_in_list', 'fulldelivery_bought'})
        self.assertLessEqual(m['disposal_bought'], m['disposal_in_list']); self.assertLessEqual(m['fulldelivery_bought'], m['fulldelivery_in_list'])

    def test_cum_cstar_report_only(self):
        s = self.R['summary']
        self.assertNotIn('cstar_cumulative_nav', s)
        self.assertIn('不寫入 CSTAR.txt', s['cstar_cumulative_nav_report_only']['note'])

    def test_no_codes_in_output(self):
        body = json.dumps(self.R, ensure_ascii=False)
        self.assertNotIn('S0', body)
        self.assertEqual(F.leaks_codes(body, self.codes), [])

    def test_deterministic(self):
        D2, _, _ = X.build_dry(268)
        self.assertEqual(json.dumps(X.scan(D2), sort_keys=True), json.dumps(self.R, sort_keys=True))

    def test_cstar_consistent(self):
        s = self.R['summary']
        med = {}
        for k, v in self.R['grid'].items():
            c = int(k.split('萬')[0]) * 10000; sh = int(k.split('+')[1])
            for x in F.CELLS:
                med[(c, sh, x)] = v[x]['main']['median']
        self.assertEqual(s['cstar'], F.cstar(med))

    def test_main_target_uses_c_not_nav(self):
        """主口徑目標＝c×w50×0.5：把 E0 淨值放大 10 倍，主口徑比例不變；累積淨值口徑會變。"""
        import copy
        D2 = copy.deepcopy(self.D)
        for E in D2['e0'].values():
            E['nav'] = {e: v * 10 for e, v in E['nav'].items()}
        R2 = X.scan(D2)
        k = '100萬|+0'
        self.assertEqual(R2['grid'][k]['CT12_HALF']['main'], self.R['grid'][k]['CT12_HALF']['main'])
        self.assertNotEqual(R2['grid'][k]['CT12_HALF']['cumulative_nav'], self.R['grid'][k]['CT12_HALF']['cumulative_nav'])

    def test_held_excluded(self):
        """衛星持股排除：把某次建籃的第一名列入持股，該檔不得被選。"""
        e = self.D['EX'][0]; E = self.D['e0'][(1_000_000, 0)]
        ok = self.D['elig'][e].copy()
        for j in E['held'][e]:
            ok[j] = False
        first = F.pick(self.D['score']['CT12_HALF'][e], ok, self.D['order'])[0]
        ok2 = ok.copy(); ok2[first] = False
        self.assertNotIn(first, list(F.pick(self.D['score']['CT12_HALF'][e], ok2, self.D['order'])))


if __name__ == '__main__':
    unittest.main(verbosity=1)
