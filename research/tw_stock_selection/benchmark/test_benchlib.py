#!/usr/bin/env python3
"""BENCH-01 單元測試。python3 -I -B benchmark/test_benchlib.py（unittest）。只讀既有檔，不寫檔。"""
import sys, math, unittest
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import benchlib as B  # noqa: E402

_D = None


def real():
    global _D
    if _D is None:
        _D = B.Data()
    return _D


class NoLookahead(unittest.TestCase):
    """打亂／改寫 t* 之後的 0050 資料，不得改變 t* 以前（含）的曝險、波動估計與淨值。"""

    def _perturb(self, D, cut_date, seed):
        rng = np.random.default_rng(seed)
        e = D.e50.copy()
        lr = np.log(e).diff()
        m = e.index > cut_date
        vals = lr[m].to_numpy().copy(); rng.shuffle(vals)
        vals = vals * rng.uniform(0.3, 3.0) + rng.normal(0, 0.01, len(vals))     # 打亂＋放大＋加雜訊
        new = lr.copy(); new[m] = vals
        e2 = pd.Series(np.exp(np.r_[np.log(e.iloc[0]), new.iloc[1:].cumsum().to_numpy() + np.log(e.iloc[0])]), index=e.index)
        e2.iloc[0] = e.iloc[0]
        C2 = e2.reindex(D.IDX).ffill().to_numpy(float)
        return e2, C2

    def test_shuffle_future(self):
        D = real()
        for cut, seed in [('2008-10-15', 1), ('2013-06-28', 2), ('2020-03-16', 3), ('2025-06-10', 4)]:
            cut = pd.Timestamp(cut); tc = int(np.searchsorted(D.IDX.values, np.datetime64(cut), 'right')) - 1
            e2, C2 = self._perturb(D, cut, seed)
            v1 = B.realized_vol(D.IDX, D.e50); v2 = B.realized_vol(D.IDX, e2)
            np.testing.assert_allclose(v1[:tc + 1], v2[:tc + 1], rtol=0, atol=1e-15, equal_nan=True)
            self.assertFalse(np.allclose(v1[tc + 80:], v2[tc + 80:], equal_nan=True))      # 未來確實被改
            dec = [d for d in D.dec if d <= tc]
            for tv in B.DEMO_TARGETS:
                w1 = B.vol_target_weights(v1, D.dec, tv); w2 = B.vol_target_weights(v2, D.dec, tv)
                for d in dec:
                    self.assertEqual(w1[d], w2[d])
                n1 = B.simulate(D.IDX, D.C, D.TRADED, D.rf, w1, t0=D.t0)
                n2 = B.simulate(D.IDX, C2, D.TRADED, D.rf, w2, t0=D.t0)
                k = tc - D.t0
                np.testing.assert_allclose(n1['nav'].to_numpy()[:k + 1], n2['nav'].to_numpy()[:k + 1], rtol=1e-13)
                np.testing.assert_allclose(n1['x'].to_numpy()[:k + 1], n2['x'].to_numpy()[:k + 1], rtol=1e-13)

    def test_rf_no_lookahead(self):
        D = real()
        rm2 = D.rm.copy(); rm2[rm2.index > pd.Period('2016-05', 'M')] = 0.5
        a, _ = B.rf_daily(D.IDX, D.rm); b, _ = B.rf_daily(D.IDX, rm2)
        t = int(np.searchsorted(D.IDX.values, np.datetime64('2016-06-01'), 'left'))   # 6 月第一個交易日的區間起點在 5 月
        np.testing.assert_array_equal(a[:t + 1], b[:t + 1])


