#!/usr/bin/env python3
"""MON-58R：G7 複核（SPA 自動區塊長度與欄序無關；候選欄取較大）。合成 AR(1)／iid 混合矩陣。用法：probe_g7.py <鏡像根> <輸出 json>"""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]).resolve() / 'governance'))
import numpy as np, mtlib as M
g = np.random.default_rng(3); T, K = 600, 120
d = g.normal(0, 0.01, (T, K))
for k in range(60, 120):                       # 後 60 欄高自相關（原 v1.1 只看前 50 欄 → L 偏小）
    e = g.normal(0, 0.01, T); x = np.zeros(T)
    for t in range(1, T): x[t] = 0.9 * x[t - 1] + e[t]
    d[:, k] = x
d[:, 0] += 0.0015
perm = np.r_[0, g.permutation(np.arange(1, K))]
L1, L2 = M.block_length(d), M.block_length(d[:, perm])
r1 = M.spa(d, B=2000, seed=1); r2 = M.spa(d[:, perm], B=2000, seed=1)
old = float(np.median([M.optimal_block_length(d[:, k]) for k in range(50)]))
out = dict(L_all_cols=L1, L_permuted=L2, L_old_rule_first50=old, L_with_cand=M.block_length(d, cand_col=0),
           spa_p_c=r1['p_c'], spa_p_c_permuted=r2['p_c'], spa_L=r1['mean_block'], spa_L_permuted=r2['mean_block'])
json.dump(out, open(sys.argv[2], 'w'), indent=1); print(out)
