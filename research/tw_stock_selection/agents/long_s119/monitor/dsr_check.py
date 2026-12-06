#!/usr/bin/env python3
"""MON-03：試驗數 4,216 → 4,239 對 DSR 的影響（自寫 Bailey & López de Prado 公式，不 import longlib）。只輸出 DSR 數字。"""
import json, math
from statistics import NormalDist
import pandas as pd
AG = '/home/user/-/research/tw_stock_selection/agents'
nav = pd.read_csv(AG + '/long_s119/nav_long_s119.csv.gz', parse_dates=['date']).set_index('date')
ANN = 245; nd = NormalDist()
def dsr(r, N, v_ann=0.25):
    sr = r.mean() / r.std(ddof=1); n = len(r)
    sk = float(((r - r.mean())**3).mean() / r.std(ddof=0)**3); ku = float(((r - r.mean())**4).mean() / r.std(ddof=0)**4)
    v = v_ann / ANN; g = 0.5772156649
    em = math.sqrt(v) * ((1 - g) * nd.inv_cdf(1 - 1 / N) + g * nd.inv_cdf(1 - 1 / (N * math.e)))
    den = math.sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4 * sr * sr))
    return nd.cdf((sr - em) * math.sqrt(n - 1) / den)
segs = {'2008-01～2015-06': ('2008-01-01', '2015-06-30'), '2015-07～2018-12': ('2015-07-01', '2018-12-31'),
        '2019-01～2026-10': ('2019-01-01', '2026-10-31'), '全期': ('2008-01-03', '2026-10-31')}
out = {}
for col in ['S119_close_strict', 'S119_open_chart_strict', 'TXBH_strict', 'combo50_close_v3_strict', 'SURGE_v3_strict']:
    r = nav[col].pct_change().dropna()
    out[col] = {}
    for s, (a, b) in segs.items():
        x = r[(r.index >= a) & (r.index <= b)]
        out[col][s] = {'N4216': round(dsr(x, 4216), 4), 'N4239': round(dsr(x, 4239), 4)}
json.dump(out, open(AG + '/long_s119/monitor/dsr_out.json', 'w'), ensure_ascii=False, indent=1)
for k, v in out.items(): print(k, v)