class Costs(unittest.TestCase):
    def test_hand_calc(self):
        # 買 50 萬：手續費 500000×0.001425×0.28＝199.5；滑價 0.1%＝500；不課稅 → 699.5
        self.assertAlmostEqual(B.etf_trade_cost(500000, +1), 199.5 + 500.0, places=9)
        # 賣 50 萬：再加證交稅 0.1%＝500 → 1199.5
        self.assertAlmostEqual(B.etf_trade_cost(500000, -1), 199.5 + 500.0 + 500.0, places=9)
        # 賣 1 萬：手續費 3.99 → 最低 20；稅 10；滑價 10 → 40
        self.assertAlmostEqual(B.etf_trade_cost(10000, -1), 40.0, places=9)
        # 成本×2 全項目（含最低手續費）
        self.assertAlmostEqual(B.etf_trade_cost(10000, -1, mult=2.0), 80.0, places=9)
        self.assertEqual(B.etf_trade_cost(0, 1), 0.0)

    def test_simulate_hand(self):
        """3 日合成：基期全現金 100 萬，判斷日 0 目標 0.5，lag 1 → 第 1 日收盤買 50 萬；第 2 日 0050 +10%、rf 0。"""
        IDX = pd.DatetimeIndex(['2020-01-02', '2020-01-03', '2020-01-06'])
        C = np.array([100.0, 100.0, 110.0]); TR = np.ones(3, bool); rf = np.zeros(3)
        out = B.simulate(IDX, C, TR, rf, {0: 0.5}, lag=1, t0=0, capital=1e6)
        c1 = 500000 * 0.001425 * 0.28 + 500000 * 0.001
        nav1 = 1e6 - c1
        self.assertAlmostEqual(out['nav'].iloc[1], nav1, places=6)
        self.assertAlmostEqual(out['x'].iloc[1], 0.5)
        nav2 = nav1 * 0.5 * 1.1 + nav1 * 0.5
        self.assertAlmostEqual(out['nav'].iloc[2], nav2, places=6)
        self.assertAlmostEqual(out['x'].iloc[2], nav1 * 0.55 / nav2, places=12)

    def test_halt_postpones(self):
        IDX = pd.bdate_range('2020-01-01', periods=5)
        C = np.array([100.0, 100.0, 100.0, 101.0, 102.0]); TR = np.array([1, 1, 0, 0, 1], bool); rf = np.zeros(5)
        out = B.simulate(IDX, C, TR, rf, {1: 1.0}, lag=1, t0=0, capital=1e6)
        self.assertEqual(list(out['traded_value'] > 0), [False, False, False, False, True])   # 2、3 停牌 → 順延到 4

    def test_cap_floor(self):
        v = np.array([0.05, 0.10, 0.40, np.nan])
        w = B.vol_target_weights(v, [0, 1, 2, 3], 0.15)
        self.assertEqual(w[0], 1.0); self.assertEqual(w[1], 1.0); self.assertAlmostEqual(w[2], 0.375); self.assertTrue(np.isnan(w[3]))


class RatesAndStats(unittest.TestCase):
    def test_rf_calendar_accrual(self):
        IDX = pd.DatetimeIndex(['2019-01-02', '2020-01-02'])      # 365 天
        rm = pd.Series([0.01], index=pd.PeriodIndex([pd.Period('2019-01', 'M')]))
        r, _ = B.rf_daily(IDX, rm)
        self.assertAlmostEqual(r[1], 0.01, places=12)

    def test_realized_vol_manual(self):
        D = real(); t = int(np.searchsorted(D.IDX.values, np.datetime64('2015-12-31'), 'left'))
        v = B.realized_vol(D.IDX, D.e50)[t]
        lr = np.log(D.e50[D.e50.index <= D.IDX[t]]).diff().dropna().to_numpy()[-B.L_VOL:]
        self.assertAlmostEqual(v, lr.std(ddof=1) * math.sqrt(252), places=12)

    def test_lw_identical_and_sign(self):
        rng = np.random.default_rng(0); a = rng.normal(0.0004, 0.01, 3000)
        r = B.sharpe_diff_lw(a, a); self.assertAlmostEqual(r['diff'], 0.0, places=14)
        b = rng.normal(0.0, 0.01, 3000)
        r2 = B.sharpe_diff_lw(a + 0.001, b)
        self.assertGreater(r2['z'], 3)
        jk = B.sharpe_diff_jk_memmel(a + 0.001, b)
        self.assertLess(abs(jk['z'] - r2['z']) / r2['z'], 0.15)     # iid 常態下兩法相近

    def test_hac_reduces_to_iid(self):
        rng = np.random.default_rng(1); x = rng.normal(0, 1, 5000)
        m, se, t = B.hac_mean_t(x, q=0)
        self.assertAlmostEqual(se, x.std(ddof=0) / math.sqrt(len(x)), places=12)

    def test_metrics_simple(self):
        idx = pd.bdate_range('2020-01-01', periods=4)
        r = pd.Series([0.1, -0.5, 0.2, 0.0], index=idx[:4]); rf = pd.Series(0.0, index=idx)
        m = B.metrics(r, rf, '2019-12-31')
        self.assertAlmostEqual(m['mdd_daily'], -0.5, places=12)

    def test_excess_frame_format(self):
        idx = pd.bdate_range('2020-01-01', periods=3)
        f = B.excess_frame(pd.Series([0.01, 0.02, 0.0], idx), pd.Series([0.0, 0.01, 0.01], idx))
        self.assertEqual(list(f.columns), ['strategy_ret', 'benchmark_ret', 'excess']); self.assertEqual(f.index.name, 'date')
        np.testing.assert_allclose(f['excess'].to_numpy(), [0.01, 0.01, -0.01])


