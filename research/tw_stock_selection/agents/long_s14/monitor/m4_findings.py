# MON-27 m4：FINDINGS 引用數字從 results.json 逐項印出（D1）。
import json, numpy as np
R = json.load(open('/home/user/-/research/tw_stock_selection/agents/long_s14/results.json'))
J = R['judge']; P = R['paths']; BM = R['bench_0050']
f = lambda x: round(x * 100, 2)
print('0050', {w: f(BM[w]['CAGR']) for w in ('TR', 'VA', 'FULL', 'VA1', 'VA2', 'A1115', 'B1518', 'H1')}, 'MDD', f(BM['FULL']['maxDD']), f(BM['TR']['maxDD']))
for c in ('E0', 'D', 'DA', 'Dn', 'DAn', 'C', 'CA', 'Cn', 'CAn', 'C0'):
    m = P['v3_strict_main'][c]['100萬|+0']
    print(c, [f(m[w]['CAGR']) for w in ('TR', 'VA', 'FULL', 'VA1', 'VA2', 'A1115', 'B1518')], 'MDD', f(m['FULL']['maxDD']), 'TRMDD', f(m['TR']['maxDD']),
          'TR08', f(m['TR08']['CAGR']), 'FULL08', f(m['FULL08']['CAGR']), 'O1526cal', f(m['O1526']['CAGR_cal']), 'H1', f(m['H1']['CAGR']), R['windows']['H1'])
    print('   bears', {k: f(v) for k, v in m['bears'].items()})
for cfg, j in J.items():
    print('==', cfg, 'select', j['select']['selected'], j['select']['eligible'], j['select']['valid_verdict'], {c: (v['npos'], round(v['med'], 2)) for c, v in j['select']['TR_table'].items()})
    print('  Q1', {x: (v['verdict'], round(v['VA_median'] * 100, 2), v['n_above'], round(v['main_full_diff_pp'], 2), round(v['VA_min']*100,2), round(v['VA_max']*100,2)) for x, v in j['Q1'].items()})
    print('  Q2', {c: (v['verdict'], v['VA']['npos'], round(v['VA']['med'], 2), round(v['VA1']['med'], 2), v['VA1']['npos'], round(v['VA2']['med'], 2), v['VA2']['npos'],
                      'mm', round(v['VA']['med_minus_med'], 2), round(v['VA1']['med_minus_med'], 2), round(v['VA2']['med_minus_med'], 2), 'medA', round(v['VA']['medA'], 2), round(v['VA']['medB'], 2), v['edge']) for c, v in j['Q2'].items()})
    if cfg in ('v3_strict_main', 'v3_strict_08'):
        for k, v in j['pairs'].items():
            print('  pair', k, {w: (x['npos'], round(x['med'], 2)) for w, x in v.items() if w != 'mdd'})
        for k, v in j['bears'].items():
            print('  bear', k, {w: (x['n_shallower'], round(x['med'], 2), x['cls']) for w, x in v.items()})
# 20 條中位數與範圍
for c in ('E0', 'D', 'DA', 'Dn', 'DAn', 'C', 'CA', 'Cn', 'CAn', 'C0'):
    a = np.array([v['VA']['CAGR'] for v in P['v3_strict_main'][c].values()]); t = np.array([v['TR']['CAGR'] for v in P['v3_strict_main'][c].values()])
    md = np.array([v['FULL']['maxDD'] for v in P['v3_strict_main'][c].values()])
    print('20條', c, 'VA med', f(np.median(a)), f(a.min()), f(a.max()), 'TR med', f(np.median(t)), 'FULL MDD med', f(np.median(md)))
# 事後拆解：依位移
Pm = P['v3_strict_main']
for a, b in (('C', 'C0'), ('Cn', 'C0')):
    for w in ('TR', 'VA', 'VA2'):
        print('shift', a, '-', b, w, {s: (round(min((Pm[a][k][w]['CAGR'] - Pm[b][k][w]['CAGR']) * 100 for k in Pm[a] if k.endswith(f'+{s}')), 2),
                                        round(max((Pm[a][k][w]['CAGR'] - Pm[b][k][w]['CAGR']) * 100 for k in Pm[a] if k.endswith(f'+{s}')), 2)) for s in range(4)})
# 八項
for c, v in R['main'].items():
    print('8chk', c, v['cls'], v['fails'], 'x2', {w: f(x['CAGR']) for w, x in v['costx2'].items()}, 'blk5', {w: f(x['CAGR']) for w, x in v['block5'].items()}, [(t['code'], t['sleeve']) for t in v['block5_top']])
    print('   dsr', {w: (round(x['sharpe'], 3), round(x['dsr'], 3)) for w, x in v['dsr_sharpe'].items()})
    if 'uw' in v['metrics']: print('   uw', {k: (x['peak'], x['trough'], x['recovered'], f(x['depth'])) for k, x in v['metrics']['uw'].items() if k in ('2011', '2018', '2022', '2024-07～2025-04')})
print('0050 uw', {k: (x['peak'], x['trough'], x['recovered'], f(x['depth'])) for k, x in BM['uw'].items()})
C = R['concentration']
print('C-C0 main', {c: (v['n_years_pos'], v['n_years_neg'], v['best_year'], round(v['best_year_pp'], 2), round(v['total_pp'], 2), round(v['drop_best_FULL_diff_pp'], 2), round(v['drop_best_VA_diff_pp'], 2)) for c, v in C['C_minus_C0_main'].items()})
print('dropbest paths', {c: (round(v['VA_median'], 2), v['VA_npos'], v['best_year_counts']) for c, v in C['drop_best_year_paths'].items()})
print('Cn by year', {k: round(v, 2) for k, v in C['C_minus_C0_main']['Cn']['by_year_pp'].items()})
E = R['event_layer']
for x in ('D', 'Dn'):
    e = E[x]; g = lambda s: (s.get('n'), round(s.get('net_mean', 0) * 100, 2), round(s.get('net_median', 0) * 100, 2), round(s.get('t_month', 0), 2), s.get('n_months'))
    print('ev', x, 'all', g(e['all']), 'ext', g(e['extended']), 'nonext', g(e['not_extended']), {k: g(v) for k, v in e['by_period'].items()}, 'nonext', {k: g(v) for k, v in e['not_extended_by_period'].items()}, e['status_counts'])
print('cross', {k: v for k, v in R['cross_check'].items() if k not in ('by_year',)})
print('A3', {k: v for k, v in R['acceptance']['A3'].items() if 'detail' not in k})
print('cap29', R['cap29'])
