#!/usr/bin/env python3
"""REP-S158 比對：重現值 vs 原版（monitor_history.csv、results_main.json 的 S158、monthly_B2.csv 的 F1_A／F2_A／n_A）。
門檻照 SPEC.txt（sha256 見 SPEC.sha256）。輸出 compare.json、compare_monthly.csv、compare_windows.csv。執行：python3 -I -B compare.py"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection/agents')
O, S = RS / 'rep_s158', RS / 's156_revenue_momentum_eras'
SUF = '_' + sys.argv[1] if len(sys.argv) > 1 else ''

rep_m = pd.read_csv(O / f'monthly_rep{SUF}.csv', dtype={'month': str})
org_m = pd.read_csv(S / 'monthly_B2.csv', dtype={'month': str})[['month', 'sig_date', 'k2', 'n_A', 'F1_A', 'F2_A']]
org_m = org_m[org_m['F1_A'].notna()]
mm = org_m.merge(rep_m, on='month', how='outer', suffixes=('_org', '_rep'), indicator=True)
only = mm[mm['_merge'] != 'both'][['month', '_merge']]
b = mm[mm['_merge'] == 'both'].copy()
b['dF1'] = b['F1'] - b['F1_A']; b['dF2'] = b['F2'] - b['F2_A']; b['dn'] = b['n_A_rep'] - b['n_A_org']
b['sig_same'] = b['sig_date_org'] == b['sig_date_rep']
b[['month', 'sig_date_org', 'sig_date_rep', 'n_A_org', 'n_A_rep', 'dn', 'F1_A', 'F1', 'dF1', 'F2_A', 'F2', 'dF2']].to_csv(O / f'compare_monthly{SUF}.csv', index=False)

rep_w = pd.read_csv(O / f'monitor_history_rep{SUF}.csv', dtype={'end_month': str})
org_w = pd.read_csv(S / 'monitor_history.csv', dtype={'end_month': str})
w = org_w.merge(rep_w, on='end_month', how='outer', suffixes=('_org', '_rep'), indicator=True)
wonly = w[w['_merge'] != 'both'][['end_month', '_merge']]
w = w[w['_merge'] == 'both'].copy()
for x in ('M1', 'M2', 'M3'):
    w['d' + x] = w[x + '_rep'] - w[x + '_org']
w.drop(columns='_merge').to_csv(O / f'compare_windows{SUF}.csv', index=False)

org_s = json.load(open(S / 'results_main.json'))['S158']
rep_s = json.load(open(O / f'rep_summary{SUF}.json'))
res = {}
res['1_month_set'] = dict(n_org=len(org_m), n_rep=len(rep_m), only_one_side=only.values.tolist(), n_windows_org=len(org_w), n_windows_rep=len(rep_w),
                          windows_only_one_side=wonly.values.tolist(),
                          pass_=len(only) == 0 and len(wonly) == 0 and len(org_w) == len(rep_w) == 213)
res['sig_dates_same'] = int(b['sig_same'].sum())
a1 = b['dF1'].abs(); a2 = b['dF2'].abs()
res['2_F1'] = dict(share_le_0p001=float((a1 <= 0.001).mean()), max_abs=float(a1.max()), max_month=b.loc[a1.idxmax(), 'month'],
                   mean_diff=float(b['dF1'].mean()), n_exact_1e9=int((a1 <= 1e-9).sum()),
                   pass_=bool((a1 <= 0.001).mean() >= 0.95 and a1.max() <= 0.005))
res['3_F2'] = dict(share_le_0p005=float((a2 <= 0.005).mean()), max_abs=float(a2.max()), max_month=b.loc[a2.idxmax(), 'month'],
                   mean_diff=float(b['dF2'].mean()), n_exact_1e9=int((a2 <= 1e-9).sum()),
                   pass_=bool((a2 <= 0.005).mean() >= 0.95 and a2.max() <= 0.02))
res['4_nA'] = dict(share_same=float((b['dn'] == 0).mean()), n_diff=int((b['dn'] != 0).sum()),
                   diff_months=b.loc[b['dn'] != 0, ['month', 'n_A_org', 'n_A_rep']].values.tolist()[:60],
                   pass_=bool((b['dn'] == 0).mean() >= 0.95))
res['5_M1'] = dict(max_abs=float(w['dM1'].abs().max()), at=w.loc[w['dM1'].abs().idxmax(), 'end_month'], pass_=bool(w['dM1'].abs().max() <= 0.05))
res['6_M2'] = dict(max_abs=float(w['dM2'].abs().max()), at=w.loc[w['dM2'].abs().idxmax(), 'end_month'], pass_=bool(w['dM2'].abs().max() <= 0.001))
d3 = w['dM3'].abs() > 1e-12
res['7_M3'] = dict(n_diff=int(d3.sum()), max_abs=float(w['dM3'].abs().max()), diff_windows=w.loc[d3, ['end_month', 'M3_org', 'M3_rep']].values.tolist(),
                   pass_=bool(d3.sum() == 0 or (d3.sum() <= 2 and w['dM3'].abs().max() <= 1 / 36 + 1e-12)))
tol = dict(M1=0.05, M2=0.0005, M3=1e-12)
res['8_yellow'] = {x: dict(org=org_s[x]['yellow'], rep=rep_s[x]['yellow'], diff=rep_s[x]['yellow'] - org_s[x]['yellow'],
                           red_org=org_s[x]['n_at_or_below_red'], red_rep=rep_s[x]['n_at_or_below_red'],
                           median_org=org_s[x]['hist_median'], median_rep=rep_s[x]['hist_median'],
                           last_org=org_s[x]['last'], last_rep=rep_s[x]['last']) for x in ('M1', 'M2', 'M3')}
res['8_yellow']['pass_'] = all(abs(res['8_yellow'][x]['diff']) <= tol[x] and res['8_yellow'][x]['red_org'] == res['8_yellow'][x]['red_rep'] for x in ('M1', 'M2', 'M3'))
touch = {}
for x in ('M1', 'M2', 'M3'):
    yo, yr = org_s[x]['yellow'], rep_s[x]['yellow']
    so = set(w.loc[w[x + '_org'] <= yo + 1e-12, 'end_month']); sr = set(w.loc[w[x + '_rep'] <= yr + 1e-12, 'end_month'])
    touch[x] = dict(n_org=len(so), n_rep=len(sr), only_org=sorted(so - sr), only_rep=sorted(sr - so),
                    range_org=[min(so), max(so)] if so else None, pass_=len(so ^ sr) <= 2)
last = w.iloc[-1]
touch['last_window'] = last['end_month']
touch['M2_last_below_yellow'] = dict(org=bool(last['M2_org'] <= org_s['M2']['yellow']), rep=bool(last['M2_rep'] <= rep_s['M2']['yellow']),
                                     org_val=float(last['M2_org']), rep_val=float(last['M2_rep']))
touch['M2_since_2026_03'] = w.loc[w['end_month'] >= '2026-03', ['end_month', 'M2_org', 'M2_rep']].values.tolist()
touch['pass_'] = all(touch[x]['pass_'] for x in ('M1', 'M2', 'M3')) and touch['M2_last_below_yellow']['org'] == touch['M2_last_below_yellow']['rep']
res['9_touch'] = touch
res['10_min_end'] = {x: dict(org=org_s[x]['hist_min_end'], rep=rep_s[x]['hist_min_end'], org_val=org_s[x]['hist_min'], rep_val=rep_s[x]['hist_min']) for x in ('M1', 'M2', 'M3')}
res['10_min_end']['pass_'] = all(res['10_min_end'][x]['org'] == res['10_min_end'][x]['rep'] for x in ('M1', 'M2', 'M3'))
core = res['1_month_set']['pass_'] and res['8_yellow']['pass_'] and res['9_touch']['pass_']
allp = core and all(res[k]['pass_'] for k in ('2_F1', '3_F2', '4_nA', '5_M1', '6_M2', '7_M3', '10_min_end'))
res['verdict_mechanical'] = '確認' if allp else ('部分確認（待指認差異原因）' if core else '不確認')
json.dump(res, open(O / f'compare{SUF}.json', 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps(res, ensure_ascii=False, indent=1, default=str)[:8000])
