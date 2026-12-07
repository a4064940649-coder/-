#!/usr/bin/env python3
"""C3 程式單元測試（PREREG v3.6 8.1(c)；D-035、D-037）。一律：cd agents/c3/code && python3 -I -B test_c3.py
全部只用合成資料（亂數種子固定）；讀真實檔的只有 T01（只讀 e50 的 date 欄與 trading_days.txt 以核對日數，不讀價格）、
T23（benchlib 檔 sha256）、T25（c3 程式與三資料檔的 sha256 位元組雜湊、帳本 verify 與成員列；不載入資料、不算報酬）。
不計算任何真實 C3 格的報酬或績效。各測試預期值見 EXPECTED.txt。"""
import sys, unittest, types, math
from pathlib import Path
import numpy as np, pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import c3_rules as R                      # noqa: E402
simulate_slip = R.simulate_slip              # c3_rules 以絕對路徑載入（G-P2）

B14 = R.B14
SEED = 20261207


def synth_data(start='2001-01-01', end='2008-06-30', base='2004-07-30', seed=SEED, halts=('2005-03-08', '2005-03-09', '2006-11-15'),
               saturdays=('2004-10-16',), rf_day=0.00005, drift=0.0003, vol=0.012, path=None):
    """合成 Data（與 benchlib_v14.Data 同屬性）：營業日＋指定週六；指定停牌日（TRADED False、價格沿用前一成交日）。"""
    rng = np.random.default_rng(seed)
    IDX = pd.bdate_range(start, end).union(pd.DatetimeIndex(pd.to_datetime(list(saturdays))))
    n = len(IDX)
    if path is None:
        lr = drift + vol * rng.standard_normal(n); lr[0] = 0.0
        px = 50.0 * np.exp(np.cumsum(lr))
    else:
        px = np.asarray(path, float)
    TRADED = ~np.asarray(IDX.isin(pd.to_datetime(list(halts))))
    e50 = pd.Series(px[TRADED], index=IDX[TRADED])
    C = e50.reindex(IDX).ffill().to_numpy(float)
    rf = np.r_[0.0, np.full(n - 1, rf_day)]
    D = types.SimpleNamespace(IDX=IDX, C=C, TRADED=TRADED, e50=e50, rf=rf)
    b = pd.Timestamp(base)
    D.t0 = int(np.searchsorted(IDX.values, np.datetime64(b), 'left'))
    assert IDX[D.t0] == b
    D.dec = np.unique(np.r_[D.t0, B14.month_end_pos(IDX, D.t0)]).astype(int)
    return D


