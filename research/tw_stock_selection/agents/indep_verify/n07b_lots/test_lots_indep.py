#!/usr/bin/env python3
"""lots_indep.py 的測試。全部是手編或亂數假資料。跑法：python3 -I -B <本檔絕對路徑>"""
import pathlib
import sys
import unittest

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import lots_indep as L

Q = lambda close, value=1e9, v60=2e8, **k: L.Quote(close, value, v60, **k)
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

    def test_stuck_shares_count_or_not(self):
        m = {c: Q(20) for c in FIVE} | {"2001": Q(100, down=True)}
        a = L.rebalance({"2001": 1}, FIVE, 500_000, 1_000_000, m)
        b = L.rebalance({"2001": 1}, FIVE, 500_000, 1_000_000, m, L.Opt(count_stuck=False))
        self.assertEqual((a.loss["trim"], b.loss["trim"]), (100_000, 0))

    def test_over_is_reported_when_nothing_can_be_trimmed(self):
        f = L.rebalance({"2001": 9}, [], 0, 1_000_000, {"2001": Q(100, down=True)})
        self.assertEqual((f.over, f.pending), (400_000, {"2001": 9}))


class Cost(unittest.TestCase):
    def test_hand_computed(self):
        q = Q(50, v60=2e8)                                               # 半跳動 0.05／50＝0.1%
        self.assertAlmostEqual(L.trade_cost("B", 2, q), 100_000 * .004 + 39.9)
        self.assertAlmostEqual(L.trade_cost("S", 2, q), 100_000 * .007 + 39.9)
        self.assertAlmostEqual(L.trade_cost("B", 1, Q(20)), 20_000 * (.003 + .00125) + 20)   # 最低 20 元
        self.assertAlmostEqual(L.trade_cost("B", 2, Q(50, v60=5e7)), 100_000 * .006 + 39.9)
        self.assertAlmostEqual(L.trade_cost("B", 2, q, mult=2), 2 * L.trade_cost("B", 2, q))
        self.assertAlmostEqual(L.trade_cost("B", 2, q, extra=.002), L.trade_cost("B", 2, q) + 200)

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
        self.assertEqual(len(L.pick_losers(self.S, banned=["3000"], opt=L.Opt(ct_refill=False))), 4)

    def test_random_seed_and_ban(self):
        pool = sorted(self.S)
        want = [pool[i] for i in np.random.default_rng(268_000 + 3 * 50 + 7).permutation(25)]
        self.assertEqual(L.pick_random(self.S, L.rng_for(3, 7)), want[:5])
        self.assertEqual(L.pick_random(self.S, L.rng_for(3, 7), banned=want[:2]), want[2:7])
        seeds = {268_000 + p * 50 + g for p in range(16) for g in range(50)}
        self.assertEqual(len(seeds), 800)


class Converge(unittest.TestCase):
    G = lambda self, bad=0, v=2e-4: {(p, g): (v if p * 50 + g < bad else 1e-6) for p in range(16) for g in range(50)}

    def test_deciding_always_stops(self):
        ok = self.G()
        self.assertFalse(L.convergence({"E0": 1e-4}, {"base": ok})["stop"])          # 剛好 1e-4 不算超過
        for v in (1.51e-4, float("nan"), float("inf"), None):
            self.assertTrue(L.convergence({"E0": 0.0, "CT12": v}, {"base": ok})["stop"])

    def test_random_threshold(self):
        r = L.convergence({"E0": 0.0}, {"base": self.G(8)})
        self.assertEqual((r["stop"], len(r["listed"]["base"])), (False, 8))         # 8／800 剛好 1%
        self.assertTrue(L.convergence({"E0": 0.0}, {"base": self.G(9)})["stop"])

    def test_denominator_readings_differ(self):
        one = {"a": self.G(1), "b": self.G(0)}
        nine = {"a": self.G(9), "b": self.G(0)}
        stop = lambda g, by: L.convergence({"E0": 0.0}, g, opt=L.Opt(pool_by=by))["stop"]
        self.assertEqual([stop(one, b) for b in ("scenario", "path", "all")], [False, True, False])
        self.assertEqual([stop(nine, b) for b in ("scenario", "path", "all")], [True, True, False])

    def test_removal_is_refused(self):
        g = self.G(1)
        del g[(0, 0)]
        with self.assertRaises(ValueError):
            L.convergence({"E0": 0.0}, {"base": g})
        with self.assertRaises(KeyError):
            L.control_medians(g, [])

    def test_side_by_side(self):
        v = {(p, g): float(g) for p in range(16) for g in range(50)}
        r = L.control_medians(v, [(0, 0), (0, 1)])
        self.assertEqual((r[0]["all"], r[0]["without"], r[0]["dropped"]), (24.5, 25.5, 2))
        self.assertEqual((r[1]["all"], r[1]["without"]), (24.5, 24.5))

    def test_four_rounds_always(self):
        n = []
        x, gap = L.fixed_point(lambda a: (n.append(1), a * 0 + 5.0)[1], np.ones(3))
        self.assertEqual((len(n), gap), (4, 0.0))
        self.assertTrue(L.failed(L.fixed_point(lambda a: a * 1.001, np.ones(3))[1]))
        self.assertTrue(L.failed(L.fixed_point(lambda a: a * np.nan, np.ones(3))[1]))

    def test_whole_lots_can_flip_forever(self):
        """整張造成的來回跳動：買 5 張就只夠買 4 張、買 4 張又夠買 5 張 → 四輪後仍不收斂。"""
        step = lambda a: np.array([1_000_000 - (300 if a[0] >= 1_000_000 - 100 else 0)], float)
        self.assertTrue(L.failed(L.fixed_point(step, np.array([1_000_000.0]))[1]))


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
        r = np.random.default_rng(2)
        for opt in (L.Opt(), L.Opt(small_pool="keep")):
            s = L.Sleeve(1_500_000, opt)
            px = {f"{5000 + i}": 40.0 + i for i in range(30)}
            for day in range(60):
                px = {c: round(p * float(1 + r.normal(0, .02)), 2) for c, p in px.items()}
                m = {c: Q(p, value=6e6, down=bool(r.random() < .05)) for c, p in px.items()}
                r50 = float(r.normal(0, .01))
                before = s.e50 * (1 + r50) + sum(n * 1000 * px[c] for c, n in s.held.items())
                old, n0 = dict(s.held), len(s.log)
                act = "exit" if day == 45 else "build" if day in (3, 20, 40) else None
                picks = [str(c) for c in r.permutation(sorted(px))[:5]] if day != 40 else None
                s.close(day, r50, m, act, picks, 750_000 if act == "build" else 0)
                self.assertAlmostEqual(before - sum(t[5] for t in s.log[n0:]), s.total(), places=4)
                if day == 40:
                    self.assertEqual(s.held == old, opt.small_pool == "keep" and len(s.log) == n0)
            self.assertEqual((s.held, s.pend), ({}, {}))


if __name__ == "__main__":
    unittest.main(verbosity=1)
