#!/usr/bin/env python3
"""c4a_engine.py 合成測試（PREREG v1.7 4.1 驗收條件與 13.3 引擎案例）。
全部為合成資料（虛構價格、虛構匯率、虛構 CMT、虛構日曆）；不讀任何真實價格、匯率或殖利率檔，不連網、不寫 repo。
讀取的真實檔：benchlib_v14.py／benchlib.py（import 前核對 1.1 鎖定 sha）、核准必列九檔（含 PREREG、SRC_NAMING_15_1_0.txt）（只算 sha）、config.json 與 governance/DECISIONS.md（B2／m8 規格判定）。
python3 -I -B agents/c4a/forward/tools/test_c4a_engine.py
"""
import gzip, hashlib, os, sys, tempfile, unittest
from unittest import mock

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import c4a_engine as E  # noqa: E402
B14, B15, F = E.B14, E.B15, E.F


# ---------------------------------------------------------------- 合成資料
class SynD:
    """與 benchlib Data 同介面的合成資料物件（IDX、C、TRADED、e50、rf、t0、dec、ext）。"""
    def __init__(self, IDX, t0=0, halts=(), seed=1, rf=0.00008):
        rng = np.random.default_rng(seed)
        self.IDX = pd.DatetimeIndex(IDX)
        lr = rng.normal(0.0003, 0.013, len(self.IDX))
        px = 100.0 * np.exp(np.cumsum(lr))
        traded = np.ones(len(self.IDX), bool)
        for h in halts:
            traded[h] = False
        self.e50 = pd.Series(px[traded], index=self.IDX[traded])
        self.C = self.e50.reindex(self.IDX).ffill().to_numpy(float)
        self.TRADED = traded
        self.rf = np.r_[0.0, np.full(len(self.IDX) - 1, rf)]
        self.t0 = t0
        self.dec = np.unique(np.r_[t0, B14.month_end_pos(self.IDX, t0)]).astype(int)
        self.ext = None


def syn_fx(n, seed=2):
    rng = np.random.default_rng(seed)
    return 30.0 * np.exp(np.cumsum(rng.normal(0, 0.003, n)))


def run(D, S, targets, ru=None, cost_mult=1.0):
    return E.simulate_fx(D.IDX, D.C, D.TRADED, D.rf, S, ru, targets, t0=D.t0, cost_mult=cost_mult)


def d_segment_idx(seed=5):
    """合成 D 段日曆：基期 2007-12-31、窗末 2026-11-20、窗內恰 4,637 日（日期為虛構工作日子集）。"""
    b = pd.bdate_range('2007-12-31', '2026-11-20')
    rng = np.random.default_rng(seed)
    inner = np.arange(1, len(b) - 1)
    drop = rng.choice(inner, size=len(b) - (E.D_N + 1), replace=False)
    keep = np.setdiff1d(np.arange(len(b)), drop)
    IDX = b[keep]
    assert IDX[0] == pd.Timestamp('2007-12-31') and IDX[-1] == pd.Timestamp('2026-11-20') and len(IDX) - 1 == E.D_N
    return IDX


class Approval:
    """暫存目錄內自產測試核准檔（列 REQUIRED_LISTED 九檔之 repo 現檔 sha，依路徑排序）。"""
    def __init__(self, files=F.REQUIRED_LISTED):
        self.td = tempfile.TemporaryDirectory(prefix='c4a_engine_test_')
        self.path = os.path.join(self.td.name, 'CODE_C4A.sha256')
        with open(self.path, 'w', newline='\n') as f:
            f.write(''.join('%s  %s\n' % (E.sha256_file(os.path.join(E.ROOT, r)), r) for r in sorted(files)))
        self.sha = E.sha256_file(self.path)

    def kw(self):
        return dict(approval_path=self.path, approval_sha=self.sha)

    def close(self):
        self.td.cleanup()


class Base(unittest.TestCase):
    def setUp(self):
        self.IDX = pd.bdate_range('2019-01-01', periods=420)
        self.D = SynD(self.IDX, halts=(30, 150, 151))
        self.S = syn_fx(len(self.IDX))


# ---------------------------------------------------------------- 4.1 驗收：q≡0 等價
class T01_QZeroEquivalence(Base):
    def test_bitwise_equal_b_vol(self):
        vol = B14.realized_vol(self.D.IDX, self.D.e50, 63)
        w = B14.vol_target_weights(vol, self.D.dec, 0.15)
        self.assertTrue(any(np.isnan(v) for v in w.values()))          # 含 vol 缺值判斷日
        tg = {d: (v, 0.0 if np.isfinite(v) else np.nan) for d, v in w.items()}
        sim = run(self.D, self.S, tg)
        bv = B14.b_vol(self.D, 0.15)
        self.assertTrue(sim.index.equals(bv.index))
        self.assertTrue(np.array_equal(sim['nav'].to_numpy(), bv['nav'].to_numpy()))      # 逐位元
        self.assertEqual(sim['nav'].to_numpy().tobytes(), bv['nav'].to_numpy().tobytes())
        self.assertTrue(np.array_equal(sim['x'].to_numpy(), bv['x'].to_numpy()))
        self.assertTrue(np.array_equal(sim['cost'].to_numpy(), bv['cost'].to_numpy()))
        self.assertEqual(sim.attrs['s_reads'], 0)
        self.assertTrue((sim['u'] == 0).all())

    def test_bitwise_equal_with_cost2_and_halt_on_exec_day(self):
        D = SynD(self.IDX, halts=tuple(int(p) + 1 for p in self.D.dec[3:6]), seed=9)   # 成交日停牌順延
        vol = B14.realized_vol(D.IDX, D.e50, 63)
        w = B14.vol_target_weights(vol, D.dec, 0.15)
        tg = {d: (v, 0.0 if np.isfinite(v) else np.nan) for d, v in w.items()}
        sim = run(D, self.S, tg, cost_mult=2.0)
        bv = B14.b_vol(D, 0.15, cost_mult=2.0)
        self.assertEqual(sim['nav'].to_numpy().tobytes(), bv['nav'].to_numpy().tobytes())

    def test_build_targets_a1_w_identical_to_b_vol_weights(self):
        vol = B14.realized_vol(self.D.IDX, self.D.e50, 63)
        w = B14.vol_target_weights(vol, self.D.dec, 0.15)
        tg = E.build_targets(self.D, 'A1')
        self.assertEqual(sorted(tg), sorted(w))
        for d in w:
            a, b = tg[d][0], w[d]
            self.assertTrue((np.isnan(a) and np.isnan(b)) or a == b)
            if np.isnan(b):
                self.assertTrue(np.isnan(tg[d][1]))                    # q 同步 NaN
            else:
                self.assertEqual(tg[d][1], (1.0 - b) * 1.0)
        a2 = E.build_targets(self.D, 'A2'); a3 = E.build_targets(self.D, 'A3')
        d = next(k for k in w if np.isfinite(w[k]))
        self.assertEqual(a2[d][1], 0.5 * (1.0 - w[d]))
        self.assertEqual(set(a3.values()), {(0.70, 0.30)})


