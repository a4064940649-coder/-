#!/usr/bin/env python3
"""MON-10 D1：把 FINDINGS 引用的數字從 results.json 印出來對照。python3 -I -B d1_numbers.py"""
import json
from pathlib import Path
H = Path(__file__).resolve().parent.parent
R = json.loads((H / 'results.json').read_text())
S = R['paths_v3_vs_base']
for rid, o in S.items():
    print(rid, 'T0', o['T0']['n_improved'], round(o['T0']['cagr_median_pp'], 2), 'V1', o['V1']['npos'], 'V2', round(o['V2']['median_pp'], 2),
          'V4', round(o['V4']['seg2022']['median_pp'], 2), o['V4']['seg2022']['npos'], round(o['V4']['seg2407']['median_pp'], 2), o['V4']['seg2407']['npos'],
          'A段', round(o['A_0801_1506']['CAGR']['median_pp'], 2), round(o['A_0801_1506']['maxDD']['median_pp'], 2),
          'V1med', round(o['valid']['maxDD']['median_pp'], 2), 'calmar_train', round(o['train']['calmar']['median'], 3), o['train']['calmar']['npos'])
    mb = R['main_brief'][f'{rid}|v3|strict|B2']['seg']['全期']; print('    main 全期', mb['CAGR'], mb['maxDD'], ' 2008 bear', R['main_brief'][f'{rid}|v3|strict|B2']['bears']['2008'],
                                                                  'base 2008', R['main_brief']['BASE|v3|strict|B2']['bears']['2008'])
v3 = R['V3_block']; print('V3', v3['valid_CAGR'], [x['code'] for x in v3['top5']], v3['pass_'])
for k, v in R['main'].items():
    if 'report' in v and 'vs_bench' in v['report']:
        tv = v['report']['vs_bench']['train_valid']; sg = v['report']['seg']['全期']
        print(k, {kk[:2]: (round(x['CAGR_pp'], 2), round(x['maxDD_pp'], 2)) for kk, x in tv.items()}, '全期', round(sg['CAGR'] * 100, 2), round(sg['maxDD'] * 100, 2),
              'cal', round(sg['CAGR_cal'] * 100, 2), 'n_trades', v.get('n_trades'), 'DSR', {kk: round(x['dsr'], 3) for kk, x in v['report']['seg'].items()})
print('BASE DSR', {kk: round(x['dsr'], 3) for kk, x in R['main']['BASE|v3|strict|B2']['report']['seg'].items()}, R['main']['BASE|v3|strict|B2']['report']['n_trials'])
print('random', json.dumps({k: v for k, v in R['random_control'].items() if k not in ('seeds',)}, ensure_ascii=False))
p = R['pre2015_e50_open_proxy']; print('pre2015', p['n_exec_days'], p['sum_contrib_pp'], p['sum_abs_contrib_pp'], p['mean_buy_frac'])
o = R['orig_S23']; print('orig verdict', json.dumps(o['verdict'], ensure_ascii=False)[:400]); print('orig T0', json.dumps(o['T0'], ensure_ascii=False)[:400])
for k in ('pairs_fresh', 'pairs_fresh_blk'):
    print(k, json.dumps(o[k], ensure_ascii=False)[:900])
print('orig main', json.dumps(o['main_cont'], ensure_ascii=False)[:600])
s = R['S139_v3']['A']; print('S139', json.dumps(s, ensure_ascii=False)[:700])
print('hook', R['hook_warning_counts']['n_runs'], R['hook_warning_counts']['n_runs_with_warnings'], R['hook_warning_counts']['total'])
yb = R['main_brief']['BRD_STOP_Q20|v3|strict|B2']['yearly']; ya = R['main_brief']['BASE|v3|strict|B2']['yearly']
print('yearly', {y: (yb[y], ya[y]) for y in yb})