def _ev(st, bv, b0, rf, base, ss, s50, pre=None, p_adj=None, bref=None, h=None):
    """v1.3 evaluate 的測試捷徑：B-VOL_REF 預設與 B-VOL 相同序列；σ0050_preOOS 預設＝σ0050_train；日曆＝序列本身日期。"""
    return B.evaluate(st, bv, b0, rf, base, ss, s50, p_adj=p_adj, bvol_ref_ret=bv if bref is None else bref,
                      sigma_0050_preoos=s50 if pre is None else pre, calendar=st.index, h=h)


ALL0 = {'BVOL': 0.0, 'B0050': 0.0, 'BVOL_REF': 0.0}


class V13Routing(unittest.TestCase):
    """分支、不得無法判定、p 取較嚴（v1.1／v1.2 測試依 v1.3 介面改寫）。"""

    def _syn(self, scale, seed=0, edge=0.0):
        rng = np.random.default_rng(seed); T = 2500
        idx = pd.bdate_range('2015-01-01', periods=T)
        mkt = rng.normal(0.0004, 0.012, T)
        bvol = pd.Series(0.7 * mkt, idx); b0050 = pd.Series(mkt, idx)
        strat = pd.Series(scale * mkt + rng.normal(edge, 0.004, T), idx)
        rf = pd.Series(0.00004, idx)
        return strat, bvol, b0050, rf, idx[0] - pd.Timedelta(days=3)

    def test_choose_branch_table(self):
        cb = B.choose_branch
        self.assertEqual(cb(1.0, 0.15, 0.20, 0.20)[0], 'S')
        self.assertEqual(cb(0.8, 0.15, 0.20, 0.20)[0], 'S')
        self.assertEqual(cb(1.25, 0.30, 0.20, 0.20)[0], 'S')
        br, pr, req = cb(1.30, 0.25, 0.20, 0.20)
        self.assertEqual((br, pr), ('H1', 'B0050'))
        self.assertEqual(req, {'B0050': ('W1', 'W2', 'W3_strict'), 'BVOL': ('W1', 'W3_scaled'), 'BVOL_REF': ('W1',)})
        self.assertEqual(cb(1.30, 0.20, 0.20, 0.20)[0], 'H1')               # ≥ 含等號
        self.assertEqual(cb(1.30, 0.20, 0.18, 0.21)[0], 'H2')               # D-016 方案 B：須 ≥ max(train, preOOS)
        self.assertEqual(cb(1.30, 0.15, 0.20, 0.20)[0], 'H2')
        self.assertEqual(cb(0.70, 0.05, 0.20, 0.20)[0], 'L')
        for br in ('S', 'H1', 'H2', 'L'):
            self.assertIn('BVOL_REF', B._REQ[br])                             # D-016 G-M2：所有分支都要 W1 對 B-VOL(σ_ref)

    def test_never_undetermined(self):
        for scale in (0.2, 0.7, 1.5, 3.0):
            for ss in (0.05, 0.30):
                ev = _ev(*self._syn(scale), ss, 0.2, p_adj={'BVOL': 0.01, 'B0050': 0.01, 'BVOL_REF': 0.01})
                self.assertIn(ev['verdict'], ('打贏', '未打贏'))

    def test_high_risk_routes(self):
        st, bv, b0, rf, base = self._syn(2.0, edge=0.0008)
        ev1 = _ev(st, bv, b0, rf, base, 0.40, 0.20, p_adj=ALL0)
        self.assertGreater(ev1['vol_ratio_bvol'], 1.25); self.assertEqual(ev1['branch'], 'H1')
        d = ev1['detail']
        exp = d['B0050']['cond_sharpe'] and d['B0050']['cond_cagr'] and d['B0050']['cond_mdd_strict'] and d['BVOL']['cond_sharpe'] \
            and d['BVOL']['cond_mdd_scaled'] and d['BVOL_REF']['cond_sharpe']
        self.assertEqual(ev1['beat'], exp)
        ev2 = _ev(st, bv, b0, rf, base, 0.10, 0.20, p_adj=ALL0)
        self.assertEqual(ev2['branch'], 'H2')
        self.assertEqual(ev2['beat'], ev2['detail']['BVOL']['beat'] and ev2['detail']['B0050']['beat'] and ev2['detail']['BVOL_REF']['cond_sharpe'])

    def test_h1_beats_b0050_but_loses_sharpe_to_bvol(self):
        """D-006：H1 下全面打贏 B-0050，但 Sharpe 輸 B-VOL → 未打贏。"""
        rng = np.random.default_rng(11); T = 2500
        idx = pd.bdate_range('2015-01-01', periods=T)
        mkt = rng.normal(0.0002, 0.012, T)
        b0050 = pd.Series(mkt, idx)
        bvol = pd.Series(0.5 * mkt + 0.0004 + rng.normal(0, 0.001, T), idx)
        strat = pd.Series(1.6 * mkt + 0.0004 + rng.normal(0, 0.003, T), idx)
        rf = pd.Series(0.00004, idx); base = idx[0] - pd.Timedelta(days=3)
        ev = _ev(strat, bvol, b0050, rf, base, 0.30, 0.20, p_adj=ALL0)
        self.assertEqual(ev['branch'], 'H1')
        self.assertFalse(ev['detail']['BVOL']['cond_sharpe'])
        self.assertEqual(ev['verdict'], '未打贏')

    def test_h1_bvol_w2_not_required(self):
        """D-006：H1 時對 B-VOL 不要求 W2；v1.3 起對 B-VOL 要求 W3_scaled、對 B-0050 要求 W3_strict。"""
        rng = np.random.default_rng(21); T = 2500
        idx = pd.bdate_range('2015-01-01', periods=T)
        mkt = pd.Series(rng.normal(0.0003, 0.012, T), idx)
        strat = mkt + 0.0006 + pd.Series(rng.normal(0, 0.002, T), idx)
        bvol = 0.5 * mkt + 0.0004; rf = pd.Series(0.00004, idx); base = idx[0] - pd.Timedelta(days=3)
        ev = _ev(strat, bvol, mkt, rf, base, 0.25, 0.19, p_adj=ALL0)
        d = ev['detail']
        self.assertEqual(ev['branch'], 'H1')
        self.assertEqual(ev['beat'], d['B0050']['cond_sharpe'] and d['B0050']['cond_cagr'] and d['B0050']['cond_mdd_strict']
                         and d['BVOL']['cond_sharpe'] and d['BVOL']['cond_mdd_scaled'] and d['BVOL_REF']['cond_sharpe'])
        self.assertNotIn('BVOL:W2', ev['failed'])

    def test_h1_mdd_deeper_than_0050_fails(self):
        """D-016 方案 A(i)：H1 下回撤深於 B-0050（即使在 +5pp 內）→ 未打贏。"""
        rng = np.random.default_rng(31); T = 2500
        idx = pd.bdate_range('2015-01-01', periods=T)
        mkt = pd.Series(rng.normal(0.0002, 0.012, T), idx)
        strat = 1.08 * mkt + 0.0004 + pd.Series(rng.normal(0, 0.002, T), idx)
        bvol = 0.5 * mkt; rf = pd.Series(0.0, idx); base = idx[0] - pd.Timedelta(days=3)
        ev = _ev(strat, bvol, mkt, rf, base, 0.25, 0.19, p_adj=ALL0)
        d = ev['detail']['B0050']
        self.assertEqual(ev['branch'], 'H1')
        if abs(d['strategy']['mdd_daily']) > abs(d['benchmark']['mdd_daily']):
            self.assertFalse(d['cond_mdd_strict']); self.assertFalse(ev['beat'])
            self.assertIn('B0050:W3_strict', ev['failed'])

    def test_low_risk_routes_bvol(self):
        ev = _ev(*self._syn(0.2), 0.05, 0.2)
        self.assertLess(ev['vol_ratio_bvol'], 0.8); self.assertEqual(ev['branch'], 'L')

    def test_stricter_p(self):
        st, bv, b0, rf, base = self._syn(0.7, edge=0.0006)
        raw = B.compare(st, bv, rf, base)
        self.assertTrue(raw['cond_sharpe'])
        hard = B.compare(st, bv, rf, base, p_adj=0.2)
        self.assertFalse(hard['cond_sharpe']); self.assertEqual(hard['p_eff'], 0.2)
        soft = B.compare(st, bv, rf, base, p_adj=1e-9)
        self.assertEqual(soft['p_eff'], max(raw['lw_p_one'], 1e-9)); self.assertEqual(soft['cond_sharpe'], raw['cond_sharpe'])
        st2, bv2, _, rf2, base2 = self._syn(0.7, seed=5, edge=-0.0001)
        self.assertGreater(B.compare(st2, bv2, rf2, base2)['lw_p_one'], 0.05)
        self.assertFalse(B.compare(st2, bv2, rf2, base2, p_adj=1e-6)['cond_sharpe'])

    def test_provisional_without_padj(self):
        ev = _ev(*self._syn(0.7), 0.1, 0.2, p_adj={'BVOL': 0.01, 'B0050': 0.5})
        self.assertFalse(ev['final']); self.assertTrue(ev['verdict'].startswith('暫定'))
        ev2 = _ev(*self._syn(0.7), 0.1, 0.2, p_adj={'BVOL': 0.01, 'B0050': 0.5, 'BVOL_REF': 0.01})
        self.assertTrue(ev2['final'])

    def test_ref_benchmark_w1_required(self):
        """D-016 G-M2：對 B-VOL 全面打贏，但 Sharpe 輸 B-VOL(σ_ref) → 未打贏。"""
        st, bv, b0, rf, base = self._syn(0.7, edge=0.0006)
        rng = np.random.default_rng(41)
        bref = st * 0.6 + 0.0006 + pd.Series(rng.normal(0, 0.0005, len(st)), st.index)   # Sharpe 明顯高於策略的參考基準
        ev = _ev(st, bv, b0, rf, base, 0.12, 0.2, p_adj=ALL0, bref=bref)
        self.assertTrue(ev['detail']['BVOL']['beat'])
        self.assertFalse(ev['detail']['BVOL_REF']['cond_sharpe'])
        self.assertEqual(ev['verdict'], '未打贏'); self.assertIn('BVOL_REF:W1', ev['failed'])

    def test_ex_post_info_only(self):
        D = real(); r = pd.Series(np.random.default_rng(3).normal(0, 0.005, 300), index=D.IDX[-300:])
        o = B.b_vol_ex_post(D, r)
        self.assertIn('只供資訊', o.attrs['note'])


