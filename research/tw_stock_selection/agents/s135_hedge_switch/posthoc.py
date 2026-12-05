#!/usr/bin/env python3
"""S135 事後描述（只描述凍結格，不新增格、不影響判定）。python3 -I -B posthoc.py → results_posthoc.json
讀 valid_nav_M_SOXMA_200_fut_1.0.csv.gz 與 base_daily.csv.gz：避險比例在各段的平均、風險高的換股月份、原版 MDD 低點當天凍結格的回撤。"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import s135lib as L
v = pd.read_csv(HERE / 'valid_nav_M_SOXMA_200_fut_1.0.csv.gz', parse_dates=['date']).set_index('date')
b = L.load_base()
rs = b['navC'].pct_change().loc[v.index]
sig = L.build_signal('SOXMA_200', b.index).loc[v.index]
ex = b['exec_day'].loc[v.index]
eq = (1 + v['ret']).cumprod(); eqb = (1 + rs).cumprod()
ddc = eq / eq.cummax() - 1; ddb = eqb / eqb.cummax() - 1
segs = {'2022': ('2022-01-01', '2022-12-31'), 'SURGE_MDD_2024-07-17_2025-04-09': ('2024-07-17', '2025-04-09'),
        '2024-08': ('2024-07-17', '2024-08-31'), '2025-03_04': ('2025-03-01', '2025-04-30'), 'all': ('2022-01-01', '2026-10-31')}
out = {}
for k, (s, e) in segs.items():
    vv = v.loc[s:e]; r0 = rs.loc[s:e]
    out[k] = dict(mean_hedge=float(vv['hedge'].mean()), max_hedge=float(vv['hedge'].max()), days_hedged=int((vv['hedge'] > 0).sum()), days=len(vv),
                  cell_ret=float((1 + vv['ret']).prod() - 1), surge_ret=float((1 + r0).prod() - 1),
                  mean_stockfrac=float(b['stockfrac'].loc[s:e].mean()))
risk_months = [str(d.date()) for d in ex.index[ex.values] if sig.loc[d] > 0.5]
first = v.index[0]
out['risk_exec_days'] = risk_months + ([str(first.date()) + '(期初)'] if sig.loc[first] > 0.5 and not ex.loc[first] else [])
tb = ddb.idxmin()
out['at_surge_trough'] = dict(date=str(tb.date()), surge_dd=float(ddb.min()), cell_dd=float(ddc.loc[tb]))
out['cell_trough'] = dict(date=str(ddc.idxmin().date()), cell_dd=float(ddc.min()))
json.dump(out, open(HERE / 'results_posthoc.json', 'w'), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
