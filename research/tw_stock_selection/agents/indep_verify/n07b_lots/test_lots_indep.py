#!/usr/bin/env python3
"""lots_indep.py 的測試。全部是手編或亂數假資料。跑法：python3 -I -B <本檔絕對路徑>"""
import pathlib
import sys
import unittest

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import lots_indep as L

Q = lambda close, value=1e9, v60=2e8, prev=None, **k: L.Quote(close, value, v60, prev or close, **k)
M = lambda f: {c: (s, n) for c, s, n, _, _ in f.trades}
FIVE = ["1101", "1102", "1103", "1104", "1105"]


class Buy(unittest.TestCase):
    def test_floor_and_no_refill(self):
        m = dict(zip(FIVE, (Q(30), Q(99), Q(100), Q(100.5), Q(250))))
        f = L.rebalance({}, FIVE, 500_000, 2_000_000, m)      # 每檔 10 萬
        self.assertEqual(f.held, {"1101": 3, "1102": 1, "1103": 1})
        self.assertAlmostEqual(f.loss["lot"], 10_000 + 1_000 + 0 + 100_000 + 100_000)

    def test_limit_up_halt_and_volume_cap(self):
        m = dict(zip(FIVE, (Q(20, up=True), Q(20, value=0, halted=True), Q(20, value=1_250_000), Q(20), Q(20))))
        f = L.rebalance({}, FIVE, 500_000, 2_000_000, m)
        self.assertEqual(f.held, {"1103": 3, "1104": 5, "1105": 5})     # 5%＝62,500 元＝3 張
        self.assertEqual((f.loss["limit"], f.loss["cap"]), (200_000, 40_000))

    def test_trim_one_each_from_largest_code(self):
        m = {c: Q(20) for c in FIVE}
        f = L.rebalance({}, FIVE, 500_000, 860_000, m)        # 25 張 50 萬，上限 43 萬 → 減 4 張
        self.assertEqual(f.held, {"1101": 5, "1102": 4, "1103": 4, "1104": 4, "1105": 4})
        f = L.rebalance({}, FIVE, 500_000, 760_000, m)        # 上限 38 萬 → 減 6 張，第二輪又從最大代號開始
        self.assertEqual(f.held, {"1101": 4, "1102": 4, "1103": 4, "1104": 4, "1105": 3})

    def test_trim_boundary_exact_half_is_allowed(self):
        m = {c: Q(20) for c in FIVE}
        self.assertEqual(L.rebalance({}, FIVE, 500_000, 1_000_000, m).loss["trim"], 0)

    def test_held_pick_limit_up_is_kept(self):
        m = {c: Q(20) for c in FIVE}
        m["1101"] = Q(20, up=True)
        f = L.rebalance({"1101": 2}, FIVE, 500_000, 2_000_000, m)
        self.assertEqual(f.held["1101"], 2)
        self.assertNotIn("1101", M(f))


