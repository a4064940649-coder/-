#!/usr/bin/env python3
"""S147 事後補充（不在 SPEC；只供解讀 WFE>100%）：把 0050 同窗年化扣掉後的「超額版 WFE」。用法：python3 -I -B posthoc.py"""
import json
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
OFF = pd.read_csv('/home/user/-/xq_scripts/site/navs_official.csv.gz', index_col=0, parse_dates=True)
E = OFF['0050']; IDX = OFF.index
ye = {y: IDX[IDX.year == y][-1] for y in range(2015, 2027)}
cagr = lambda s, a, b: float((s.loc[b] / s.loc[a]) ** (365.25 / (b - a).days) - 1)
W = json.loads((HERE / 'out' / 'wfa_results.json').read_text())
out = {}
for k in ('W3', 'W5', 'WX'):
    o = W[k]; is50 = []
    for w in o['windows']:
        y0, y1 = [int(x) for x in w['train'].split('–')]
        is50.append(cagr(E, ye[y0 - 1], ye[y1]))
    is_ex = o['is_mean_cagr'] - float(np.mean(is50)); oos_ex = o['wf']['cagr'] - o['e50_official_col']['cagr']
    out[k] = dict(is_mean_0050=float(np.mean(is50)), is_excess=is_ex, oos_0050=o['e50_official_col']['cagr'], oos_excess=oos_ex, wfe_excess=oos_ex / is_ex,
                  cur_is_excess=o['is_mean_cagr_current'] - float(np.mean(is50)), cur_oos_excess=o['fixed_current_s46']['cagr'] - o['e50_official_col']['cagr'],
                  median45_oos_excess=o['median45']['cagr'] - o['e50_official_col']['cagr'])
(HERE / 'out' / 'posthoc_results.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps(out, indent=1))
