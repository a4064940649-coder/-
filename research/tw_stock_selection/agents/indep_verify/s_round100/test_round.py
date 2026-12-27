#!/usr/bin/env python3
"""round_engine.py 的測試，全用假行情。跑法：python3 -I -B <本檔絕對路徑>"""
import ast
import math
import sys
import types
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parents[1]
sys.path[:0] = [str(HERE), str(AG / 'r109_replicate_s108')]


def grab(path, names, env):
    for n in ast.parse(path.read_text()).body:
        if isinstance(n, ast.FunctionDef) and n.name in names:
            exec(compile(ast.Module([n], []), str(path), 'exec'), env)
    return env


st = grab(AG / 's1_shortterm_leaderboard/stlib.py', {'_fee', 'etf_tick'}, dict(np=np, math=math))
cs = grab(AG / 'o_ext_canslim_xs/cslib.py', {'tick'}, dict(np=np))
for name, d in dict(stlib=dict(FEE=0.001425 * 0.28, TAX=0.003, MINFEE=20.0, TAX_ETF=0.001, _fee=st['_fee'], etf_tick=st['etf_tick']),
                    cslib=dict(tick=cs['tick'], ODD_DATE=pd.Timestamp('2020-10-26')),
                    s10lib=dict(COSTS=dict(strict=dict(cmult=1.0, xslip=.003, oddx=0.0)))).items():
    sys.modules[name] = types.ModuleType(name)
    sys.modules[name].__dict__.update(d)
import round_engine as E

ORIG = grab(AG / 'r109_replicate_s108/r109lib.py', {'simulate_lot'}, dict(sys=sys, np=np, pd=pd, math=math))['simulate_lot']


def fake(seed, thin=False, lo=12, hi=900, T=900, N=50):
    r = np.random.default_rng(seed)
    tk = cs['tick']
    O, C, REF, AMT = (np.full((T, N), np.nan) for _ in range(4))
    last = np.exp(r.uniform(np.log(lo), np.log(hi), N))
    last = np.round(last / tk(last)) * tk(last)
    m = r.normal(.0006, .01, T)
    for t in range(T):
        REF[t] = last
        O[t] = np.round(last * np.exp(r.normal(0, .01, N)) / tk(last)) * tk(last)
        C[t] = np.maximum(np.round(np.clip(O[t] * np.exp(m[t] + r.normal(0, .02, N)), last * .91, last * 1.09) / tk(last)) * tk(last), .5)
        last = C[t]
    AMT[:] = np.exp(r.normal(np.log(1e6 if thin else 3e8), .7, (T, N)))
    e = 90 * np.exp(np.cumsum(m))
    P = types.SimpleNamespace(T=T, N=N, t0=5, O=O, C=C, CF=C, R=C / REF - 1, REF=REF, AMT=AMT, LIMUP=REF * 1.1, LIMDN=REF * .9, MK=np.ones((T, N)), E50=e,
                              E50O=np.r_[90, e[:-1]], E50O_raw=np.r_[90, e[:-1]], IDX=pd.bdate_range('2019-06-03', periods=T), COLS=np.array([str(2000 + i) for i in range(N)]))
    S = dict(sig=np.zeros((T, N), bool), rank=np.full((T, N), np.nan), X=np.zeros((T, N), bool), max_hold=None, sigrows=np.zeros(T, bool), info=[])
    for k in range(20, T - 2, 21):
        s = r.random(N)
        o = np.argsort(-s)
        S['info'].append(dict(k=k)); S['sigrows'][k] = True
        S['X'][k] = True; S['X'][k, o[:18]] = False
        pick = o[:10][r.random(10) < .6]
        S['sig'][k, pick] = True; S['rank'][k, pick] = s[pick]
    return P, S, np.ones((T, N), bool)


def run(P, S, U, rule=None, **k):
    return E.simulate_round(P, S, U, rule=rule, **k)


