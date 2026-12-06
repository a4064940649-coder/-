#!/usr/bin/env python3
"""MON-29 m8：B4 假報酬、逐位等於基底的格、A0b（基底 20 條對 s75 results_v3.json）。只讀 m1_out.pkl 與 s75 結果。"""
import json, pickle
import numpy as np, pandas as pd
O = pickle.load(open('/home/user/-/research/tw_stock_selection/agents/long_s133/monitor/m1_out.pkl', 'rb'))
IDX = pd.DatetimeIndex(O['NAV_IDX']); NAV = O['NAV']; bn = O['BENCH']
cells = sorted(set(c for c, p in NAV)); paths = sorted(set(p for c, p in NAV))
ident = [c for c in cells if c != 'base' and all(np.array_equal(NAV[(c, p)], NAV[('base', p)]) for p in paths)]
print('cells bitwise identical to base on all 20 paths:', ident)
r50 = bn[1:] / bn[:-1] - 1
ev = {}
for (c, p), v in NAV.items():
    r = v[1:] / v[:-1] - 1
    for i in np.flatnonzero(np.abs(r) > 0.09):
        ev.setdefault(str(IDX[i + 1].date()), set()).add((round(float(r[i]) * 100, 2), round(float(r50[i]) * 100, 2)))
print('days with |daily ret| > 9% in any of 340 paths (date: {(path ret, 0050 ret)}):')
for d in sorted(ev): print(' ', d, sorted(ev[d])[:3], '... n distinct', len(ev[d]))
rv = json.load(open('/home/user/-/research/tw_stock_selection/agents/s75_continuous_2008_2026/v3_2026-11-25_limit7/results_v3.json'))['versions']['V_BRIDGE']['paths']
print('A0b base 20 paths max rel diff vs s75:', max(abs(NAV[('base', p)][-1] / rv[p]['final_nav'] - 1) for p in paths))
