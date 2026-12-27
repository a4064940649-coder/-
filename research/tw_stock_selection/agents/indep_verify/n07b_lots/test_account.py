#!/usr/bin/env python3
"""account.py、study.py 的測試。行情全是亂數假資料。跑法：python3 -I -B <本檔絕對路徑>
對照：把共用引擎 s10lib.simulate_s10 的函式原文取出，用同一份假行情跑，逐日比淨值、逐筆比交易。"""
import ast
import math
import pathlib
import sys
import types
import unittest

import numpy as np
import pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import account as A
import lots_indep as L
import study as Y

AG = HERE.parents[1]


def shared_engine():
    """只取需要的函式原文，不 import 共用模組（那會連到真實資料的快取設定）。"""
    def grab(path, names, env):
        for n in ast.parse(path.read_text()).body:
            if isinstance(n, ast.FunctionDef) and n.name in names:
                exec(compile(ast.Module([n], []), str(path), "exec"), env)
        return env
    st = grab(AG / "s1_shortterm_leaderboard/stlib.py", {"_fee", "etf_tick"}, {"np": np, "math": math})
    cs = grab(AG / "o_ext_canslim_xs/cslib.py", {"tick"}, {"np": np})
    env = dict(np=np, pd=pd, math=math, COSTS={}, FEE=0.001425 * 0.28, TAX=0.003, MINFEE=20.0, TAX_ETF=0.001,
               cslib=types.SimpleNamespace(tick=cs["tick"], ODD_DATE=pd.Timestamp("2020-10-26")),
               stlib=types.SimpleNamespace(_fee=st["_fee"], etf_tick=st["etf_tick"]))
    return grab(AG / "s10_exit_details/s10lib.py", {"simulate_s10"}, env)["simulate_s10"]


ENGINE = shared_engine()


def fake(seed=0, n=60, start="2018-01-01", end="2022-12-31", thin=False, vol=.018, top=300, bears=((.32, .42), (.62, .75), (.86, .93))):
    """假行情：漲跌停、停牌、除息、減資、下市、量不足都有；指數有兩段空頭。"""
    r = np.random.default_rng(seed)
    dates = np.arange(np.datetime64(start), np.datetime64(end) + np.timedelta64(1, 'D'))
    dates = dates[np.is_busday(dates)]
    T = len(dates)
    tick = np.vectorize(L.tick)
    mkt = r.normal(.0006, .009, T)
    for a, b in bears:
        mkt[int(a * T):int(b * T)] -= .0045
    p0 = np.exp(r.uniform(np.log(12), np.log(top), n))
    O, C, CF, R, REF, AMT, MK = (np.full((T, n), np.nan) for _ in range(7))
    MK[:] = 1
    last = p0.copy()
    for t in range(T):
        ref = last.copy()
        div = r.random(n) < .004
        ref[div] *= .95
        cut = r.random(n) < .0004                       # 減資：參考價變 1.6 倍
        ref[cut] *= 1.6
        tk = tick(ref)
        ref = np.maximum(np.round(ref / tk) * tk, .5)
        up = np.floor(ref * 1.1 / tick(ref * 1.1) + 1e-9) * tick(ref * 1.1)
        dn = np.ceil(ref * .9 / tick(ref * .9) - 1e-9) * tick(ref * .9)
        rnd = lambda x: np.clip(np.round(x / tick(x)) * tick(x), dn, up)
        jump = np.where(r.random(n) < .02, r.choice([-.2, .2], n), 0)
        o = rnd(ref * np.exp(r.normal(0, .008, n) + jump * (r.random(n) < .5)))
        c = rnd(o * np.exp(mkt[t] + r.normal(0, vol, n) + jump))
        halt = r.random(n) < .004
        o[halt], c[halt] = np.nan, np.nan
        if t:
            gone = MK[t - 1] == 0
        else:
            gone = np.zeros(n, bool)
        gone |= (r.random(n) < .0001) & (t > 300)
        MK[t:, gone] = 0
        o[gone], c[gone] = np.nan, np.nan
        O[t], C[t], REF[t] = o, c, np.where(np.isfinite(c), ref, last)
        R[t] = np.where(np.isfinite(c), c / ref - 1, 0)
        last = np.where(np.isfinite(c), c, last)
        CF[t] = last
        AMT[t] = np.where(np.isfinite(c), np.exp(r.normal(np.log(2e6 if thin else 2e8), .8, n)), np.where(gone, np.nan, 0))
    tk = tick(REF * 1.1)
    LU = np.floor(REF * 1.1 / tk + 1e-9) * tk
    tk = tick(REF * .9)
    LD = np.ceil(REF * .9 / tk - 1e-9) * tk
    v60 = pd.DataFrame(np.nan_to_num(AMT)).rolling(60).mean().to_numpy() * (100 if thin else 1)
    G = np.cumprod(1 + R, axis=0)
    e = 90 * np.exp(np.cumsum(mkt + r.normal(0, .003, T)))
    eo = np.concatenate([[90.0], e[:-1]]) * np.exp(r.normal(0, .004, T))
    UA = np.isfinite(C) & (np.nan_to_num(v60) >= 1e7) & (CF >= 10)
    tx = 10000 * np.exp(np.cumsum(mkt))
    M = A.Market(dates, [f"{2000 + i}" for i in range(n)], O, C, CF, R, REF, AMT, LU, LD, MK, v60, G, np.cumsum(MK > 0, axis=0), UA, e, eo, eo, e)
    early = np.arange(np.datetime64(start) - np.timedelta64(420, 'D'), np.datetime64(start))
    early = early[np.is_busday(early)]
    tx_d = np.concatenate([early, dates])
    tx_c = np.concatenate([10000 * np.exp(np.cumsum(r.normal(0, .004, len(early)))) , tx])
    return M, A.panel_states(tx_d, tx_c, dates), r