class Rules(unittest.TestCase):
    def test_eight(self):
        self.assertEqual(list(E.RULES), ['U100', 'U200', 'U300', 'U500', 'UALL', 'N200', 'N500', 'U10P'])
        f = lambda k, sh, p: E.RULES[k].apply(sh, p)
        self.assertEqual([f('UALL', s, 3000) for s in (1, 99, 100, 101, 1209, 1300)], [100, 100, 100, 200, 1300, 1300])
        for k, cap in (('U100', 100), ('U200', 200), ('U300', 300), ('U500', 500)):
            self.assertEqual((f(k, 1209, cap), f(k, 1209, cap + .5)), (1300, 1209))
        self.assertEqual([f('N200', s, 200) for s in (49, 50, 149, 150, 1249, 1250, 1209)], [49, 100, 100, 200, 1200, 1300, 1200])
        self.assertEqual((f('N200', 1209, 200.5), f('N500', 1209, 500), f('N500', 1209, 505)), (1209, 1200, 1209))
        self.assertEqual([f('U10P', s, 900) for s in (1209, 1000, 1001, 91, 90, 1818, 1819, 182, 181)], [1300, 1000, 1100, 100, 90, 1900, 1900, 200, 181])
        for bad in (float('nan'), 0.0):
            with self.assertRaises(ValueError):
                f('U100', 100, bad)

    def test_price_basis(self):
        """股價上限用哪一天的價，只有剛好跨過上限的那幾筆不同。"""
        P, S, U = fake(1)
        S['sig'][:] = False; S['sig'][20, 3] = True; S['rank'][20, 3] = 1.0
        P.C[20, 3] = 199.0; P.O[21, 3] = 201.0; P.LIMUP[21, 3], P.LIMDN[21, 3] = 218, 180
        a, b = (run(P, S, U, E.Rule('up', 200, price_at=x))[1].iloc[0].shares for x in ('signal_close', 'open'))
        self.assertEqual((a % 100, b), (0, run(P, S, U)[1].iloc[0].shares))
        self.assertGreater(a, b)


class Runner(unittest.TestCase):
    def test_gate(self):
        import run as X
        sha = 'ab' * 32
        row = f'| 2026-12-27 | D-999 | S-ROUND100 准予執行一次，登記 {sha[:12]} | 總監 |'
        self.assertTrue(X.allowed(row, 'D-999', sha))
        for t, d in ((row, 'D-99'), (row.replace('執行', ''), 'D-999'), (row.replace(sha[:12], ''), 'D-999'), (row.replace('S-ROUND100', ''), 'D-999'), ('', 'D-999')):
            self.assertFalse(X.allowed(t, d, sha))

    def test_summary(self):
        import run as X
        a = [dict(cagr=.1 * i, maxdd=-.1 * i, maxw=.1 * i) for i in range(1, 4)]
        b = [dict(r, cagr=r['cagr'] + .01, maxdd=r['maxdd'] - .02) for r in a]
        c = X.summary(a)
        d = X.summary(b, c, a)
        self.assertAlmostEqual((c['cagr_worst'], c['maxdd_worst'], c['maxw_worst']), (.1, -.1 * 3, .1 * 3))
        self.assertAlmostEqual(d['vs_control']['cagr_median'], .01)
        self.assertAlmostEqual(d['vs_control']['maxdd_worst'], -.02)
        self.assertAlmostEqual(d['paired_cagr_median'], .01)


