#!/usr/bin/env python3
"""MON-20：m1_out.json（監控員獨立重算）vs results.json 逐情境逐欄比對（中位數、P10）。python3 -I -B m4_compare.py"""
import json
from pathlib import Path
H = Path(__file__).resolve().parent
m = json.load(open(H / 'm1_out.json')); r = json.load(open(H.parent / 'results.json'))
for k in ('z_own_vs_B2_2016on', 'fpm_counts', 'fpm_changed_cells_total', 'fpm_pre2024_06_identical', 'fpm_rows_changed_z_cells', 'fpm_ratio_quantiles', 'A10_vs_base_av_diff',
          'std_vs_base_cents_equal', 'VIS_lists_equal_CUR_ON', 'VIS_nav_equal_CUR_ON_20', 'COMB_lists_equal_FPM_all_D', 'COMB_nav_equal_FPM_LATE_0.4_100',
          'masked_cells_z_A10', 'FPM_vs_CUR_list_diff_dates_A10s0', 'delta', 'navfile_check', 'runtime_s', 'maxrss_mb', 'n_sim'):
    print(k, json.dumps(m[k], ensure_ascii=False))
print('n_masked 一致：', all(m['n_masked'].get(k) == v for k, v in r['n_cells_masked'].items()), {k: v for k, v in m['n_masked'].items() if k not in r['n_cells_masked']})
print('delta v3 差', m['delta']['v3'][0] - r['delta_W']['v3|COMB']['median'], 'v2 差', m['delta']['v2'][0] - r['delta_W']['v2|COMB']['median'])
mx = 0; worst = None; n = 0
for sc, cols in m['summary'].items():
    for c, v in cols.items():
        if c == 'dbar':
            d = abs(v['median'] - r['summary'][sc]['dbar_monthly']['median']) * 100
            n += 1
            if d > mx: mx, worst = d, (sc, c, 'median')
            continue
        for q in ('median', 'p10'):
            d = abs(v[q] - r['summary'][sc][c][q]) * 100; n += 1
            if d > mx: mx, worst = d, (sc, c, q)
print(f'情境×欄×(中位數,P10) 比對 {n} 個，最大差 {mx:.2e} pp，出現在', worst)
for c in m['std_metrics']:
    pass
d1 = max(abs(m['std_metrics'][c] - r['standard_path'][c]) * 100 for c in m['std_metrics'])
d2 = max(abs(m['e0050'][c] - r['e0050'][c]) * 100 for c in m['e0050'])
print('標準路徑全部欄最大差 pp', d1, '0050 最大差 pp', d2)
S = m['summary']
f = lambda x: f'{x*100:.2f}'
for sc in ('S1_CUR_ON_0.3', 'S6_中性', 'S7_中性打一半', '保守（0.5%＋晚＋HALF）', '成本x1.25_中性', '成本x2_中性', '成本x1.25_中性打一半', '成本x2_中性打一半'):
    print(sc, ' '.join(f"{s}:{f(S[sc]['CAGR|'+s]['median'])}/{f(S[sc]['CAGR|'+s]['p10'])}" for s in ('全期', '訓練', '驗證', '2019～2023', '2024起')),
          'MDD', f(S[sc]['maxDD']['median']), f(S[sc]['maxDD']['p10']))
for sc in ('S6_中性', 'S7_中性打一半', '保守（0.5%＋晚＋HALF）'):
    print('空頭', sc, ' '.join(f"{b}:{f(S[sc]['bear|'+b]['median'])}/{f(S[sc]['bear|'+b]['p10'])}({f(S[sc]['uw|'+b]['median'])})" for b in ('2008', '2011', '2015', '2018', '2020上半', '2022', '2024-07～2025-04')))
print('dbar2016 中性打一半 日曆天驗證', f(S['敏感_dbar2016_中性打一半']['CAGRcal|驗證']['median']), ' 245 日', f(S['敏感_dbar2016_中性打一半']['CAGR|驗證']['median']))
print('配對', json.dumps(m['paired'], ensure_ascii=False))