def signals(M, seed, shift=0, first=70):
    """假的衛星名單：每月一次，亂數分數；可續抱約 20 檔。"""
    r = np.random.default_rng(1000 + seed)
    buy, keep = {}, {}
    for t in range(first, M.T - 6):
        if M.month[t] != M.month[t - 1]:
            k = t + 7 + shift
            if k >= M.T:
                break
            s = r.random(M.N)
            js = [j for j in np.argsort(-s) if M.UA[k, j]]
            keep[k] = {M.codes[j] for j in js[:20]}
            buy[k] = [(M.codes[j], float(s[j])) for j in js[:10] if r.random() < .6]
    return A.Signals(buy, keep)


def run_shared(M, sig, t0, cap, mult, unit=None):
    """用共用引擎跑同一份行情；unit 給了就把 0050 換成該單位報酬組成的指數。"""
    e, eo = M.E50, M.E50O
    if unit is not None:
        e, eo = np.ones(M.T), np.ones(M.T)
        for t in range(t0 + 1, M.T):
            eo[t] = e[t - 1] * (1 + unit[t, 0])
            e[t] = eo[t] * (1 + unit[t, 1])
    P = types.SimpleNamespace(T=M.T, N=M.N, t0=t0, O=M.O, CF=M.CF, R=M.R, REF=M.REF, AMT=M.AMT, G=M.G, C=M.C, LIMUP=M.LIMUP, LIMDN=M.LIMDN, MK=M.MK,
                              E50=e, E50O=eo, E50O_raw=M.PO, E50C_raw=M.PC, IDX=pd.DatetimeIndex(M.dates), COLS=np.array(M.codes))
    S = dict(sig=np.zeros((M.T, M.N), bool), rank=np.full((M.T, M.N), np.nan), X=np.zeros((M.T, M.N), bool), max_hold=None,
             sigrows=np.zeros(M.T, bool), info=[dict(k=k, n_tgt=len(sig.buy[k])) for k in sig.keep])
    for k in sig.keep:
        S["sigrows"][k] = True
        S["X"][k] = [c not in sig.keep[k] for c in M.codes]
        for c, v in sig.buy[k]:
            S["sig"][k, M.col[c]], S["rank"][k, M.col[c]] = True, v
    return ENGINE(P, S, np.ones((M.T, M.N), bool), sat_w=.7, cost=dict(cmult=mult, xslip=.003, oddx=0.0), capital=cap)