class InputValidation(unittest.TestCase):
    """D-016 G-H2：缺值、交集縮減、VR 非有限一律報錯。"""

    def setUp(self):
        rng = np.random.default_rng(0); self.idx = pd.bdate_range('2019-01-01', periods=600)
        self.s = pd.Series(rng.normal(0.0004, 0.01, 600), self.idx); self.b = pd.Series(rng.normal(0.0003, 0.008, 600), self.idx)
        self.rf = pd.Series(0.00004, self.idx); self.base = self.idx[0] - pd.Timedelta(days=3)

    def test_nan_in_strategy_raises(self):
        s = self.s.copy(); s.iloc[[10, 200]] = np.nan
        with self.assertRaises(B.BenchInputError):
            B.compare(s, self.b, self.rf, self.base)

    def test_dropped_days_raise(self):
        """GOV-02 C8 例：把基準漲最多的 5 天從策略刪掉 → v1.2 靜默縮減，v1.3 報錯。"""
        top = self.b.nlargest(5).index
        with self.assertRaises(B.BenchInputError):
            B.compare(self.s.drop(top), self.b, self.rf, self.base)
        with self.assertRaises(B.BenchInputError):
            B.excess_frame(self.s.drop(top), self.b, self.rf)

    def test_calendar_gap_raises(self):
        cal = self.idx.insert(5, pd.Timestamp('2019-01-05'))                  # 日曆多一天（週六補班）→ 序列缺該日
        with self.assertRaises(B.BenchInputError):
            B.compare(self.s, self.b, self.rf, self.base, calendar=cal)

    def test_branch_nan_raises(self):
        for args in ((float('nan'), 0.2, 0.2, 0.2), (1.0, float('nan'), 0.2, 0.2), (1.0, 0.2, 0.2, float('nan'))):
            with self.assertRaises(B.BenchInputError):
                B.choose_branch(*args)

    def test_evaluate_requires_v13_args(self):
        with self.assertRaises(B.BenchInputError):
            B.evaluate(self.s, self.b, self.b, self.rf, self.base, 0.1, 0.2)

    def test_full_calendar_bench_nan_raises(self):
        b = self.b.copy(); b.iloc[3] = np.nan
        with self.assertRaises(B.BenchInputError):
            B.excess_full_calendar(self.s, b, self.rf, self.idx, self.idx[0], self.idx[-1])
        f = B.excess_full_calendar(self.s.drop(self.idx[3]), self.b, self.rf, self.idx, self.idx[0], self.idx[-1])
        self.assertEqual(int(f['strategy_present'].sum()), 599); self.assertEqual(f['excess'].iloc[3], 0.0)


