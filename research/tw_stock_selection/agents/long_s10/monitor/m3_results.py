#!/usr/bin/env python3
"""MON-22：把 FINDINGS 引用的數字從 results.json 印出來逐項對照（D1）。python3 -I -B m3_results.py"""
import json
from pathlib import Path
H = Path(__file__).resolve().parent.parent
d = json.load(open(H / 'results.json'))
L = d['labels']['v3']
print('== 表 A')
for c in ('W10_70', 'WN_70'):
    for v in L:
        x = L[v][c]
        print(c, v, ' | '.join(f"{s}:{x[s]['ret']['npos']},{x[s]['ret']['med']:+.2f},{x[s]['ret']['label']} dd {x[s]['dd']['nshallow']},{x[s]['dd']['med']:+.2f},{x[s]['dd']['label']}" for s in ('TR', 'VA', 'D5')))
print('== 表 B paths')
P = d['paths']['v3']
for k in ('E0|W10_70', 'MANO|W10_70', 'TS15M|W10_70', 'DMA60|W10_70', 'TS15|W10_70', 'R10|W10_70', 'E0|WN_70', 'MANO|WN_70', 'MA20|WN_70'):
    v = P[k]; print(k, 'med %.2f/%.2f  %.2f/%.2f full %.2f | main %.2f/%.2f cal %.2f' % (v['TR']['cagr_median']*100, v['TR']['mdd_median']*100, v['VA']['cagr_median']*100, v['VA']['mdd_median']*100, v['FULL']['cagr_median']*100, v['TR']['main_cagr']*100, v['VA']['main_cagr']*100, v['full_cal_main']*100))
b = d['bench_0050']; print('0050', {k: (round(b[k]['cagr']*100, 2), round(b[k]['mdd']*100, 2)) for k in ('TR', 'VA', 'FULL')}, round(b['full_cal']*100, 2), 'half1', round(b['half1']*100, 2))
print('== DSR')
for k, r in d['reports'].items():
    tv = r['train_valid']; sg = r['seg']
    print(k, 'TR %.4f VA %.4f FULL %.4f' % (tv['訓練_2008-01～2018-12']['dsr'], tv['驗證_2019-01～2026-10']['dsr'], sg['全期']['dsr']))
print('== family pool')
F = d['family']['v3']
for c in F:
    for s in ('TR', 'VA'):
        print(c, s, round(F[c][s]['pool220_median']*100, 2), round(F[c][s]['pool220_p10']*100, 2))
for s in ('x125', 'x2', 'v2'):
    print(s, {c: {sg: round(d['family'][s][c][sg]['P3_pp'], 2) for sg in ('TR', 'VA')} for c in ('W10_70', 'WN_70')})
print('== bears')
B = d['bears']
for c in B:
    print(c, 'E0', {k: round(v['median']*100, 2) for k, v in B[c]['E0'].items()})
    for e in ('MANO', 'MA20', 'DMA60', 'TS15', 'TS25', 'TS15M', 'R10', 'R30'):
        print(c, e, {k: (round(v['vsE0']['med'], 2), v['vsE0']['nshallow'], v['vsE0']['label']) for k, v in B[c][e].items()})
    print(c, 'MANO uw', {k: (round(v['uw_vsE0']['med'], 2), v['uw_vsE0']['nshallow']) for k, v in B[c]['MANO'].items()})
    print(c, 'E0 uw main', {k: v['uw_main'] for k, v in B[c]['E0'].items()})
print('0050 bears', {k: round(v*100, 2) for k, v in b['bears'].items()})
print('== yearly MANO-E0 main')
Y = d['yearly']
print(list(Y)[:5])
for c in ('W10_70', 'WN_70'):
    try:
        ym = Y[f'MANO|{c}']; ye = Y[f'E0|{c}']
        print(c, {y: round((ym[y] - ye[y])*100, 1) for y in ym})
    except Exception as ex:
        print('yearly key', ex)
print('== posthoc'); print(json.dumps(d['posthoc'], ensure_ascii=False))
print('== conc'); print({c: {v: (round(x['total_pnl_diff']/1e4, 1), round(x['share_top1'] or 0, 3), round(x['share_top3'] or 0, 3)) for v, x in d['concentration'][c].items()} for c in d['concentration']})
print('== block5 MANO'); print({k: {kk: v[kk] for kk in v if kk.startswith('d_')} for k, v in d['block5_main'].items() if 'MANO' in k})
print('== mask'); M = d['mask_main']; print(list(M)[:3]); print(json.dumps({k: v for k, v in M.items() if 'MANO' in k or 'DMA60' in k or 'E0' in k}, ensure_ascii=False)[:2500])
print('== main_info')
for k, v in d['main_info'].items():
    print(k, v['n_trades'], v['why'], round(v['hold_mean'], 1), 'turn %.2f cost %.2f%%' % (v['turnover_oneway'], v['cost_pct_nav']*100), v.get('sell_defer_limdn'))
print('== eight'); print({k: (v['n_pass'], v['cls']) for k, v in d['eight'].items()}); print(d['eight']['E0|W10_70']['values'])
print('== D5 labels MANO dd'); print(L['MANO']['WN_70']['D5'], L['MANO']['W10_70']['D5'])
print('== A4A5'); a = d['audit_A4_A5']; print({k: {kk: v[kk] for kk in ('n', 'cond_bad', 'late', 'late_cap', 'on_suspend', 'on_exright', 'g_mismatch')} for k, v in a['audit'].items()})
for e in a['events']:
    print(e['event'], e['code'], e['day'], e['ent'], e['exit'], e.get('why'))
    for r in e['days']: print('   ', r)
print('== train_best'); print(d['train_best'])
print('== verdicts'); print(json.dumps(d['verdicts'], ensure_ascii=False))
print('== stop_rule'); print(d['stop_rule'])
print('== DMA60 lit labels'); print(json.dumps(d['labels_DMA60_lit'], ensure_ascii=False)[:600])