# ---------------------------------------------------------------- 4.1 (i)(ii)：基期與首日 S NaN、u＝0 不讀 S
class T02_BaseAndFirstDayS(Base):
    def test_s_nan_at_base_and_first_day_not_read_when_u0(self):
        S = self.S.copy(); S[0] = np.nan; S[1] = np.nan
        tg = {0: (1.0, 0.0), 40: (0.5, 0.5)}                           # 首日成交 q＝0；之後才買美元
        a = run(self.D, S, tg)
        S2 = S.copy(); S2[0] = 77.0; S2[1] = 11.0                      # 改動 S[t0]、S[t0+1] 不影響結果 → 未讀
        b = run(self.D, S2, tg)
        self.assertEqual(a['nav'].to_numpy().tobytes(), b['nav'].to_numpy().tobytes())
        self.assertEqual(a.attrs['fx']['n_missing'], 1)                # 窗 (t0, T−1] 內只有首日無值，揭露計數
        self.assertEqual(a.attrs['fx_missing_dates'], [str(self.IDX[1].date())])

    def test_first_usd_buy_uses_first_day_s_not_base(self):
        S = self.S.copy(); S[0] = np.nan                                # D 段：S(2007-12-31) 無值
        tg = {0: (0.6, 0.4)}                                            # 首次買美元在 t0+1 收盤，用 S(t0+1)
        a = run(self.D, S, tg)
        S2 = S.copy(); S2[0] = 99.0
        b = run(self.D, S2, tg)
        self.assertEqual(a['nav'].to_numpy().tobytes(), b['nav'].to_numpy().tobytes())
        self.assertEqual(a['u'].iloc[0], 0.0); self.assertEqual(a['u'].iloc[1], 0.4)

    def test_need_s_but_no_earlier_value_incomplete(self):
        S = self.S.copy(); S[0] = np.nan; S[1] = np.nan
        with self.assertRaises(E.Incomplete):
            run(self.D, S, {0: (0.6, 0.4)})                             # t0+1 須讀 S 而回補後仍無值


# ---------------------------------------------------------------- R-05 回補與上限
class T03_FxFillAndCaps(Base):
    def test_fill_uses_previous_market_day_value(self):
        tg = {0: (0.5, 0.5)}
        S = self.S.copy(); S[100] = np.nan
        a = run(self.D, S, tg)
        S2 = self.S.copy(); S2[100] = S2[99]
        b = run(self.D, S2, tg)
        self.assertEqual(a['nav'].to_numpy().tobytes(), b['nav'].to_numpy().tobytes())
        self.assertEqual(a.attrs['fx']['n_missing'], 1)
        self.assertEqual(a.attrs['fx']['max_consecutive_missing'], 1)

    def test_consecutive_gap_cap(self):
        tg = {0: (0.5, 0.5)}
        D = SynD(pd.bdate_range('2019-01-01', periods=1000), seed=8)  # 窗 999 日，使 6 日無值不觸及 1% 上限
        S = syn_fx(1000); S[200:205] = np.nan                          # 連續 5 日 → 可
        self.assertEqual(run(D, S, tg).attrs['fx']['max_consecutive_missing'], 5)
        S[205] = np.nan                                                # 連續 6 日 → 未完成
        with self.assertRaises(E.Incomplete) as cm:
            run(D, S, tg)
        self.assertEqual(cm.exception.info['max_consecutive_missing'], 6)

    def test_gap_cap_applies_even_without_usd(self):
        S = self.S.copy(); S[200:206] = np.nan                         # 取嚴：上限不論當日是否持有美元
        with self.assertRaises(E.Incomplete):
            run(self.D, S, {0: (1.0, 0.0)})

    def test_window_share_cap(self):
        n = len(self.IDX) - 1                                          # 窗 419 日；1% ＝ 4.19 日
        S = self.S.copy()
        for p in (50, 100, 200, 300):
            S[p] = np.nan                                              # 4 日 ≤ 4.19 → 可
        self.assertEqual(run(self.D, S, {0: (0.5, 0.5)}).attrs['fx']['n_missing'], 4)
        S[350] = np.nan                                                # 5 日 ＞ 1% → 未完成
        with self.assertRaises(E.Incomplete):
            run(self.D, S, {0: (0.5, 0.5)})
        self.assertGreater(5, 0.01 * n)

    def test_nonpositive_fx_incomplete(self):
        S = self.S.copy(); S[10] = 0.0
        with self.assertRaises(E.Incomplete):
            run(self.D, S, {0: (0.5, 0.5)})


# ---------------------------------------------------------------- R-06 U1：CMT 缺值與 τ 規則
class T04_U1Tau(unittest.TestCase):
    def setUp(self):
        self.IDX = pd.DatetimeIndex(['2020-01-06', '2020-01-07', '2020-01-08', '2020-01-09', '2020-01-10', '2020-01-13', '2020-01-14'])

    def test_tau_strictly_earlier_and_nan_skipped(self):
        cmt = pd.Series({pd.Timestamp('2020-01-03'): 1.55, pd.Timestamp('2020-01-06'): 9.99,   # 1-06 不得用於 IDX[t−1]＝1-06
                         pd.Timestamp('2020-01-07'): np.nan, pd.Timestamp('2020-01-08'): 1.60,
                         pd.Timestamp('2020-01-09'): 1.65, pd.Timestamp('2020-01-10'): 1.70, pd.Timestamp('2020-01-13'): 0.50})
        ru, info = E.build_ru(self.IDX, cmt, 0)
        self.assertEqual(ru[0], 0.0)
        exp1 = (1 + max(0.0, 1.55 - 0.75) / 100.0) ** (1 / 365.0) - 1     # t＝1：IDX[0]＝1-06 → τ＝1-03
        self.assertEqual(ru[1], exp1)
        exp2 = (1 + max(0.0, 9.99 - 0.75) / 100.0) ** (1 / 365.0) - 1     # t＝2：IDX[1]＝1-07 → τ＝1-06
        self.assertEqual(ru[2], exp2)
        exp3 = (1 + max(0.0, 9.99 - 0.75) / 100.0) ** (1 / 365.0) - 1     # t＝3：IDX[2]＝1-08 → 1-07 為 NaN，τ＝1-06
        self.assertEqual(ru[3], exp3)
        exp5 = (1 + max(0.0, 1.65 - 0.75) / 100.0) ** (3 / 365.0) - 1     # t＝5：IDX[4]＝1-10 → τ＝1-09；1-10→1-13 3 個日曆天
        self.assertEqual(ru[5], exp5)
        self.assertEqual(ru[6], 0.0 * 0 + ((1 + max(0.0, 1.70 - 0.75) / 100.0) ** (1 / 365.0) - 1))
        self.assertEqual(info['n_checked'], 6)

    def test_floor_and_variants(self):
        cmt = pd.Series({d - pd.Timedelta(days=1): 0.30 for d in self.IDX})
        ru, _ = E.build_ru(self.IDX, cmt, 0)
        self.assertTrue((ru == 0).all())                               # max(0, 0.30−0.75)＝0
        rn, _ = E.build_ru(self.IDX, cmt, 0, variant='usd_nospread')
        self.assertEqual(rn[1], (1 + 0.30 / 100.0) ** (1 / 365.0) - 1)
        rz, _ = E.build_ru(self.IDX, cmt, 0, variant='usd_zero')
        self.assertTrue((rz == 0).all())
        rc, _ = E.build_ru(self.IDX, cmt, 0, variant='cost2')
        self.assertTrue(np.array_equal(rc, ru))

    def test_gap_10_ok_11_incomplete(self):
        IDX = pd.DatetimeIndex(['2020-01-20', '2020-01-21'])
        ok = pd.Series({pd.Timestamp('2020-01-10'): 1.0})              # IDX[0]−τ＝10 日 → 可
        E.build_ru(IDX, ok, 0)
        bad = pd.Series({pd.Timestamp('2020-01-09'): 1.0})             # 11 日 → 未完成
        with self.assertRaises(E.Incomplete):
            E.build_ru(IDX, bad, 0)
        with self.assertRaises(E.Incomplete):
            E.build_ru(IDX, pd.Series({pd.Timestamp('2020-01-20'): 1.0}), 0)   # 無嚴格較早值

    def test_nan_run_causes_gap(self):
        IDX = pd.DatetimeIndex(['2020-02-03', '2020-02-04'])
        c = pd.Series({pd.Timestamp('2020-01-20'): 1.0, pd.Timestamp('2020-01-27'): np.nan, pd.Timestamp('2020-01-31'): np.nan})
        with self.assertRaises(E.Incomplete):                          # 有效 τ＝1-20，差 14 日
            E.build_ru(IDX, c, 0)

    def test_u1_ru_applied_only_when_holding_usd(self):
        IDX = pd.bdate_range('2021-01-04', periods=300)
        D = SynD(IDX, seed=3)
        cmt = pd.Series(2.0, index=pd.bdate_range('2020-12-01', '2022-06-30'))
        ru, _ = E.build_ru(IDX, cmt, 0)
        S = syn_fx(len(IDX))
        a = run(D, S, {0: (0.5, 0.5)}, ru=ru)
        b = run(D, S, {0: (0.5, 0.5)})
        self.assertNotEqual(a['nav'].iloc[-1], b['nav'].iloc[-1])
        c = run(D, S, {0: (1.0, 0.0)}, ru=ru); d = run(D, S, {0: (1.0, 0.0)})
        self.assertEqual(c['nav'].to_numpy().tobytes(), d['nav'].to_numpy().tobytes())

    def test_nan_ru_when_holding_usd_incomplete(self):
        IDX = pd.bdate_range('2021-01-04', periods=50)
        D = SynD(IDX); ru = np.zeros(50); ru[10] = np.nan
        with self.assertRaises(E.Incomplete):
            run(D, syn_fx(50), {0: (0.5, 0.5)}, ru=ru)


