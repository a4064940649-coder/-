#!/usr/bin/env python3
"""BENCH-01 單元測試（v1.5）。python3 -I -B benchmark/test_benchlib.py（unittest）。只讀既有檔；只寫 out/h1_counterexample_v14.csv 與系統暫存目錄（自動刪除）。"""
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
        t = int(np.searchsorted(D.IDX.values, np.datetime64('2016-07-01'), 'left'))   # v1.4：區間起點在 6 月者用 5 月值
        np.testing.assert_array_equal(a[:t + 1], b[:t + 1])
        self.assertFalse(np.array_equal(a[:t + 30], b[:t + 30]))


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
        rm = pd.Series([0.01], index=pd.PeriodIndex([pd.Period('2018-12', 'M')]))      # v1.4：區間起點 2019-01 用 2018-12 牌告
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
    """內部 _evaluate（v1.4 起非公開）的測試捷徑：B-VOL_REF 預設與 B-VOL 相同序列；σ0050_preOOS 預設＝σ0050_train；日曆＝序列本身日期。"""
    return B._evaluate(st, bv, b0, rf, base, ss, s50, p_adj=p_adj, bvol_ref_ret=bv if bref is None else bref,
                      sigma_0050_preoos=s50 if pre is None else pre, calendar=st.index, h=h)


ALL0 = {'BVOL': 0.0, 'B0050': 0.0, 'BVOL_REF': 0.0}


def J(s, *a, **k):
    """v1.5 judge：自動帶入 PREREG 凍結的策略首日與完整序列 sha256（＝序列本身）。"""
    return B.judge(s, *a, strategy_start=s.index[0], strategy_sha256=B.series_sha256(s), **k)


