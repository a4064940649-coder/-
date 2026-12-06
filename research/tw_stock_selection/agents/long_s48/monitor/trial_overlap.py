#!/usr/bin/env python3
"""MON-35：LONG-S48 各格 20 條淨值 vs LONG-S10 nav_paths_v3（W10_70）逐日比對（試驗數重複計數）。python3 -I -B trial_overlap.py
只讀 long_s48/navs_family.csv.gz、long_s10/nav_paths_v3.csv.gz；輸出 monitor/trial_overlap.json。"""
import json
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; S48 = HERE.parent; AG = S48.parent
fam = pd.read_csv(S48 / 'navs_family.csv.gz', index_col=0, parse_dates=True)
s10 = pd.read_csv(AG / 'long_s10' / 'nav_paths_v3.csv.gz', index_col=0, parse_dates=True)
KEYS = [f'{c}萬|+{s}' for s in range(4) for c in (60, 80, 100, 150, 200)]
cells48 = sorted({c.split('|')[0] for c in fam.columns if '|x2|' not in c})
ex10 = sorted({c.split('|')[0] for c in s10.columns if c.split('|')[1] == 'W10_70'})
out = dict(same_index=bool(fam.index.equals(s10.index)), n_days=len(fam), pairs={})
for a in cells48:
    for b in ex10:
        d = np.array([float((fam[f'{a}|{k}'] - s10[f'{b}|W10_70|{k}']).abs().max()) for k in KEYS])
        if d.max() < 0.02:
            out['pairs'][f'{a}=LONG-S10 {b}|W10_70'] = dict(max_abs_yuan_20paths=float(d.max()), n_paths=20)
# 對照：預期四對的最大差（即使不相同也印）
for a, b in (('N15_M60', 'R15'), ('N30_M60', 'R30'), ('N20_M20', 'MA20'), ('N20_Mnone', 'MANO'), ('N20_M60', 'E0')):
    d = [float((fam[f'{a}|{k}'] - s10[f'{b}|W10_70|{k}']).abs().max()) for k in KEYS]
    out[f'check_{a}_vs_{b}'] = dict(max_abs_yuan=max(d), final_main_48=float(fam[f'{a}|100萬|+0'].iloc[-1]), final_main_s10=float(s10[f'{b}|W10_70|100萬|+0'].iloc[-1]))
out['n_cells_equal_to_LONG_S10'] = len({k.split('=')[0] for k in out['pairs']})
(HERE / 'trial_overlap.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps(out, ensure_ascii=False, indent=1))