# ---------------------------------------------------------------- R-03 停牌順延（含換匯）
class T05_HaltDeferral(unittest.TestCase):
    def test_trade_and_fx_deferred_to_next_traded_day(self):
        IDX = pd.bdate_range('2022-03-01', periods=40)
        D = SynD(IDX, halts=(1, 2))
        sim = run(D, syn_fx(40), {0: (0.6, 0.4)})
        self.assertEqual(list(sim['u'].iloc[:3]), [0.0, 0.0, 0.0])
        self.assertEqual(list(sim['x'].iloc[:3]), [0.0, 0.0, 0.0])
        self.assertEqual(sim['cost'].iloc[1], 0.0); self.assertEqual(sim['cost'].iloc[2], 0.0)
        self.assertEqual(sim['u'].iloc[3], 0.4); self.assertEqual(sim['x'].iloc[3], 0.6)
        self.assertGreater(sim['cost_fx'].iloc[3], 0.0)

    def test_halt_until_end_no_trade(self):
        IDX = pd.bdate_range('2022-03-01', periods=10)
        D = SynD(IDX, halts=tuple(range(1, 10)))
        sim = run(D, syn_fx(10), {0: (0.6, 0.4)})
        self.assertTrue((sim['u'] == 0).all() and (sim['cost'] == 0).all())


# ---------------------------------------------------------------- R-01 vol 缺值（w、q 同時 NaN）
class T06_VolMissing(Base):
    def test_nan_targets_skip_both_legs(self):
        sim = run(self.D, self.S, {0: (np.nan, np.nan), 60: (0.5, 0.5)})
        self.assertTrue((sim['x'].iloc[:61] == 0).all() and (sim['u'].iloc[:61] == 0).all())
        self.assertTrue((sim['cost'].iloc[:61] == 0).all())
        held = run(self.D, self.S, {0: (0.5, 0.5), 20: (np.nan, np.nan)})
        ref = run(self.D, self.S, {0: (0.5, 0.5)})
        self.assertEqual(held['nav'].to_numpy().tobytes(), ref['nav'].to_numpy().tobytes())   # NaN 判斷日＝不調整

    def test_half_nan_refused(self):
        with self.assertRaises(E.Refuse):
            run(self.D, self.S, {0: (np.nan, 0.3)})
        with self.assertRaises(E.Refuse):
            run(self.D, self.S, {0: (0.7, np.nan)})


