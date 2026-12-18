#!/usr/bin/env python3
"""REP-S154B C 節方法審查用的補充表（讀 out_cd.json）＋ κ_H 敏感度（複核者加的，只為判斷「保守上限」結論穩不穩，不是新情境登記）。
python3 -I -B c_review.py → out_c_review.json"""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
o = json.loads((Path(__file__).resolve().parent / 'out_cd.json').read_text()); C = o['C']; e = o['e50']
res = {}
print('0050', {k: round(v * 100, 2) for k, v in e.items()})
for tn in ('100', '300', '500', '1000'):
    z = [C[f'{tn}|ZERO|{s}'] for s in range(4)]; h = [C[f'{tn}|HIGH|{s}'] for s in range(4)]
    row = dict(zero_full=[x['full'] for x in z], high_full=[x['full'] for x in h], ret_full=[x['ret_full'] for x in h], ret19=[x['ret19'] for x in h], dt_full=[x['dt_full'] for x in h], dt19=[x['dt19'] for x in h],
               t_full_zero=z[0]['t_full'], t_full_high=h[0]['t_full'], beat_all=all(x['full'] > e['full'] for x in h),
               seg_cost={k: h[0][k] - z[0][k] for k in ('s1', 's2', 's3', 'full')}, seg_excess_zero={k: z[0][k] - e[k] for k in ('s1', 's2', 's3', 'full')}, imp=h[0]['imp'], imp_mid=C[f'{tn}|MID|0']['imp'],
               mid_ret_full=[C[f'{tn}|MID|{s}']['ret_full'] for s in range(4)], low_ret_full=[C[f'{tn}|LOW|{s}']['ret_full'] for s in range(4)])
    row['pass_shift0'] = bool(row['ret_full'][0] >= 0.8 and row['dt_full'][0] >= -0.30 and row['beat_all'])
    res[tn] = row
    f = lambda v: [round(x * 100, 1) for x in v]
    print(tn, 'HIGH full', f(row['high_full']), 'ret_full', f(row['ret_full']), 'med', round(float(np.median(row['ret_full'])) * 100, 1), 'ret19', f(row['ret19']), 'dt_full', [round(x, 2) for x in row['dt_full']], 't', round(row['t_full_zero'], 2), round(row['t_full_high'], 2), 'pass', row['pass_shift0'])
    print('   seg cost', {k: round(v * 100, 2) for k, v in row['seg_cost'].items()}, 'seg excess(zero)', {k: round(v * 100, 2) for k, v in row['seg_excess_zero'].items()})
    print('   imp HIGH', row['imp']); print('   imp MID', row['imp_mid']); print('   MID ret', f(row['mid_ret_full']))
print('GROW 100 HIGH', round(o['grow_100_HIGH']['full'] * 100, 2), o['grow_100_HIGH']['imp'])
if '--kappa' in sys.argv:
    import englib as E
    P, SG = E.load(); AG = E.HERE.parent
    O5 = json.loads((AG / 'o_exec_capacity_tiers/data/model_spec.json').read_text()); kH = o['kappa_H']
    sens = {}
    for lab, k in (('0.675(主)', kH), ('0.5(o5 原假設)', 0.5), ('0.302(f=0.25)', 0.30172085816652106), ('0.151(f=1)', 0.15086042908326053)):
        IM = E.Impact(P, O5, k); IM.mode = 'HIGH'
        for tn, K in (('100', 1e6), ('300', 3e6), ('500', 5e6), ('1000', 1e7)):
            IM.log = []; nav, _, _ = E.simulate2(P, SG[0], capital=K, imp_fn=IM, fix_cap=K); c = E.cagr(nav)
            sens[f'{lab}|{tn}'] = dict(full=c, ret_full=(c - e['full']) / (C[f'{tn}|ZERO|0']['full'] - e['full']))
        print(lab, {tn: (round(sens[f'{lab}|{tn}']['full'] * 100, 2), round(sens[f'{lab}|{tn}']['ret_full'] * 100)) for tn in ('100', '300', '500', '1000')})
    res['kappa_sens'] = sens
(Path(__file__).resolve().parent / 'out_c_review.json').write_text(json.dumps(res, ensure_ascii=False, indent=1))
