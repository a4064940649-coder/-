#!/usr/bin/env python3
"""MON-26：m1_out.json（自己重算）對 results.json（研究員）逐項比較；印最大差。python3 -I -B m3_compare.py"""
import json
from pathlib import Path
import numpy as np
H = Path(__file__).resolve().parent
M = json.load(open(H / 'm1_out.json')); R = json.load(open(H.parent / 'results.json'))
CAND = ['MS33', 'MS50', 'MS67', 'MU', 'NP6', 'NP8', 'NP9']
MX = []
def cmp(name, a, b, tol=1e-6):
    d = abs(a - b); MX.append(d); flag = '' if d <= tol else '  <-- 差'
    print(f'{name:55s} mine {a:12.6f} res {b:12.6f} diff {d:.2e}{flag}')
print('maxrel nav vs nav_paths_v3:', M['maxrel_vs_nav_paths'])
for c in CAND + ['LOW']:
    cmp(f'keep_frac train {c}', M['keep_frac'][c]['train'], R['keep_frac']['train'][c]); cmp(f'keep_frac valid {c}', M['keep_frac'][c]['valid'], R['keep_frac']['valid'][c])
sc = R['main']['train_selection']['scores']
for c in CAND:
    cmp(f'train score med {c}', M['train'][c]['med'], sc[c]['med']); cmp(f'train npos {c}', M['train'][c]['npos'], sc[c]['npos'])
print('order mine', M['order'], 'res', R['main']['train_selection']['order'], 'FZ', M['FZ'], R['main']['frozen'], 'T0', M['T0'], R['main']['verdict']['T0'])
cmp('LOW train med', M['train']['LOW']['med'], R['cont']['pairs']['LOW']['TR']['med'])
for seg in ('H1', 'H2', 'D5', 'VA', 'FULL', 'V1', 'V2'):
    for c in CAND + ['LOW']:
        cmp(f'cont pair {seg} {c} med', M['cont_pair_' + seg][c]['med'], R['cont']['pairs'][c][seg]['med'])
        cmp(f'cont pair {seg} {c} npos', M['cont_pair_' + seg][c]['npos'], R['cont']['pairs'][c][seg]['npos'])
print('D5 order mine', M['D5_order'], 'res', R['D5_train_selection']['order'])
for c in CAND + ['LOW']:
    cmp(f'fresh VA pair {c} med', M['fresh_VA'][c]['med'], R['fresh']['pairs'][c]['VA']['med']); cmp(f'fresh VA pair {c} npos', M['fresh_VA'][c]['npos'], R['fresh']['pairs'][c]['VA']['npos'])
    for seg in ('V1', 'V2'):
        cmp(f'fresh {seg} pair {c} med', M['fresh_V1V2'][seg][c]['med'], R['fresh']['pairs'][c][seg]['med'])
for c in ['CUR'] + CAND + ['LOW']:
    cmp(f'fresh VA median {c}', M['fresh_med_VA'][c], R['fresh']['med'][c]['VA']['cagr_med'])
BN = {'2020H1': '2020上半', '2022': '2022', '2024-07~2025-04': '2024-07～2025-04'}
for c in CAND + ['LOW']:
    for b, bb in BN.items():
        cmp(f'V4 {c} {b} med-of-diff', M['V4'][c][b]['med'], R['fresh']['all_rules_V'][c]['V4']['bears'][bb]['med'])
        cmp(f'V4 {c} {b} npos', M['V4'][c][b]['npos'], R['fresh']['all_rules_V'][c]['V4']['bears'][bb]['npos'])
for c in ('NP6', 'MS33'):
    cmp(f'V3 {c} med', M['V3'][c]['med'], R['main']['V'][c]['V3']['med']); cmp(f'V3 {c} npos', M['V3'][c]['npos'], R['main']['V'][c]['V3']['npos'])
    print('V3 union mine', M['V3'][c]['union'], 'res', sorted(R['main']['V3_block_union'][c]))
    for b, bb in BN.items():
        cmp(f'V4 diff-of-medians {c} {b}', M['V4_diff_of_medians'][c][b], R['main']['V'][c]['V4']['bears'][bb]['diff_of_medians'])
BC = {'2008': '2008', '2011': '2011', '2015': '2015', '2018': '2018', '2020H1': '2020上半', '2022': '2022', '2024-07~2025-04': '2024-07～2025-04'}
for b, bb in BC.items():
    cmp(f'bear CUR med {b}', M['bears_cont_CURmed'][b], R['cont']['bears']['CUR'][bb]['med'])
    for c in CAND + ['LOW']:
        cmp(f'bear {c} {b} med', M['bears_cont'][c][b]['med'], R['cont']['bears'][c][bb]['diff']['med'])
        cmp(f'bear {c} {b} npos', M['bears_cont'][c][b]['npos'], R['cont']['bears'][c][bb]['diff']['npos'])
for s in ('TR', 'VA', 'H1', 'H2', 'V1', 'V2', 'FULL', 'D5', 'VA_fresh'):
    cmp(f'P3 {s}', M['P3'][s]['P3'], R['family_P3'][s]['P3_pp']); cmp(f'P3 rank {s}', M['P3'][s]['rank'], R['family_P3'][s]['CUR_rank'])
print('P3 verdict res', R['family_P3_verdict'])
for c in ['CUR'] + CAND + ['LOW']:
    for s in ('TR', 'VA', 'FULL'):
        cmp(f'main cont {c} {s}', M['main_path']['cont'][c][s]['cagr'], R['cont']['main_path'][c][s]['cagr'])
    cmp(f'main cont {c} full_cal', M['main_path']['cont'][c]['full_cal'], R['cont']['main_path'][c]['full_cal'])
    cmp(f'main cont {c} FULL mdd', M['main_path']['cont'][c]['fullmdd'], R['cont']['main_path'][c]['FULL']['mdd'])
    cmp(f'main fresh {c} VA', M['main_path']['fresh'][c]['VA']['cagr'], R['fresh']['main_path'][c]['VA']['cagr'])
    cmp(f'main fresh {c} VA mdd', M['main_path']['fresh'][c]['VA']['mdd'], R['fresh']['main_path'][c]['VA']['mdd'])
    cmp(f'n_trades cont {c}', M['main_path']['cont'][c]['n_trades'], R['cont']['n_trades_main'][c])
cmp('fresh scale', M.get('fresh_scale', np.nan) if 'fresh_scale' in M else R['main']['fresh_capital_scale'], R['main']['fresh_capital_scale'])
for c in ('NP6', 'MS33', 'LOW'):
    k = f'cont|{c}_vs_CUR'; rc = R['concentration'][k]
    print(c, 'conc mine', json.dumps(M[f'conc_{c}'], ensure_ascii=False)); print(c, 'conc res ', json.dumps(rc, ensure_ascii=False)[:600])
    for y, v in M[f'yearly_diff_{c}'].items():
        cmp(f'yearly diff {c} {y}', v, R['yearly_diff_main_cont'][c][str(y)])
print('top5 cont CUR', M['top5_cont_CUR']); print('top5 cont NP6', M['top5_cont_NP6']); print('res top5', json.dumps(R['concentration']['cont|top5'], ensure_ascii=False)[:800])
print('MAX numeric diff', max(MX))