# ---------------------------------------------------------------- R-07 換匯成本、R-08、4.1 估值式（手算）
class T07_CostsAndValuation(unittest.TestCase):
    def setUp(self):
        IDX = pd.DatetimeIndex(['2023-05-01', '2023-05-02', '2023-05-03', '2023-05-05'])
        class D: pass
        self.D = D(); self.D.IDX = IDX; self.D.t0 = 0
        self.D.C = np.array([100.0, 101.0, 99.5, 102.25]); self.D.TRADED = np.ones(4, bool)
        self.D.rf = np.array([0.0, 0.0001, 0.0001, 0.0002])
        self.S = np.array([np.nan, 30.0, 30.6, 30.3])
        self.ru = np.array([0.0, 0.0, 0.00005, 0.00011])

    def manual(self, cost_mult, ru):
        C, rf, S = self.D.C, self.D.rf, self.S
        NAV = 1e7
        # t＝1：x＝u＝0 → NAV 只有新台幣利息；收盤成交 w＝0.6、q＝0.4
        NAV = NAV * 0.0 * (1 + (C[1] / C[0] - 1)) + NAV * (1 - 0.0 - 0.0) * (1 + rf[1]) + 0.0
        c1 = B14.etf_trade_cost(abs(0.6 - 0.0) * NAV, 1, mult=cost_mult)
        c2 = cost_mult * 0.0020 * abs(0.4 - 0.0) * NAV
        NAV1 = NAV - (c1 + c2); x, u = 0.6, 0.4
        navs = [1e7, NAV1]; costs = (c1, c2)
        NAV = NAV1
        for t in (2, 3):
            Ev = NAV * x * (1 + (C[t] / C[t - 1] - 1)); K = NAV * (1 - x - u) * (1 + rf[t])
            U = NAV * u * (1 + ru[t]) * S[t] / S[t - 1]
            NAV = Ev + K + U; x = Ev / NAV; u = U / NAV
            navs.append(NAV)
        return navs, costs

    def test_hand_computed_u1(self):
        sim = E.simulate_fx(self.D.IDX, self.D.C, self.D.TRADED, self.D.rf, self.S, self.ru, {0: (0.6, 0.4)}, t0=0)
        navs, (c1, c2) = self.manual(1.0, self.ru)
        self.assertEqual(list(sim['nav']), navs)
        self.assertEqual(sim['cost_etf'].iloc[1], c1); self.assertEqual(sim['cost_fx'].iloc[1], c2)
        self.assertAlmostEqual(c2, 0.002 * 0.4 * (1e7 * 1.0001), places=6)
        self.assertEqual(sim['cost'].iloc[1], c1 + c2)
        self.assertEqual(sim.attrs['s_reads'], 2)

    def test_cost_mult_2_doubles_both_legs(self):
        a = E.simulate_fx(self.D.IDX, self.D.C, self.D.TRADED, self.D.rf, self.S, None, {0: (0.6, 0.4)}, t0=0)
        b = E.simulate_fx(self.D.IDX, self.D.C, self.D.TRADED, self.D.rf, self.S, None, {0: (0.6, 0.4)}, t0=0, cost_mult=2.0)
        self.assertEqual(b['cost_fx'].iloc[1], 2 * a['cost_fx'].iloc[1])
        self.assertEqual(b['cost_etf'].iloc[1], 2 * a['cost_etf'].iloc[1])
        navs, _ = self.manual(2.0, np.zeros(4))
        self.assertEqual(list(b['nav']), navs)

    def test_fx_cost_on_rebalance_uses_abs_q_minus_u(self):
        IDX = pd.bdate_range('2023-01-02', periods=30)
        D = SynD(IDX, seed=4)
        sim = run(D, syn_fx(30), {0: (0.6, 0.4), 10: (0.9, 0.1)})
        k = 11
        pre_u = sim['u'].iloc[k - 1]                                   # 前一日收盤後 u；當日估值後 u 再變
        self.assertGreater(sim['cost_fx'].iloc[k], 0.0)
        self.assertAlmostEqual(sim['cost_fx'].iloc[k] / sim['fx_value'].iloc[k], 0.0020, places=15)
        self.assertNotEqual(pre_u, 0.1)

    def test_fixed_params_refused(self):
        with self.assertRaises(E.Refuse):
            E.simulate_fx(self.D.IDX, self.D.C, self.D.TRADED, self.D.rf, self.S, None, {0: (0.6, 0.4)}, t0=0, c_fx=0.001)
        with self.assertRaises(E.Refuse):
            E.simulate_fx(self.D.IDX, self.D.C, self.D.TRADED, self.D.rf, self.S, None, {0: (0.6, 0.4)}, t0=0, cost_mult=1.5)
        with self.assertRaises(E.Refuse):
            E.simulate_fx(self.D.IDX, self.D.C, self.D.TRADED, self.D.rf, self.S, None, {0: (0.8, 0.4)}, t0=0)