class Satellite(unittest.TestCase):
    def compare(self, mine, theirs, M, t0, tol):
        nav, lg, _ = theirs
        self.assertLess(np.max(np.abs(mine.nav[t0:] / nav.to_numpy() - 1)), tol)
        key = lambda c, e, x, w: (str(c), int(e), int(x), w)
        self.assertEqual(sorted(key(x["code"], x["ent"], x["exit"], x["why"]) for x in mine.trades),
                         sorted(key(M.codes[a], b, c, d) for a, b, c, d in zip(lg.j, lg.ent_t, lg.exit_t, lg.why)))
        return len(lg)

    def test_e0_matches_shared_engine(self):
        """E0：跨整張、零股兩個時期，成本 0、1、2 倍，量足與量不足。"""
        n = 0
        for seed in range(4):
            M, _, _ = fake(seed, thin=seed == 3)
            sig = signals(M, seed)
            for mult in (0.0, 1.0, 2.0):
                for cap in (1e6, 2.2e6):
                    n += self.compare(A.simulate(M, sig, 5, cap, L.Opt(mult=mult)), run_shared(M, sig, 5, cap, mult), M, 5, 2e-4)      # 引擎每次進出最多留約 20 元現金
        self.assertGreater(n, 1000)

    def test_cur_matches_shared_engine(self):
        M, _, _ = fake(1)
        none = A.Signals({}, {})
        r = A.simulate(M, none, 5, 2.2e6)
        self.compare(r, run_shared(M, none, 5, 2.2e6, 1.0), M, 5, 1e-6)
        self.assertEqual(r.trades, [])

    def test_basket_runs_match_index_replacement(self):
        """成本 0 時，把我算出的 0050 部位單位報酬放回共用引擎，淨值必須完全一樣（驗證等比例動與一起算的寫法）。"""
        for seed in (0, 2):
            M, on, _ = fake(seed)
            sig, opt = signals(M, seed), L.Opt(mult=0.0)
            act, segs = A.schedule(on, M.month, 5)
            e0 = A.simulate(M, sig, 5, 2.2e6, opt)
            r = A.simulate(M, sig, 5, 2.2e6, opt, act, A.baskets(M, act, e0, "CT12"), e0)
            self.assertGreater(len(r.sleeve.log), 20)
            self.compare(r, run_shared(M, sig, 5, 2.2e6, 0.0, r.unit), M, 5, 1e-9)
            self.assertGreater(np.max(np.abs(r.nav[5:] / e0.nav[5:] - 1)), 1e-3)

    def test_ban_blocks_that_month_only(self):
        M, _, _ = fake(0)
        sig = signals(M, 0)
        r = A.simulate(M, sig, 5, 2.2e6)
        x = r.trades[10]
        ban = {(x["code"], M.month[x["ent"]])}
        b = A.simulate(M, sig, 5, 2.2e6, ban=ban)
        self.assertFalse([y for y in b.trades if (y["code"], M.month[y["ent"]]) in ban])
        self.assertTrue([y for y in b.trades if y["code"] == x["code"]] or len(b.trades) > 10)

    def test_future_prices_do_not_matter(self):
        """把 t 之後的行情換掉，t 以前的淨值與名單不變（K5）。"""
        M, on, _ = fake(0)
        cut = 900
        N, _, _ = fake(0)
        rr = np.random.default_rng(9)
        for f in ("O", "C", "CF"):
            getattr(N, f)[cut + 1:] *= rr.uniform(.9, 1.1)
        N.G[cut + 1:] *= rr.uniform(.5, 2, N.G[cut + 1:].shape)
        N.R[cut + 1:] += np.where(np.isfinite(N.O[cut + 1:]), .01, 0)
        out = []
        for X in (M, N):
            sig = signals(M, 0)
            act, _ = A.schedule(on, X.month, 5)
            e0 = A.simulate(X, sig, 5, 2.2e6)
            pk = A.baskets(X, act, e0, "CT1")
            out.append((A.simulate(X, sig, 5, 2.2e6, L.Opt(), act, pk, e0).nav[5:cut + 1], {d: v for d, v in pk.items() if act[d][1] <= cut}))
        np.testing.assert_array_equal(out[0][0], out[1][0])
        self.assertEqual(out[0][1], out[1][1])


