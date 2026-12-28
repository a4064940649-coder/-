#!/usr/bin/env python3
"""MON_TWO_ERAS_CHECK 第一節的分段數字與「沒有名單三年」的持股。只讀已提交的 S75 v3 淨值與交易檔；描述，試驗數 +0。"""
import sys, pandas as pd
R = '/home/user/-/research/tw_stock_selection'; P = R + '/agents/s75_continuous_2008_2026/v3_2026-11-25_limit7/'
sys.path[:0] = [R + '/benchmark']
import benchlib as B
nv = pd.read_csv(P + 'nav_2008_2026_v3.csv.gz', parse_dates=['date']).set_index('date')
b = pd.Series(B.b_0050(B.Data(start=nv.index[0]))['ret']).reindex(nv.index)
for a, e in (('2008-01-03', '2013-01-31'), ('2013-02-01', '2016-01-31'), ('2016-02-01', '2018-12-31'), ('2008-01-03', '2018-12-31')):
    print(a, e, {c: round((nv[c].pct_change() - b).loc[a:e].mean() * 245.54 * 100, 2) for c in ('V_MASK', 'V_BRIDGE')})
t = pd.read_csv(P + 'trades_v3.csv.gz')
for v in ('V_MASK', 'V_BRIDGE'):
    m = t[t.version == v]
    print(v, '賺一倍以上', {k: int(((m.ent_date.str[:4] >= x) & (m.ent_date.str[:4] <= y) & (m.ret >= 1)).sum()) for k, x, y in (('2008-18', '2008', '2018'), ('2019-26', '2019', '2026'))},
          '抱過三年', m[(m.ent_date < '2013-02-01') & (m.exit_date > '2016-01-01')].ret.round(3).tolist())