# ---------------------------------------------------------------- U0 時 ru≡0；run_cell、匯出與核准
class T08_U0AndRunCell(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ap = Approval()
        IDX = d_segment_idx()
        cls.D = SynD(IDX, halts=(500, 501, 2000), seed=11)
        cls.fx = pd.Series(syn_fx(len(IDX), seed=12), index=IDX)
        cls.fx.iloc[0] = np.nan                                        # 基期無匯率值

    @classmethod
    def tearDownClass(cls):
        cls.ap.close()

    def test_u0_ru_identically_zero(self):
        cmt = pd.Series(5.0, index=pd.bdate_range('2007-01-01', '2026-12-31'))
        a = E.run_cell(self.D, 'D', 'A1', 'U0', E.D_END, fx=self.fx, **self.ap.kw())
        with self.assertRaisesRegex(E.Refuse, 'U0'):                                   # m8(b)：U0 給 CMT 一律拒跑
            E.run_cell(self.D, 'D', 'A1', 'U0', E.D_END, fx=self.fx, cmt=cmt, **self.ap.kw())
        z = E.simulate_fx(self.D.IDX, self.D.C, self.D.TRADED, self.D.rf, E.align_fx(self.D.IDX, self.fx), np.zeros(len(self.D.IDX)),
                          E.build_targets(self.D, 'A1'), t0=0)
        self.assertEqual(a['nav'].to_numpy().tobytes(), z['nav'].to_numpy().tobytes())
        self.assertEqual(a.attrs['ru']['variant'], 'U0')
        with self.assertRaises(E.Refuse):
            E.run_cell(self.D, 'D', 'A1', 'U0', E.D_END, 'usd_zero', fx=self.fx, **self.ap.kw())
        with self.assertRaises(E.Refuse):
            E.run_cell(self.D, 'D', 'A1', 'U0', E.D_END, 'usd_nospread', fx=self.fx, **self.ap.kw())

    def test_u1_and_u1_zero_variant(self):
        cmt = pd.Series(3.0, index=pd.bdate_range('2007-01-01', '2026-12-31'))
        a = E.run_cell(self.D, 'D', 'A1', 'U1', E.D_END, fx=self.fx, cmt=cmt, **self.ap.kw())
        z = E.run_cell(self.D, 'D', 'A1', 'U1', E.D_END, 'usd_zero', fx=self.fx, **self.ap.kw())
        u0 = E.run_cell(self.D, 'D', 'A1', 'U0', E.D_END, fx=self.fx, **self.ap.kw())
        self.assertEqual(z['nav'].to_numpy().tobytes(), u0['nav'].to_numpy().tobytes())
        self.assertGreater(a.attrs['ru']['n_checked'], 0)
        with self.assertRaises(E.Incomplete):                          # CMT 斷檔 ＞10 日
            E.run_cell(self.D, 'D', 'A1', 'U1', E.D_END, fx=self.fx, cmt=cmt[(cmt.index < '2015-03-02') | (cmt.index > '2015-03-20')],
                       **self.ap.kw())

    def test_export_d_segment(self):
        sim = E.run_cell(self.D, 'D', 'A1', 'U0', E.D_END, fx=self.fx, **self.ap.kw())
        rec = E.export_series(sim, self.D, E.D_END)
        self.assertEqual(rec['n'], 4637)
        self.assertEqual(rec['strategy_start'], str(self.D.IDX[1].date()))
        self.assertEqual(rec['oos_end'], E.D_END)
        r = sim['nav'].loc[self.D.IDX[0]:self.D.IDX[-1]].pct_change().iloc[1:]
        self.assertEqual(rec['series_sha256'], B15.series_sha256(r))
        self.assertEqual(rec['approval_mode'], E.MODE_TEST)
        self.assertEqual(set(E.FREEZE_FIELDS) - set(rec), set())
        self.assertIn('prereg_sha256', E.FREEZE_FIELDS)                                # m6
        self.assertEqual(rec['prereg_sha256'], F.PREREG_SHA256)
        self.assertIn('"prereg_sha256":"%s"' % F.PREREG_SHA256, E.freeze_line(rec))
        self.assertIn('"segment":"D"', E.freeze_line(rec))
        with self.assertRaises(E.Refuse):
            E.append_freeze(rec)                                       # 測試模式不得寫 FREEZE_C4A.txt
        self.assertFalse(os.path.exists(E.FREEZE_PATH))
        with self.assertRaises(E.Refuse):
            E.export_series(sim, self.D, '2026-11-19')

    def test_segment_and_variant_restrictions(self):
        kw = dict(fx=self.fx, **self.ap.kw())
        with self.assertRaises(E.Refuse):
            E.run_cell(self.D, 'D', 'A2', 'U0', E.D_END, **kw)        # D 段只跑 A1
        with self.assertRaises(E.Refuse):
            E.run_cell(self.D, 'D', 'A1', 'U0', '2026-11-19', **kw)   # D 段窗末寫死
        with self.assertRaises(E.Refuse):
            E.run_cell(self.D, 'X', 'A1', 'U0', E.D_END, **kw)
        c2 = E.run_cell(self.D, 'D', 'A1', 'U0', E.D_END, 'cost2', **kw)
        self.assertEqual(c2.attrs['variant'], 'cost2')

    def test_fx_after_eval_end_not_checked(self):
        IDX = self.D.IDX.append(pd.bdate_range('2026-11-23', periods=20))
        D2 = SynD(IDX, seed=11)
        fx = pd.Series(syn_fx(len(IDX), seed=12), index=IDX); fx.iloc[-15:] = np.nan    # 窗後缺值不影響 D 段
        sim = E.run_cell(D2, 'D', 'A1', 'U0', E.D_END, fx=fx, **self.ap.kw())
        self.assertEqual(sim.index[-1], pd.Timestamp(E.D_END))


class T09_FSegment(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ap = Approval()
        IDX = pd.bdate_range('2026-06-01', '2029-01-31')
        cls.t0 = int(np.where(IDX == pd.Timestamp('2027-02-26'))[0][0])
        cls.D = SynD(IDX, t0=cls.t0, seed=21)
        cls.fx = pd.Series(syn_fx(len(IDX), seed=22), index=IDX)

    @classmethod
    def tearDownClass(cls):
        cls.ap.close()

    def test_f_base_and_eval_dates(self):
        sim = E.run_cell(self.D, 'F', 'A3', 'U0', '2027-12-31', fx=self.fx, **self.ap.kw())
        rec = E.export_series(sim, self.D, '2027-12-31')
        self.assertEqual(rec['strategy_start'], '2027-03-01')
        sim2 = E.run_cell(self.D, 'F', 'A3', 'U0', '2028-12-31', fx=self.fx, **self.ap.kw())
        rec2 = E.export_series(sim2, self.D, '2028-12-31')
        self.assertTrue(E.check_prefix(rec2, rec))                     # 7.1 延長評估日前綴 sha
        with self.assertRaises(E.Refuse):
            E.run_cell(self.D, 'F', 'A1', 'U0', '2028-06-30', fx=self.fx, **self.ap.kw())
        with self.assertRaises(E.Refuse):
            E.run_cell(self.D, 'F', 'A1', 'U0', '2027-12-31', base_month='2027-03', fx=self.fx, **self.ap.kw())
        sim3 = E.run_cell(self.D, 'F', 'A3', 'U0', '2027-12-31', base_month=F.BASE_MONTH, fx=self.fx, **self.ap.kw())
        self.assertEqual(sim3.attrs['base_month'], F.BASE_MONTH)                       # m8(c)：三支程式共用同一基期月份常數
        self.assertEqual(E.BASE_MONTH, '2027-02')
        with self.assertRaises(E.Refuse):
            E.run_cell(self.D, 'F', 'A2', 'U0', '2027-12-31', 'cost2', fx=self.fx, **self.ap.kw())   # 敏感度只跑 A1

    def test_wrong_base_refused(self):
        D = SynD(self.D.IDX, t0=self.t0 - 1, seed=21)
        with self.assertRaises(E.Refuse):
            E.run_cell(D, 'F', 'A1', 'U0', '2027-12-31', fx=self.fx, **self.ap.kw())


class T10_ApprovalGate(unittest.TestCase):
    def setUp(self):
        self.D = SynD(pd.bdate_range('2027-01-04', '2028-01-31'), seed=1)
        self.fx = pd.Series(syn_fx(len(self.D.IDX)), index=self.D.IDX)

    def test_production_refuses_without_approval(self):
        with self.assertRaises(E.Refuse):
            E.run_cell(self.D, 'F', 'A1', 'U0', '2027-12-31', fx=self.fx)
        with self.assertRaises(E.Refuse):
            E.verify_approval()

    def test_test_mode_refuses_real_data_objects(self):
        ap = Approval()
        try:
            for cls in (B14.Data, B15.Data):
                fake = cls.__new__(cls)                                # 不載入任何真實資料，只測型別閘門
                fake.IDX, fake.t0, fake.ext = self.D.IDX, 0, None
                with self.assertRaises(E.Refuse):
                    E.run_cell(fake, 'F', 'A1', 'U0', '2027-12-31', fx=self.fx, **ap.kw())
            self.D.ext = '/tmp/x.json'
            with self.assertRaises(E.Refuse):
                E.run_cell(self.D, 'F', 'A1', 'U0', '2027-12-31', fx=self.fx, **ap.kw())
        finally:
            ap.close()

    def test_bad_approval_files(self):
        ap = Approval()
        try:
            with self.assertRaises(E.Refuse):
                E.verify_approval(ap.path, '0' * 64)                   # sha 不符
            with self.assertRaises(E.Refuse):
                E.verify_approval(ap.path, None)                       # 只給一半
            p2 = os.path.join(ap.td.name, 'bad.sha256')
            with open(p2, 'w', newline='\n') as f:
                f.write('%s  %s\n' % ('0' * 64, E.ENGINE_REL))         # 引擎 sha 不符（程式改動）
            with self.assertRaises(E.Refuse):
                E.verify_approval(p2, E.sha256_file(p2))
            p3 = os.path.join(ap.td.name, 'crlf.sha256')
            with open(p3, 'wb') as f:
                f.write(('%s  %s\r\n' % (E.sha256_file(E.__file__), E.ENGINE_REL)).encode())
            with self.assertRaises(E.Refuse):
                E.verify_approval(p3, E.sha256_file(p3))
            with self.assertRaises(E.Refuse):                          # 核准檔在 repo 內 → 不算暫存
                E.verify_approval(E.__file__, E.sha256_file(E.__file__))
            got, mode, listed = E.verify_approval(ap.path, ap.sha)
            self.assertEqual(mode, E.MODE_TEST); self.assertIn(E.ENGINE_REL, listed)
        finally:
            ap.close()

    def test_decisions_row_check(self):
        """P7（議題欄前綴分類）＋n2；測試模式只做分類，正式模式（預設）另要求定版列存在（P8）。"""
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, 'DEC.md'); pin = 'a' * 64; ps = 'b' * 64
            ok = '| 2027-01-20 | D-120 | C4-A 核准 CODE_C4A.sha256 | MON | 核准 CODE_C4A.sha256 %s；approval_pin %s | 總監 |\n' % (pin, ps)
            with open(p, 'w', encoding='utf-8') as f:
                f.write(ok)
            self.assertEqual(E.check_decisions_approval(pin, ps, p, mode=E.MODE_TEST), 'D-120')
            with self.assertRaisesRegex(E.Refuse, '定版列'):
                E.check_decisions_approval(pin, ps, p)                               # 預設正式模式：無定版列 → 拒跑
            with open(p, 'a', encoding='utf-8') as f:
                f.write('| 2027-01-21 | D-121 | C4-A 撤銷 CODE_C4A.sha256 | MON | x | 總監 |\n')
            with self.assertRaisesRegex(E.Refuse, 'D-121'):
                E.check_decisions_approval(pin, ps, p, mode=E.MODE_TEST)
            # n2：須含正面字樣「核准 CODE_C4A.sha256 <pin>」，且否定詞（不予核准、駁回…）一律拒跑；P7：議題欄前綴須為核准前綴
            for bad in ('| 2027-01-20 | D-120 | C4-A 核准 CODE_C4A.sha256 | MON | CODE_C4A.sha256 %s；approval_pin %s | 總監 |\n' % (pin, ps),
                        '| 2027-01-20 | D-120 | C4-A 核准 CODE_C4A.sha256 | MON | 核准 CODE_C4A.sha256 %s；approval_pin %s；不予核准 | 總監 |\n' % (pin, ps),
                        '| 2027-01-20 | D-120 | C4-A 核准 CODE_C4A.sha256 | MON | 駁回：核准 CODE_C4A.sha256 %s；approval_pin %s | 總監 |\n' % (pin, ps),
                        '| 2027-01-20 | D-120 | x | MON | 核准 CODE_C4A.sha256 %s；approval_pin %s | 總監 |\n' % (pin, ps),
                        '| 2027-01-20 | D-120 | C4-A MON 核准 CODE_C4A.sha256 | MON | 核准 CODE_C4A.sha256 %s；approval_pin %s | 總監 |\n' % (pin, ps)):
                with self.subTest(bad=bad[:60]):
                    with open(p, 'w', encoding='utf-8') as f:
                        f.write(bad)
                    with self.assertRaises(E.Refuse):
                        E.check_decisions_approval(pin, ps, p, mode=E.MODE_TEST)

    def test_approval_file_must_list_all_required(self):
        for miss in (F.E50_REL, F.FETCH_REL, F.CONFIG_REL, 'agents/c4a/forward/tools/test_c4a_e50_ext.py'):
            with self.subTest(miss=miss):
                ap = Approval(files=[r for r in F.REQUIRED_LISTED if r != miss])
                try:
                    with self.assertRaisesRegex(E.Refuse, '未列'):
                        E.verify_approval(ap.path, ap.sha)
                finally:
                    ap.close()

    def test_prereg_sha_checked(self):
        ap = Approval()
        try:
            with mock.patch.object(F, 'PREREG_SHA256', '0' * 64):
                with self.assertRaisesRegex(E.Refuse, 'PREREG'):
                    E.verify_approval(ap.path, ap.sha)
        finally:
            ap.close()

    def test_production_gate_is_shared_and_checks_running_file(self):
        with self.assertRaisesRegex(E.Refuse, 'approval_pin'):                        # 正式模式走 c4a_fetch.gate_verify
            E.verify_approval()
        calls = []
        orig = F.gate_verify
        def spy(root, mode, rel, f):
            calls.append((root, mode, rel, f)); return orig(root, mode, rel, f)
        with mock.patch.object(F, 'gate_verify', spy):
            with self.assertRaises(E.Refuse):
                E.verify_approval()
        self.assertEqual(calls[0][1:3], (E.MODE_PROD, E.ENGINE_REL))                 # n1：核對執行中程式即 ENGINE_REL
        self.assertEqual(os.path.realpath(calls[0][3]), os.path.realpath(E.__file__))


class T12_SpecAndInputBinding(unittest.TestCase):
    """B2（真實 DECISIONS 目前「未核准」）、m8(a) 設定檔同一口徑、m1／m2 正式模式不接受呼叫端給 fx／cmt。"""
    def test_real_decisions_owner_not_approved_and_spec_u0(self):
        oa = F.owner_approval(E.DECISIONS_PATH)
        self.assertFalse(oa['approved'])
        self.assertEqual(E.spec_from_config({E.CONFIG_REL: 'x'}, E.MODE_TEST), 'U0')
        with self.assertRaisesRegex(E.Refuse, '定版列'):                                # P5（m10）：正式模式、真實 DECISIONS 無定版列 → 拒跑
            E.spec_from_config({E.CONFIG_REL: 'x'}, E.MODE_PROD)

    def test_production_refuses_caller_inputs(self):
        D = SynD(pd.bdate_range('2027-01-04', '2028-01-31'), seed=1)
        fx = pd.Series(syn_fx(len(D.IDX)), index=D.IDX)
        fake = lambda *a, **k: dict(approval_sha256='f' * 64, mode=E.MODE_PROD, listed={E.CONFIG_REL: 'x'},
                                    decisions_row='D-300', approval_class=F.CLS_GENERAL)   # 只為測輸入綁定（不讀真實資料、不模擬）
        for seg, spec, kw in (('D', 'U0', dict(fx=fx)), ('F', 'U0', dict(fx=fx)), ('F', 'U0', dict(fx_manifest_sha256='0' * 64)),
                              ('D', 'U1', dict(cmt=pd.Series([1.0]))), ('F', 'U1', dict(cmt=pd.Series([1.0])))):
            with self.subTest(seg=seg, kw=list(kw)):
                with mock.patch.object(E, 'gate_approval', fake), mock.patch.object(E, 'spec_from_config', lambda listed, mode: spec):
                    with self.assertRaisesRegex(E.Refuse, '不得由呼叫端給'):
                        E.run_cell(D, seg, 'A1', spec, E.D_END if seg == 'D' else '2027-12-31', **kw)

    def test_parse_par_yield_descending_and_dup(self):
        txt = 'Date,"1 Mo","3 Mo"\n01/04/2099,1.0,1.30\n01/03/2099,1.0,1.25\n01/02/2099,1.0,1.20\n'
        s = E.parse_par_yield_csv(txt)                                                  # B3：新到舊 → 排序後接受
        self.assertEqual(list(s.index.strftime('%Y-%m-%d')), ['2099-01-02', '2099-01-03', '2099-01-04'])
        with self.assertRaises(E.Incomplete):
            E.parse_par_yield_csv('Date,"1 Mo","3 Mo"\n01/03/2099,1.0,1.25\n01/03/2099,1.0,1.20\n')
        with self.assertRaises(E.Incomplete):
            E.parse_par_yield_csv('Date,"1 Mo","3 Mo"\n01/03/2099,1.0\n')            # 欄數不符（與 c4a_fetch 同口徑）


class T13_FixP8(unittest.TestCase):
    """FIX_P8：P5（spec_from_config 由呼叫端傳 mode）、P11＋n10（FREEZE 記錄核定列 D 編號與類別，寫入前核對 rec）、P12（SRC_NAMING）。不讀真實市場資料、不模擬真實序列。"""
    def setUp(self):
        self.D = SynD(pd.bdate_range('2019-01-01', periods=420), halts=(30,))
        self.fx = pd.Series(syn_fx(len(self.D.IDX)), index=self.D.IDX)

    def test_p5_run_cell_passes_mode_and_production_without_tf_refused(self):
        seen = []
        fake = lambda *a, **k: dict(approval_sha256='f' * 64, mode=E.MODE_PROD, listed={E.CONFIG_REL: 'x'},
                                    decisions_row='D-300', approval_class=F.CLS_GENERAL)
        orig = E.spec_from_config
        spy_fn = lambda listed, mode: (seen.append(mode), orig(listed, mode))[1]
        with mock.patch.object(E, 'gate_approval', fake), mock.patch.object(E, 'spec_from_config', spy_fn):
            with self.assertRaisesRegex(E.Refuse, '定版列'):                             # 真實 DECISIONS 無定版列 → 正式模式拒跑
                E.run_cell(self.D, 'D', 'A1', 'U0', E.D_END)
        self.assertEqual(seen, [E.MODE_PROD])

    def test_p11_freeze_fields_and_test_mode_record(self):
        self.assertEqual(E.FREEZE_FIELDS[-2:], ('decisions_row', 'approval_class'))
        ap = Approval()
        try:
            IDX = pd.bdate_range('2026-06-01', '2028-03-31')
            D = SynD(IDX, t0=int(np.where(IDX == pd.Timestamp('2027-02-26'))[0][0]), seed=21)
            sim = E.run_cell(D, 'F', 'A1', 'U0', '2027-12-31', fx=pd.Series(syn_fx(len(D.IDX)), index=D.IDX), **ap.kw())
            rec = E.export_series(sim, D, '2027-12-31')
        finally:
            ap.close()
        self.assertEqual((sim.attrs['decisions_row'], sim.attrs['approval_class']), (None, 'test'))
        self.assertEqual((rec['decisions_row'], rec['approval_class']), (None, 'test'))
        self.assertIn('"approval_class":"test"', E.freeze_line(rec))
        with self.assertRaises(E.Refuse):
            E.append_freeze(rec)                                                              # 測試模式不得寫

    def _rec(self, **over):
        rec = dict(approval_mode=E.MODE_PROD, approval_sha256='a' * 64, code_sha256='c' * 64, prereg_sha256=F.PREREG_SHA256,
                   decisions_row='D-300', approval_class=F.CLS_GENERAL)
        rec.update(over)
        return rec

    def test_p11_n10_check_freeze_rec(self):
        listed = {E.ENGINE_REL: 'c' * 64}
        info = dict(decisions_row='D-300', approval_class=F.CLS_GENERAL)
        self.assertTrue(E.check_freeze_rec(self._rec(), 'a' * 64, listed, info))
        for k, v in (('approval_mode', E.MODE_TEST), ('approval_sha256', 'b' * 64), ('code_sha256', 'd' * 64), ('prereg_sha256', '0' * 64),
                     ('decisions_row', 'D-299'), ('decisions_row', None), ('approval_class', F.CLS_POSTFIX), ('approval_class', 'test')):
            with self.subTest(k=k, v=v):
                with self.assertRaisesRegex(E.Refuse, k):
                    E.check_freeze_rec(self._rec(**{k: v}), 'a' * 64, listed, info)
        for cls in (F.CLS_POSTFIX, F.CLS_RESTORE):
            self.assertTrue(E.check_freeze_rec(self._rec(approval_class=cls, decisions_row='D-330'), 'a' * 64, listed,
                                               dict(decisions_row='D-330', approval_class=cls)))

    def test_p11_append_freeze_writes_row_and_class(self):
        with tempfile.TemporaryDirectory() as td:
            fp = os.path.join(td, 'FREEZE_C4A.txt')
            rec = dict(self._rec(approval_class=F.CLS_RESTORE, decisions_row='D-330'), utc='2028-01-01T00:00:00Z', segment='F',
                       eval_date='2027-12-31', cell='A1', spec='U0', variant='main', strategy_start='2027-03-01', oos_end='2027-12-31', n=1,
                       series_sha256='e' * 64, manifest_d_sha256=None, manifest_fx_sha256=None)
            fake_g = lambda *a, **k: dict(approval_sha256='a' * 64, mode=E.MODE_PROD, listed={E.ENGINE_REL: 'c' * 64},
                                          decisions_row='D-330', approval_class=F.CLS_RESTORE)
            with mock.patch.object(E, 'FREEZE_PATH', fp), mock.patch.object(E, 'gate_approval', fake_g):
                E.append_freeze(rec)
                with open(fp, encoding='utf-8') as f:
                    ln = f.read()
                self.assertIn('"approval_class":"恢復"', ln); self.assertIn('"decisions_row":"D-330"', ln)
                with self.assertRaisesRegex(E.Refuse, 'decisions_row'):
                    E.append_freeze(dict(rec, decisions_row='D-320'))
                with open(fp, encoding='utf-8') as f:
                    self.assertEqual(f.read(), ln)                                        # 不符者未寫入

    def test_p12_src_naming_checked_in_test_mode(self):
        ap = Approval()
        try:
            with mock.patch.object(F, 'SRC_NAMING_SHA256', '0' * 64):
                with self.assertRaisesRegex(E.Refuse, 'SRC_NAMING'):
                    E.verify_approval(ap.path, ap.sha)
            self.assertEqual(E.verify_approval(ap.path, ap.sha)[1], E.MODE_TEST)            # 正向對照
        finally:
            ap.close()
        ap = Approval(files=[r for r in F.REQUIRED_LISTED if r != F.SRC_NAMING_REL])
        try:
            with self.assertRaisesRegex(E.Refuse, '未列'):
                E.verify_approval(ap.path, ap.sha)
        finally:
            ap.close()


    def test_n18_pycache_checked_in_test_mode(self):
        calls = []
        def spy(root, f):
            calls.append((root, f)); raise F.Refuse('tools 下有 __pycache__（模擬）')
        ap = Approval()
        try:
            with mock.patch.object(F, 'gate_check_pycache', spy):
                with self.assertRaisesRegex(E.Refuse, '__pycache__'):
                    E.verify_approval(ap.path, ap.sha)
            self.assertEqual(os.path.realpath(calls[0][1]), os.path.realpath(E.__file__))
            self.assertEqual(E.verify_approval(ap.path, ap.sha)[1], E.MODE_TEST)                # 正向對照（repo tools 下無 __pycache__）
        finally:
            ap.close()


class T14_D118(unittest.TestCase):
    """D-118 ②：m2（P11 核定列以本次核准之回傳值明確傳遞，不經模組全域）、m3（檔頭 sys.pycache_prefix）。不讀真實市場資料。"""
    def fake_gate(self, cls=F.CLS_RESTORE, did='D-330'):
        return lambda *a, **k: dict(approval_sha256='a' * 64, decisions_row=did, approval_class=cls, decisions_lineno=9,
                                    listed={E.ENGINE_REL: 'c' * 64}, prereg_sha256=F.PREREG_SHA256, src_naming_sha256=F.SRC_NAMING_SHA256)

    def test_m2_no_module_global_state(self):
        self.assertFalse(hasattr(E, '_LAST_GATE')); self.assertFalse(hasattr(E, 'approval_info'))

    def test_m2_production_gate_returns_row_and_class_after_test_mode(self):
        ap = Approval()
        try:
            self.assertEqual(E.gate_approval(ap.path, ap.sha)['approval_class'], 'test')       # 先跑一次測試模式核准
        finally:
            ap.close()
        with mock.patch.object(F, 'gate_verify', self.fake_gate()):
            g = E.gate_approval()
            self.assertEqual((g['mode'], g['decisions_row'], g['approval_class']), (E.MODE_PROD, 'D-330', F.CLS_RESTORE))
            self.assertEqual(E.verify_approval(), ('a' * 64, E.MODE_PROD, {E.ENGINE_REL: 'c' * 64}))

    def test_m2_append_freeze_uses_this_gate_values(self):
        with tempfile.TemporaryDirectory() as td:
            fp = os.path.join(td, 'FREEZE_C4A.txt')
            rec = dict(approval_mode=E.MODE_PROD, approval_sha256='a' * 64, code_sha256='c' * 64, prereg_sha256=F.PREREG_SHA256,
                       decisions_row='D-330', approval_class=F.CLS_RESTORE, utc='2028-01-01T00:00:00Z', segment='F',
                       eval_date='2027-12-31', cell='A1', spec='U0', variant='main', strategy_start='2027-03-01', oos_end='2027-12-31', n=1,
                       series_sha256='e' * 64, manifest_d_sha256=None, manifest_fx_sha256=None)
            ap = Approval()
            try:
                E.gate_approval(ap.path, ap.sha)                                                  # 測試模式核准在前，不影響之後正式核准之紀錄
            finally:
                ap.close()
            with mock.patch.object(E, 'FREEZE_PATH', fp), mock.patch.object(F, 'gate_verify', self.fake_gate()):
                E.append_freeze(rec)
                with self.assertRaisesRegex(E.Refuse, 'approval_class'):
                    E.append_freeze(dict(rec, approval_class=F.CLS_GENERAL))
            with mock.patch.object(E, 'FREEZE_PATH', fp), mock.patch.object(F, 'gate_verify', self.fake_gate(cls=F.CLS_GENERAL, did='D-300')):
                with self.assertRaisesRegex(E.Refuse, 'decisions_row'):
                    E.append_freeze(rec)
            tg = dict(approval_sha256='a' * 64, mode=E.MODE_TEST, listed={E.ENGINE_REL: 'c' * 64}, decisions_row='D-330', approval_class=F.CLS_RESTORE)
            with mock.patch.object(E, 'FREEZE_PATH', fp), mock.patch.object(E, 'gate_approval', lambda *a, **k: dict(tg)):
                with self.assertRaisesRegex(E.Refuse, '正式核准'):                                  # 本次核准非正式模式 → 拒寫
                    E.append_freeze(rec)
            with open(fp, encoding='utf-8') as f:
                lines = f.read().splitlines()
            self.assertEqual(len(lines), 1); self.assertIn('"decisions_row":"D-330"', lines[0])

    def test_m2_run_cell_attrs_from_this_gate_call(self):
        IDX = pd.bdate_range('2026-06-01', '2028-03-31')
        D = SynD(IDX, t0=int(np.where(IDX == pd.Timestamp('2027-02-26'))[0][0]), seed=22)
        g = dict(approval_sha256='b' * 64, mode=E.MODE_TEST, listed={}, decisions_row='D-777', approval_class='test')
        with mock.patch.object(E, 'gate_approval', lambda *a, **k: dict(g)):
            sim = E.run_cell(D, 'F', 'A1', 'U0', '2027-12-31', fx=pd.Series(syn_fx(len(D.IDX)), index=D.IDX))
        self.assertEqual((sim.attrs['decisions_row'], sim.attrs['approval_class'], sim.attrs['approval_sha256']), ('D-777', 'test', 'b' * 64))

    def test_m3_pycache_prefix_set_before_any_import(self):
        import ast
        self.assertEqual(E.PYCACHE_PREFIX, F.PYCACHE_PREFIX); self.assertEqual(sys.pycache_prefix, F.PYCACHE_PREFIX)
        tree = ast.parse(open(E.__file__, encoding='utf-8').read())
        idx = [i for i, n in enumerate(tree.body) if isinstance(n, ast.Assign)
               and any(isinstance(t, ast.Attribute) and t.attr == 'pycache_prefix' for t in n.targets)]
        later = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))
                 and any(a.name.split('.')[0] in ('numpy', 'pandas', 'c4a_fetch', 'benchlib', 'benchlib_v14') for a in n.names)]
        self.assertEqual(len(idx), 1); self.assertEqual(len(later), 5)
        self.assertTrue(all(tree.body.index(n) > idx[0] for n in later))