class Basket(unittest.TestCase):
    def setUp(self):
        self.M, self.on, _ = fake(0)
        self.sig = signals(self.M, 0)
        self.act, self.segs = A.schedule(self.on, self.M.month, 5)
        self.e0 = A.simulate(self.M, self.sig, 5, 2.2e6)

    def test_all_on_equals_e0(self):
        act, segs = A.schedule(np.ones(self.M.T, bool), self.M.month, 5)
        self.assertEqual((act, segs), ({}, []))
        r = A.simulate(self.M, self.sig, 5, 2.2e6, L.Opt(), act, {}, self.e0)
        np.testing.assert_array_equal(r.nav, self.e0.nav)

    def test_same_as_e0_before_first_basket(self):
        r = A.simulate(self.M, self.sig, 5, 2.2e6, L.Opt(), self.act, A.baskets(self.M, self.act, self.e0, "CT12"), self.e0)
        d = min(x[0] for x in r.sleeve.log)
        np.testing.assert_array_equal(r.nav[5:d], self.e0.nav[5:d])

    def test_books_balance_in_both_modes(self):
        """兩種口徑：0050 不為負、籃子不超過一半（建籃當天）、出場後清空、張數不動時沒有零碎進出。"""
        for flow in ("index", "fixed"):
            for kind in ("CT12", "CT1", "RND"):
                pk = A.baskets(self.M, self.act, self.e0, kind, path=0, group=0)
                r = A.simulate(self.M, self.sig, 5, 2.2e6, L.Opt(flow=flow), self.act, pk, self.e0)
                self.assertTrue(np.all(r.nav[5:] > 0) and r.sleeve.e50 >= 0)
                self.assertEqual(bool(r.sleeve.bits), flow == "index")
                self.assertTrue(all(len(v) == 5 for v in pk.values() if v))
                self.assertTrue(set(r.own) <= {d for d, (w, _) in self.act.items() if w == "build"})
                bought = {}
                for d, c, s, n, p, k in r.sleeve.log:
                    if s == "B":
                        bought[d] = bought.get(d, 0) + n * 1000 * p
                        self.assertEqual(self.act[d][0], "build")
                        self.assertEqual(n, int(n))
                for d, v in bought.items():
                    self.assertLessEqual(v, r.own[d] / 2 + 1e-3)
                    self.assertLessEqual(v, self.e0.part[d] / 2 + 1e-3)

    def test_episodes_sum_to_basket_profit(self):
        r = A.simulate(self.M, self.sig, 5, 2.2e6, L.Opt(), self.act, A.baskets(self.M, self.act, self.e0, "CT12"), self.e0)
        ep, S = A.episodes(self.M, r, 0), r.sleeve
        want = sum((1 if s == "S" else -1) * n * 1000 * p - k for _, _, s, n, p, k in S.log)
        want += sum((1 if s == "S" else -1) * a - k for _, _, s, _, a, k in S.bits) + S.basket()
        self.assertAlmostEqual(sum(x[0] for x in ep if x[3] == "籃子"), want, places=3)
        self.assertEqual(sum(x[3] == "衛星" for x in ep), len(r.trades))
        self.assertEqual([x[0] for x in ep], sorted((x[0] for x in ep), reverse=True))

    def test_scale_capital(self):
        run = lambda x: A.simulate(self.M, self.sig, 5, x, end=700)
        r, cap, err = A.scale_capital(run, 2.2e6, 700)
        self.assertLess(abs(err), .05)                            # 整張買賣使淨值一格一格跳，找不到剛好的資金
        self.assertAlmostEqual(r.nav[700] / 2.2e6 - 1, err)
        n = []
        A.scale_capital(lambda x: (n.append(1), types.SimpleNamespace(nav=[x * 1.5 * (1 + .01 * len(n))]))[1], 1e6, 0)
        self.assertEqual(len(n), 6)

    def test_half_cash(self):
        """RB_HALF：狀態不變時每天＝一半 0050＋一半定存；轉弱那天計一次移轉成本。"""
        h = A.HalfCash(L.Opt(), np.full(9, .0001))
        h.open_day(0, 0.0, {}, 100.0)
        h.flow(0, 1e6)
        v = h.v
        self.assertAlmostEqual(v + v * (.00025 + .000399), 1e6, places=4)
        h.close_day(0, 0.0, "build", pc=100.0)
        self.assertAlmostEqual(h.v, v * (1 - .5 * (.000399 + .00025 + .001)))
        v = h.v
        h.open_day(1, .02, {}, 100.0)
        h.close_day(1, .01, None, pc=100.0)
        self.assertAlmostEqual(h.v, v * (1 + .5 * (1.02 * 1.01 - 1) + .5 * .0001))
        r = A.simulate(self.M, self.sig, 5, 2.2e6, L.Opt(), self.act, sleeve=A.HalfCash(L.Opt(), np.zeros(self.M.T)))
        self.assertTrue(np.all(r.nav[5:] > 0))