class LogConventionAndOutputs(unittest.TestCase):
    def test_sigma_0050_log_manual(self):
        D = real(); v = B.sigma_0050(D, '2007-12-31', '2018-12-31')
        lr = np.log(D.e50).diff(); lr = lr[(lr.index > '2007-12-31') & (lr.index <= '2018-12-31')]
        self.assertAlmostEqual(v, lr.std(ddof=1) * math.sqrt(252), places=12)

    def test_sigma_star_log(self):
        idx = pd.bdate_range('2018-01-01', periods=600); r = pd.Series(np.random.default_rng(2).normal(0, 0.012, 600), idx)
        s, n = B.sigma_star_from_returns(r, '2017-12-31', idx[-1])
        self.assertEqual(n, 600); self.assertAlmostEqual(s, np.log1p(r).std(ddof=1) * math.sqrt(252), places=12)

    def test_preoos_sigma(self):
        D = real(); v = B.sigma_0050_preoos(D, '2008-01-02')
        lr = np.log(D.e50).diff(); lr = lr[(lr.index > '2003-06-30') & (lr.index < '2008-01-02')]
        self.assertAlmostEqual(v, lr.std(ddof=1) * math.sqrt(252), places=12)

    def test_voladj_and_risk_match(self):
        idx = pd.bdate_range('2020-01-01', periods=300); rng = np.random.default_rng(4)
        s = pd.Series(rng.normal(0.0005, 0.012, 300), idx); b = pd.Series(rng.normal(0.0003, 0.01, 300), idx); rf = pd.Series(0.0001, idx)
        f = B.excess_frame(s, b, rf, h=1.3)
        np.testing.assert_allclose(f['excess_voladj'].to_numpy(), ((s - rf) - 1.3 * (b - rf)).to_numpy())
        c = B.compare(s, b, rf, idx[0] - pd.Timedelta(days=3), h=1.3)
        for k in ('vol_ratio', 'downside_vol_ratio', 'beta', 'mdd_ratio'):
            self.assertIn(k, c['risk_match'])
        self.assertIn('lw_p_one_pwlag', c); self.assertIn('excess_voladj_t_hac', c)


