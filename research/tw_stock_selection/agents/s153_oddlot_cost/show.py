#!/usr/bin/env python3
"""印 results.json 的主表。用法：python3 -I -B show.py"""
import json
from pathlib import Path
R = json.loads((Path(__file__).resolve().parent / 'results.json').read_text(encoding='utf-8')); M = R['MAIN']; E = R['e50']
print('0050', {k: round(v * 100, 2) for k, v in E.items()}, R['period'])
for tn in M:
    for rg in M[tn]:
        print(f'== {tn} {rg}')
        for sc, c in M[tn][rg].items():
            d = c['0']; a = c['agg']; o = d['odd19']
            print(f"  {sc:6s} c19 {d['c19']*100:6.2f} ex {d['ex_c19']*100:6.2f} Δ19 {d['d_c19']*100:6.2f} | c21 {d['c21']*100:6.2f} ex {d['ex_c21']*100:6.2f} Δ21 {d['d_c21']*100:6.2f} | full {d['cfull']*100:6.2f} Δ {d['d_cfull']*100:6.2f} | med4 c19 {a['c19_med4']*100:6.2f} min {a['c19_min4']*100:6.2f} Δmed {a['d19_med4']*100:6.2f} Δmin {a['d19_min4']*100:6.2f} Δ21med {a['d21_med4']*100:6.2f} beat {a['all_beat_0050_19']}/{a['all_beat_0050_21']} t {d.get('pair_t19', float('nan')):.2f} rate19 {o['odd_cost_rate_per_yr']*100:.2f} rate21 {d['odd21']['odd_cost_rate_per_yr']*100:.2f} mdd {d['mdd']*100:.1f}")
        for w in ('odd19', 'odd21', 'oddfull'):
            o = M[tn][rg]['Z0']['0'][w]; print('   ', w, {k: (round(v, 3) if isinstance(v, float) else v) for k, v in o.items()})
        z = M[tn][rg]['Z0']['0']; print('    blk', z['n_buy'], z['blk_lot'], z['blk_min'], z['blk_nocash'])
print(R['SUP_high_impact']); print(R['verdict']); print(R['acceptance'])
