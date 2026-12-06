#!/usr/bin/env python3
"""MON-16：從 results.json 重印 FINDINGS 各表（自己的格式），供逐格比對。python3 -I -B mon16_tables.py"""
import json
from pathlib import Path
H = Path(__file__).resolve().parent
R = json.loads((H.parent / 'results.json').read_text(encoding='utf-8'))
f = lambda x: f'{100*x:.1f}'
print('== 三 bootstrap B6_12 EFF')
for p in ['FULL', 'P1507', 'P1602', 'P19', 'P0815']:
    for h in ['12m', '36m', '60m']:
        x = R['bootstrap'][p]['B6_12']['scen']['EFF'][h]; a = x['strat_ann']; b = x['b0050_ann']; e = x['excess_ann']; d = x['maxdd']
        print(p, h, '/'.join(f(a[k]) for k in ['p5', 'p25', 'p50', 'p75', 'p95']), '|', '/'.join(f(b[k]) for k in ['p5', 'p50', 'p95']), '|',
              '/'.join(f(e[k]) for k in ['p5', 'p50', 'p95']), '|', f(x['p_loss']), f(x['p_0050_loss']), f(x['p_lose_to_0050']), '|', '/'.join(f(d[k]) for k in ['p50', 'p10', 'p5']),
              '| cum', '/'.join(f(x['strat_cum'][k]) for k in ['p5', 'p25', 'p50', 'p75', 'p95']), '| xcum', '/'.join(f(x['excess_cum'][k]) for k in ['p5', 'p25', 'p50', 'p75', 'p95']),
              '| dd0050 p5', f(x['maxdd_0050']['p5']), '| p10/p90', f(a['p10']), f(a['p90']))
b = R['bootstrap']['FULL']['B6_12']
print('mean', b['sample_mean_monthly_strat'], b['boot_mean_monthly_strat'], b['sample_mean_monthly_0050'], b['boot_mean_monthly_0050'])
print('== width boot')
for h in ['12m', '36m', '60m']:
    w = R['width_bootstrap']['B6_12'][h]
    print(h, [(p, f(w[p]['w90']), f(w[p]['iqr'])) for p in ['FULL', 'P1507', 'P19']], round(w['FULL_minus_P1507']['w90_ratio'], 2), round(w['FULL_minus_P1507']['iqr_ratio'], 2))
print('== 4a rolling daily')
for p in ['FULL', 'P1507', 'P1602', 'P19', 'P0815']:
    for h in ['245', '735', '1225']:
        x = R['rolling_daily'][p][h]['std']; a = x['strat_ann']; e = x['excess_ann']; d = x['maxdd']
        print(p, h, x['n_windows'], round(x['eff_nonoverlap'], 1), '/'.join(f(a[k]) for k in ['p5', 'p25', 'p50', 'p75', 'p95']), f(a['min']), f(a['max']), '|',
              '/'.join(f(e[k]) for k in ['p5', 'p50', 'p95']), 'min', f(e['min']), '|', f(x['p_loss']), f(x['p_0050_loss']), f(x['p_lose_to_0050']), '|', f(d['p50']), f(d['p5']), f(d['min']))
for h in ['245', '735', '1225']:
    x = R['rolling_daily']['FULL'][h]['pool20']
    print('pool20', h, '/'.join(f(x['strat_ann'][k]) for k in ['p5', 'p50', 'p95']), f(x['p_lose_to_0050']), f(x['maxdd']['p5']))
print('== 4b monthend')
for p in ['FULL', 'P1507', 'P19']:
    for h in ['12', '36', '60']:
        x = R['rolling_monthend'][p][h]['std']
        print(p, h, '/'.join(f(x['strat_ann'][k]) for k in ['p5', 'p50', 'p95']), f(x['p_loss']), f(x['p_lose_to_0050']), f(x['maxdd']['p50']), f(x['maxdd']['p5']))
print('== width rolling')
for h in ['12m', '36m', '60m']:
    w = R['width_rolling_daily'][h]
    print(h, [(p, f(w[p]['w90']), f(w[p]['iqr'])) for p in ['FULL', 'P1507', 'P19']], [round(w[k][r], 2) for k in ['FULL_minus_P1507', 'FULL_minus_P19'] for r in ['w90_ratio', 'iqr_ratio']])
for p in ['FULL', 'P1507', 'P19', 'P0815']:
    d = R['period_dd_daily_vs_monthend'][p]; print('ddcmp', p, f(d['mdd_monthend']), f(d['mdd_daily']), 'cagr', round(100 * d['cagr245'], 2), round(100 * d['e50_cagr245'], 2))
print('== 六 compare')
for k in R['compare_orig_s27']:
    for h in ['12m', '36m', '60m']:
        c = R['compare_orig_s27'][k][h]
        for s in ['orig', 'long_same_window', 'long_P1507', 'long_FULL']:
            x = c[s]; a = x['strat_ann']
            print(k, h, s, '/'.join(f(a[q]) for q in ['p5', 'p10', 'p50', 'p90', 'p95']), f(x['p_lose_to_0050']), f(x['p_strat_loss']), f(x['maxdd_p50']), f(x['maxdd_p90']))
print('== 七 sens')
for bk in ['B6_12', 'B12', 'B24']:
    for h in ['12m', '36m', '60m']:
        x = R['bootstrap']['FULL'][bk]['scen']['EFF'][h]; a = x['strat_ann']
        print(bk, h, '/'.join(f(a[k]) for k in ['p5', 'p50', 'p95']), f(x['p_loss']), f(x['p_lose_to_0050']), f(x['maxdd']['p5']))
for c in ['STDv3', 'v2', 'x2']:
    for h in ['12m', '36m', '60m']:
        x = R['bootstrap_sens_single_path'][c]['scen']['EFF'][h]; a = x['strat_ann']
        print(c, h, '/'.join(f(a[k]) for k in ['p5', 'p25', 'p50', 'p75', 'p95']), f(x['p_loss']), f(x['p_lose_to_0050']))
for c in ['v2', 'x2']:
    for h in ['245', '735', '1225']:
        x = R['rolling_daily']['FULL'][h][c]; print('roll', c, h, '/'.join(f(x['strat_ann'][k]) for k in ['p5', 'p50', 'p95']), f(x['p_lose_to_0050']))
for sc in ['HALF', 'ZERO']:
    for h in ['12m', '36m', '60m']:
        x = R['bootstrap']['FULL']['B6_12']['scen'][sc][h]; a = x['strat_ann']
        print(sc, h, '/'.join(f(a[k]) for k in ['p5', 'p50', 'p95']), f(x['p_loss']), f(x['p_lose_to_0050']))
for p in ['FULL', 'P1507', 'P19', 'P0815']: print('dbar', p, round(100 * R['bootstrap'][p]['B6_12']['dbar_monthly_median'], 2))
print('== 空頭')
for c in ['STDv3', '0050', 'v2', 'x2']:
    for k, v in R['bears'][c].items():
        print(c, k, v['peak'], v['trough'], f(v['mdd']), v['peak_to_trough_td'], v['trough_to_rec_td'], v['recovered'], v['peak_to_rec_td'], v['peak_to_rec_cal'], 'seg', f(v['seg_ret']),
              '| ath', v['ath']['peak'], f(v['ath']['mdd']), v['ath']['trough_to_rec_td'])
for k, v in R['bears_20paths'].items(): print('b20', k, f(v['mdd_median']), f(v['mdd_worst']), v['rec_td_median'], v['rec_td_max'], v['n_unrecovered'])
print('== external', json.dumps(R['external'], ensure_ascii=False))