class Sell(unittest.TestCase):
    def test_drop_limit_down_and_cap_are_deferred(self):
        m = {c: Q(20) for c in FIVE}
        m |= {"2001": Q(10, down=True), "2002": Q(10, value=400_000), "2003": Q(10)}
        f = L.rebalance({"2001": 4, "2002": 5, "2003": 6}, FIVE, 500_000, 2_000_000, m)
        self.assertEqual(f.pending, {"2001": 4, "2002": 3})             # 5%＝2 萬＝2 張
        self.assertEqual(M(f)["2003"], ("S", 6))
        g = L.sell_pending(f.held, f.pending, {"2001": Q(9), "2002": Q(9, value=0, halted=True)})
        self.assertEqual((g.pending, M(g)), ({"2002": 3}, {"2001": ("S", 4)}))

    def test_kept_pick_reduced_but_capped_is_deferred(self):
        m = {c: Q(20) for c in FIVE}
        m["1101"] = Q(20, value=800_000)                                 # 一天最多 2 張
        f = L.rebalance({"1101": 9}, FIVE, 500_000, 2_000_000, m)
        self.assertEqual((f.held["1101"], f.pending), (7, {"1101": 2}))

    def test_stuck_shares_count(self):
        m = {c: Q(20) for c in FIVE} | {"2001": Q(100, down=True)}
        f = L.rebalance({"2001": 1}, FIVE, 500_000, 1_000_000, m)
        self.assertEqual((f.loss["trim"], f.over, f.pending), (100_000, 0, {"2001": 1}))

    def test_over_is_reported_when_nothing_can_be_trimmed(self):
        f = L.rebalance({"2001": 9}, [], 0, 1_000_000, {"2001": Q(100, down=True)})
        self.assertEqual((f.over, f.pending), (400_000, {"2001": 9}))


    def test_trim_beyond_volume_cap_is_deferred(self):
        """稽核部的例子：五檔各 5 張、一天最多賣 2 張、上限 25 萬 → 今天各賣 2 張，還差 3 張順延。"""
        m = {c: Q(20, value=800_000) for c in FIVE}
        f = L.rebalance({c: 5 for c in FIVE}, FIVE, 500_000, 500_000, m)
        self.assertEqual((f.held, f.over), ({c: 3 for c in FIVE}, 50_000))
        self.assertEqual(f.pending, {"1105": 1, "1104": 1, "1103": 1})
        g = L.sell_pending(f.held, f.pending, m)
        self.assertEqual((sum(g.held.values()), g.pending), (12, {}))

    def test_deferral_counts_exits_already_queued(self):
        m = {c: Q(20, down=True) for c in FIVE} | {"2001": Q(100, down=True)}
        f = L.rebalance({"2001": 2} | {c: 5 for c in FIVE}, FIVE, 500_000, 1_000_000, m)
        self.assertEqual((f.over, f.pending), (200_000, {"2001": 2}))       # 2001 賣掉後就剛好 50%