def _gov_counterexample(D, k, seed, alpha, rf):
    """GOV-02 G-H1 合成反例：r_s＝k×0050＋α＋ε（ε～N(0,0.4%)），訓練 2005～2007、樣本外 2008～2012。"""
    b0 = B.b_0050(D)['ret'].iloc[1:]
    eps = np.random.default_rng(seed).normal(0, 0.004, len(b0))
    rs = k * b0 + alpha + eps
    tr = (rs.index > '2004-12-31') & (rs.index <= '2007-12-31'); oo = (rs.index >= '2008-01-02') & (rs.index <= '2012-12-31')
    return b0, rs, tr, oo


class H1Tightening(unittest.TestCase):
    """D-016 G-H1 回歸測試（GOV-02 反例，k＝0.90～1.30，種子 7／8／9，α 0.04%／0.06%）＋ v1.3 只會更嚴。"""

    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location('benchlib_v12', str(HERE / 'benchlib_v12.py'))
        cls.V12 = importlib.util.module_from_spec(spec); spec.loader.exec_module(cls.V12)
        D = B.Data('2004-12-31'); D12 = cls.V12.Data('2004-12-31')
        rf = pd.Series(D.rf, index=D.IDX); cal = D.IDX
        s50 = B.sigma_0050(D, '2004-12-31', '2007-12-31'); pre = B.sigma_0050_preoos(D, '2008-01-02')
        s50_12 = cls.V12.sigma_0050(D12, '2004-12-31', '2007-12-31')
        base = pd.Timestamp('2007-12-31'); rows = []
        for seed in (7, 8, 9):
            for alpha in (0.0004, 0.0006):
                for k in (0.90, 0.95, 1.00, 1.05, 1.10, 1.15, 1.20, 1.25, 1.30):
                    b0, rs, tr, oo = _gov_counterexample(D, k, seed, alpha, rf)
                    sig = B.log_vol(rs[tr]); sig12 = float(rs[tr].std(ddof=1) * math.sqrt(252))
                    bv = B.b_vol(D, sig)['ret'].iloc[1:]; bref = B.b_vol(D, B.sigma_ref(sig, s50))['ret'].iloc[1:]
                    ev = B.evaluate(rs[oo], bv[oo], b0[oo], rf, base, sig, s50, p_adj=ALL0, bvol_ref_ret=bref[oo],
                                    sigma_0050_preoos=pre, calendar=cal)
                    bv12 = cls.V12.b_vol(D12, sig12)['ret'].iloc[1:]
                    ev12 = cls.V12.evaluate(rs[oo], bv12[oo], b0[oo], rf, base, sig12, s50_12, p_adj={'BVOL': 0.0, 'B0050': 0.0})
                    d0 = ev['detail']['B0050']
                    rows.append(dict(seed=seed, alpha=alpha, k=k, branch13=ev['branch'], beat13=ev['beat'], branch12=ev12['branch'],
                                     beat12=ev12['verdict'] == '打贏', mdd_s=d0['strategy']['mdd_daily'], mdd_0050=d0['benchmark']['mdd_daily']))
        cls.rows = pd.DataFrame(rows)
        cls.rows.to_csv(HERE / 'out' / 'h1_counterexample_v13.csv', index=False, float_format='%.5f') if (HERE / 'out').exists() else None

    def test_v12_flip_reproduced(self):
        """先確認反例在 v1.2 下確實存在（k 較高打贏、k 0.90 未打贏）。"""
        r = self.rows
        flips = 0
        for (sd, a), g in r.groupby(['seed', 'alpha']):
            g = g.sort_values('k')
            if not g['beat12'].iloc[0] and g['beat12'].iloc[1:].any():
                flips += 1
        self.assertGreaterEqual(flips, 4)

    def test_no_winner_deeper_than_0050(self):
        r = self.rows[self.rows['beat13']]
        self.assertTrue((r['mdd_s'].abs() <= r['mdd_0050'].abs() + 1e-12).all())

    def test_v13_winners_subset_of_v12(self):
        r = self.rows
        self.assertFalse((r['beat13'] & ~r['beat12']).any())
        self.assertLessEqual(int(r['beat13'].sum()), int(r['beat12'].sum()))