# ---------------------------------------------------------------- 輸入解析（合成檔）
class T11_Parsers(unittest.TestCase):
    def test_fx_7232_parser(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, 'fx.csv.gz')
            with gzip.open(p, 'wb') as f:
                f.write('﻿日期,NTD/USD\r\n20990102,31.234\r\n20990103,\r\n20990104,31.5\r\n'.encode('utf-8'))
            s = E.load_fx_7232(p, expect_sha=None)
            self.assertEqual(len(s), 3); self.assertTrue(np.isnan(s.iloc[1])); self.assertEqual(s.iloc[0], float('31.234'))
            with self.assertRaises(E.Refuse):
                E.load_fx_7232(p)                                      # 不是 1.2 鎖定檔
            with gzip.open(p, 'wb') as f:
                f.write('日期,USD\r\n20990102,31.2\r\n'.encode('utf-8'))
            with self.assertRaises(E.Incomplete):
                E.load_fx_7232(p, expect_sha=None)
            with gzip.open(p, 'wb') as f:
                f.write('日期,NTD/USD\r\n20990102,-\r\n'.encode('utf-8'))
            with self.assertRaises(E.Incomplete):
                E.load_fx_7232(p, expect_sha=None)

    def test_par_yield_parser(self):
        txt = 'Date,"1 Mo","3 Mo","6 Mo"\n01/03/2099,1.0,1.25,1.3\n01/02/2099,1.0,N/A,1.3\n'
        s = E.parse_par_yield_csv(txt)
        self.assertEqual(list(s.index.strftime('%Y-%m-%d')), ['2099-01-02', '2099-01-03'])
        self.assertTrue(np.isnan(s.iloc[0])); self.assertEqual(s.iloc[1], 1.25)
        with self.assertRaises(E.Incomplete):
            E.parse_par_yield_csv('Date,"1 Mo","13 Week"\n01/03/2099,1.0,1.2\n')   # 「3 Mo」欄名改變
        with tempfile.TemporaryDirectory() as td:
            ps = []
            for y, body in ((2098, '12/31/2098,1.0,1.1,1.2\n'), (2099, '01/02/2099,1.0,1.2,1.3\n')):
                p = os.path.join(td, 'py%d.csv' % y); ps.append(p)
                with open(p, 'w') as f:
                    f.write('Date,1 Mo,3 Mo,6 Mo\n' + body)
            h = hashlib.sha256()
            for p in ps:
                with open(p, 'rb') as f:
                    h.update(f.read())
            cat = h.hexdigest()
            self.assertEqual(len(E.load_par_yield_files(ps, cat)), 2)
            with self.assertRaises(E.Refuse):
                E.load_par_yield_files(ps)                             # 非 1.2 鎖定串接 sha


if __name__ == '__main__':
    unittest.main(verbosity=2)
