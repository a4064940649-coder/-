#!/usr/bin/env python3
"""MON-09：2007 暖機用 0050 含息價（e50_spliced adj；raw/pre2015 日 K 沒有 0050）與加權指數（DATA_MAP 登錄的 taiex_twii.csv）做合理性比對：
日報酬相關、月底累積走勢、120 日線位置。python3 -I -B"""
from pathlib import Path
import numpy as np, pandas as pd
A = Path(__file__).resolve().parents[2]
sp = pd.read_csv(A / 's75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv', parse_dates=['date']).set_index('date')['adj']
tx = pd.read_csv(A / 'integrate_o6/data/taiex_twii.csv', parse_dates=['date']).set_index('date')
tc = tx['close'] if 'close' in tx else tx.iloc[:, 3]
for a, b in (('2007-01-01', '2007-12-31'), ('2008-01-01', '2008-12-31')):
    e = sp.loc[a:b]; t = tc.reindex(e.index)
    print(a[:4], 'rows', len(e), 'TAIEX missing', int(t.isna().sum()), 'corr daily ret', round(float(e.pct_change().corr(t.pct_change())), 4),
          'year ret 0050', round(float(e.iloc[-1] / e.iloc[0] - 1) * 100, 2), 'TAIEX', round(float(t.iloc[-1] / t.iloc[0] - 1) * 100, 2))
e = sp.loc['2007-01-01':'2009-06-30']; t = tc.reindex(e.index)
w0 = e > e.rolling(120).mean(); w1 = t > t.rolling(120).mean()
x = pd.DataFrame(dict(e=w0, t=w1)).loc['2008-01-01':]
print('2008-01～2009-06 above-MA120 agreement 0050 vs TAIEX', round(float((x.e == x.t).mean()), 3))