class Events(unittest.TestCase):
    def start(self, opt=L.Opt()):
        s = L.Sleeve(1_000_000, opt)
        s.held, s.mkt = {"1101": 4}, {"1101": Q(50)}
        return s

    def day(self, s, q, r50=0.0):
        s.close(1, r50, {"1101": q})
        return s

    def test_dividend_uses_total_return(self):
        self.assertAlmostEqual(self.day(self.start(), Q(48, r=0.0)).basket(), 200_000)     # 配息 2 元，含息報酬 0
        self.assertEqual(self.day(self.start(), Q(51, r=.02)).held["1101"], 4)

    def test_capital_reduction(self):
        s = self.start()
        s.pend = {"1101": 2}
        self.day(s, Q(100, r=0.0, down=True))                               # 減資一半、參考價加倍
        self.assertEqual((s.held, s.pend), ({"1101": 2}, {"1101": 1}))
        self.assertAlmostEqual(s.basket(), 200_000)

    def test_fractional_holding_trades_whole_lots(self):
        m = {c: Q(20) for c in FIVE + ["2001"]}
        f = L.rebalance({"1101": 5.3, "1102": 7.4, "1103": 2.5, "2001": 1.2}, FIVE, 500_000, 2_000_000, m)
        self.assertEqual(M(f), {"1102": ("S", 2), "1103": ("B", 2), "1104": ("B", 5), "1105": ("B", 5), "2001": ("S", 1.2)})

    def test_delisting(self):
        q = Q(30, r=-.4, value=0, prev=50, delisted=True)
        s = self.day(self.start(), q)
        self.assertEqual((s.held, s.pend), ({}, {}))
        got = 120_000 - L.trade_cost("S", 4, q)
        self.assertAlmostEqual(s.total(), 1_000_000 + got - got * (.001 + .000399))        # 收回的錢買 0050
        self.assertAlmostEqual(self.day(self.start(L.Opt(delist_zero=True)), q).total(), 1_000_000)
        f = L.rebalance({}, FIVE, 500_000, 2_000_000, {c: Q(20, delisted=c == "1101") for c in FIVE})
        self.assertNotIn("1101", f.held)

    def test_missing_or_bad_quote_raises(self):
        with self.assertRaises(KeyError):
            self.start().close(1, 0.0, {})
        for q in (Q(50), Q(50, r=float("nan")), Q(float("nan"), r=0.0), Q(50, r=.1, halted=True)):
            with self.assertRaises(ValueError):
                self.day(self.start(), q)

    def test_flow_index_at_open(self):
        """0050 100 萬＋籃子 4 張。開盤：0050 +2%、個股 50→55；進出約 10%；收盤：0050 +1%、個股 52。"""
        for sign, side in ((1, "B"), (-1, "S")):
            for mult in (1, 2):
                s, q = self.start(L.Opt(mult=mult)), Q(52, r=.04, prev=50, open=55)
                t = 1_020_000 + 220_000
                x = t * .1                                                          # 實際買進或賣出的金額
                rate = .003 + .05 / 55 + (.003 if sign < 0 else 0)                  # 0.3%＋開盤價的半跳動＋賣出稅
                cost = mult * (22_000 * rate + 20)                                  # 最低 20 元，成本 ×2 時 40 元
                c50 = mult * 102_000 * (.00025 + .000399 + (.001 if sign < 0 else 0))
                s.close(1, .01, {"1101": q}, flow=sign * x + cost + c50, r50_open=.02)
                self.assertAlmostEqual(s.held["1101"], 4 + sign * .4)
                self.assertAlmostEqual(s.e50, 1_020_000 * (1 + sign * .1) * 1.01 / 1.02, places=4)
                self.assertEqual([(b[1], b[2], round(b[4], 4), round(b[5], 4)) for b in s.bits], [("1101", side, 22_000, round(cost, 4))])
                self.assertAlmostEqual(s.parked[0][2], c50, places=4)

    def test_flow_open_on_dividend_day_and_no_open(self):
        s = self.start()                                                    # 除息 5 元、平盤開 45：籃子仍是 20 萬
        s.close(1, 0.0, {"1101": Q(45, r=0.0, prev=50, open=45)}, flow=120_000, r50_open=0.0)
        self.assertAlmostEqual(s.basket(), 200_000 + s.bits[0][4])
        self.assertAlmostEqual(s.basket() / s.total(), 1 / 6)
        s = self.start()                                                    # 沒開盤價：用前收 50 估，不用收盤 40
        s.close(1, 0.0, {"1101": Q(40, r=-.2, prev=50)}, flow=120_000, r50_open=0.0)
        self.assertAlmostEqual(s.bits[0][4] / s.parked[0][1], .2)

    def test_flow_everything_out(self):
        s = self.start()
        s.open_day(1, 0.0, {"1101": Q(50, r=0.0)})
        s0 = s.raisable()                                                   # 扣成本後最多能拿的
        self.assertTrue(1_190_000 < s0 < 1_200_000)
        s = self.start()
        s.close(1, 0.0, {"1101": Q(50, r=0.0)}, flow=-s0, r50_open=0.0)
        self.assertEqual(s.held, {})
        self.assertAlmostEqual(s.e50, 0, places=3)
        with self.assertRaises(L.Unfinished):
            self.start().close(1, 0.0, {"1101": Q(50, r=0.0)}, flow=-1_200_000, r50_open=0.0)

    def fixed(self, cash, held, need, mkt, pend=None, **k):
        s = L.Sleeve(cash, L.Opt(flow="fixed", **k))
        s.held, s.mkt, s.pend = dict(held), {c: Q(20) for c in held}, dict(pend or {})
        s.close(1, 0.0, mkt, flow=-need, r50_open=0.0)
        return s

    def test_fixed_enough_cash_keeps_lots(self):
        m = {"1101": Q(20, r=0.0, open=20)}
        s = self.fixed(300_000, {"1101": 4}, 300_000 * (1 - .001649), m)      # 0050 賣出成本 0.1649%
        self.assertEqual((s.held, round(s.e50, 4), s.bits, s.forced), ({"1101": 4}, 0, [], []))
        with self.assertRaises(ValueError):
            s.close(2, 0.0, m, flow=1.0)                                     # 沒給開盤報酬

    def test_fixed_shortage_sells_one_each_from_largest(self):
        m = {c: Q(20, r=0.0, open=20) for c in FIVE}
        one, net = 20_000 - L.trade_cost("S", 1, Q(20)), 100_000 - 164.9
        s = self.fixed(100_000, dict.fromkeys(FIVE, 3), net + 6 * one - 60, m)
        self.assertEqual(s.held, {"1101": 2, "1102": 2, "1103": 2, "1104": 2, "1105": 1})
        self.assertGreaterEqual(s.e50, 0)
        s = self.fixed(100_000, dict.fromkeys(FIVE, 3), net + one - 1e-6, m)     # 剛好一張
        self.assertEqual((s.held["1105"], s.held["1104"]), (2, 3))
        self.assertAlmostEqual(s.e50, 0, places=4)
        s = self.fixed(100_000, dict.fromkeys(FIVE, 3), net + 20_000, m)     # 價金夠、扣成本不夠 → 要賣兩張
        self.assertEqual((s.held["1105"], s.held["1104"]), (2, 2))
        self.assertEqual(L.forced_summary({0: s, 1: L.Sleeve(1)}), dict(times=1, paths=1, amount=40_000))

    def test_fixed_shortage_limits(self):
        m = {c: Q(20, r=0.0, open=20) for c in FIVE}
        m |= {"1105": Q(20, r=0.0, open=20, open_down=True), "1104": Q(20, r=0.0, open=20, halted=True),
              "1103": Q(20, r=0.0), "1102": Q(20, value=400_000, r=0.0, open=20)}
        s = self.fixed(0, dict.fromkeys(FIVE, 3), 70_000, m)
        self.assertEqual(s.held, {"1102": 2, "1103": 3, "1104": 3, "1105": 3})   # 1102 一天最多 1 張
        with self.assertRaises(L.Unfinished):
            self.fixed(0, dict.fromkeys(FIVE, 3), 80_000, m)                  # 最多賣 3＋1 張，扣成本後不到 8 萬

    def test_forced_and_close_sales_share_the_daily_cap(self):
        """一天最多 5 張：開盤被迫賣 2 張，收盤只能再賣 3 張；順延賣單、轉強全賣、月重建都一樣。"""
        m = {c: Q(20, r=0.0, open=20) for c in FIVE} | {"2001": Q(20, value=2_000_000, r=0.0, open=20)}
        for act, pend in ((None, {"2001": 9}), ("exit", {}), ("build", {})):
            s = L.Sleeve(1_000_000, L.Opt(flow="fixed"))
            s.held, s.mkt, s.pend = {"2001": 9}, m, dict(pend)
            s.close(1, 0.0, m, act, FIVE, 0, flow=-1_030_000, r50_open=0.0)
            self.assertEqual((s.forced[0][3], s.held, s.pend), (2, {"2001": 4}, {"2001": 4}))
            s.close(2, 0.0, m)                                                # 隔天額度重算
            self.assertEqual(s.held, {})
        self.assertEqual(L.day_cap(Q(20, value=2_000_000), 150_000), 0)       # 開盤價較高、已超過時不可為負

    def test_buy_back_shares_the_daily_cap(self):
        """A15：一天最多 5 張，開盤被迫賣 2 張後，收盤最多只能再買 3 張。"""
        m = {c: Q(20, value=2_000_000, r=0.0, open=20) for c in FIVE}
        s = L.Sleeve(1_000_000, L.Opt(flow="fixed"))
        s.held, s.mkt = {"1105": 2}, m
        s.e50 = 40_000
        s.open_day(1, 0.0, m)
        s.flow(1, -70_000)
        self.assertEqual(s.forced[0][3], 2)
        s.e50 = 2_000_000
        f = s.close_day(1, 0.0, "build", FIVE, 1_000_000)
        self.assertEqual(s.held, dict.fromkeys(FIVE[:4], 5) | {"1105": 3})
        self.assertEqual(f.loss["cap"], 4 * 100_000 + 140_000)

    def test_fixed_shortage_uses_open_price_and_pending(self):
        s = self.fixed(0, {"1101": 3}, 30_000, {"1101": Q(22, r=.1, prev=20, open=19, down=True)}, pend={"1101": 2})
        self.assertEqual((s.held, s.pend, s.forced[0][4]), ({"1101": 1}, {}, 38_000))

    def test_small_pool_sells_old_basket(self):
        s = self.start()
        s.close(1, 0.0, {"1101": Q(50, r=0.0)}, "build", None, 500_000)
        self.assertEqual(s.held, {})


