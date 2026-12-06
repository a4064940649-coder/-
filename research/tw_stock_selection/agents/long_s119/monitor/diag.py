#!/usr/bin/env python3
"""MON-03 診斷：列出 open_chart 日報酬差最大的日期（只印日期、差值、部位，無價格）。"""
import runpy, sys
import pandas as pd
g = runpy.run_path('/home/user/-/research/tw_stock_selection/agents/long_s119/monitor/recalc.py', run_name='diag')
nav = g['nav']; mine = g['mine']; sig = g['sig']
th = nav['S119_open_chart_strict'].pct_change()
d = (mine['open_chart'] - th.reindex(mine['open_chart'].index))
big = d.abs().sort_values(ascending=False).head(12)
for t in big.index:
    j = nav.index.get_loc(t)
    print(t.date(), round(d[t]*100, 3), 'pp | sig t-2,t-1:', sig.shift(2).get(t), sig.shift(1).get(t),
          '| their pos_day/overnight:', nav['pos_day_open_chart'].iloc[j], nav['pos_overnight_open_chart'].iloc[j-1], nav['pos_overnight_open_chart'].iloc[j])
x = nav[['pos_overnight_close']].join(sig.rename('sig'))
mm = x[x.pos_overnight_close != x.sig]
print('close pos mismatch first/last', mm.index[:5].tolist(), len(mm)); print(mm.head())
