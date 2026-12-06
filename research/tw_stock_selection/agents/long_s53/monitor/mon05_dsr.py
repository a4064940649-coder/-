#!/usr/bin/env python3
"""MON-05：驗證段 DSR（N=4,243、年化 Sharpe 變異數 0.25、245 日）自算。python3 -I -B mon05_dsr.py"""
import math, json
from statistics import NormalDist
from pathlib import Path
import pandas as pd
f = pd.read_csv(Path(__file__).resolve().parent.parent/'nav_long_s53.csv.gz', parse_dates=['date']).set_index('date')
nd = NormalDist(); N = 4243; v = 0.25/245; g = 0.5772156649
em = math.sqrt(v)*((1-g)*nd.inv_cdf(1-1/N)+g*nd.inv_cdf(1-1/(N*math.e)))
out = {}
for c in ['base_v3_strict', 'B120|main_v3_strict', 'B60|main_v3_strict', 'B60_R|main_v3_strict', 'B120_R|main_v3_strict']:
    s = f[c].dropna(); s = s[s.index >= s[s.index < '2019-01-01'].index[-1]]
    r = s.pct_change().iloc[1:]; sr = r.mean()/r.std(ddof=1); sk = r.skew(); ku = r.kurt()+3; n = len(r)
    out[c] = round(nd.cdf((sr-em)*math.sqrt(n-1)/math.sqrt(1-sk*sr+(ku-1)/4*sr*sr)), 3)
print(out); json.dump(out, open(Path(__file__).resolve().parent/'mon05_dsr.json', 'w'), ensure_ascii=False)
