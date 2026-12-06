#!/usr/bin/env python3
"""MON-16：mon16_out.json 對 results.json 逐項比對。python3 -I -B mon16_compare.py"""
import json
from pathlib import Path
H = Path(__file__).resolve().parent
R = json.loads((H.parent / 'results.json').read_text(encoding='utf-8')); M = json.loads((H / 'mon16_out.json').read_text(encoding='utf-8'))
pp = lambda x: round(100 * x, 2)
worst = {}
def cmp(tag, a, b, tol):
    d = abs(a - b) * 100
    worst[tag] = max(worst.get(tag, 0), d)
    if d > tol: print('超差', tag, pp(a), pp(b), round(d, 3))
print('K2 maxrel', M['k2_maxrel'])
# 滾動日窗
for p in ['FULL', 'P1507', 'P1602', 'P19', 'P0815']:
    for h in ['245', '735', '1225']:
        r = R['rolling_daily'][p][h]['std']; m = M['RD'][p][h]
        assert r['n_windows'] == m['n']
        for k in ['p5', 'p10', 'p25', 'p50', 'p75', 'p90', 'p95']:
            cmp('Rd_ann', r['strat_ann'][k], m['ann'][k], 0.1); cmp('Rd_exc', r['excess_ann'][k], m['exc'][k], 0.1)
        for k in ['p50', 'p5']: cmp('Rd_dd', r['maxdd'][k], m['dd'][k], 0.1)
        cmp('Rd_dd', r['maxdd']['min'], m['dd_min'], 0.1); cmp('Rd_ann', r['strat_ann']['min'], m['ann_min'], 0.1); cmp('Rd_ann', r['strat_ann']['max'], m['ann_max'], 0.1)
        cmp('Rd_exc', r['excess_ann']['min'], m['exc_min'], 0.1)
        for k1, k2 in [('p_loss', 'p_loss'), ('p_0050_loss', 'p_0050_loss'), ('p_lose_to_0050', 'p_lose')]: cmp('Rd_prob', r[k1], m[k2], 0.1)
    for h in ['12', '36', '60']:
        r = R['rolling_monthend'][p][h]['std']; m = M['RM'][p][h]
        for k in ['p5', 'p50', 'p95']: cmp('Rm_ann', r['strat_ann'][k], m['ann'][k], 0.1)
        for k1, k2 in [('p_loss', 'p_loss'), ('p_lose_to_0050', 'p_lose')]: cmp('Rm_prob', r[k1], m[k2], 0.1)
        for k in ['p50', 'p5']: cmp('Rm_dd', r['maxdd'][k], m['dd'][k], 0.1)
    d = R['period_dd_daily_vs_monthend'][p]
    cmp('ddcmp', d['mdd_daily'], M['RD'][p]['mdd_daily'], 0.1); cmp('ddcmp', d['mdd_monthend'], M['RD'][p]['mdd_me'], 0.1)
    cmp('cagr', d['cagr245'], M['RD'][p]['cagr245'], 0.1); cmp('cagr', d['e50_cagr245'], M['RD'][p]['e_cagr245'], 0.1)
for h in ['245', '735', '1225']:
    r = R['rolling_daily']['FULL'][h]['pool20']
    for k in ['p5', 'p50', 'p95']: cmp('pool20', r['strat_ann'][k], M['pool20'][h]['ann'][k], 0.1)
    cmp('pool20', r['p_lose_to_0050'], M['pool20'][h]['p_lose'], 0.1)
