#!/usr/bin/env python3
"""own.py 的測試：假行情上和計畫指定的 replib.simulate 逐日比（準時、晚 1／2 天、5 種資金），禁買與名單搬移用手算。跑法：python3 -I -B <本檔>"""
import sys
import types
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 's_round100'), str(HERE.parents[1] / 'rep_s154')]
import own as W
import replib as L
import test_round as T


def world(seed, thin):
    P, S, U = T.fake(seed, thin)
    r = np.random.default_rng(seed)
    P.U, P.odd_t = U, 450
    P.MK[600:, 7] = 0                                          # 一檔下市
    up = r.random(P.O.shape) < .02
    P.LIMUP = np.where(up, P.O, P.LIMUP)                        # 一些開盤漲停、跌停、沒開盤
    P.LIMDN = np.where(r.random(P.O.shape) < .02, P.O, P.LIMDN)
    P.O[r.random(P.O.shape) < .01] = np.nan
    P.O[:, :] = np.where(np.isfinite(P.O), P.O, np.nan)
    ls = {}
    for x in S['info']:
        k = x['k']
        b = [int(j) for j in np.flatnonzero(S['sig'][k])]
        ls[k] = (sorted(b, key=lambda j: -S['rank'][k, j]), frozenset(int(j) for j in np.flatnonzero(~S['X'][k])))
    return P, ls


def theirs(P, ls, cap):
    return L.simulate(P, {k: dict(buy=b, keep=set(q)) for k, (b, q) in ls.items()}, capital=cap)


class Test(unittest.TestCase):
    def test_same_as_replib(self):
        n = 0
        for seed in range(4):
            P, ls = world(seed, seed == 3)
            for d in (0, 1, 2):
                for cap in W.CAPS:
                    q = W.delayed(ls, d, P.T)
                    a, (nav, tr, _) = W.Account(P, P.t0, cap).run(q), theirs(P, q, cap)
                    self.assertLess(np.max(np.abs(a.nav[P.t0:] / nav.to_numpy() - 1)), 1e-11)
                    self.assertEqual(sorted((t['j'], t['ent'], t['exit'], t['why']) for t in a.trades), sorted(zip(tr.j, tr.ent_t, tr.exit_t, tr.why)))
                    n += len(tr)
        self.assertGreater(n, 5000)

    def test_delay_moves_whole_list(self):
        self.assertEqual(W.delayed({3: 'a', 8: 'b', 9: 'c'}, 2, 11), {5: 'a', 10: 'b'})

    def test_ban_is_inclusive_and_not_replaced(self):
        P, ls = world(0, False)
        base = W.Account(P, P.t0, 1e6).run(ls)
        x = next(t for t in base.trades if t['why'] == 'rule' and t['ent'] > 100)
        for lo, hi, blocked in ((x['ent'], x['exit'], True), (x['ent'], x['ent'], True), (x['ent'] - 9, x['ent'] - 1, False), (x['ent'] + 1, x['exit'], False)):
            a = W.Account(P, P.t0, 1e6, [(x['j'], lo, hi)]).run(ls)
            same = {(t['j'], t['ent']) for t in a.trades if t['ent'] == x['ent']}
            self.assertEqual((x['j'], x['ent']) not in same, blocked)
            before = {(t['j'], t['ent']) for t in base.trades if t['ent'] == x['ent']}
            self.assertLessEqual(same, before)                   # 不補別檔

    def test_stats(self):
        import pandas as pd
        P = types.SimpleNamespace(IDX=pd.to_datetime(['2020-01-01', '2020-07-01', '2021-01-01']))
        s = W.stats(P, 0, 2, np.array([100, 80, 121.0]))
        self.assertAlmostEqual(s['maxdd'], -.2)
        self.assertAlmostEqual(s['cagr'], 1.21 ** (365.25 / 366) - 1)


if __name__ == '__main__':
    unittest.main()