class Engine(unittest.TestCase):
    def test_none_is_identical(self):
        for seed in range(3):
            for thin in (False, True):
                P, S, U = fake(seed, thin)
                for lot in ('Z0all', 'Z0', 'W1', 'W2'):
                    for k in (dict(capital=1e6), dict(capital=8e5, start_t=300, sweep_min=16000.0)):
                        a, b = ORIG(P, S, U, lot=lot, **k), E.simulate_round(P, S, U, lot=lot, **k)
                        self.assertTrue(np.array_equal(a[0].to_numpy(), b[0].to_numpy(), equal_nan=True) and a[1].equals(b[1]))

    def test_shares_follow_rule(self):
        n = 0
        for seed in range(3):
            P, S, U = fake(seed)
            for name, rule in E.RULES.items():
                nav, lg, s = run(P, S, U, rule)
                self.assertTrue(np.all(nav > 0))
                self.assertEqual(len(s['over']), len(lg))
                n += len(lg)
                if not s['cut_cap'] and not s['cut_cash']:
                    hi = [(sh, sh0, o) for _, sh, sh0, o in s['over']]
                    self.assertTrue(all(sh % 100 == 0 or sh == sh0 for sh, sh0, o in hi))
                    self.assertTrue(all(abs(sh - sh0) < 100 for sh, sh0, o in hi))
                    if name[0] == 'U':
                        self.assertTrue(all(sh >= sh0 for sh, sh0, o in hi))
        self.assertGreater(n, 1000)

    def test_money_is_conserved(self):
        """不計成本、股價與 0050 都不動時，湊不湊淨值都不變（多買的錢確實從 0050 出）。"""
        P, S, U = fake(0)
        for a in ('O', 'C', 'CF', 'REF'):
            setattr(P, a, np.repeat(P.C[:1], P.T, 0))
        P.R = np.zeros_like(P.R); P.LIMUP, P.LIMDN = P.REF * 1.1, P.REF * .9
        P.E50 = P.E50O = P.E50O_raw = np.full(P.T, 90.0)
        for rule in (None, *E.RULES.values()):
            nav, lg, s = run(P, S, U, rule, cost=dict(cmult=0.0, xslip=0.0, oddx=0.0))
            self.assertLess(np.max(np.abs(nav / 1e6 - 1)), 1e-12)
            self.assertGreater(len(lg), 100)

    def test_one_buy_by_hand(self):
        """第一筆：100 萬、每檔 7 萬、股價 53 → 原 1,3xx 股；進位後多買的金額與持股成本都對得起來。"""
        P, S, U = fake(0)
        k = 20
        S['sig'][:] = False; S['sig'][k, 3] = True; S['rank'][k, 3] = 1.0
        P.O[k + 1, 3] = 53.0; P.LIMUP[k + 1, 3], P.LIMDN[k + 1, 3] = 58, 48
        P.C[k, 3] = 53.0
        a, b = run(P, S, U)[1].iloc[0], run(P, S, U, E.RULES['UALL'])[1].iloc[0]
        self.assertGreater(a.shares % 100, 0)
        self.assertEqual(b.shares, -(-a.shares // 100) * 100)
        px = 53 * (1 + .5 * .1 / 53 + .003)
        whole = b.shares // 1000 * 1000
        fee = sum(max(20, q * px * .000399) for q in (whole, b.shares - whole) if q)
        self.assertAlmostEqual(b.cost, b.shares * px + fee, places=6)

    def test_volume_cap_and_cash(self):
        P, S, U = fake(2, thin=True)
        for rule in (E.RULES['UALL'], E.Rule('up', cap_floor=False)):
            _, lg, s = run(P, S, U, rule)
            self.assertGreater(s['cut_cap'], 0)
            for _, r in lg.iterrows():
                self.assertLessEqual(r.shares * P.O[r.ent_t, r.j], .05 * P.AMT[r.ent_t, r.j] + 1e-6)
        r = E.Rule('up')
        self.assertEqual([r.cut(x, 0) for x in (1250, 99)], [1200, 99])
        self.assertEqual([r.step(x, 0) for x in (1300, 200, 100, 99)], [1200, 100, 99, 98])
        self.assertEqual(E.Rule('up', unit=1).step(1300, 0), 1299)

    def test_expensive_stock_small_account(self):
        """高價股：一檔 3,000 元、目標 7 萬 → 原 23 股，進位成 100 股＝30 萬，單檔遠超過目標。"""
        P, S, U = fake(0)
        k = 20
        S['sig'][:] = False; S['sig'][k, 3] = True; S['rank'][k, 3] = 1.0
        P.O[k + 1, 3] = 3000.0; P.LIMUP[k + 1, 3], P.LIMDN[k + 1, 3] = 3300, 2700
        P.C[k, 3] = 3000.0
        for name, want in (('UALL', 100), ('U500', None), ('U10P', None)):
            base = run(P, S, U)[1].iloc[0].shares
            self.assertEqual(run(P, S, U, E.RULES[name])[1].iloc[0].shares, want or base)
        self.assertGreater(run(P, S, U, E.RULES['UALL'])[2]['over'][0][0], 4)


if __name__ == '__main__':
    unittest.main(verbosity=1)