# bootstrap 同種子
for p in ['FULL', 'P1507', 'P1602', 'P19', 'P0815']:
    for bk in ['B6_12', 'B12', 'B24']:
        for h in ['12', '36', '60']:
            r = R['bootstrap'][p][bk]['scen']['EFF'][h + 'm']; m = M['B'][p][bk]['EFF'][h]
            for k in ['p5', 'p10', 'p25', 'p50', 'p75', 'p90', 'p95']: cmp('boot_same', r['strat_ann'][k], m['ann'][k], 0.3)
            for k1, k2 in [('p_loss', 'p_loss'), ('p_0050_loss', 'p_0050_loss'), ('p_lose_to_0050', 'p_lose')]: cmp('boot_same', r[k1], m[k2], 0.3)
            for k in ['p50', 'p10', 'p5']: cmp('boot_same', r['maxdd'][k], m['dd'][k], 0.3)
            for k in ['p5', 'p50', 'p95']: cmp('boot_same', r['excess_ann'][k], m['exc'][k], 0.3); cmp('boot_same', r['b0050_ann'][k], m['e_ann'][k], 0.3)
            if bk == 'B6_12':
                for s in ['777', '31337']:
                    a = M['BALT'][p][s][h]
                    for k in ['p5', 'p25', 'p50', 'p75', 'p95']: cmp(f'boot_alt_{p}_{h}', r['strat_ann'][k], a['ann'][k], 99)
                    cmp(f'boot_alt_{p}_{h}', r['p_loss'], a['p_loss'], 99); cmp(f'boot_alt_{p}_{h}', r['p_lose_to_0050'], a['p_lose'], 99)
                    cmp(f'boot_alt_{p}_{h}', r['maxdd']['p5'], a['dd']['p5'], 99)
for sc in ['HALF', 'ZERO']:
    for h in ['12', '36', '60']:
        r = R['bootstrap']['FULL']['B6_12']['scen'][sc][h + 'm']; m = M['B']['FULL']['B6_12'][sc][h]
        for k in ['p5', 'p50', 'p95']: cmp('scen_alt', r['strat_ann'][k], m['ann'][k], 99)
        cmp('scen_alt', r['p_loss'], m['p_loss'], 99); cmp('scen_alt', r['p_lose_to_0050'], m['p_lose'], 99)
for c, rc in [('STD', 'STDv3'), ('v2', 'v2'), ('x2', 'x2')]:
    for h in ['12', '36', '60']:
        r = R['bootstrap_sens_single_path'][rc]['scen']['EFF'][h + 'm']
        for s in ['s900', 'sFULL']:
            m = M['SENS'][c][s][h]; tag = 'sens_' + s
            for k in ['p5', 'p25', 'p50', 'p75', 'p95']: cmp(tag, r['strat_ann'][k], m['ann'][k], 0.3 if s == 's900' else 99)
            cmp(tag, r['p_loss'], m['p_loss'], 0.3 if s == 's900' else 99); cmp(tag, r['p_lose_to_0050'], m['p_lose'], 0.3 if s == 's900' else 99)
# 空頭
for c, rc in [('STD', 'STDv3'), ('E', '0050'), ('v2', 'v2'), ('x2', 'x2')]:
    for k, rk in zip(M['BEARS'][c], R['bears'][rc]):
        a, b = R['bears'][rc][rk], M['BEARS'][c][k]
        same = (a['peak'], a['trough'], a['recovered'], a['peak_to_trough_td'], a['trough_to_rec_td'], a['peak_to_rec_td'], a['peak_to_rec_cal']) == \
               (b['pk'], b['tr'], b['rec'], b['p2t'], b['t2r'], b['p2r'], b['cal'])
        cmp('bears_mdd', a['mdd'], b['mdd'], 0.01); cmp('bears_seg', a['seg_ret'], b['seg'], 0.01)
        if not same: print('空頭不同', rc, rk, a, b)
for k, rk in zip(M['BEARS20'], R['bears_20paths']):
    a, b = R['bears_20paths'][rk], M['BEARS20'][k]
    cmp('b20', a['mdd_median'], b['mdd_med'], 0.01); cmp('b20', a['mdd_worst'], b['mdd_worst'], 0.01)
    if (a['rec_td_median'], a['rec_td_max']) != (b['t2r_med'], b['t2r_max']): print('20條回復不同', rk, a, b)
for t, v in worst.items(): print(f'{t:22s} 最大差 {v:.4f} pp')
print('bimodal', json.dumps(M['bimodal'], ensure_ascii=False))