def JF(s, *a, p_adj, **k):
    """v1.5 定版判定的測試流程：先跑 judge 取 judge_core_sha256 → 寫一個「定版」p_adj_pipeline 輸出（綁定該值）→ 附 p_adj_source 重跑。"""
    import tempfile, json
    j0 = J(s, *a, p_adj=p_adj, **k)
    with tempfile.TemporaryDirectory() as T:
        fp = Path(T) / 'pipeline.json'
        fp.write_text(json.dumps({'status': '定版', 'p_adj_final': {x: float(v) for x, v in p_adj.items()},
                                  'judge_core_sha256': j0['judge_core_sha256']}), encoding='utf-8')
        j1 = J(s, *a, p_adj=p_adj, p_adj_source={'path': str(fp), 'sha256': B.file_sha256(fp)}, **k)
    assert j1['judge_core_sha256'] == j0['judge_core_sha256'] and j1['final'], j1['p_adj_source']
    return j1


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
                self.assertIn(ev['beat'], (True, False))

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
        self.assertEqual(ev2['beat'], ev2['detail']['BVOL']['w123'] and ev2['detail']['B0050']['w123'] and ev2['detail']['BVOL_REF']['cond_sharpe'])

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
        self.assertFalse(ev['beat'])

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
        self.assertFalse(ev['padj_complete'])
        ev2 = _ev(*self._syn(0.7), 0.1, 0.2, p_adj={'BVOL': 0.01, 'B0050': 0.5, 'BVOL_REF': 0.01})
        self.assertTrue(ev2['padj_complete'])

    def test_ref_benchmark_w1_required(self):
        """D-016 G-M2：對 B-VOL 全面打贏，但 Sharpe 輸 B-VOL(σ_ref) → 未打贏。"""
        st, bv, b0, rf, base = self._syn(0.7, edge=0.0006)
        rng = np.random.default_rng(41)
        bref = st * 0.6 + 0.0006 + pd.Series(rng.normal(0, 0.0005, len(st)), st.index)   # Sharpe 明顯高於策略的參考基準
        ev = _ev(st, bv, b0, rf, base, 0.12, 0.2, p_adj=ALL0, bref=bref)
        self.assertTrue(ev['detail']['BVOL']['w123'])
        self.assertFalse(ev['detail']['BVOL_REF']['cond_sharpe'])
        self.assertFalse(ev['beat']); self.assertIn('BVOL_REF:W1', ev['failed'])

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
            B._evaluate(self.s, self.b, self.b, self.rf, self.base, 0.1, 0.2)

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
                    ev = B._evaluate(rs[oo], bv[oo], b0[oo], rf, base, sig, s50, p_adj=ALL0, bvol_ref_ret=bref[oo],
                                    sigma_0050_preoos=pre, calendar=cal)
                    bv12 = cls.V12.b_vol(D12, sig12)['ret'].iloc[1:]
                    ev12 = cls.V12.evaluate(rs[oo], bv12[oo], b0[oo], rf, base, sig12, s50_12, p_adj={'BVOL': 0.0, 'B0050': 0.0})
                    d0 = ev['detail']['B0050']
                    rows.append(dict(seed=seed, alpha=alpha, k=k, branch13=ev['branch'], beat13=ev['beat'], branch12=ev12['branch'],
                                     beat12=ev12['verdict'] == '打贏', mdd_s=d0['strategy']['mdd_daily'], mdd_0050=d0['benchmark']['mdd_daily']))
        cls.rows = pd.DataFrame(rows)
        cls.rows.to_csv(HERE / 'out' / 'h1_counterexample_v14.csv', index=False, float_format='%.5f') if (HERE / 'out').exists() else None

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
            ev13 = B._evaluate(st, bv, b0, rf, base, ss, s50, p_adj={'BVOL': pa, 'B0050': pa, 'BVOL_REF': pa},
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
            out = JF(rs, '2007-12-31', '2018-12-31', '2019-01-02', '2026-11-20', p_adj=ALL0, with_sensitivity=False)
            if out['floors']['v1.2']['beat'] is False or out['floors']['v1.3']['beat'] is False:
                self.assertFalse(out['beat'])
            self.assertEqual(out['beat'], all(v['beat'] for v in out['variants'].values()) and out['floors']['v1.2']['beat']
                             and out['floors']['v1.3']['beat'])


class DualSigmaPath(unittest.TestCase):
    """D-016 G-M3：訓練段 <504 日走宣告值；≥126 日時另以實現值建基準，兩者都要打贏。"""

    def test_dual_variants(self):
        D = real(); b0 = B.b_0050(D)['ret'].iloc[1:]
        rs = 0.7 * b0[b0.index >= '2017-01-03'] + 0.0003
        out = JF(rs, '2016-12-30', '2017-12-29', '2018-01-02', '2026-11-20', declared_sigma=0.12, p_adj=ALL0,
                      with_sensitivity=False)
        self.assertEqual(set(out['variants']), {'declared', 'realized_preoos'})          # v1.3 的 realized_short 改名
        self.assertEqual(out['beat'], all(v['beat'] for v in out['variants'].values()) and out['floors']['v1.2']['beat']
                         and out['floors']['v1.3']['beat'])
        short = J(rs, '2016-12-30', '2017-03-31', '2017-04-05', '2026-11-20', declared_sigma=0.12, with_sensitivity=False)
        self.assertEqual(set(short['variants']), {'declared', 'ex_post'})              # v1.4：樣本外前 <126 日 → 加事後組（只更嚴）
        with self.assertRaises(B.BenchInputError):
            J(rs, '2016-12-30', '2017-12-29', '2018-01-02', '2026-11-20', with_sensitivity=False)

    def test_judge_sensitivity_flags(self):
        D = real(); b0 = B.b_0050(D)['ret'].iloc[1:]
        rs = 0.8 * b0 + 0.0002
        out = J(rs, '2007-12-31', '2018-12-31', '2019-01-02', '2026-11-20')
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


# ================================================================ v1.4（D-019：MON-58 G1～G14、C3-H (a)(b)）
def _mon_synth(k, alpha, sd=0.004, seed=7, start='2010-01-04', end='2026-11-20'):
    """MON-58 manip_probe.py 的合成策略：r_s＝k·r_0050＋(1−k)·rf＋α＋ε（只用 0050）。"""
    D = real(); cal = D.IDX
    e50r = pd.Series(np.r_[np.nan, D.C[1:] / D.C[:-1] - 1], index=cal); rf = pd.Series(D.rf, index=cal)
    r = e50r.loc[start:end]; eps = np.random.default_rng(seed).normal(0, sd, len(r))
    return (k * r + (1 - k) * rf.loc[r.index] + alpha + eps).astype(float)


def _mon_drift():
    """MON-58 manip_probe2.py：風險漂移（訓練段 k＝0.6、樣本外 k＝1.0）＋α 0.03%＋ε。"""
    D = real(); cal = D.IDX
    e50r = pd.Series(np.r_[np.nan, D.C[1:] / D.C[:-1] - 1], index=cal); rf = pd.Series(D.rf, index=cal)
    r = e50r.loc['2010-01-04':'2026-11-20']; rng = np.random.default_rng(21)
    k = np.where(r.index <= pd.Timestamp('2017-12-29'), 0.6, 1.0)
    return (k * r + (1 - k) * rf.loc[r.index] + 0.0003 + rng.normal(0, 0.003, len(r))).astype(float)


TR0, TR1, OO0, OO1 = '2009-12-31', '2017-12-29', '2018-01-02', '2026-11-20'
P001 = {'BVOL': 0.001, 'B0050': 0.001, 'BVOL_REF': 0.001}


class MON58Regressions(unittest.TestCase):
    """MON-58 稽核實例逐項重現（evidence/manip.json、manip2.json）。"""

    def test_G1_nan_padj_never_final(self):
        s = _mon_synth(0.75, 0.00035)
        hi = JF(s, TR0, TR1, OO0, OO1, p_adj={'BVOL': 0.4, 'B0050': 0.4, 'BVOL_REF': 0.4}, with_sensitivity=False)
        self.assertTrue(hi['final']); self.assertEqual(hi['verdict'], '未打贏'); self.assertFalse(hi['beat'])
        for pa in ({'BVOL': float('nan'), 'B0050': float('nan'), 'BVOL_REF': float('nan')},       # A2：v1.3 判定版「打贏」
                   {'BVOL': 0.0, 'B0050': 0.0, 'BVOL_REF': float('nan')},
                   {'BVOL': None, 'B0050': None, 'BVOL_REF': None},
                   {'BVOL': 0.0, 'B0050': 0.0}, None):
            j = J(s, TR0, TR1, OO0, OO1, p_adj=pa, with_sensitivity=False)
            self.assertFalse(j['final']); self.assertIsNone(j['beat']); self.assertTrue(j['verdict'].startswith('暫定'))
        for bad in ({'BVOL': 0.0, 'B0050': 0.0, 'BVOL_REF': 0.0, 'BVOLREF': 0.0}, {'BVOL': 1.5, 'B0050': 0.0, 'BVOL_REF': 0.0},
                    {'BVOL': 'x', 'B0050': 0.0, 'BVOL_REF': 0.0}, {'BVOL': float('inf'), 'B0050': 0.0, 'BVOL_REF': 0.0}, [0.1]):
            with self.assertRaises(B.BenchInputError):
                J(s, TR0, TR1, OO0, OO1, p_adj=bad, with_sensitivity=False)
        idx = pd.bdate_range('2020-01-01', periods=300); rng = np.random.default_rng(1)
        a = pd.Series(rng.normal(0.001, 0.01, 300), idx); b = pd.Series(rng.normal(0, 0.01, 300), idx); rf = pd.Series(0.0, idx)
        c = B.compare(a, b, rf, idx[0] - pd.Timedelta(days=3), p_adj=float('nan'))
        self.assertTrue(c['p_adj_missing']); self.assertIsNone(c['p_adj'])

    def test_G2_no_alpha_no_floor_switch_and_audit_fields(self):
        import inspect
        params = set(inspect.signature(B.judge).parameters)
        self.assertEqual(params, {'strategy_ret', 'train_start', 'train_end', 'oos_start', 'oos_end', 'strategy_start', 'strategy_sha256',
                                  'declared_sigma', 'p_adj', 'p_adj_source', 'with_sensitivity', 'data_ext'})
        s = _mon_synth(0.75, 0.0002)
        pa = {'BVOL': 0.4, 'B0050': 0.4, 'BVOL_REF': 0.4}
        with self.assertRaises(TypeError):
            J(s, TR0, TR1, OO0, OO1, p_adj=pa, alpha=0.5, with_sensitivity=False)          # B1：v1.3 以 alpha 0.5 翻成打贏
        with self.assertRaises(TypeError):
            J(s, TR0, TR1, OO0, OO1, p_adj=pa, with_v12_floor=False, with_sensitivity=False)
        j = JF(s, TR0, TR1, OO0, OO1, p_adj=pa, with_sensitivity=False)
        self.assertEqual(j['verdict'], '未打贏'); self.assertEqual(j['alpha'], 0.05)
        self.assertTrue(j['floors']['enabled']); self.assertIn('v1.3', j['floors']); self.assertIn('v1.2', j['floors'])
        sh = j['sha256']
        self.assertEqual(sh['strategy_ret'], B.series_sha256(s))
        for f in ('benchlib.py', 'benchlib_v14.py', 'benchlib_v13.py', 'benchlib_v12.py'):
            self.assertEqual(sh[f], B.file_sha256(HERE / f))
        self.assertEqual(sh['benchlib_v14.py'], '9a2ff4711210e306e74be022955cdf2d34504023cddbb43fefa2718f7cdaf900')
        self.assertIn('v1.4', j['floors'])
        self.assertEqual(sh['benchlib_v12.py'], '83a95957ea1e83c7c0aeaef8e667a6295af49b076995ec9fdf0519ba0a85fd2e')
        self.assertEqual(sh['benchlib_v13.py'], '2ec9a540648ac4fa8c2e93b5a304cb8b4d9032c77a7fe8697ec9a234e020a62c')
        for k in ('rf', 'b0050', 'realized:bvol', 'realized:bvol_ref', 'e50', 'trading_days', 'rate'):
            self.assertIn(k, sh)
        import json
        self.assertEqual(json.loads(B.judge_json(j))['alpha'], 0.05)

    def test_G3_evaluate_not_public(self):
        self.assertFalse(hasattr(B, 'evaluate'))
        st, bv, b0 = _mon_drift(), None, None
        j = JF(st, TR0, TR1, OO0, OO1, p_adj=P001, with_sensitivity=False)        # 誠實：H2 未打贏（BVOL:W3）
        self.assertEqual(j['variants']['realized']['branch'], 'H2'); self.assertEqual(j['verdict'], '未打贏')
        idx = pd.bdate_range('2020-01-01', periods=300); rng = np.random.default_rng(2)
        a = pd.Series(rng.normal(0.001, 0.01, 300), idx); b = pd.Series(rng.normal(0, 0.01, 300), idx); rf = pd.Series(0.0, idx)
        ev = B._evaluate(a, b, b * 1.01, rf, idx[0] - pd.Timedelta(days=3), 0.15, 0.2, bvol_ref_ret=b, sigma_0050_preoos=0.2, calendar=idx)
        self.assertNotIn('verdict', ev); self.assertNotIn('final', ev)
        self.assertNotIn('verdict', B.compare(a, b, rf, idx[0] - pd.Timedelta(days=3)))

    def test_G4_overlap_and_window_errors(self):
        s = _mon_synth(0.75, 0.00035)
        for args in ((TR0, '2022-12-30', OO0, OO1), (TR0, OO0, OO0, OO1), (TR0, TR1, OO0, '2027-01-04'), (TR0, TR1, '2008-01-02', OO1),
                     (TR1, TR0, OO0, OO1), (TR0, TR1, OO1, OO0)):
            with self.assertRaises(B.BenchInputError):
                J(s, *args, p_adj=P001, with_sensitivity=False)

    def test_G4_short_declared_training_cannot_win(self):
        """manip_probe2：同一風險漂移序列，訓練段宣告成 84 日（2017-08-31 起）或 103 日（2017-08-04 起）＋宣告 σ*。
        v1.3 判打贏（0.18、0.21），v1.4 必須未打贏（樣本外前 8 年資料一律建 realized_preoos 組）。"""
        s = _mon_drift(); v13_won = 0
        for st, n in (('2017-08-31', 84), ('2017-08-04', 103)):
            for dec in (0.14, 0.18, 0.21):
                j = JF(s, st, TR1, OO0, OO1, declared_sigma=dec, p_adj=P001, with_sensitivity=False)
                self.assertEqual(j['n_train_days'], n); self.assertTrue(j['final'])
                self.assertIn('realized_preoos', j['variants'])
                self.assertEqual(j['verdict'], '未打贏'); self.assertFalse(j['beat'])
                v13_won += j['floors']['v1.3']['beat']
        self.assertGreaterEqual(v13_won, 4)              # v1.3 確實有洞，v1.4 已堵住

    def test_G10_fullcal_limits(self):
        D = real(); cal = D.IDX; cs = cal[(cal >= OO0) & (cal <= OO1)]
        s = _mon_synth(0.75, 0.00035).loc[OO0:OO1]; b = B.b_0050(B.Data(TR1))['ret'].reindex(cs); rf = pd.Series(D.rf, index=cal)
        sm = s.drop(s.sample(frac=0.30, random_state=1).index)                   # manip_probe G：30% 缺日
        with self.assertRaises(B.BenchInputError):
            B.excess_full_calendar(sm, b, rf, cal, OO0, OO1)
        with self.assertRaises(B.BenchInputError):                               # 連續 6 日
            B.excess_full_calendar(s.drop(cs[100:106]), b, rf, cal, OO0, OO1)
        f = B.excess_full_calendar(s.drop(cs[100:105]).drop(cs[[300, 900, 1500]]), b, rf, cal, OO0, OO1, h=1.2)
        self.assertEqual(int((f['strategy_present'] == 0).sum()), 8); self.assertEqual(f.attrs['max_missing_run'], 5)
        self.assertIn('excess_voladj', f.columns); self.assertEqual(f['excess_voladj'].iloc[100], 0.0)
        n = len(cs); k = int(0.02 * n) + 1
        drop = cs[np.arange(0, n, n // k)[:k]]
        with self.assertRaises(B.BenchInputError):                               # 零星但 >2%
            B.excess_full_calendar(s.drop(drop), b, rf, cal, OO0, OO1)

    def test_G12_calendar_crosscheck(self):
        before = (B.file_sha256(B.E50_FILE), B.file_sha256(B.TD_FILE))
        df = B.calendar_crosscheck()
        self.assertEqual(before, (B.file_sha256(B.E50_FILE), B.file_sha256(B.TD_FILE)))     # 不改既有日曆檔
        pre = df[df['period'] == 'pre2015']
        # 2015 前 e50 的 10 個週六成交日中 9 個官方列「open_makeup_saturday」（一致）；只有 2014-12-27 官方列「補班但未載明交易」
        self.assertEqual(set(pre.loc[pre['kind'] == 'calendar_only', 'date']), {'2014-12-27'})
        for d in ('2009-01-10', '2012-02-04', '2013-09-14'):
            self.assertNotIn(d, set(df['date']))
        self.assertEqual(set(pre.loc[pre['kind'] == 'tpex_only', 'date']),
                         {'2008-07-28', '2008-09-29', '2009-08-07', '2012-08-02', '2013-08-21', '2014-07-23'})
        self.assertTrue((pre.loc[pre['kind'] == 'calendar_only', 'tpex_status'] != 'open').all())

    def test_G13_rf_previous_month_only(self):
        IDX = pd.DatetimeIndex(['2019-01-31', '2019-02-01', '2019-02-28', '2019-03-01', '2019-04-01'])
        rm = pd.Series([0.01, 0.02, 0.50, 0.90], index=pd.period_range('2018-12', '2019-03', freq='M'))
        r, _ = B.rf_daily(IDX, rm)
        self.assertAlmostEqual(r[1], (1.01) ** (1 / 365) - 1, places=14)          # 區間起點 1 月 → 2018-12 牌告
        self.assertAlmostEqual(r[3], (1.02) ** (1 / 365) - 1, places=14)          # 起點 2 月 → 1 月
        self.assertAlmostEqual(r[4], (1.50) ** (31 / 365) - 1, places=14)         # 起點 3 月 → 2 月
        D = real()
        for m in ('2011-03', '2016-05', '2020-02'):
            rm2 = D.rm.copy(); rm2[rm2.index >= pd.Period(m, 'M')] = 0.77               # 月 m 起資料全改
            a, _ = B.rf_daily(D.IDX, D.rm); b, _ = B.rf_daily(D.IDX, rm2)
            end_m = (pd.Period(m, 'M') + 1).to_timestamp()                               # 到 m 月最後一個區間起點為止都不受影響
            t = int(np.searchsorted(D.IDX.values, np.datetime64(end_m), 'left'))
            np.testing.assert_array_equal(a[:t + 1], b[:t + 1])

    def test_G14_freeze_covers_outputs_and_tests(self):
        txt = (HERE / 'FREEZE.sha256').read_text(encoding='utf-8')
        names = {ln.split()[-1] for ln in txt.splitlines() if ln and not ln.startswith('#')}
        for f in ('benchlib.py', 'benchlib_v14.py', 'benchlib_v13.py', 'benchlib_v12.py', 'test_benchlib.py', 'run_bench.py', 'BENCHMARK_SPEC.txt',
                  'COST_RULES.txt', 'out/bench_daily.csv', 'out/metrics.json', 'out/excess_format_example.csv', 'out/run_log.txt',
                  'out/test_log.txt', 'out/h1_counterexample_v14.csv', 'out/calendar_crosscheck_tpex.csv', 'out/judge_demo.json'):
            self.assertIn(f, names)
        self.assertIn('UTC', txt.splitlines()[0])


class NoTrainingSegment(unittest.TestCase):
    """C3-H (a)：策略在評估窗前 0 日（基期 2004-07-30）時 h 與 σ0050_train 的取法：只用 ≤train_end 資料，只讓判定更嚴。"""

    @classmethod
    def setUpClass(cls):
        D = real(); cal = D.IDX
        e50r = pd.Series(np.r_[np.nan, D.C[1:] / D.C[:-1] - 1], index=cal); rf = pd.Series(D.rf, index=cal)
        r = e50r.loc['2004-08-02':'2007-12-31']; rng = np.random.default_rng(3)
        cls.s = (0.5 * r + 0.5 * rf.loc[r.index] + 0.0002 + rng.normal(0, 0.002, len(r))).astype(float)
        cls.args = ('2003-06-30', '2004-07-30', '2004-08-02', '2007-12-31')
        cls.j = JF(cls.s, *cls.args, declared_sigma=0.15, p_adj=ALL0, with_sensitivity=False)

    def test_variants_and_sigma(self):
        j = self.j
        self.assertEqual(j['base'], '2004-07-30'); self.assertEqual(j['n_train_days'], 0); self.assertEqual(j['n_preoos_days'], 0)
        self.assertEqual(set(j['variants']), {'declared', 'ex_post'})
        self.assertAlmostEqual(j['sigma_0050_train'], B.sigma_0050(real(), '2003-06-30', '2004-07-30'), places=12)
        self.assertEqual(j['floors']['v1.3']['h_fallback'], True)              # v1.3 無法算 h（只影響報告欄），底線仍執行
        self.assertEqual(j['beat'], all(v['beat'] for v in j['variants'].values()) and j['floors']['v1.3']['beat'] and j['floors']['v1.2']['beat'])

    def test_h_proxy_finite_and_no_lookahead(self):
        ev = self.j['variants']['declared']
        for k in B.P_KEYS:
            self.assertTrue(np.isfinite(ev['h'][k])); self.assertEqual(ev['h_source'][k], 'proxy_from_train_start')
        orig = B.load_calendar_and_e50
        def perturbed(*a, **k):                                                  # 2004-07-30 之後的 0050 價格全部改掉
            IDX, C, TR, e = orig(*a, **k); m = IDX > pd.Timestamp('2004-07-30')
            C = C.copy(); C[m] = C[m] * np.linspace(0.5, 3.0, m.sum()); e = e.copy(); em = e.index > pd.Timestamp('2004-07-30')
            e[em] = e[em] * np.linspace(0.5, 3.0, em.sum())
            return IDX, C, TR, e
        D = real()
        h0 = B._h_value(0.15, lambda E: B.b_vol(E, 0.15)['ret'].iloc[1:], pd.Timestamp('2004-07-30'), *self.args[:2], D)
        try:
            B.load_calendar_and_e50 = perturbed
            h1 = B._h_value(0.15, lambda E: B.b_vol(E, 0.15)['ret'].iloc[1:], pd.Timestamp('2004-07-30'), *self.args[:2], D)
        finally:
            B.load_calendar_and_e50 = orig
        self.assertEqual(h0, h1)
        self.assertAlmostEqual(h0[0], ev['h']['BVOL'], places=12)

    def test_h_does_not_change_verdict(self):
        """h 只進 d̃ 報告欄（GOV-02 取 d 與 d̃ 較大 p → 只會更嚴）；W1～W3 與分支不受 h 影響。"""
        idx = pd.bdate_range('2020-01-01', periods=500); rng = np.random.default_rng(9)
        m = rng.normal(0.0004, 0.012, 500)
        st = pd.Series(0.8 * m + rng.normal(0.0002, 0.003, 500), idx); bv = pd.Series(0.7 * m, idx); b0 = pd.Series(m, idx)
        rf = pd.Series(0.00004, idx); base = idx[0] - pd.Timedelta(days=3)
        a = _ev(st, bv, b0, rf, base, 0.12, 0.2, p_adj=ALL0)
        for hv in (0.3, 1.0, 3.0):
            b = _ev(st, bv, b0, rf, base, 0.12, 0.2, p_adj=ALL0, h={'BVOL': hv, 'B0050': hv, 'BVOL_REF': hv})
            self.assertEqual((a['beat'], a['failed'], a['branch']), (b['beat'], b['failed'], b['branch']))

    def test_ex_post_only_stricter(self):
        """ex_post 組是額外必要條件：拿掉它的結果（只看 declared）打贏 ⇐ 全部打贏。"""
        v = self.j['variants']
        if self.j['beat']:
            self.assertTrue(v['declared']['beat'])


class DataExtension(unittest.TestCase):
    """C3-H (b)：F 段延伸資料只經版本檔清單讀取；原檔不改、重疊段逐字核對；窗名可擴充。"""

    @classmethod
    def setUpClass(cls):
        import tempfile, json
        cls.tmp = tempfile.TemporaryDirectory(); T = Path(cls.tmp.name)
        e = B.E50_FILE.read_text(encoding='utf-8').splitlines(); hdr, rows = e[0], e[1:]
        td = [l.strip() for l in B.TD_FILE.read_text(encoding='utf-8').splitlines() if l.strip()]
        new_days = pd.bdate_range('2026-11-23', periods=70)
        td_new = sorted(set(td) | {d.strftime('%Y-%m-%d') for d in new_days})
        lvl = float(rows[-1].split(',')[1]); rng = np.random.default_rng(0); add = []
        for d in new_days:
            lvl *= 1 + rng.normal(0.0004, 0.012); add.append(f'{d:%Y-%m-%d},{lvl:.10f}')
        cls.paths = {}
        def write(name, lines):
            p = T / name; p.write_text('\n'.join(lines) + '\n', encoding='utf-8'); return p
        cls.paths['e50'] = write('e50_ext.csv', [hdr] + rows[-40:] + add)
        cls.paths['td'] = write('td_ext.txt', td_new[-200:])
        def manifest(name, e50p, tdp, e50sha=None):
            m = {'version': 'test', 'e50': {'path': str(e50p), 'sha256': e50sha or B.file_sha256(e50p)},
                 'trading_days': {'path': str(tdp), 'sha256': B.file_sha256(tdp)}}
            p = T / name; p.write_text(json.dumps(m), encoding='utf-8'); return p
        cls.manifest = manifest
        cls.ok = manifest('ok.json', cls.paths['e50'], cls.paths['td'])
        bad_rows = rows[-40:]; bad_rows[5] = bad_rows[5][:-1] + ('0' if bad_rows[5][-1] != '0' else '1')
        cls.bad_text = manifest('bad_text.json', write('e50_bad.csv', [hdr] + bad_rows + add), cls.paths['td'])
        cls.bad_gap = manifest('bad_gap.json', write('e50_gap.csv', [hdr] + rows[-40:-20] + rows[-19:] + add), cls.paths['td'])
        cls.bad_hdr = manifest('bad_hdr.json', write('e50_hdr.csv', ['date,close'] + rows[-40:] + add), cls.paths['td'])
        cls.bad_sha = manifest('bad_sha.json', cls.paths['e50'], cls.paths['td'], e50sha='0' * 64)
        cls.no_ov = manifest('no_ov.json', write('e50_noov.csv', [hdr] + add), cls.paths['td'])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_extension_loads_and_original_untouched(self):
        h0 = (B.file_sha256(B.E50_FILE), B.file_sha256(B.TD_FILE))
        D0 = real(); D1 = B.Data(ext=str(self.ok))
        self.assertEqual(len(D1.IDX), len(D0.IDX) + 70)
        n = len(D0.IDX)
        self.assertTrue(D1.IDX[:n].equals(D0.IDX)); np.testing.assert_array_equal(D1.C[:n], D0.C)
        self.assertEqual(h0, (B.file_sha256(B.E50_FILE), B.file_sha256(B.TD_FILE)))
        info = B.load_extension(str(self.ok))['info']
        self.assertEqual(info['e50']['new_days'], 70); self.assertEqual(info['e50']['overlap_days'], 40)

    def test_extension_rejects_tampering(self):
        for m in (self.bad_text, self.bad_gap, self.bad_hdr, self.bad_sha, self.no_ov):
            with self.assertRaises(B.BenchInputError):
                B.load_extension(str(m))

    def test_judge_f_segment(self):
        D1 = B.Data(ext=str(self.ok)); b0 = B.b_0050(D1)['ret'].iloc[1:]
        rs = (0.7 * b0 + 0.3 * pd.Series(D1.rf, index=D1.IDX).reindex(b0.index) + 0.0002
              + np.random.default_rng(4).normal(0, 0.003, len(b0)))
        Fs, Fe = '2026-11-23', str(D1.IDX[-1].date())
        with self.assertRaises(B.BenchInputError):
            J(rs, '2007-12-31', '2026-11-20', Fs, Fe, with_sensitivity=False)        # 無延伸清單 → 報錯
        j = JF(rs, '2007-12-31', '2026-11-20', Fs, Fe, p_adj=ALL0, with_sensitivity=False, data_ext=str(self.ok))
        self.assertEqual(j['windows']['oos'], (Fs, Fe)); self.assertEqual(j['data_ext']['e50']['new_days'], 70)
        self.assertIn(j['verdict'], ('打贏', '未打贏'))
        self.assertEqual(j['beat'], all(v['beat'] for v in j['variants'].values()) and j['floors']['v1.3']['beat'] and j['floors']['v1.2']['beat'])

    def test_window_names(self):
        self.assertEqual(B.excess_filename('C3M1', 'BVOL', 'oosH'), 'excess_C3M1_BVOL_oosH.csv')
        self.assertEqual(B.excess_filename('C3M1', 'BVOLREF', 'oosF', fullcal=True), 'excess_C3M1_BVOLREF_oosF_fullcal.csv')
        for w in ('train', 'oos', 'full'):
            B.excess_filename('X1', 'B0050', w)
        for w in ('oosh', 'test', 'oos_F', 'OOSF', ''):
            with self.assertRaises(B.BenchInputError):
                B.excess_filename('X1', 'B0050', w)
        with self.assertRaises(B.BenchInputError):
            B.excess_filename('X1', 'BVOL_REF', 'oos')


class StrictnessVsV13(unittest.TestCase):
    """D-019 總則：v1.4 不得比 v1.3 寬鬆。(1) 規則層：同一組輸入，v1.4 _evaluate 打贏 ⇒ v1.3 evaluate 打贏；
    (2) judge 層：真實日曆多情境，v1.4 打贏 ⇒ v1.3 judge（原版、含 v1.2 底線）打贏；且 MON-58 例中 v1.3 打贏、v1.4 未打贏者存在。"""

    @classmethod
    def setUpClass(cls):
        cls.V13 = B._load_frozen('v1.3')

    def test_rule_level_random(self):
        rng = np.random.default_rng(2027); n_bad = 0; n13 = n14 = 0
        for i in range(120):
            T = int(rng.choice([750, 1250])); idx = pd.bdate_range('2012-01-02', periods=T)
            mkt = rng.normal(0.0003, rng.choice([0.008, 0.012, 0.018]), T); k = float(rng.choice([0.3, 0.6, 0.9, 1.1, 1.4, 1.8]))
            st = pd.Series(k * mkt + rng.normal(rng.choice([0.0, 0.0003, 0.0008]), 0.004, T), idx)
            b0 = pd.Series(mkt, idx); bv = pd.Series(float(rng.choice([0.5, 0.7, 0.9])) * mkt, idx)
            bref = pd.Series(float(rng.choice([0.4, 0.6])) * mkt + rng.normal(0, 0.0005, T), idx)
            rf = pd.Series(0.00004, idx); base = idx[0] - pd.Timedelta(days=3)
            ss = float(rng.choice([0.05, 0.12, 0.2, 0.3])); s50 = float(rng.choice([0.17, 0.2, 0.22])); pre = float(rng.choice([s50, 0.23]))
            pa = float(rng.choice([0.0, 0.01, 0.2])); P = {'BVOL': pa, 'B0050': pa, 'BVOL_REF': pa}
            e13 = self.V13.evaluate(st, bv, b0, rf, base, ss, s50, p_adj=P, bvol_ref_ret=bref, sigma_0050_preoos=pre, calendar=idx)
            e14 = B._evaluate(st, bv, b0, rf, base, ss, s50, p_adj=P, bvol_ref_ret=bref, sigma_0050_preoos=pre, calendar=idx)
            n13 += e13['beat']; n14 += e14['beat']; n_bad += bool(e14['beat'] and not e13['beat'])
        self.assertEqual(n_bad, 0); self.assertLessEqual(n14, n13)

    def test_judge_level(self):
        cases = []
        for k, a, sd, seed in ((0.75, 0.00035, 0.004, 7), (0.75, 0.0002, 0.004, 7), (0.9, 0.00012, 0.006, 11), (0.5, 0.0003, 0.003, 5),
                               (1.2, 0.0005, 0.004, 3)):
            cases.append((_mon_synth(k, a, sd, seed), (TR0, TR1, OO0, OO1), None))
        d = _mon_drift()
        cases += [(d, (TR0, TR1, OO0, OO1), None), (d, ('2017-08-31', TR1, OO0, OO1), 0.18), (d, ('2017-08-04', TR1, OO0, OO1), 0.21)]
        loosened = tightened = 0
        for s, w, dec in cases:
            j14 = JF(s, *w, declared_sigma=dec, p_adj=P001, with_sensitivity=False)
            j13 = self.V13.judge(s, *w, declared_sigma=dec, p_adj=P001, with_sensitivity=False)
            loosened += bool(j14['beat'] and not j13['beat']); tightened += bool(j13['beat'] and not j14['beat'])
        self.assertEqual(loosened, 0); self.assertGreaterEqual(tightened, 2)


# ================================================================ v1.5（D-024：MON-58R H1、H2、H3／H8、H7、H10）
class MON58RRegressions(unittest.TestCase):
    """MON-58R 實例逐項重現（probe_ext.py、probe_floor_trunc.py、probe_pipeline.py、reprobe_g.py）。"""

    @classmethod
    def setUpClass(cls):
        import tempfile, json
        cls.tmp = tempfile.TemporaryDirectory(); cls.T = Path(cls.tmp.name)
        cls.E = [l.rstrip('\r\n') for l in open(B.E50_FILE, encoding='utf-8') if l.strip()]
        cls.TDL = [l.rstrip('\r\n') for l in open(B.TD_FILE, encoding='utf-8') if l.strip()]
        last = float(cls.E[-1].split(',')[1])
        cls.NEW_DATES = ['2026-11-23', '2026-11-24', '2026-11-25', '2026-11-26', '2026-11-27', '2026-11-30', '2026-12-01', '2026-12-02', '2026-12-03']
        px = last * np.cumprod(1 + np.random.default_rng(5).normal(0, 0.012, len(cls.NEW_DATES)))
        cls.NEW_ISO = [f'{d},{p:.10f}' for d, p in zip(cls.NEW_DATES, px)]
        cls.NEW_TXT = [f'{pd.Timestamp(d).strftime("%b %d %Y")},{p:.10f}' for d, p in zip(cls.NEW_DATES, px)]
        e50 = pd.read_csv(B.E50_FILE, parse_dates=['date']).set_index('date')['adj']
        cls.fake2020 = f'Jun 06 2020,{e50.loc["2020-06-05"] * 1.5:.10f}'
        cls.fake2010 = f'Jun 06 2010,{e50.loc["2010-06-04"] * 1.5:.10f}'
        cls.n = 0
        def mk(e50_lines=None, td_lines=None, halt=None):
            cls.n += 1; m = {'version': f'm{cls.n}'}
            if e50_lines is not None:
                pth = cls.T / f'e{cls.n}.csv'; pth.write_text('\n'.join(e50_lines) + '\n', encoding='utf-8')
                m['e50'] = {'path': str(pth), 'sha256': B.file_sha256(pth)}
            if td_lines is not None:
                pth = cls.T / f't{cls.n}.txt'; pth.write_text('\n'.join(td_lines) + '\n', encoding='utf-8')
                m['trading_days'] = {'path': str(pth), 'sha256': B.file_sha256(pth)}
            if halt is not None:
                m['halt_days'] = halt
            mp = cls.T / f'm{cls.n}.json'; mp.write_text(json.dumps(m), encoding='utf-8'); return str(mp)
        cls.mk = staticmethod(mk)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_H1_date_format_injection_rejected(self):
        ok = self.mk(self.E + self.NEW_ISO)
        info = B.load_extension(ok)['info']; self.assertEqual(info['e50']['new_days'], 9)
        self.assertEqual(info['e50']['new_first'], '2026-11-23')
        bad = {'X9 Nov 23 2026 注入 2020': self.E + self.NEW_TXT + [self.fake2020],
               'X10 注入 2010': self.E + self.NEW_TXT + [self.fake2010],
               '只有非 ISO 新增列': self.E + self.NEW_TXT,
               'ISO 歷史日附在最後（亂序）': self.E + self.NEW_ISO + ['2020-06-06,1.0'],
               '重複日期': self.E + self.NEW_ISO[:3] + [self.NEW_ISO[2]] + self.NEW_ISO[3:],
               '亂序新增': self.E + [self.NEW_ISO[1], self.NEW_ISO[0]] + self.NEW_ISO[2:],
               '無效日期': self.E + self.NEW_ISO + ['2026-02-30,1.0'],
               '斜線格式': self.E + self.NEW_ISO + ['2026/12/04,1.0'],
               '新增日為週六（非交易日）': self.E + self.NEW_ISO[:5] + ['2026-11-28,500.0'] + self.NEW_ISO[5:]}
        for name, lines in bad.items():
            with self.assertRaises(B.BenchInputError, msg=name):
                B.load_extension(self.mk(lines))
        with self.assertRaises(B.BenchInputError):                                   # X12：交易日檔注入
            B.load_extension(self.mk(td_lines=self.TDL[-3:] + ['2026-12-04', 'Jun 06 2020']))
        with self.assertRaises(B.BenchInputError):
            B.Data(ext=self.mk(self.E + self.NEW_TXT + [self.fake2020]))

    def test_H7_missing_trading_day_is_error_unless_listed_halt(self):
        omit = [x for x in self.NEW_ISO if not x.startswith('2026-11-25')]
        with self.assertRaises(B.BenchInputError):                                   # X8：漏 2026-11-25
            B.load_extension(self.mk(self.E + omit))
        mp = self.mk(self.E + omit, halt=['2026-11-25'])
        D = B.Data(ext=mp); i = D.IDX.get_loc(pd.Timestamp('2026-11-25'))
        self.assertFalse(bool(D.TRADED[i])); self.assertEqual(B.load_extension(mp)['info']['halt_days'], ['2026-11-25'])
        for h in (['2026-11-24'], ['2026-11-28'], ['2026-12-10'], ['Nov 25 2026']):     # 已有列／非交易日／超出延伸期間／非 ISO
            with self.assertRaises(B.BenchInputError, msg=str(h)):
                B.load_extension(self.mk(self.E + omit, halt=h))

    def test_H2_truncated_history_rejected_and_honest_loses(self):
        D = real(); cal = D.IDX
        e50r = pd.Series(np.r_[np.nan, D.C[1:] / D.C[:-1] - 1], index=cal); rf = pd.Series(D.rf, index=cal)
        r = e50r.loc['2010-01-04':'2026-11-20']; k = np.where(r.index < pd.Timestamp('2017-01-01'), 0.6, 1.0)
        sd = (k * r + (1 - k) * rf.loc[r.index] + 0.0003 + np.random.default_rng(21).normal(0, 0.003, len(r))).astype(float)
        full = dict(strategy_start='2010-01-04', strategy_sha256=B.series_sha256(sd))
        j0 = JF(sd, TR0, TR1, OO0, OO1, p_adj=ALL0, with_sensitivity=False)             # T0：誠實全史 → H2 未打贏
        self.assertEqual(j0['verdict'], '未打贏'); self.assertEqual(j0['variants']['realized']['branch'], 'H2')
        for cut, tr0 in (('2017-08-01', '2017-07-31'), ('2017-01-03', '2016-12-30')):   # T2、T1：截短
            tr = sd.loc[cut:]
            with self.assertRaises(B.BenchInputError):
                B.judge(tr, tr0, TR1, OO0, OO1, declared_sigma=0.18, p_adj=ALL0, with_sensitivity=False, **full)
            with self.assertRaises(B.BenchInputError):                                   # 首日照截短後填，但 sha 仍是凍結全序列
                B.judge(tr, tr0, TR1, OO0, OO1, declared_sigma=0.18, p_adj=ALL0, with_sensitivity=False,
                        strategy_start=cut, strategy_sha256=full['strategy_sha256'])
        with self.assertRaises(TypeError):                                               # 不得省略綁定
            B.judge(sd, TR0, TR1, OO0, OO1, p_adj=ALL0, with_sensitivity=False)
        sd2 = sd.copy(); sd2.iloc[-1] += 1e-9
        with self.assertRaises(B.BenchInputError):                                       # 序列內容被改
            B.judge(sd2, TR0, TR1, OO0, OO1, p_adj=ALL0, with_sensitivity=False, **full)

    def test_H3_padj_source_binding(self):
        import json
        s = _mon_synth(0.75, 0.00035)
        a = (TR0, TR1, OO0, OO1)
        j0 = J(s, *a, p_adj=ALL0, with_sensitivity=False)
        self.assertFalse(j0['final']); self.assertIsNone(j0['beat'])                     # 無來源 → 暫定
        core = j0['judge_core_sha256']
        def run(doc, p_adj=ALL0, sha=None):
            fp = self.T / f'pipe{abs(hash(json.dumps(doc, sort_keys=True))) % 10**8}.json'
            fp.write_text(json.dumps(doc), encoding='utf-8')
            return J(s, *a, p_adj=p_adj, p_adj_source={'path': str(fp), 'sha256': sha or B.file_sha256(fp)}, with_sensitivity=False)
        good = {'status': '定版', 'p_adj_final': dict(ALL0), 'judge_core_sha256': core}
        jg = run(good); self.assertTrue(jg['final']); self.assertTrue(jg['p_adj_source']['verified']); self.assertIn(jg['verdict'], ('打贏', '未打贏'))
        cases = {'P1c 管線暫定': dict(good, status='暫定'),
                 '值不同': dict(good, p_adj_final={'BVOL': 0.0, 'B0050': 0.0, 'BVOL_REF': 0.01}),
                 '缺鍵': dict(good, p_adj_final={'BVOL': 0.0, 'B0050': 0.0}),
                 '未綁定': {k: v for k, v in good.items() if k != 'judge_core_sha256'},
                 '綁到別的 judge': dict(good, judge_core_sha256='0' * 64),
                 'p_adj_final 為 None': dict(good, p_adj_final=None)}
        for name, doc in cases.items():
            j = run(doc)
            self.assertFalse(j['final'], name); self.assertIsNone(j['beat'], name); self.assertTrue(j['verdict'].startswith('暫定'), name)
        self.assertFalse(run(good, sha='f' * 64)['final'])                                # 檔案 sha 不符
        other = _mon_synth(0.75, 0.0002)                                                 # 另一序列的 judge 不可借用
        j_other = J(other, *a, p_adj=ALL0, with_sensitivity=False)
        self.assertNotEqual(j_other['judge_core_sha256'], core)
        with self.assertRaises(B.BenchInputError):
            J(s, *a, p_adj=ALL0, p_adj_source=('x', 'y'), with_sensitivity=False)

    def test_H8_padj_only_float(self):
        s = _mon_synth(0.75, 0.00035)
        for bad in ({'BVOL': False, 'B0050': False, 'BVOL_REF': False}, {'BVOL': '0.01', 'B0050': 0.0, 'BVOL_REF': 0.0},
                    {'BVOL': 0, 'B0050': 0.0, 'BVOL_REF': 0.0}, {'BVOL': np.bool_(False), 'B0050': 0.0, 'BVOL_REF': 0.0}):
            with self.assertRaises(B.BenchInputError):
                J(s, TR0, TR1, OO0, OO1, p_adj=bad, with_sensitivity=False)
        idx = pd.bdate_range('2020-01-01', periods=300); rng = np.random.default_rng(1)
        a_ = pd.Series(rng.normal(0.001, 0.01, 300), idx); b_ = pd.Series(rng.normal(0, 0.01, 300), idx)
        for bad in (True, '0.1', 1):
            with self.assertRaises(B.BenchInputError):
                B.compare(a_, b_, pd.Series(0.0, idx), idx[0] - pd.Timedelta(days=3), p_adj=bad)
        self.assertEqual(B.compare(a_, b_, pd.Series(0.0, idx), idx[0] - pd.Timedelta(days=3), p_adj=np.float64(0.2))['p_adj'], 0.2)

    def test_H10_deterministic_outputs(self):
        import re
        log = (HERE / 'out' / 'run_log.txt').read_text(encoding='utf-8')
        self.assertIsNone(re.search(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}', log))             # 無執行時間戳
        s = _mon_synth(0.75, 0.00035)
        j1 = J(s, TR0, TR1, OO0, OO1, p_adj=ALL0, with_sensitivity=False); j2 = J(s, TR0, TR1, OO0, OO1, p_adj=ALL0, with_sensitivity=False)
        self.assertEqual(B.judge_json(j1), B.judge_json(j2))
        tl = HERE / 'out' / 'test_log.txt'
        if tl.exists():
            self.assertIsNone(re.search(r'Ran \d+ tests? in [\d.]+s', tl.read_text(encoding='utf-8')))


class StrictnessVsV14(unittest.TestCase):
    """D-024 總則：v1.5 不比 v1.4 寬鬆。v1.5 的打贏 ⇒ 凍結 v1.4 judge 打贏（結構：v1.4 judge 是 v1.5 的底線）；逐案驗證。"""

    def test_judge_level(self):
        V14 = B._load_frozen('v1.4'); n = 0
        cases = [(_mon_synth(k, a, sd, sdd), (TR0, TR1, OO0, OO1), None)
                 for k, a, sd, sdd in ((0.75, 0.00035, 0.004, 7), (0.5, 0.0003, 0.003, 5), (1.2, 0.0005, 0.004, 3))]
        d = _mon_drift(); cases += [(d, (TR0, TR1, OO0, OO1), None), (d, ('2017-08-31', TR1, OO0, OO1), 0.18)]
        for s, w, dec in cases:
            j15 = JF(s, *w, declared_sigma=dec, p_adj=P001, with_sensitivity=False)
            j14 = V14.judge(s, *w, declared_sigma=dec, p_adj=P001, with_sensitivity=False)
            self.assertFalse(j15['beat'] and not j14['beat'])
            self.assertEqual(j15['floors']['v1.4']['verdict'], j14['verdict'])
            self.assertEqual(j15['beat'], bool(j15['beat_v15_rules'] and j14['beat_provisional']
                                                and j15['floors']['v1.3']['beat'] and j15['floors']['v1.2']['beat']))
            n += 1
        self.assertEqual(n, 5)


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
