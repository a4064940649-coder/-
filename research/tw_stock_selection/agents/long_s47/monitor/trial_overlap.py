#!/usr/bin/env python3
"""MON-32：試驗數核對——LONG-S47 各格 20 條（v3 嚴）逐日淨值是否「到分相同」於已入帳的長期題目格：
LONG-S51（S70_D8／S80_D10／S100_D12）、LONG-S38（衛星50/60/80｜0050占100）、LONG-S8（S60）；另核對 S100_D10 是否等於任何長期已計格。
只讀 navs_family.csv.gz 與上述題目的 nav_paths_v3.csv.gz。輸出 trial_overlap.json。"""
import json
from pathlib import Path
import numpy as np, pandas as pd
M = Path(__file__).resolve().parent; AG = M.parent.parent
nf = pd.read_csv(M.parent / 'navs_family.csv.gz', index_col=0)
KEYS = [f'{c}萬|+{s}' for s in range(4) for c in (60, 80, 100, 150, 200)]
src = {'LONG-S51': AG / 'long_s51/nav_paths_v3.csv.gz', 'LONG-S38': AG / 'long_s38/nav_paths_v3.csv.gz', 'LONG-S8': AG / 'long_s8/nav_paths_v3.csv.gz'}
pairs = [('S70_D8', 'LONG-S51', 'S70_D8'), ('S80_D10', 'LONG-S51', 'S80_D10'), ('S100_D12', 'LONG-S51', 'S100_D12'), ('S70_D10', 'LONG-S51', 'S70_D10'),
         ('S50_D10', 'LONG-S38', '衛星50｜0050占100'), ('S60_D10', 'LONG-S38', '衛星60｜0050占100'), ('S80_D10', 'LONG-S38', '衛星80｜0050占100'),
         ('S70_D10', 'LONG-S38', '衛星70｜0050占100'), ('S60_D10', 'LONG-S8', 'S60'), ('S70_D10', 'LONG-S8', 'W10_70')]
out = {}
cache = {}
for mine, st, theirs in pairs:
    if st not in cache:
        cache[st] = pd.read_csv(src[st], index_col=0)
    o = cache[st]
    cols = [f'{theirs}|{k}' for k in KEYS]
    miss = [c for c in cols if c not in o.columns]
    if miss:
        out[f'{mine}~{st}:{theirs}'] = dict(missing=miss[:3]); continue
    same_idx = bool(o.index.equals(nf.index))
    dif = [float(np.abs(nf[f'{mine}|{k}'].to_numpy() - o[f'{theirs}|{k}'].to_numpy()).max()) for k in KEYS]
    out[f'{mine}~{st}:{theirs}'] = dict(same_index=same_idx, n_paths=20, max_abs_diff_yuan=max(dif), n_paths_le_0p01=int(sum(d <= 0.0100001 for d in dif)))
# S100_D10：與其他長期題目任何欄是否相同（只比主路徑）
x = nf['S100_D10|100萬|+0'].to_numpy()
hits = []
for st, o in cache.items():
    for c in o.columns:
        if c.endswith('|100萬|+0') and np.abs(o[c].to_numpy() - x).max() <= 0.0100001:
            hits.append(f'{st}:{c}')
out['S100_D10_main_hits_in_S51_S38_S8'] = hits
(M / 'trial_overlap.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps(out, ensure_ascii=False, indent=1))
