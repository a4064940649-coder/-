# MON-23 m4：把 FINDINGS 引用的數字從 results.json 印出（四捨五入），供逐項比對（D1）。python3 -I -B m4_findings.py
import json, numpy as np
R = json.load(open('/home/user/-/research/tw_stock_selection/agents/long_s80/results.json'))
f2 = lambda x: round(x * 100, 2)
M = R['main_report']; m = M['v3_strict']; b = m['bench']
for k in list(m['seg']) :
    print('SEG', k, 'rule', f2(m['seg'][k]['CAGR']), f2(m['seg'][k]['CAGR_cal']), f2(m['seg'][k]['maxDD']), round(m['seg'][k]['sharpe'], 3), round(m['seg'][k]['calmar'], 3), round(m['seg'][k]['dsr'], 3),
          '| base', f2(b['seg'][k]['CAGR']), f2(b['seg'][k]['CAGR_cal']), f2(b['seg'][k]['maxDD']), round(b['seg'][k]['sharpe'], 3), round(b['seg'][k]['calmar'], 3), round(b['seg'][k]['dsr'], 3))
for k in list(m['train_valid']):
    print('TV', k, 'rule', f2(m['train_valid'][k]['CAGR']), f2(m['train_valid'][k]['maxDD']), round(m['train_valid'][k]['sharpe'], 3), round(m['train_valid'][k]['calmar'], 3), round(m['train_valid'][k]['dsr'], 3),
          '| base', f2(b['train_valid'][k]['CAGR']), f2(b['train_valid'][k]['maxDD']), round(b['train_valid'][k]['dsr'], 3))
print('yearly pp', {k: round(v, 1) for k, v in m['vs_bench']['yearly_pp'].items()})
yp = m['vs_bench']['yearly_pp']; print('win years', sum(v > 0 for v in yp.values()), 'lose', sum(v < 0 for v in yp.values()))
print('yearly rule 2020', f2(m['yearly']['2020'] if '2020' in m['yearly'] else m['yearly'][2020]), 'base', f2(b['yearly']['2020'] if '2020' in b['yearly'] else b['yearly'][2020]))
for key in ('v3_x125', 'v3_x2', 'v2_strict'):
    x = M[key]; print('SENS main', key, 'full', f2(x['seg']['全期']['CAGR']), round(x['vs_bench']['seg']['全期']['CAGR_pp'], 2), 'dMDD', round(x['vs_bench']['seg']['全期']['maxDD_pp'], 2), 'VA', f2(x['train_valid']['驗證_2019-01～2026-10']['CAGR']))
t = R['main_trades']; print('trades', t['base'], t['rule'], 'e50 cost', round(t['engine_base']['e50_cost']), round(t['engine_rule']['e50_cost']))
E = R['events']; print('cash frac main', round(E['cash_day_frac_main'] * 100, 1)); ep = R['events_paths']['v3_strict']
cf = [v['cash_day_frac'] for v in ep.values()]; ne = [v['n_events'] for v in ep.values()]
print('paths cash frac', round(min(cf) * 100, 1), round(max(cf) * 100, 1), round(np.median(cf) * 100, 1), 'events', min(ne), max(ne))
print('weak seg', E['weak_sig_by_segment']); print('weak year', E['weak_sig_by_year'])
for e in E['main']: print('EV', e['exit_sig'], e['n_weak_sig'], round(e['br_at_exit'] * 100, 1), e['days_out'], '0050', f2(e['ret_0050']), 'base', f2(e['ret_base']), 'rule', f2(e['ret_rule']), 'attr', round(e['logdiff_pp_attrib'], 1))
c = E['concentration']; print('conc', round(c['total_logdiff_pp'], 2), round(c['sum_2008_events_pp'], 2), round(c['total_ex_2008_events_pp'], 2), c['n_events_positive'], {k: round(v, 1) for k, v in c['by_year_pp'].items()})
print('placebo', {k: {a: round(v, 2) for a, v in d.items()} for k, d in R['placebo'].items()})
J = R['judge']['v3_strict']['paired']
for k, v in J['bears'].items(): print('BEAR', k, round(v['d_med'], 2), v['n_shallower'], 'uw', round(v['uw_depth_d_med'], 2))
print('mainbears rule', {k: f2(v['mdd']) for k, v in m['bears'].items()}, 'base', {k: f2(v['mdd']) for k, v in b['bears'].items()})
P = R['paths']['v3_strict']
for who in ('base', 'rule'):
    for k, v in P[who]['100萬|+0']['uw'].items(): print('UW', who, k, v['peak'], v['trough'], v['recovered'], f2(v['depth']))
for w, v in J['orig'].items(): print('ORIG', w, f2(v['base_cagr_med']), f2(v['rule_cagr_med']), round(v['dCAGR_med'], 2), v['nCAGR_pos'], f2(v['base_mdd_med']), f2(v['rule_mdd_med']), round(v['dMDD_med'], 2), v['nMDD_shallower'])
print('orig gates', R['judge']['v3_strict']['gates']['orig_split'], 'edge', R['judge']['v3_strict']['gates']['edge'])
for w in ('VA', 'FULL'): print('range', w, round(J[w]['dCAGR_min'], 2), round(J[w]['dCAGR_max'], 2))
D = R['data05']
for nm in ('all_weak', 'all_not_weak'): print('D05', nm, {w: (f2(v['CAGR']), f2(v['maxDD'])) for w, v in D[nm]['seg'].items()}, '2008', f2(D[nm]['bears']['2008']))
for r in D['rows']:
    if r['weak'] or r['flip_possible']: print('D05row', r['sig'], r['m_missing'], r['n'], round(r['br'] * 100, 1), round(r['br_lo'] * 100, 1), round(r['br_hi'] * 100, 1), r['flip_possible'])
ms = [r['m_missing'] for r in D['rows']]; print('m range', min(ms), max(ms), 'frac', round(min(r['m_missing'] / r['n'] for r in D['rows']) * 100, 1), round(max(r['m_missing'] / r['n'] for r in D['rows']) * 100, 1))
print('hook', R['hook_warning'], 'n_trials', R['n_trials'])
