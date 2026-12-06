#!/usr/bin/env python3
"""MON-22：停牌日季線翻轉格數（PREREG 探查的 53 格）、DMA60 主路徑持股期間停牌事件逐日（自己挑，不用研究員的 2457／2375）。python3 -I -B m5_suspend.py"""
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
noopen = (P.MK == 1) & ~(np.isfinite(P.O) & (P.O > 0)); noopen[:P.t0] = False
flip = noopen & ~F60 & np.vstack([np.zeros((1, P.N), bool), F60[:-1]])
notr = ~(np.isfinite(P.C) & (P.C > 0)) & (P.MK == 1); notr[:P.t0] = False
flip2 = notr & ~F60 & np.vstack([np.zeros((1, P.N), bool), F60[:-1]])
print('停牌（無開盤）日 F60 真→假格數', int(flip.sum()), '；以無收盤定義', int(flip2.sum()))
traded = np.isfinite(P.C) & (P.C > 0)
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
S0 = dict(sig=sig, rank=rank, info=info, RQ={}, sigrows=sr, SD=None, max_hold=None, X=XE | ~F60)   # 原字面版：最容易在停牌日假出場
for sizing in ('W10', 'WN'):
    nav, lg, st = T.simulate_lt(P, S0, U, cost=dict(T.COSTS['strict']), capital=1e6, cap_pct=0.05, sat_w=0.7, sizing=sizing, lock=False, band=0.10, slots=10,
                                ndiv=None, idle='e50', H=None, min_frac=0.5, block={})
    hits = []
    for r in lg.itertuples():
        j, e, xt = int(r.j), int(r.ent_t), int(r.exit_t)
        for t in range(e + 1, xt):
            if not traded[t, j]:
                hits.append((str(P.COLS[j]), t, j, e, xt, r.why)); break
    print(sizing, 'DMA60_lit 主路徑：持有期內有停牌的部位', len(hits), [(h[0], str(IDX[h[1]].date()), h[5]) for h in hits])
    for h in hits:
        if h[0] in ('2457', '2375'):
            continue
        c, t, j, e, xt, why = h
        print('  事件', c, '進', IDX[e].date(), '出', IDX[xt].date(), why)
        for u in range(max(t - 2, e), min(t + 4, xt + 1)):
            print('    ', IDX[u].date(), 'O', P.O[u, j], 'C', P.C[u, j], 'R', round(float(P.R[u, j]), 5), 'G', round(float(G[u, j]), 5), 'MA60', round(float(ma60[u, j]), 5), 'F60', bool(F60[u, j]), 'traded', bool(traded[u, j]))
        break
