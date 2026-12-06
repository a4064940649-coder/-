#!/usr/bin/env python3
"""MON-29 m7：size_min_frac_skip 警告的日期與原因（主路徑；傾斜 4 格＋基底配恆等 size 掛勾）。只 import 引擎 longtool；籌碼讀 m1 存的位移 0 檔。"""
import sys, pickle
import numpy as np, pandas as pd
from scipy.special import ndtri
sys.path.insert(0, '/home/user/-/research/tw_stock_selection/agents/long_tool')
import longtool as T
P, U = T.panel()
CH = pickle.load(open('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon29_chips_shift0.pkl', 'rb'))
def ns(x, m):
    c = np.full(P.N, np.nan); c[m] = 0; ok = m & np.isfinite(x); n = ok.sum()
    if n >= 5: c[ok] = ndtri((pd.Series(x[ok]).rank().to_numpy() - .5) / n)
    return c
for sig, a in (('base', 0), ('FH', .25), ('FH', .5), ('DSNET', .25), ('DSNET', .5)):
    WM = {}
    def sel(c):
        if sig == 'base': return None
        tg = list(c.default_targets)
        if tg:
            cs = ns(CH[c.k][sig], c.eligible); mp = 1 + a * np.clip(cs[tg] / 2, -1, 1); m = mp / mp.mean()
            for j, x in zip(tg, m): WM[(c.k, j)] = x
        return None
    r = T.run(selector=sel, size=lambda c: c.u * WM.get((c.t - 1, c.j), 1.0))
    w = pd.DataFrame(r.hook_warnings)
    if len(w):
        w['frac'] = w.bought_value / w.target
        w['lot_era'] = pd.to_datetime(w.date) < pd.Timestamp('2020-10-26')
        w['m'] = [WM.get((t - 1, P.ci[c]), 1.0) for t, c in zip(w.t, w.code)]
        # 5% 成交值上限？整張？：一張的價值
        w['one_lot_value'] = [float(P.O[t, P.ci[c]]) * 1000 if hasattr(P, 'O') else np.nan for t, c in zip(w.t, w.code)]
    print(sig, a, 'blk_min', r.stats.get('blk_min'), 'blk_lot', r.stats.get('blk_lot'), 'warnings', len(w))
    if len(w): print(w[['date', 'code', 'target', 'bought_value', 'frac', 'm', 'one_lot_value', 'lot_era']].to_string())