class Calendar(unittest.TestCase):
    def test_ma200b(self):
        x = np.concatenate([np.full(200, 100.0), [98.1, 97.0, 99.0, 101.0, 103.0]])
        s = A.ma200b(x)
        self.assertEqual(s[198:], [None, True, True, False, False, False, True])

    def test_dates_missing_from_panel_are_dropped_first(self):
        d = np.arange(np.datetime64("2020-01-01"), np.datetime64("2020-01-01") + 260)
        x = np.r_[np.full(230, 100.0), np.full(30, 90.0)]
        panel = np.delete(d[210:], 25)
        s = A.panel_states(d, x, panel)
        keep = np.delete(np.arange(260), 235)
        np.testing.assert_array_equal(s, [A.ma200b(x[keep])[i] for i in range(210, 259)])
        with self.assertRaises(ValueError):
            A.panel_states(d[:240], x[:240], d[210:])

    def test_schedule(self):
        """月底：4、9。3 轉弱（隔天成交，剛好月底→5 再建）、9 月底重建、11 轉強。"""
        mon = np.array(["a"] * 5 + ["b"] * 5 + ["c"] * 5)
        on = np.ones(15, bool)
        on[3:11] = False
        act, segs = A.schedule(on, mon, 0)
        self.assertEqual(act, {4: ("build", 3), 5: ("build", 4), 10: ("build", 9), 12: ("exit", 11)})
        self.assertEqual((len(segs), segs[0].first, segs[0].back, segs[0].days), (1, 3, 11, 8))
        self.assertEqual(A.schedule(A.drop_segment(on, segs[0]), mon, 0), ({}, []))
        on[:] = False                                             # 起始就是 off；最後一天不成交、不當月底
        act, segs = A.schedule(on, mon, 0)
        self.assertEqual((sorted(act), segs[0].back), ([1, 5, 10], None))
        on[:] = True
        on[4:9] = False                                           # 月底當天轉弱只建一次；轉強日不重建
        self.assertEqual(A.schedule(on, mon, 0)[0], {5: ("build", 4), 10: ("exit", 9)})

    def test_scores_and_random_reseed(self):
        M, on, _ = fake(0)
        t = 400
        s12, s1 = A.scores(M, t, "CT12"), A.scores(M, t, "CT1")
        c = next(iter(s12))
        j = M.col[c]
        self.assertAlmostEqual(s12[c], np.prod(1 + M.R[t - 251:t - 20, j]) - 1)
        self.assertAlmostEqual(s1[c], np.prod(1 + M.R[t - 20:t + 1, j]) - 1)
        self.assertEqual(A.scores(M, 251, "CT12"), {})
        act = {300: ("build", 299), 500: ("build", 499), 700: ("build", 699), 800: ("exit", 799), 900: ("build", 899)}
        e0 = types.SimpleNamespace(after=[frozenset()] * M.T)
        a = A.baskets(M, act, e0, "RND", path=2, group=3)
        b = A.baskets(M, act, e0, "RND", path=2, group=3, reseed_from=600)
        only = A.baskets(M, {d: x for d, x in act.items() if d > 600}, e0, "RND", path=2, group=3)
        self.assertEqual(({d: a[d] for d in (300, 500)}, {d: b[d] for d in (700, 900)}), ({d: b[d] for d in (300, 500)}, only))
        self.assertNotEqual(a[700], b[700])


