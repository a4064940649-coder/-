#!/usr/bin/env python3
"""REP-S156 步驟 2：重算完成後才讀 S156 的輸出檔（monthly_B2.csv、results_main.json、verdict.json），逐月與彙總比對。→ diff_table.csv、diff_monthly.json"""
import json
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; S = HERE.parent / 's156_revenue_momentum_eras'
me = pd.read_csv(HERE / 'rep_monthly_B2.csv', parse_dates=['sig_date']); th = pd.read_csv(S / 'monthly_B2.csv', parse_dates=['sig_date'])
m = me.merge(th, on='sig_date', suffixes=('_me', '_th'), how='outer', indicator=True)
out = dict(months_me=len(me), months_them=len(th), only_one_side=int((m['_merge'] != 'both').sum()))
pairs = [('F1_A_me', 'F1_A_th'), ('F2_A_me', 'F2_A_th'), ('F1_B_me', 'F1_B_th'), ('F2_B_me', 'F2_B_th'), ('F4_A_me', 'F4_A_th'), ('S3_A', 'sd_A'), ('S4_A', 'tail30_A'), ('S4_B', 'tail30_B'), ('n_A_me', 'n_A_th'), ('n_B_me', 'n_B_th'),
         ('e50_me', 'e50_th'), ('L2_me', 'L2_th'), ('L3_me', 'L3_th'), ('n_L3_me', 'n_L3_th'), ('top_A', 'LQ5'), ('pool_A', 'ew_A')]
b = m[m['_merge'] == 'both']
for a, c in pairs:
    d = (b[a] - b[c]).abs(); out[f'{a} vs {c}'] = dict(max_abs=float(d.max()), n_gt_1e9=int((d > 1e-9).sum()), worst=str(b.loc[d.idxmax(), 'sig_date'].date()) if d.max() > 0 else None)
json.dump(out, open(HERE / 'diff_monthly.json', 'w'), ensure_ascii=False, indent=1); print(json.dumps(out, ensure_ascii=False, indent=1))
d = (b['S4_A'] - b['tail30_A']); print(b.loc[d.abs() > 1e-9, ['sig_date', 'S4_A', 'tail30_A', 'n_A_me']].assign(dn=lambda x: (x.S4_A - x.tail30_A) * x.n_A_me))
d = (b['F2_A_me'] - b['F2_A_th']); print(b.loc[d.abs() > 1e-6, ['sig_date', 'F2_A_me', 'F2_A_th']].head(10), int((d.abs() > 1e-6).sum()))
