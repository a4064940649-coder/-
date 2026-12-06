#!/usr/bin/env python3
"""MON-03 C1：nav 檔 SURGE 欄與 long_base_v3 基底逐日比對；各半組合用自己的每日再平衡公式重算全期年化。只輸出差值。"""
import json
import pandas as pd
A = '/home/user/-/research/tw_stock_selection/agents/'
nav = pd.read_csv(A + 'long_s119/nav_long_s119.csv.gz', parse_dates=['date']).set_index('date')
o = {}
for v, col in (('v3', 'SURGE_v3_strict'), ('v2', 'SURGE_v2_strict')):
    b = pd.read_csv(A + f'long_base_v3/base_daily_{v}.csv.gz', parse_dates=['date']).set_index('date')['navC']
    b = b / b.iloc[0] * 1e6
    d = (nav[col] / b.reindex(nav.index) - 1).abs()
    o[f'{col}_max_rel_diff_vs_base'] = float(d.max()); o[f'{col}_n_days'] = int(d.notna().sum())
rs = nav['SURGE_v3_strict'].pct_change(); rc = nav['S119_close_strict'].pct_change()
combo = (1 + 0.5 * rs + 0.5 * rc).fillna(1).cumprod()
theirs = nav['combo50_close_v3_strict'] / 1e6
o['combo50_close_v3_max_rel_diff'] = float((combo - theirs).abs().max())
n = len(combo) - 1
o['combo50_close_v3_full_CAGR_pct_mine'] = round((combo.iloc[-1] ** (245 / n) - 1) * 100, 2)
json.dump(o, open(A + 'long_s119/monitor/c1_out.json', 'w'), ensure_ascii=False, indent=1)
print(o)