class Gates(unittest.TestCase):
    def test_metrics(self):
        d = np.array(["2020-01-01", "2020-07-01", "2021-01-01"], "datetime64[D]")
        nav = np.array([100.0, 80.0, 121.0])
        self.assertAlmostEqual(Y.cagr(nav, d, 0, 2), 1.21 ** (365.25 / 366) - 1)
        self.assertAlmostEqual(Y.mdd(nav, 0, 2), -.2)
        x = np.cumprod(1 + np.random.default_rng(0).normal(.001, .01, 500))
        r = pd.Series(x).pct_change().dropna()
        self.assertAlmostEqual(Y.sharpe(x, 0, 499), r.mean() / r.std() * 252 ** .5)
        diff, se = Y.memmel_se(x, x * 1.0, 0, 499)
        self.assertEqual((diff, round(se, 9)), (0, 0))

    def test_t0_gate(self):
        self.assertTrue(Y.t0_gate([.01] * 16))
        self.assertFalse(Y.t0_gate([.0099] * 16))                       # 中位數不到 1pp
        good = [.02, .02, .02, -.01] * 4
        self.assertTrue(Y.t0_gate(good))                                 # 剛好 12 條
        self.assertFalse(Y.t0_gate([.02, .02, -.01, -.01] + good[:12]))  # 11 條
        one_bad = [-.01, -.01, -.01, .02] + [.02] * 12                   # 13 條，但位移 0 中位數為負
        self.assertFalse(Y.t0_gate(one_bad))
        for bad in ([.02] * 15, [.02] * 15 + [math.nan]):
            with self.assertRaises(ValueError):
                Y.t0_gate(bad)

    def test_v_group(self):
        ok = dict(d=[.03] * 16, ban=[.01] * 16, bears=[[-.02] * 16, [0] * 16], v2=.02)
        self.assertTrue(all(Y.v_group(**ok).values()))
        self.assertFalse(Y.v_group(**(ok | dict(d=[.0199] * 16)))["V2"])
        self.assertFalse(Y.v_group(**(ok | dict(d=[0.0] * 16)))["V1"])
        self.assertFalse(Y.v_group(**(ok | dict(ban=[0.0] * 16)))["V3"])
        self.assertFalse(Y.v_group(**(ok | dict(bears=[[0] * 16, [-.0201] * 16])))["V4"])

    def test_s_criteria(self):
        d = np.arange(np.datetime64("2019-12-31"), np.datetime64("2023-12-31") + 1)
        up = np.exp(np.arange(len(d)) * .0004 + .002 * np.sin(np.arange(len(d))))
        rf = np.zeros(len(d))
        self.assertTrue(all(Y.s_criteria(up, d, 0, len(d) - 1, rf).values()))
        s = Y.s_criteria(1 / up, d, 0, len(d) - 1, rf)
        self.assertFalse(any(s.values()))