class T(unittest.TestCase):
    # T01 日數（B2）
    def test_T01_calendar_counts(self):
        c = R.calendar_day_counts()
        self.assertEqual(c['D'], 4637); self.assertEqual(c['D_traded'], 4632); self.assertEqual(c['H'], 848)
        self.assertEqual(c['D_halts'], ['2025-06-11', '2025-06-12', '2025-06-13', '2025-06-16', '2025-06-17'])
        self.assertTrue(c['base_D_is_ME']); self.assertTrue(c['base_H_is_ME'])
        self.assertEqual((c['first_date'], c['last_date']), ('2003-07-01', '2026-11-20'))

    # T02 T2 嚴格不等式
    def test_T02_T2_strict(self):
        IDX = pd.bdate_range('2003-01-01', '2004-02-27')
        me = R.month_end_map(IDX); d = me[pd.Period('2004-02')]; d12 = me[pd.Period('2003-02')]
        rf = np.r_[0.0, np.full(len(IDX) - 1, 0.0001)]
        cum = float(np.prod(1 + rf[d12 + 1:d + 1]))
        for mult, exp in ((cum, False), (cum * (1 + 1e-9), True), (cum * (1 - 1e-9), False)):
            C = np.full(len(IDX), 100.0); C[d] = 100.0 * mult
            self.assertEqual(R.trend_T2(IDX, C, rf, d), exp)
        C = np.full(len(IDX), 100.0)
        self.assertFalse(R.trend_T2(IDX, C, np.zeros(len(IDX)), d))      # rf＝0、P0＝P12 → off

    # T03 T1 嚴格不等式
    def test_T03_T1_strict(self):
        IDX = pd.bdate_range('2003-01-01', '2004-02-27')
        me = R.month_end_map(IDX); d = me[pd.Period('2004-02')]
        C = np.full(len(IDX), 100.0)
        self.assertFalse(R.trend_T1(IDX, C, d))                           # 等於平均 → off
        C2 = C.copy(); C2[d] = 100.0 + 1e-9
        self.assertTrue(R.trend_T1(IDX, C2, d))
        C3 = C.copy(); C3[me[pd.Period('2003-09')]] = 200.0              # 第 10 個月（m−5）抬高平均
        C3[d] = 109.0                                                     # 平均＝(9×100−100+200+109)/10…
        mean = np.mean([C3[me[pd.Period('2004-02') - k]] for k in range(10)])
        self.assertEqual(R.trend_T1(IDX, C3, d), bool(C3[d] > mean))
        self.assertFalse(R.trend_T1(IDX, C3, d))                          # 109 ＜ 110.9

    # T04 資料不足即報錯
    def test_T04_insufficient(self):
        IDX = pd.bdate_range('2003-07-01', '2004-07-30'); me = R.month_end_map(IDX)
        C = np.full(len(IDX), 100.0); rf = np.zeros(len(IDX))
        d = me[pd.Period('2004-07')]
        self.assertIsInstance(R.trend_T2(IDX, C, rf, d), bool)            # 2003-07 存在 → 可算
        with self.assertRaises(R.C3Error):
            R.trend_T2(IDX, C, rf, me[pd.Period('2004-06')])              # 需 2003-06
        self.assertIsInstance(R.trend_T1(IDX, C, me[pd.Period('2004-04')]), bool)   # 需 2003-07～2004-04
        with self.assertRaises(R.C3Error):
            R.trend_T1(IDX, C, me[pd.Period('2004-03')])                  # 需 2003-06

    # T05 判斷日須為月底
    def test_T05_decision_must_be_month_end(self):
        IDX = pd.bdate_range('2003-01-01', '2004-03-31'); C = np.full(len(IDX), 100.0)
        d = int(np.searchsorted(IDX.values, np.datetime64('2004-02-16')))
        with self.assertRaises(R.C3Error):
            R.trend_T2(IDX, C, np.zeros(len(IDX)), d)
        with self.assertRaises(R.C3Error):
            R.trend_T1(IDX, C, d)

    # T06 2.5 權重表
    def test_T06_cell_table(self):
        wv = 0.6
        exp = {('C3-M1', True, True): 0.6, ('C3-M1', False, True): 0.0, ('C3-M2', True, False): 0.6, ('C3-M2', False, True): 0.3,
               ('C3-M3', True, True): 0.6, ('C3-M3', True, False): 0.0, ('C3-M4', False, True): 0.6, ('C3-M4', True, False): 0.3,
               ('C3-V', False, False): 0.6, ('C3-T2', True, False): 1.0, ('C3-T2', False, True): 0.0,
               ('C3-T1', False, True): 1.0, ('C3-T1', True, False): 0.0}
        for (c, t2, t1), w in exp.items():
            self.assertEqual(R.cell_weight(c, t2, t1, wv), w, (c, t2, t1))
        with self.assertRaises(R.C3Error):
            R.cell_weight('C3-X', True, True, wv)

    # T07 w_vol
    def test_T07_wvol(self):
        self.assertEqual(R.w_vol(0.30), 0.5); self.assertEqual(R.w_vol(0.10), 1.0); self.assertEqual(R.w_vol(0.15), 1.0)
        for bad in (float('nan'), float('inf'), 0.0, -0.1):
            with self.assertRaises(R.C3Error):
                R.w_vol(bad)

    # T08 2.7 引擎驗收（合成）
    def test_T08_engine_acceptance(self):
        D = synth_data()
        ok, md = R.engine_acceptance(D, R.run_cell(D, 'C3-V'))
        self.assertTrue(ok); self.assertEqual(md, 0.0)
        r_bad = R.run_cell(D, 'C3-V').copy(); r_bad.iloc[100] += 1e-9
        self.assertFalse(R.engine_acceptance(D, r_bad)[0])

    # T09 壓力版複製版 slip＝0.001 逐位一致
    def test_T09_slip_copy_bitwise(self):
        for seed in (1, 2, 3):
            D = synth_data(seed=seed)
            for c in R.CELLS:
                tg = R.targets(D, c)
                for cm in (1.0, 2.0):
                    a = B14.simulate(D.IDX, D.C, D.TRADED, D.rf, tg, lag=1, t0=D.t0, capital=1e7, cost_mult=cm)
                    b = simulate_slip(D.IDX, D.C, D.TRADED, D.rf, tg, lag=1, t0=D.t0, capital=1e7, cost_mult=cm, slip=0.001)
                    self.assertTrue(a.equals(b), (seed, c, cm))
                    self.assertEqual(R.series_sha256(a['ret']), R.series_sha256(b['ret']))

    # T10 slip 0.003 的成本差
    def test_T10_slip_stress_cost(self):
        IDX = pd.bdate_range('2004-01-01', '2004-03-31'); n = len(IDX)
        C = np.full(n, 100.0); TR = np.ones(n, bool); rf = np.zeros(n)
        tg = {0: 1.0}
        a = B14.simulate(IDX, C, TR, rf, tg, lag=1, t0=0, capital=1e7)
        b = simulate_slip(IDX, C, TR, rf, tg, lag=1, t0=0, capital=1e7, slip=0.003)
        fee = 0.001425 * 0.28 * 1e7
        self.assertAlmostEqual(a['cost'].iloc[1], fee + 0.001 * 1e7, places=6)    # 13,990
        self.assertAlmostEqual(b['cost'].iloc[1], fee + 0.003 * 1e7, places=6)    # 33,990
        self.assertAlmostEqual(a['cost'].iloc[1] - b['cost'].iloc[1], -20000.0, places=6)
        st = R.run_stress_M1(synth_data())
        self.assertEqual(set(st), {'cost_x2', 'slip_plus_0.2pct'})

    # T11 2.8(c) 前綴比對（合成：D 截至 prefix_end，F 延伸）
    def test_T11_prefix(self):
        full = synth_data(start='2001-01-01', end='2008-06-30', base='2004-07-30')
        cut = pd.Timestamp('2007-11-20'); n = int((full.IDX <= cut).sum())
        Dd = types.SimpleNamespace(IDX=full.IDX[:n], C=full.C[:n].copy(), TRADED=full.TRADED[:n].copy(),
                                   e50=full.e50[full.e50.index <= cut].copy(), rf=full.rf[:n].copy(), t0=full.t0)
        Dd.dec = np.unique(np.r_[Dd.t0, B14.month_end_pos(Dd.IDX, Dd.t0)]).astype(int)
        for c in R.CELLS:
            rD = R.run_cell(Dd, c); rF = R.run_cell(full, c)
            ok, _ = R.prefix_check(rF, R.series_sha256(rD), prefix_end=str(cut.date()))
            self.assertTrue(ok, c)
        rF2 = R.run_cell(full, 'C3-M1').copy(); rF2.iloc[5] += 1e-15
        self.assertFalse(R.prefix_check(rF2, R.series_sha256(R.run_cell(Dd, 'C3-M1')), prefix_end=str(cut.date()))[0])

    # T12 B1：2004 部分年
    def test_T12_partial_year_B1(self):
        idx = pd.bdate_range('2004-08-02', '2007-12-31'); rf = pd.Series(0.0, index=idx)
        n04 = int((idx.year == 2004).sum())
        r = pd.Series(np.where(idx.year == 2004, -0.001, 0.0005), index=idx)
        m = B14.metrics(r, rf, '2004-07-30')
        self.assertEqual(sorted(m['yearly']), [2005, 2006, 2007]); self.assertEqual(m['n_loss_years'], 0)
        self.assertGreater(m['worst_year'], 0)
        nl, wy, p = R.partial_first_year_adjust(r, m)
        self.assertEqual(n04, 110); self.assertAlmostEqual(p, 0.999 ** 110 - 1, places=12)
        self.assertEqual(nl, 1); self.assertAlmostEqual(wy, 0.999 ** 110 - 1, places=12)
        s = R.eval_H_b(r, rf, 0.99, 0.99)
        self.assertFalse(s['S3'])
        # 2004 部分年 −5%：n_loss_years_H＝1 → S3 不過（worst −5% 本身未破 −10%）
        k = (0.95) ** (1 / 110) - 1
        r2 = pd.Series(np.where(idx.year == 2004, k, 0.0005), index=idx)
        s2 = R.eval_H_b(r2, rf, 0.99, 0.99)
        self.assertEqual(s2['n_loss_years_H'], 1); self.assertAlmostEqual(s2['worst_year_H'], -0.05, places=10); self.assertFalse(s2['S3'])
        # 2004 部分年為正：n_loss_years 不變；worst_year_H＝min(全年最差, 部分年報酬)，部分年 +5.65% 較小即取之（照公式）
        r3 = pd.Series(0.0005, index=idx)
        m3 = B14.metrics(r3, rf, '2004-07-30'); s3 = R.eval_H_b(r3, rf, 0.99, 0.99)
        self.assertEqual(s3['n_loss_years_H'], m3['n_loss_years'])
        self.assertAlmostEqual(s3['worst_year_H'], min(m3['worst_year'], 1.0005 ** 110 - 1), places=12)
        self.assertAlmostEqual(s3['worst_year_H'], 1.0005 ** 110 - 1, places=12); self.assertTrue(s3['S3'])

    # T13 H-a
    def test_T13_H_a(self):
        def j(p=0.001, beat=True, final=True, fl=True, var=('declared', 'ex_post')):
            return dict(final=final, beat=beat, variants={v: dict(beat=beat, p_raw={x: p for x in R.P_KEYS}) for v in var},
                        floors={'v1.4': dict(beat=fl), 'v1.3': dict(beat=fl), 'v1.2': dict(beat=fl)})
        self.assertTrue(R.eval_H_a(j(), j())[0])
        self.assertTrue(R.eval_H_a(j(0.0125), j(0.0125))[0])               # 4×0.0125＝0.05 → 過（≤）
        self.assertFalse(R.eval_H_a(j(0.0126), j(0.0126))[0])              # 0.0504 → H 段失敗
        self.assertFalse(R.eval_H_a(j(), j(0.0126))[0])                    # 任一份輸出違反即失敗
        self.assertFalse(R.eval_H_a(j(beat=None, final=False), j())[0])    # 暫定 → 不打贏
        self.assertFalse(R.eval_H_a(j(), j(fl=False))[0])
        self.assertFalse(R.eval_H_a(j(var=('declared',)), j())[0])

    # T14 judge 呼叫參數（注入假 judge 記錄引數）
    def test_T14_judge_args(self):
        rec = []
        f = lambda *a, **k: rec.append((a[1:], k)) or {}
        r = pd.Series([0.0, 0.0, 0.0], index=pd.bdate_range('2004-08-02', periods=3))
        R.judge_calls_H(r, 'SHA_H', {'BVOL': 0.1}, {'path': 'p', 'sha256': 's'}, judge14=f, judge15=f)
        self.assertEqual(rec[0], (('2003-06-30', '2004-07-30', '2004-08-02', '2007-12-31'),
                                  dict(declared_sigma=0.15, p_adj={'BVOL': 0.1}, with_sensitivity=True, data_ext=None)))
        self.assertEqual(rec[1], (('2003-06-30', '2004-07-30', '2004-08-02', '2007-12-31'),
                                  dict(strategy_start='2004-08-02', strategy_sha256='SHA_H', declared_sigma=0.15, p_adj={'BVOL': 0.1},
                                       p_adj_source={'path': 'p', 'sha256': 's'}, with_sensitivity=True, data_ext=None)))
        R.judge_call_F(r, 'SHA_F', '2027-01-04', '2030-12-31', None, None, 'm.json', judge15=f)
        self.assertEqual(rec[2], (('2007-12-31', '2026-11-20', '2027-01-04', '2030-12-31'),
                                  dict(strategy_start='2008-01-02', strategy_sha256='SHA_F', declared_sigma=None, p_adj=None,
                                       p_adj_source=None, with_sensitivity=True, data_ext='m.json')))

    # T15 6.1 閘門邊界
    def test_T15_gate(self):
        m = dict(cagr=0.06, mdd_monthend=-0.20, n_loss_years=3, worst_year=-0.10, pos12_share=0.80, sharpe=0.8)
        self.assertTrue(R.gate_from_values(m, 1e-12, 0.79)['P0'])
        for k, v, g in (('cagr', 0.0599, 'G1'), ('mdd_monthend', -0.2001, 'G2'), ('n_loss_years', 4, 'G3'), ('worst_year', -0.1001, 'G3'),
                        ('pos12_share', 0.7999, 'G4'), ('sharpe', 0.7999, 'G5')):
            g2 = R.gate_from_values(dict(m, **{k: v}), 1e-12, 0.0)
            self.assertFalse(g2[g]); self.assertFalse(g2['P0'])
        self.assertFalse(R.gate_from_values(m, 0.0, 0.0)['G6'])            # ＞0 嚴格
        self.assertFalse(R.gate_from_values(m, 1.0, 0.8)['G7'])            # ＞ 嚴格
        D = synth_data(base='2004-07-30')
        r1 = R.run_cell(D, 'C3-M1'); r2 = R.run_cell(D, 'C3-T2')
        s = R.sigma_star(r1, '2004-07-30', str(D.IDX[-1].date()), len(r1))
        g, mm = R.gate_P0(D, r1, r2, s, base='2004-07-30')
        self.assertEqual(set(g), {'G1', 'G2', 'G3', 'G4', 'G5', 'G6', 'G7', 'P0'})

    # T16 σ* 取 [0]、日數核對
    def test_T16_sigma_star(self):
        idx = pd.bdate_range('2008-01-02', periods=600)
        r = pd.Series(np.random.default_rng(SEED).normal(0, 0.01, 600), index=idx)
        s = R.sigma_star(r, '2007-12-31', str(idx[-1].date()), 600)
        self.assertIsInstance(s, float)
        self.assertEqual(s, B14.sigma_star_from_returns(r, '2007-12-31', str(idx[-1].date()))[0])
        with self.assertRaises(R.C3Error):
            R.sigma_star(r, '2007-12-31', str(idx[-1].date()), 599)
        with self.assertRaises(R.C3Error):
            R.sigma_star(r.iloc[:500], '2007-12-31', str(idx[499].date()), 500)    # <504

    # T17 S1～S6 邊界
    def test_T17_s_floors(self):
        m = dict(cagr=0.06, mdd_monthend=-0.20, n_loss_years=0, worst_year=-0.10, pos12_share=0.80, sharpe=0.8)
        self.assertTrue(R.s_floors(m, 0.95, 0.95)['all'])
        self.assertFalse(R.s_floors(m, 0.95, 0.9499)['S6']); self.assertFalse(R.s_floors(m, None, 0.99)['S6'])
        self.assertFalse(R.s_floors(dict(m, n_loss_years=1), 0.99, 0.99)['S3'])
        self.assertFalse(R.s_floors(dict(m, worst_year=-0.1001), 0.99, 0.99)['S3'])

    # T18 F-1
    def test_T18_F1(self):
        def j(final=True, verdict='打贏', vb=True, fl=True, var=('realized', 'realized_preoos')):
            return dict(final=final, beat=True if final else None, verdict=verdict, variants={v: dict(beat=vb) for v in var},
                        floors={'v1.4': dict(beat=fl), 'v1.3': dict(beat=fl), 'v1.2': dict(beat=fl)})
        self.assertTrue(R.eval_F1(j())[0])
        self.assertFalse(R.eval_F1(j(final=False, verdict='暫定打贏（…）'))[0])
        self.assertFalse(R.eval_F1(j(vb=False))[0]); self.assertFalse(R.eval_F1(j(fl=False))[0])
        self.assertFalse(R.eval_F1(j(var=('realized',)))[0])

    # T19 F-3
    def test_T19_F3(self):
        jj = dict(variants={v: dict(p_raw={x: 0.001 for x in R.P_KEYS}) for v in R.F_VARIANTS})
        self.assertTrue(R.eval_F3(0.95, 0.95, 0.4999, jj)[0])
        self.assertFalse(R.eval_F3(0.9499, 0.95, 0.4, jj)[0])
        self.assertFalse(R.eval_F3(0.95, 0.95, 0.5, jj)[0])                # PBO＜0.5 嚴格
        jj2 = dict(variants={v: dict(p_raw={x: 0.0126 for x in R.P_KEYS}) for v in R.F_VARIANTS})
        self.assertFalse(R.eval_F3(0.99, 0.99, 0.1, jj2)[0])

    # T20 F-5 分支
    def test_T20_F5(self):
        ok = dict(cond_cagr=True, cond_mdd=True, cond_mdd_strict=False)
        j = lambda br, pr: dict(variants={'realized': dict(branch=br, primary=pr)})
        st = lambda b='BVOL', c2=ok: {'cost_x2': dict(bench=b, compare=ok), 'slip_plus_0.2pct': dict(bench=b, compare=c2)}
        self.assertTrue(R.eval_F5(st(), j('S', 'BVOL'))[0])                       # S：W3＝cond_mdd
        self.assertEqual(R.eval_F5(st(), j('S', 'BVOL'))[1]['w3'], 'W3')
        self.assertFalse(R.eval_F5(st('B0050'), j('H1', 'B0050'))[0])            # H1：W3_strict 不成立 → 不過
        self.assertEqual(R.eval_F5(st('B0050'), j('H1', 'B0050'))[1]['w3'], 'W3_strict')
        self.assertTrue(R.eval_F5(st(), j('H2', 'BVOL'))[0]); self.assertTrue(R.eval_F5(st(), j('L', 'BVOL'))[0])
        self.assertFalse(R.eval_F5(st(c2=dict(ok, cond_cagr=False)), j('L', 'BVOL'))[0])
        with self.assertRaises(R.C3Error):
            R.eval_F5(st(), j('XX', 'BVOL'))                                      # 未知分支
        with self.assertRaises(R.C3Error):
            R.eval_F5(st(), j(None, None))
        with self.assertRaises(R.C3Error):
            R.eval_F5(st('BVOL'), j('H1', 'B0050'))                               # 壓力版比較基準 ≠ 主要基準（誤傳）
        with self.assertRaises(R.C3Error):
            R.eval_F5(st(), j('H1', 'BVOL'))                                      # primary 與分支不符
        with self.assertRaises(R.C3Error):
            R.eval_F5({'cost_x2': dict(bench='BVOL', compare=ok)}, j('S', 'BVOL'))  # 只給一版

    # T21 PBO 輸入 T
    def test_T21_pbo_T(self):
        idx = pd.bdate_range('2008-01-02', periods=4637)
        d = {c: pd.Series(0.0, index=idx) for c in R.MAIN_CELLS}
        self.assertEqual(R.pbo_matrix(d).shape, (4637, 4))
        with self.assertRaises(R.C3Error):
            R.pbo_matrix({c: s.iloc[:4632] for c, s in d.items()})

    # T22 F-4 與最終
    def test_T22_F4_final(self):
        ok3 = {'C3-M2': 0.1, 'C3-M3': 0.1, 'C3-M4': 0.1}
        self.assertTrue(R.eval_F4(ok3, ok3, 1.0, 0.9, 0.9)[0])
        self.assertFalse(R.eval_F4(ok3, None, 1.0, 0.9, 0.9)[0])                 # 只給一組（compare）→ 不過
        self.assertFalse(R.eval_F4(None, ok3, 1.0, 0.9, 0.9)[0])                 # 只給一組（judge）→ 不過
        self.assertFalse(R.eval_F4(ok3, dict(ok3, **{'C3-M4': 0.0}), 1.0, 0.9, 0.9)[0])   # judge 組任一 ≤0
        self.assertFalse(R.eval_F4(ok3, dict(ok3, **{'C3-M3': -0.01}), 1.0, 0.9, 0.9)[0])
        self.assertFalse(R.eval_F4(dict(ok3, **{'C3-M2': 0.0}), ok3, 1.0, 0.9, 0.9)[0])   # compare 組 ＝0
        self.assertFalse(R.eval_F4(ok3, {'C3-M2': 0.1, 'C3-M3': 0.1}, 1.0, 0.9, 0.9)[0])  # 缺格
        self.assertFalse(R.eval_F4(ok3, ok3, 1.0, 1.0, 0.9)[0])
        self.assertFalse(R.eval_F4(ok3, ok3, 1.0, 0.9, 1.0)[0])
        allf = {k: True for k in ('F-1', 'F-2', 'F-3', 'F-4', 'F-5')}
        self.assertEqual(R.final_verdict(True, False, allf), 'C3 通過')
        self.assertEqual(R.final_verdict(False, False, allf), '不通過（D 段閘門）')
        self.assertEqual(R.final_verdict(True, True, allf), '不通過（H 段失敗）')
        self.assertEqual(R.final_verdict(True, False, dict(allf, **{'F-5': False})), 'C3 不通過')

    # T23 所鎖 benchlib sha 與 Stage 授權閘
    def test_T23_locked_sha_and_guard(self):
        self.assertTrue(all(ok for _, _, ok in R.verify_locked_sha().values()))
        import os
        os.environ.pop('C3_STAGE_AUTHORIZED', None)
        with self.assertRaises(R.C3Error):
            R.run_stage('D')

    # T25 run_stage 授權閘門（G-C1）：不載入真實資料
    def test_T25_stage_gate(self):
        import os
        old = os.environ.get('C3_STAGE_AUTHORIZED')
        txt = R.PREREG_FILE.read_text(encoding='utf-8')
        sec = {k: R.file_sha256(f()) for k, f in R.SEC9_FILES.items()}
        good = '九、定版時才填的欄位\n' + '；'.join(f'{k}＝{v}' for k, v in sec.items()) + '\n附錄 B：'
        ok_ledger = lambda seg, rid: None
        class Sentinel(Exception):
            pass
        def boom(*a, **k):
            raise Sentinel()
        orig = R.B14.Data
        try:
            for tag in ('', 'D:', 'D:abc', 'H:5', 'D:5x'):
                os.environ['C3_STAGE_AUTHORIZED'] = tag
                with self.assertRaises(R.C3Error):
                    R.run_stage('D', _ledger=ok_ledger, _sec9_text=good)        # 格式不符（或段別不符）
            os.environ['C3_STAGE_AUTHORIZED'] = 'D:999999'
            with self.assertRaises(R.C3Error):
                R.run_stage('D')                                                  # 真帳本：無此序 → 拒絕
            os.environ['C3_STAGE_AUTHORIZED'] = 'D:1'
            with self.assertRaises(R.C3Error):
                R.run_stage('D')                                                  # 真帳本：序 1 非 C3-D 列 → 拒絕
            v9 = R.prereg_sec9_sha(txt)['c3_rules.py']
            self.assertIn(v9, (None, sec['c3_rules.py']))                         # D-038：第九節 code sha 未填，或與實測相符
            R.B14.Data = boom                                                     # 先設哨兵：無論第九節填否都不讀資料
            if v9 is None:
                with self.assertRaises(R.C3Error):
                    R.run_stage('D', _ledger=ok_ledger)                           # 第九節未填 → 拒絕
            else:
                with self.assertRaises((R.C3Error, Sentinel)):
                    R.run_stage('D', _ledger=ok_ledger)                           # 已填：sha 不符即拒絕，全符即至哨兵
            R.B14.Data = orig
            bad = good.replace(sec['A13Rate'], '0' * 64)
            with self.assertRaises(R.C3Error):
                R.run_stage('D', _ledger=ok_ledger, _sec9_text=bad)               # 資料 sha 不符 → 拒絕
            bad2 = good.replace(sec['c3_simulate_slip.py'], '1' * 64)
            with self.assertRaises(R.C3Error):
                R.run_stage('D', _ledger=ok_ledger, _sec9_text=bad2)              # slip 程式 sha 不符 → 拒絕
            R.B14.Data = boom
            with self.assertRaises(Sentinel):
                R.run_stage('D', _ledger=ok_ledger, _sec9_text=good)              # 全過 → 才建 Data（以哨兵攔截，不讀資料）
            with self.assertRaises(R.C3Error):
                R.run_stage('F', _ledger=ok_ledger, _sec9_text=good)              # F 段不在本函式
        finally:
            R.B14.Data = orig
            if old is None:
                os.environ.pop('C3_STAGE_AUTHORIZED', None)
            else:
                os.environ['C3_STAGE_AUTHORIZED'] = old
        self.assertIsNone(R._STAGE['active'])

    # T26 run_cell 對 benchlib Data 物件須經 run_stage（G-C1）
    def test_T26_run_cell_guard(self):
        D = synth_data()
        Fake = type('Data', (), {})
        fd = Fake(); fd.__dict__.update(vars(D))
        with self.assertRaises(R.C3Error):
            R.run_cell(fd, 'C3-M1')
        R._STAGE['active'] = 'D'
        try:
            self.assertTrue(R.run_cell(fd, 'C3-M1').equals(R.run_cell(D, 'C3-M1')))
        finally:
            R._STAGE['active'] = None

    # T27 F-4 (ii) judge 呼叫參數與取值（G-B1）
    def test_T27_F4_judge(self):
        rec = []
        f = lambda *a, **k: rec.append((a[1:], k)) or {}
        r = pd.Series([0.0, 0.0, 0.0], index=pd.bdate_range('2008-01-02', periods=3))
        R.judge_call_F4(r, 'SHA_M2', '2027-01-04', '2030-12-31', 'm.json', judge15=f)
        self.assertEqual(rec[0], (('2007-12-31', '2026-11-20', '2027-01-04', '2030-12-31'),
                                  dict(strategy_start='2008-01-02', strategy_sha256='SHA_M2', declared_sigma=None, p_adj=None,
                                       p_adj_source=None, with_sensitivity=True, data_ext='m.json')))
        j = dict(variants={'realized': dict(detail={'BVOL': dict(sharpe_ann_diff=0.123)}, beat=None)}, final=False)
        self.assertEqual(R.judge_sharpe_diff(j), 0.123)                           # 暫定與否不論

    # T24 合成全流程：7 格可跑、無缺值、首日＝基期次日
    def test_T24_synthetic_all_cells(self):
        D = synth_data()
        rs = R.run_all_cells(D)
        for c, r in rs.items():
            self.assertEqual(str(r.index[0].date()), '2004-08-02', c)
            self.assertFalse(r.isna().any())
        self.assertTrue((rs['C3-M1'].index == rs['C3-T1'].index).all())


if __name__ == '__main__':
    unittest.main(verbosity=2)