class StrictnessVsV12(unittest.TestCase):
    """D-016 總則：v1.2 判「未打贏」的情境，v1.3 不得判「打贏」。
    (1) 規則層：大量合成情境（分支涵蓋 S／H1／H2／L），以同一組輸入序列比較 v1.2 evaluate 與 v1.3 evaluate。
    (2) 一站式 judge：v1.3 另含 v1.2 底線（with_v12_floor），在真實日曆上逐案驗證。"""

    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location('benchlib_v12', str(HERE / 'benchlib_v12.py'))
        cls.V12 = importlib.util.module_from_spec(spec); spec.loader.exec_module(cls.V12)

    def test_rule_level_random(self):
        rng = np.random.default_rng(2026); n_bad = 0; n12 = n13 = 0; branches = set()
        for i in range(160):
            T = int(rng.choice([750, 1250, 1900])); idx = pd.bdate_range('2012-01-02', periods=T)
            mkt = rng.normal(0.0003, rng.choice([0.008, 0.012, 0.018]), T)
            k = float(rng.choice([0.3, 0.6, 0.9, 1.1, 1.4, 1.8]))
            st = pd.Series(k * mkt + rng.normal(rng.choice([0.0, 0.0003, 0.0008]), 0.004, T), idx)
            b0 = pd.Series(mkt, idx); bv = pd.Series(float(rng.choice([0.5, 0.7, 0.9])) * mkt, idx)
            bref = pd.Series(float(rng.choice([0.4, 0.6])) * mkt + rng.normal(0, 0.0005, T), idx)
            rf = pd.Series(0.00004, idx); base = idx[0] - pd.Timedelta(days=3)
            ss = float(rng.choice([0.05, 0.12, 0.2, 0.3])); s50 = float(rng.choice([0.17, 0.2, 0.22])); pre = float(rng.choice([s50, 0.195, 0.23]))
            pa = float(rng.choice([0.0, 0.01, 0.2]))
            ev12 = self.V12.evaluate(st, bv, b0, rf, base, ss, s50, p_adj={'BVOL': pa, 'B0050': pa})
            ev13 = B.evaluate(st, bv, b0, rf, base, ss, s50, p_adj={'BVOL': pa, 'B0050': pa, 'BVOL_REF': pa},
                              bvol_ref_ret=bref, sigma_0050_preoos=pre, calendar=idx)
            w12 = ev12['verdict'] == '打贏'; w13 = ev13['beat']; branches.add(ev13['branch'])
            n12 += w12; n13 += w13
            if w13 and not w12:
                n_bad += 1
        self.assertEqual(n_bad, 0)
        self.assertGreaterEqual(len(branches), 3)
        self.assertLessEqual(n13, n12)

    def test_judge_floor_real_calendar(self):
        D = real(); b0 = B.b_0050(D)['ret'].iloc[1:]; rng = np.random.default_rng(5)
        for k, a in ((0.6, 0.0003), (1.2, 0.0006)):
            rs = k * b0 + (1 - k) * pd.Series(D.rf, index=D.IDX).reindex(b0.index) + a + rng.normal(0, 0.004, len(b0))
            out = B.judge(rs, '2007-12-31', '2018-12-31', '2019-01-02', '2026-11-20', p_adj=ALL0, with_sensitivity=False, D=D)
            if out['v12_floor']['beat'] is False:
                self.assertFalse(out['beat'])
            self.assertEqual(out['beat'], all(v['beat'] for v in out['variants'].values()) and out['v12_floor']['beat'])


