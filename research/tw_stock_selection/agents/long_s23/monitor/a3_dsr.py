#!/usr/bin/env python3
"""MON-10 A3：DSR 用 N＝4,258（研究）與 4,265（正確累計）各算一次（自己寫 Bailey–López de Prado 式；年化 Sharpe 變異數 0.25、245 日）。python3 -I -B a3_dsr.py"""
import math, json
from pathlib import Path
from statistics import NormalDist
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent.parent
R = json.loads((H / 'results.json').read_text())
M = pd.read_csv(H / 'nav_main.csv.gz', parse_dates=['date']).set_index('date')
nd = NormalDist()
def dsr(r, N):
    n = len(r); sd = r.std(ddof=1); sr = r.mean() / sd
    sk = r.skew(); ku = r.kurt() + 3
    v = 0.25 / 245; g = 0.5772156649
    em = math.sqrt(v) * ((1 - g) * nd.inv_cdf(1 - 1 / N) + g * nd.inv_cdf(1 - 1 / (N * math.e)))
    den = math.sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4 * sr * sr))
    return nd.cdf((sr - em) * math.sqrt(n - 1) / den)
SEG = {'2008-01～2015-06': ('2008-01', '2015-06'), '2015-07～2018-12': ('2015-07', '2018-12'), '2019-01～2026-10': ('2019-01', '2026-10'), '全期': ('2008-01', '2026-10')}
for col in ('BRD_STOP_Q20|v3|strict|B2', 'BASE|v3|strict|B2', 'MA_HALF|v3|strict|B2'):
    nav = M[col]
    for k, (a, b) in SEG.items():
        idx = nav.index; w = idx[(idx >= pd.Period(a, 'M').start_time) & (idx <= pd.Period(b, 'M').end_time)]
        pre = idx[idx < w[0]]; s = nav.loc[(pre[-1] if len(pre) else w[0]):w[-1]]
        r = s.pct_change().iloc[1:]
        ref = R['main'][col]['report']['seg'][k]['dsr']
        print(f'{col:28s} {k:18s} 研究 {ref:.4f}  我N=4258 {dsr(r, 4258):.4f}  N=4265 {dsr(r, 4265):.4f}')
