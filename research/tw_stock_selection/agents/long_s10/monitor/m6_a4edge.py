#!/usr/bin/env python3
"""MON-22：正式跑第 1 次 A4 停止的那一筆（TS25 × WN_70，2011-08-22 標記）獨立重算：引擎連乘、np.cumprod、G 比值三種算法。python3 -I -B m6_a4edge.py"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
AG = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T
P, U = T.panel(); T._set_version('v3'); G = P.G; IDX = P.IDX
ma60 = pd.DataFrame(G).rolling(60, min_periods=60).mean().to_numpy()
with np.errstate(invalid='ignore'):
    F60 = G > ma60; R20 = np.full(G.shape, np.nan); R20[20:] = G[20:] / G[:-20] - 1
RT = T.surge_rt('B2'); S, av = RT['S'], RT['av']
sig = np.zeros((P.T, P.N), bool); rank = np.full((P.T, P.N), np.nan); XE = np.zeros((P.T, P.N), bool); info = []
for m in S.index:
    k = av[m]
    if k >= P.T or k < 61:
        continue
    s = S.loc[m].to_numpy()
    if int((U[k] & np.isfinite(s)).sum()) < 50:
        continue
    s = T.cslib.ins15_mask_row(P, m, k, s)
    fin = U[k] & np.isfinite(s); idx = np.flatnonzero(fin & F60[k]); lma = idx[np.argsort(-s[idx], kind='stable')]
    pool = lma[:10]; tgt = pool[R20[k, pool] > 0.10][:10]
    sig[k, tgt] = True; rank[k, tgt] = s[tgt]; XE[k, :] = True; XE[k, lma[:20]] = False; info.append(dict(k=int(k), n_tgt=int(len(tgt))))
sr = np.zeros(P.T, bool); sr[[x['k'] for x in info]] = True
S0 = dict(sig=sig, rank=rank, info=info, RQ={}, sigrows=sr, SD=None, max_hold=None, X=XE)
nav, lg, st = T.simulate_lt(P, S0, U, cost=dict(T.COSTS['strict']), capital=1e6, cap_pct=0.05, sat_w=0.7, sizing='WN', lock=False, band=0.10, slots=10,
                            ndiv=None, idle='e50', H=None, min_frac=0.5, block={}, trail=0.25, trail_daily=True)
x = lg[(lg.why == 'trail') & (lg.exit_t == int(np.searchsorted(IDX.values, np.datetime64('2011-08-23'))))]
print(x[['code', 'ent_t', 'exit_t', 'shares', 'why']].assign(ent=[str(IDX[i].date()) for i in x.ent_t]))
for r in x.itertuples():
    j, e, xt = int(r.j), int(r.ent_t), int(r.exit_t)
    g = P.CF[e, j] / P.O[e, j]; pk = g; eng_hit = None
    for t in range(e + 1, xt):
        g *= (1 + P.R[t, j]); pk = max(pk, g)
        if g <= pk * 0.75 and eng_hit is None:
            eng_hit = t
    gc = (P.CF[e, j] / P.O[e, j]) * np.cumprod(np.r_[1.0, 1 + P.R[e + 1:xt, j]]); pc = np.maximum.accumulate(gc)
    gG = (P.CF[e, j] / P.O[e, j]) * G[e:xt, j] / G[e, j]; pG = np.maximum.accumulate(gG)
    m = xt - 1
    print(r.code, '進', IDX[e].date(), '出', IDX[xt].date(), '引擎式首次觸發', IDX[eng_hit].date() if eng_hit else None)
    print('  標記日', IDX[m].date(), '引擎連乘 g/peak = %.17f' % (g / pk), ' cumprod = %.17f' % (gc[-1] / pc[-1]), ' G 比值 = %.17f' % (gG[-1] / pG[-1]))
    print('  cumprod 判成立(無容忍)', bool(gc[-1] <= pc[-1] * 0.75), ' 加 1e-9', bool(gc[-1] <= pc[-1] * 0.75 * (1 + 1e-9)), ' G 加 1e-6', bool(gG[-1] <= pG[-1] * 0.75 * (1 + 1e-6)))
    print('  前一天 g/peak', '%.6f' % (gc[-2] / pc[-2]))