class DualSigmaPath(unittest.TestCase):
    """D-016 G-M3：訓練段 <504 日走宣告值；≥126 日時另以實現值建基準，兩者都要打贏。"""

    def test_dual_variants(self):
        D = real(); b0 = B.b_0050(D)['ret'].iloc[1:]
        rs = 0.7 * b0[b0.index >= '2017-01-03'] + 0.0003
        out = B.judge(rs, '2016-12-30', '2017-12-29', '2018-01-02', '2026-11-20', declared_sigma=0.12, p_adj=ALL0,
                      with_sensitivity=False, D=D)
        self.assertEqual(set(out['variants']), {'declared', 'realized_short'})
        self.assertEqual(out['beat'], all(v['beat'] for v in out['variants'].values()) and out['v12_floor']['beat'])
        short = B.judge(rs, '2016-12-30', '2017-03-31', '2017-04-05', '2026-11-20', declared_sigma=0.12, with_sensitivity=False, D=D)
        self.assertEqual(set(short['variants']), {'declared'})
        with self.assertRaises(B.BenchInputError):
            B.judge(rs, '2016-12-30', '2017-12-29', '2018-01-02', '2026-11-20', with_sensitivity=False, D=D)

    def test_judge_sensitivity_flags(self):
        D = real(); b0 = B.b_0050(D)['ret'].iloc[1:]
        rs = 0.8 * b0 + 0.0002
        out = B.judge(rs, '2007-12-31', '2018-12-31', '2019-01-02', '2026-11-20', D=D)
        ev = out['variants']['realized']
        self.assertEqual(set(ev['sensitivity_w1_p']), {'L42', 'L126', 'W', 'open_t1', 'PW_lag'})
        self.assertIn(ev['sensitive_to_benchmark_params'], (True, False))
        self.assertTrue(out['verdict'].startswith('暫定'))


class SlowSize(unittest.TestCase):
    """C6／S4：W1 在虛無下的單尾 5% 拒絕率須在 4%～7%（固定種子、每格 600 次）。"""

    def test_lw_size(self):
        for scen, seed in (('iid', 101), ('garch', 202)):
            rng = np.random.default_rng(seed); rej = 0; n = 600; T = 1000
            for _ in range(n):
                z1 = rng.standard_normal(T + 100); z2 = 0.7 * z1 + math.sqrt(1 - 0.49) * rng.standard_normal(T + 100)
                if scen == 'garch':
                    h = np.ones(T + 100); e = z1.copy()
                    for t in range(1, T + 100):
                        h[t] = 0.02 + 0.08 * e[t - 1] ** 2 + 0.9 * h[t - 1]; e[t] = math.sqrt(h[t]) * z1[t]
                    sc = np.sqrt(h); z1, z2 = z1 * sc, z2 * sc
                m = 0.6 / math.sqrt(252) * 0.01
                rej += B.sharpe_diff_lw(m + 0.01 * z2[100:], m + 0.01 * z1[100:])['p_one'] < 0.05
            self.assertGreaterEqual(rej / n, 0.04, scen); self.assertLessEqual(rej / n, 0.07, scen)


class RealSeries(unittest.TestCase):
    def test_b0050_matches_index(self):
        """B-0050 扣掉一次買進成本後，淨值比例應等於 0050 含息指數比例（2008-01-02 收盤起）。"""
        D = real(); o = B.b_0050(D)
        t1 = D.t0 + 1
        ratio_nav = o['nav'].iloc[-1] / o['nav'].iloc[1]; ratio_idx = D.C[-1] / D.C[t1]
        self.assertAlmostEqual(ratio_nav / ratio_idx, 1.0, places=10)

    def test_arbitrary_base_date(self):
        """非月底基期：基期全現金，次一交易日建倉，曝險＝基期當日 σ̂ 決定。"""
        D = B.Data('2019-01-15'); o = B.b_vol(D, 0.15)
        v = B.realized_vol(D.IDX, D.e50)[D.t0]
        self.assertEqual(o['x'].iloc[0], 0.0)
        self.assertAlmostEqual(o['x'].iloc[1], min(1.0, 0.15 / v), places=12)

    def test_static_k_matches(self):
        D = real(); k = B.b_static_match(D, 0.15)
        v = B.b_static(D, k)['ret'].iloc[1:].std(ddof=1) * math.sqrt(252)
        self.assertAlmostEqual(v, 0.15, places=4)


if __name__ == '__main__':
    unittest.main(verbosity=2)