class Study(unittest.TestCase):
    """整套流程用假資料走一遍（隨機組只跑 2 組）；另外用假成績檢查次序。"""

    def lab(self, seed=0):
        M, on, _ = fake(seed)
        b = int(np.flatnonzero(M.month == "2020-12")[-1])
        c = M.T - 1
        return Y.Lab(M, [signals(M, seed, s) for s in range(4)], on, 5, 300, b, c, 2.2e6, np.zeros(M.T), [(b, b + 120), (b + 200, c)], groups=2)

    def test_train_and_validate_run_end_to_end(self):
        lab = self.lab()
        t = Y.train(lab)
        self.assertIn(t["status"], ("不通過", "只算了等比例動，張數不動待策略端"))
        self.assertEqual(set(t["gates"]["CT12_HALF"]), {"T0-E0", "T0-MECH", "T0-RB", "T0-CUR", "T0-OFF", "T0-K7"})
        self.assertTrue(all(isinstance(v, (bool, np.bool_)) for g in t["gates"].values() for v in g.values()))
        v = Y.validate(lab, "CT12_HALF")
        self.assertEqual(len(v["gates"]), 4 + 2 * 5 + 3 + 5)
        self.assertTrue(lab.scale and max(map(abs, lab.scale.values())) <= .05)
        self.assertEqual({len(k) for k in lab.scale}, {6})
        with self.assertRaises(ValueError):
            Y.validate(lab, None)

    def test_order_and_status(self):
        """替換模擬與成績：格的年化差由表給定，檢查選格、張數不動只核一格、不過不改選。"""
        def study(diff, fixed_diff, **kw):
            seen = []
            M = types.SimpleNamespace(dates=None)
            lab = types.SimpleNamespace(a=0, b=1, groups=1, on=np.zeros(30, bool), M=M, segs=[A.Segment(0, None, 1), A.Segment(0, None, 1)])

            def go(kind, i, *, phase, opt=L.Opt(), ban=(), g=None, on=None, ban_key=""):
                seen.append((kind, opt.flow))
                x = 0.0 if kind in ("E0", "CUR", "RND", "RB_HALF") else (diff if opt.flow == "index" else fixed_diff)[kind]
                return types.SimpleNamespace(nav=np.array([1.0, 1.1 + x, 1.3 + x]), x=x)
            lab.go, lab.e0 = go, lambda i, phase: go("E0", i, phase=phase)
            lab.ann = lambda r, a, b: r.x
            lab.random = lambda i, f, **k: [f(go("RND", i, g=0, **k))]
            lab.control = lambda rows, ls: Y.Lab.control(lab, rows, ls)
            old = Y.sharpe, Y.best_segment, Y.A.drop_segment
            Y.sharpe, Y.best_segment, Y.A.drop_segment = (lambda *a: 0.0), (lambda *a: 0), (lambda on, s: on)
            lab.b = 25
            lab.on[:] = False
            navs = lambda n: n
            old_mdd, Y.mdd = Y.mdd, lambda *a: -.1
            try:
                return Y.train(lab, **kw), seen
            finally:
                Y.sharpe, Y.best_segment, Y.A.drop_segment = old
                Y.mdd = old_mdd
        both = dict(CT12_HALF=.02, CT1_HALF=.03)
        r, seen = study(both, both)
        self.assertEqual((r["candidate"], r["frozen"], r["status"]), ("CT1_HALF", None, "只算了等比例動，張數不動待策略端"))
        self.assertNotIn("fixed", {f for _, f in seen})
        r, seen = study(both, dict(CT12_HALF=.02, CT1_HALF=.001), fixed=True)     # 選出的那格不過 → 整題不過、不改選
        self.assertEqual((r["frozen"], r["status"]), (None, "不通過"))
        self.assertNotIn(("CT12_HALF", "fixed"), seen)
        r, _ = study(dict(CT12_HALF=.02, CT1_HALF=.02), both, fixed=True)          # 同分依登記順序
        self.assertEqual((r["frozen"], r["status"]), ("CT12_HALF", "凍結"))
        r, seen = study(dict(CT12_HALF=.0, CT1_HALF=.0), both, fixed=True)
        self.assertEqual((r["frozen"], r["status"]), (None, "不通過"))
        self.assertNotIn("fixed", {f for _, f in seen})

    def test_control_with_and_without(self):
        lab = types.SimpleNamespace(groups=3)
        rows = [[1.0, 2.0, 9.0]] * 16
        c = Y.Lab.control(lab, rows, {(0, 2)})
        self.assertEqual((c["all"][0], c["without"][0], c["without"][1]), (2.0, 1.5, 2.0))
        for bad in ([[1.0, 2.0]] * 16, [[1.0, 2.0, math.nan]] * 16):
            with self.assertRaises(ValueError):
                Y.Lab.control(lab, bad, ())


if __name__ == "__main__":
    unittest.main(verbosity=1)
