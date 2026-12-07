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


class V11Routing(unittest.TestCase):
    """v1.1（DECISIONS D-004／D-005）：基準選擇分支、取消「無法判定」、原始 p 與校正 p 取較嚴者。"""

    def _syn(self, scale, seed=0, edge=0.0):
        rng = np.random.default_rng(seed); T = 2500
        idx = pd.bdate_range('2015-01-01', periods=T)
        mkt = rng.normal(0.0004, 0.012, T)
        bvol = pd.Series(0.7 * mkt, idx); b0050 = pd.Series(mkt, idx)
        strat = pd.Series(scale * mkt + rng.normal(edge, 0.004, T), idx)
        rf = pd.Series(0.00004, idx)
        return strat, bvol, b0050, rf, idx[0] - pd.Timedelta(days=3)

    def test_choose_branch_table(self):
        self.assertEqual(B.choose_branch(1.0, 0.15, 0.20)[0], 'S')
        self.assertEqual(B.choose_branch(0.8, 0.15, 0.20)[0], 'S')          # 邊界含
        self.assertEqual(B.choose_branch(1.25, 0.30, 0.20)[0], 'S')
        self.assertEqual(B.choose_branch(1.30, 0.25, 0.20), ('H1', 'B0050', ['B0050'], ['BVOL']))
        self.assertEqual(B.choose_branch(1.30, 0.20, 0.20)[0], 'H1')        # σ*＝0050 訓練段波動 → H1（≥）
        self.assertEqual(B.choose_branch(1.30, 0.15, 0.20), ('H2', 'BVOL', ['BVOL', 'B0050'], []))
        self.assertEqual(B.choose_branch(0.70, 0.05, 0.20), ('L', 'BVOL', ['BVOL'], []))
        self.assertEqual(B.choose_branch(1.0, 0.15, 0.20)[3], [])

    def test_never_undetermined(self):
        for scale in (0.2, 0.7, 1.5, 3.0):
            for ss in (0.05, 0.30):
                ev = B.evaluate(*self._syn(scale), sigma_star=ss, sigma_0050_train=0.2, p_adj={'BVOL': 0.01, 'B0050': 0.01})
                self.assertIn(ev['verdict'], ('打贏', '未打贏'))
                self.assertNotIn('無法判定', str(ev['verdict']))
                for k in ('BVOL', 'B0050'):
                    self.assertIn(ev['detail'][k]['verdict'], ('打贏', '未打贏'))

    def test_high_risk_routes(self):
        st, bv, b0, rf, base = self._syn(2.0, edge=0.0008)
        ev1 = B.evaluate(st, bv, b0, rf, base, sigma_star=0.40, sigma_0050_train=0.20, p_adj={'BVOL': 0.0, 'B0050': 0.0})
        self.assertGreater(ev1['vol_ratio_bvol'], 1.25)
        self.assertEqual(ev1['branch'], 'H1'); self.assertEqual(ev1['required'], ['B0050']); self.assertEqual(ev1['sharpe_only'], ['BVOL'])
        self.assertEqual(ev1['verdict'] == '打贏', ev1['detail']['B0050']['beat'] and ev1['detail']['BVOL']['cond_sharpe'])
        ev2 = B.evaluate(st, bv, b0, rf, base, sigma_star=0.10, sigma_0050_train=0.20, p_adj={'BVOL': 0.0, 'B0050': 0.0})
        self.assertEqual(ev2['branch'], 'H2')
        self.assertEqual(ev2['verdict'] == '打贏', ev2['detail']['BVOL']['beat'] and ev2['detail']['B0050']['beat'])

    def test_h1_beats_b0050_but_loses_sharpe_to_bvol(self):
        """D-006：H1 下全面打贏 B-0050，但 Sharpe 輸 B-VOL → 未打贏。"""
        rng = np.random.default_rng(11); T = 2500
        idx = pd.bdate_range('2015-01-01', periods=T)
        mkt = rng.normal(0.0002, 0.012, T)
        b0050 = pd.Series(mkt, idx)
        bvol = pd.Series(0.5 * mkt + 0.0004 + rng.normal(0, 0.001, T), idx)   # 高 Sharpe、低波動的 B-VOL
        strat = pd.Series(1.6 * mkt + 0.0004 + rng.normal(0, 0.003, T), idx)   # 高風險，Sharpe 勝 0050、輸 B-VOL
        rf = pd.Series(0.00004, idx); base = idx[0] - pd.Timedelta(days=3)
        ev = B.evaluate(strat, bvol, b0050, rf, base, sigma_star=0.30, sigma_0050_train=0.20, p_adj={'BVOL': 0.0, 'B0050': 0.0})
        self.assertEqual(ev['branch'], 'H1')
        self.assertTrue(ev['detail']['B0050']['beat'])                         # 全面打贏 B-0050（W1～W3）
        self.assertFalse(ev['detail']['BVOL']['cond_sharpe'])                  # Sharpe 輸 B-VOL
        self.assertEqual(ev['verdict'], '未打贏')

    def test_h1_bvol_w2_w3_not_required(self):
        """D-006：H1 時對 B-VOL 只要求 W1。構造：策略≈0050＋穩定超額（全面打贏 B-0050、Sharpe 顯著勝 B-VOL），
        但 B-VOL＝0.5×0050 回撤遠小 → 對 B-VOL 的 W3 不成立，判定仍須為「打贏」。"""
        rng = np.random.default_rng(21); T = 2500
        idx = pd.bdate_range('2015-01-01', periods=T)
        mkt = pd.Series(rng.normal(0.0003, 0.012, T), idx)
        strat = mkt + 0.0006 + pd.Series(rng.normal(0, 0.002, T), idx)
        bvol = 0.5 * mkt; rf = pd.Series(0.00004, idx); base = idx[0] - pd.Timedelta(days=3)
        ev = B.evaluate(strat, bvol, mkt, rf, base, sigma_star=0.25, sigma_0050_train=0.19, p_adj={'BVOL': 0.0, 'B0050': 0.0})
        self.assertEqual(ev['branch'], 'H1')
        self.assertTrue(ev['detail']['B0050']['beat'])
        self.assertTrue(ev['detail']['BVOL']['cond_sharpe'])
        self.assertFalse(ev['detail']['BVOL']['cond_mdd'])                     # 對 B-VOL 的 W3 不成立
        self.assertFalse(ev['detail']['BVOL']['beat'])                         # 若照 S 規則全面要求 B-VOL 會是未打贏
        self.assertEqual(ev['verdict'], '打贏')                                # D-006：W2／W3 對 B-VOL 不要求

    def test_low_risk_routes_bvol(self):
        ev = B.evaluate(*self._syn(0.2), sigma_star=0.05, sigma_0050_train=0.2)
        self.assertLess(ev['vol_ratio_bvol'], 0.8); self.assertEqual(ev['branch'], 'L'); self.assertEqual(ev['required'], ['BVOL'])

    def test_stricter_p(self):
        st, bv, b0, rf, base = self._syn(0.7, edge=0.0006)
        raw = B.compare(st, bv, rf, base)
        self.assertTrue(raw['cond_sharpe'])                                  # 合成資料原始 p 顯著
        hard = B.compare(st, bv, rf, base, p_adj=0.2)
        self.assertFalse(hard['cond_sharpe']); self.assertEqual(hard['p_eff'], 0.2)
        soft = B.compare(st, bv, rf, base, p_adj=1e-9)
        self.assertEqual(soft['p_eff'], max(raw['lw_p_one'], 1e-9))          # 校正 p 較小不得放寬（取 max）
        self.assertEqual(soft['cond_sharpe'], raw['cond_sharpe'])
        st2, bv2, _, rf2, base2 = self._syn(0.7, seed=5, edge=-0.0001)
        weak = B.compare(st2, bv2, rf2, base2)
        self.assertGreater(weak['lw_p_one'], 0.05)                            # 原始 p 不顯著時，再小的校正 p 也不能讓它通過
        self.assertFalse(B.compare(st2, bv2, rf2, base2, p_adj=1e-6)['cond_sharpe'])
        hard2 = B.compare(st, bv, rf, base, p_adj=raw['lw_p_one'] * 0.5)
        self.assertEqual(hard2['cond_sharpe'], raw['cond_sharpe'])

    def test_provisional_without_padj(self):
        ev = B.evaluate(*self._syn(0.7), sigma_star=0.1, sigma_0050_train=0.2, p_adj={'BVOL': 0.01})
        self.assertFalse(ev['final']); self.assertTrue(ev['verdict'].startswith('暫定'))
        ev2 = B.evaluate(*self._syn(0.7), sigma_star=0.1, sigma_0050_train=0.2, p_adj={'BVOL': 0.01, 'B0050': 0.5})
        self.assertTrue(ev2['final'])

    def test_ex_post_info_only(self):
        D = real(); r = pd.Series(np.random.default_rng(3).normal(0, 0.005, 300), index=D.IDX[-300:])
        o = B.b_vol_ex_post(D, r)
        self.assertIn('只供資訊', o.attrs['note'])
        self.assertAlmostEqual(o['x'].max(), min(1.0, o['x'].max()))

    def test_sigma_0050_manual(self):
        D = real(); v = B.sigma_0050(D, '2007-12-31', '2018-12-31')
        r = D.e50.pct_change(); r = r[(r.index > '2007-12-31') & (r.index <= '2018-12-31')]
        self.assertAlmostEqual(v, r.std(ddof=1) * math.sqrt(252), places=12)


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
