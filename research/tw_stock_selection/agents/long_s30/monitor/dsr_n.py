#!/usr/bin/env python3
"""MON-13：以正確試驗數 N=4,277（trial_ledger LONG-S30 累計）自己重算 DSR（Bailey & López de Prado 式，年化 Sharpe 變異數 0.25、245 日）。python3 -I -B dsr_n.py"""
import math, json
from statistics import NormalDist
from pathlib import Path
import pandas as pd
H = Path(__file__).resolve().parent.parent
nm = pd.read_csv(H / 'nav_main.csv.gz', index_col=0, parse_dates=True)
ANN = 245
def dsr(nav, a, b, N):
    pa = pd.Period(a, 'M').to_timestamp(); pb = pd.Period(b, 'M').to_timestamp(how='end')
    pre = nav.index[nav.index < pa]; d0 = pre[-1] if len(pre) else nav.index[0]
    r = nav.loc[d0:pb].pct_change().iloc[1:]
    sr = r.mean() / r.std(ddof=1); sk = r.skew(); ku = r.kurt() + 3
    nd = NormalDist(); v = 0.25 / ANN; g = 0.5772156649
    em = math.sqrt(v) * ((1 - g) * nd.inv_cdf(1 - 1 / N) + g * nd.inv_cdf(1 - 1 / (N * math.e)))
    den = math.sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4 * sr * sr))
    return round(nd.cdf((sr - em) * math.sqrt(len(r) - 1) / den), 4)
o = {}
for N in (4292, 4287, 4277):
    o[N] = {c: {s: dsr(nm[c], a, b, N) for s, (a, b) in (('訓練', ('2008-01', '2018-12')), ('驗證', ('2019-01', '2026-10')), ('全期', ('2008-01', '2026-10')))}
            for c in ('v3_strict|CUR', 'v3_strict|LOWB')}
print(json.dumps(o, ensure_ascii=False, indent=1))