class Cost(unittest.TestCase):
    def test_hand_computed(self):
        q = Q(50)                                                        # 半跳動 0.05／50＝0.1%
        self.assertAlmostEqual(L.trade_cost("B", 2, q), 100_000 * .004 + 39.9)
        self.assertAlmostEqual(L.trade_cost("S", 2, q), 100_000 * .007 + 39.9)
        self.assertAlmostEqual(L.trade_cost("B", 1, Q(20)), 20_000 * (.003 + .00125) + 20)   # 最低 20 元
        self.assertAlmostEqual(L.trade_cost("B", 2, Q(50, v60=5e7)), 100_000 * .006 + 39.9)
        self.assertAlmostEqual(L.trade_cost("B", 2, q, L.Opt(mult=2)), 2 * L.trade_cost("B", 2, q))
        self.assertAlmostEqual(L.trade_cost("B", 2, q, L.Opt(extra=.002)), L.trade_cost("B", 2, q) + 200)

    def test_0050_leg(self):
        self.assertAlmostEqual(L.leg_cost(100_000), 100 + 39.9)               # 買 0050
        self.assertAlmostEqual(L.leg_cost(-100_000), 100 + 39.9 + 100)        # 賣 0050 加證交稅 0.1%
        self.assertAlmostEqual(L.leg_cost(-10_000, L.Opt(mult=2)), 2 * (10 + 20 + 10))
        self.assertEqual(L.leg_cost(0), 0)
        m = {c: Q(20, r=0.0) for c in FIVE + ["2001"]}
        s = L.Sleeve(1_000_000)
        s.held, s.mkt = {"2001": 10}, m
        s.close(1, 0.0, m, "build", FIVE, 500_000)                            # 賣 20 萬、買 50 萬 → 淨賣 0050 30 萬＋股票成本
        c = L.trade_cost("S", 10, m["2001"]) + 5 * L.trade_cost("B", 5, Q(20))
        self.assertEqual(len(s.legs), 1)
        self.assertAlmostEqual(s.legs[0][1], -300_000 - c)
        self.assertAlmostEqual(s.total(), 1_200_000 - c - (300_000 + c) * .002399)

    def test_one_tick_floor(self):
        self.assertAlmostEqual(L.slip_rate(Q(10.5, prev=10)), .005 + .025 / 10.5)      # 0.05／10＝0.5% > 0.3%
        self.assertAlmostEqual(L.slip_rate(Q(10, prev=9.9)), .003 + .0025)             # 跳動看前收：0.01／9.9

    def test_ticks(self):
        self.assertEqual([L.tick(p) for p in (9.99, 10, 49.95, 50, 99.9, 100, 499.5, 500, 999, 1000)],
                         [.01, .05, .05, .1, .1, .5, .5, 1, 1, 5])


class Pick(unittest.TestCase):
    S = {f"{3000 + i}": float(i // 2) for i in range(25)}

    def test_losers_ties_and_pool_size(self):
        self.assertEqual(L.pick_losers(self.S), ["3000", "3001", "3002", "3003", "3004"])
        self.assertEqual(L.pick_losers(self.S, held_by_e0=["3001"])[1], "3002")
        self.assertIsNotNone(L.pick_losers(self.S, held_by_e0=list(self.S)[:5]))
        self.assertIsNone(L.pick_losers(self.S, held_by_e0=list(self.S)[:6]))

    def test_banned(self):
        self.assertEqual(L.pick_losers(self.S, banned=["3000"])[-1], "3005")
        ban = {("3000", "2022-03"), ("3001", "2022-04")}
        self.assertEqual(L.banned_in(ban, "2022-03"), {"3000"})
        b = [("2022-03", ["3005"]), ("2022-03", ["3000"]), ("2022-04", ["3000", "3006"]), ("2022-05", ["3000"]), ("2022-06", ["3001"])]
        self.assertEqual(L.bought_back(ban, b), 1)                       # 3000 次月買回；3001 隔了一次，不算

    def test_banned_held_stock_is_sold_or_deferred(self):
        picks = L.pick_losers(self.S, banned=["3000"])
        m = {c: Q(20) for c in picks} | {"3000": Q(20, value=800_000)}
        f = L.rebalance({"3000": 5}, picks, 500_000, 2_000_000, m)
        self.assertEqual((M(f)["3000"], f.pending), (("S", 2), {"3000": 3}))

    def test_random_seed_and_ban(self):
        pool = sorted(self.S)
        want = [pool[i] for i in np.random.default_rng(268_000 + 3 * 50 + 7).permutation(25)]
        self.assertEqual(L.pick_random(self.S, L.rng_for(3, 7)), want[:5])
        self.assertEqual(L.pick_random(self.S, L.rng_for(3, 7), banned=want[:2]), want[2:7])
        seeds = {268_000 + p * 50 + g for p in range(16) for g in range(50)}
        self.assertEqual(len(seeds), 800)


class Converge(unittest.TestCase):
    def go(self, phase="validate", dec=None, rnd=None, scale=None, **k0):
        """全部正常的一組輸入，再把指定的幾格換掉。"""
        d = {k: 0.0 for k in L.deciding(phase, k0.get("flow", "index"), k0.get("cell"))} | (dec or {})
        g = {s: {k: 1e-6 for k in L.GROUPS} | (rnd or {}).get(s, {}) for s in L.RANDOM[phase]}
        e = {} if phase == "train" else {k: .01 for k in d if k != ("GRID:full", 0)} | {(s, *k): .01 for s in g for k in L.GROUPS}
        return L.convergence(phase, d, g, e | (scale or {}), **k0)

    BAD = (1.51e-4, float("nan"), float("inf"), None)

    def test_clean(self):
        self.assertFalse(self.go()["stop"] or self.go("train")["stop"])

    def test_every_deciding_run_stops(self):
        self.assertFalse(self.go(dec={("E0", 0): 1e-4})["stop"])                       # 剛好 1e-4 不算超過
        for phase, a in (("train", {}), ("train", dict(flow="fixed", cell="CT1_HALF")), ("validate", {}), ("validate", dict(flow="fixed"))):
            self.assertFalse(self.go(phase, **a)["stop"])
            for k in L.deciding(phase, a.get("flow", "index"), a.get("cell")):
                self.assertTrue(self.go(phase, dec={k: 1.51e-4}, **a)["stop"], k)
        for v in self.BAD:
            self.assertTrue(self.go(dec={("CUR", 5): v})["stop"])

    def test_fixed_train_only_takes_the_chosen_cell(self):
        one = L.deciding("train", "fixed", "CT12_HALF")
        self.assertEqual({n for n, _ in one}, {"E0", "CUR", "RB_HALF", "CT12_HALF", "CT12_HALF:K7"})
        self.assertEqual((len(one), len(L.deciding("train", "index"))), (65, 82))
        for extra in ({("CT1_HALF", 0): 0.0}, {("CT1_HALF:K7", 0): 0.0}):                # 帶了另一格
            with self.assertRaises(ValueError):
                self.go("train", dec=extra, flow="fixed", cell="CT12_HALF")
        for a in (("train", "fixed"), ("train", "fixed", "RB_HALF"), ("train", "index", "CT1_HALF"), ("train", "x"), ("x", "index")):
            with self.assertRaises(ValueError):
                L.deciding(*a)

    def test_compare_never_passes(self):
        ok, a = dict(stop=False, reasons=[]), {"x": 1.0, "y": 2.0}
        self.assertEqual(L.compare(ok, a, dict(a), 0)["status"], "相符")
        self.assertEqual(L.compare(ok, a, a | {"y": 2.1}, .01)["status"], "不相符")
        self.assertEqual(L.compare(dict(stop=True, reasons=["x"]), a, a, 0)["status"], "未完成")
        for b, t in (({"x": 1.0}, 0), (a | {"x": float("nan")}, 0), (a, float("nan"))):
            with self.assertRaises(ValueError):
                L.compare(ok, a, b, t)

    def test_one_percent_per_scenario(self):
        bad = [(p, g) for g in range(2) for p in range(16)]                            # 每條路徑最多 2 組
        r = self.go(rnd={"ban5": dict.fromkeys(bad[:8], 2e-4)})
        self.assertEqual((r["stop"], len(r["listed"]["ban5"])), (False, 8))            # 8／800 剛好 1%
        self.assertTrue(self.go(rnd={"ban5": dict.fromkeys(bad[:9], 2e-4)})["stop"])
        self.assertFalse(self.go(rnd={s: dict.fromkeys(bad[:8], 2e-4) for s in ("base", "ban5", "cost2")})["stop"])

    def test_same_path_more_than_two(self):
        f = lambda n: self.go(rnd={"cost2": {(3, g): 2e-4 for g in range(n)}})["stop"]
        self.assertEqual((f(2), f(3)), (False, True))
        self.assertFalse(self.go(rnd={"base": {(3, 0): 2e-4, (3, 1): 2e-4}, "ban5": {(3, 0): 2e-4}})["stop"])

    def test_not_finite_random_stops(self):
        for v in self.BAD[1:]:
            self.assertTrue(self.go(rnd={"base": {(0, 0): v}})["stop"])

    def test_scale_error_any_group_stops(self):
        self.assertFalse(self.go(scale={("base", 0, 0): -.05})["stop"])
        for v in (.0501, -.0501, float("nan"), None):
            self.assertTrue(self.go(scale={("base", 0, 0): v})["stop"])
            self.assertTrue(self.go(scale={("GRID", 0): v})["stop"])

    def test_missing_input_is_refused(self):
        d = {k: 0.0 for k in L.deciding("train", "index")}
        g = {"base": {k: 0.0 for k in L.GROUPS}}
        less = {"base": {k: 0.0 for k in L.GROUPS if k != (0, 0)}}
        for a, b, c in (({}, g, {}), (dict(list(d.items())[1:]), g, {}), (d, {}, {}), (d, less, {}), (d, g, {("E0", 0): 0.0})):
            with self.assertRaises(ValueError):
                L.convergence("train", a, b, c)
        with self.assertRaises(ValueError):
            L.convergence("validate", {k: 0.0 for k in L.deciding("validate", "index")}, g, {})

    def test_control_values(self):
        v = {(p, g): float(g) for p, g in L.GROUPS}
        full, keep = L.control_values(v, [(0, 0), (0, 1)])
        self.assertEqual((full[0], keep[0], full[1], keep[1]), (24.5, 25.5, 24.5, 24.5))
        for x in self.BAD[1:]:
            with self.assertRaises(ValueError):
                L.control_values(v | {(2, 3): x}, [(2, 3)])
        with self.assertRaises(ValueError):
            L.control_values({k: 0.0 for k in v if k != (0, 0)}, [])

    def test_four_rounds_and_both_measures(self):
        one, n = np.ones(3), []
        r = L.fixed_point(lambda a: (n.append(1), (a * 0 + 5, one))[1], one, one)
        self.assertEqual((len(n), r[2]), (4, 0.0))
        i = iter(range(1, 99))
        self.assertGreater(L.fixed_point(lambda a: (a * 1.001, one), one, one)[2], 1e-4)               # 只有金額在動
        self.assertGreater(L.fixed_point(lambda a: (a, one * (1 + next(i) / 100)), one, one)[2], 1e-4)  # 只有淨值在動
        self.assertEqual(L.fixed_point(lambda a: (a, one * np.nan), one, one)[2], float("inf"))

    def test_whole_lots_can_flip_forever(self):
        """整張造成的來回跳動：金額高時多買一張、下一輪金額就低 → 四輪後仍不收斂。"""
        step = lambda a: (np.array([1_000_000.0 - (300 if a[0] >= 999_900 else 0)]), np.ones(1))
        self.assertGreater(L.fixed_point(step, np.array([1e6]), np.ones(1))[2], 1e-4)

    def test_verdict(self):
        ok, bad = dict(stop=False, reasons=[]), dict(stop=True, reasons=["x"])
        both = {"index": ok, "fixed": ok}
        self.assertEqual(L.verdict(both, lambda f, c: True)["status"], "通過")
        for k in L.NEEDED:
            self.assertEqual(L.verdict(both, lambda f, c: (f, c) != k), dict(status="不通過", failed=[k]))
        called = []
        for r in ({"index": ok, "fixed": bad}, {"index": bad, "fixed": ok}):
            self.assertEqual(L.verdict(r, lambda *a: called.append(a))["status"], "未完成")
        self.assertEqual(called, [])                                                   # 停下時不打開任何結果
        with self.assertRaises(ValueError):
            L.verdict({"index": ok}, lambda *a: True)
        with self.assertRaises(ValueError):
            L.verdict(both, lambda *a: None)


class Random(unittest.TestCase):
    def test_invariants(self):
        """2,000 次亂數換股＋一段亂數日子：張數、上限、現金都要對得起來。"""
        r = np.random.default_rng(1)
        for _ in range(2000):
            codes = [f"{4000 + i}" for i in range(9)]
            m = {}
            for c in codes:
                k = r.integers(0, 10)
                m[c] = Q(round(float(r.uniform(10, 300)), 1), 0.0 if k == 0 else float(r.uniform(1e5, 5e7)),
                         halted=k == 0, up=k == 1, down=k == 2)
            held = {c: int(r.integers(1, 12)) for c in codes[:5] if r.random() < .6}
            picks = [str(c) for c in r.permutation(codes)[:5]]
            own = sum(n * 1000 * m[c].close for c, n in held.items()) + float(r.uniform(5e5, 4e6))
            target = own * .5 * float(r.uniform(.8, 1.2))
            f = L.rebalance(held, picks, target, own, m)
            after = dict(held)
            for c, s, n, p, cost in f.trades:
                q = m[c]
                self.assertGreater(cost, 0)
                self.assertFalse(q.halted or (s == "B" and q.up) or (s == "S" and q.down))
                self.assertLessEqual(n * 1000 * p, .05 * q.value + 1e-3)
                after[c] = after.get(c, 0) + (n if s == "B" else -n)
                if s == "B":
                    self.assertIn(c, picks)
                    self.assertLessEqual(after[c] * 1000 * p, target / 5 + 1e-3)
            self.assertEqual({c: n for c, n in after.items() if n}, f.held)
            worth = sum(n * 1000 * m[c].close for c, n in f.held.items())
            self.assertAlmostEqual(max(0, worth - own / 2), f.over, places=3)
            for c, n in f.held.items():
                if c not in picks:
                    self.assertEqual(f.pending[c], n)

    def test_sleeve_cash_and_exit(self):
        """60 天亂數行情，有配息、資金進出、跌停、量不足：每天總額＝前一天＋報酬＋進出−成本；最後要能全部賣完。"""
        r = np.random.default_rng(2)
        for opt in (L.Opt(), L.Opt(flow="fixed"), L.Opt(mult=2)):
            s = L.Sleeve(1_500_000, opt)
            px = {f"{5000 + i}": 40.0 + i for i in range(30)}
            for day in range(60):
                amt = float(r.normal(0, 20_000)) if r.random() < .3 else 0.0
                amt = 0.0 if abs(amt) < 2_000 else amt
                old, px = px, {c: round(p * float(1 + r.normal(0, .02)), 2) for c, p in px.items()}
                div = {c: 1.5 if r.random() < .1 else 0.0 for c in px}
                m = {c: Q(p, value=6e6, prev=old[c], down=bool(r.random() < .05), r=(p + div[c]) / old[c] - 1,
                          open=round(p * float(1 + r.normal(0, .01)), 2)) for c, p in px.items()}
                r50 = float(r.normal(0, .01))
                ro = float(r.normal(0, .01))
                # 另一種算法：開盤估值 → 依比例進出 → 收盤估值
                eq = {c: n * (px[c] + div[c]) / px[c] for c, n in s.held.items()}
                e, w = s.e50 * (1 + ro), {c: n * 1000 * m[c].open for c, n in eq.items()}
                n0, b0 = len(s.log), len(s.bits)
                act = "exit" if day == 45 else "build" if day in (3, 20, 40) else None
                picks = [str(c) for c in r.permutation(sorted(px))[:5]] if day != 40 else None
                s.close(day, r50, m, act, picks, 750_000 if act == "build" else 0, flow=amt, r50_open=ro)
                paid = sum(b[5] for b in s.bits[b0:]) + sum(x[2] for x in s.parked if x[0] == day)
                g = (amt - paid) / (e + sum(w.values())) if opt.flow == "index" else 0.0
                stay = e * (1 + g) if opt.flow == "index" else e + amt - paid
                before = stay * (1 + r50) / (1 + ro) + sum(n * (1 + g) * 1000 * px[c] for c, n in eq.items())
                self.assertAlmostEqual(before - sum(t[5] for t in s.log[n0:]) - sum(x[2] for x in s.legs if x[0] == day), s.total(), places=4)
                trade = sum((1 if t[2] == "S" else -1) * t[3] * 1000 * t[4] - t[5] for t in s.log[n0:])
                self.assertAlmostEqual(trade, sum(x[1] for x in s.legs if x[0] == day), places=4)
                if day == 3:
                    self.assertTrue(s.held)
            self.assertEqual((s.held, s.pend), ({}, {}))
            self.assertEqual(bool(s.bits), opt.flow == "index")


if __name__ == "__main__":
    unittest.main(verbosity=1)
