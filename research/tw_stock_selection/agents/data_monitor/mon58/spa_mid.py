#!/usr/bin/env python3
"""MON-58：SPA/RC 中段 p 值跨實作比對（獨立 indep_lib vs mtlib；不同亂數，看差是否在 MC 誤差內）。"""
import sys, json, math
from pathlib import Path
HERE = Path(__file__).resolve().parent; TS = HERE.parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(1, str(TS / 'governance'))
import numpy as np, indep_lib as I, mtlib as M
rng = np.random.default_rng(99); rows = []
for T, K, mu in [(1000, 20, 0.0005), (1000, 20, 0.0007), (1900, 40, 0.0004), (1900, 40, 0.0003)]:
    f = rng.standard_normal(T) * 0.006
    d = 0.5 * f[:, None] + rng.standard_normal((T, K)) * 0.008 - 0.0001
    for t in range(1, T): d[t] += 0.15 * d[t - 1]
    d[:, 0] += mu
    L = float(np.median([M.optimal_block_length(d[:, k]) for k in range(K)])); Bn = 5000
    a = I.rc_spa(d, Bn, L, 11); b = M.spa(d, B=Bn, mean_block=L, seed=12); c = M.reality_check(d, B=Bn, mean_block=L, seed=13)
    pairs = dict(rc=(a['p_rc'], c['p']), l=(a['p_l'], b['p_l']), c=(a['p_c'], b['p_c']), u=(a['p_u'], b['p_u']))
    z = {k: abs(x - y) / math.sqrt(max((x + y) / 2 * (1 - (x + y) / 2), 1e-4) * 2 / Bn) for k, (x, y) in pairs.items()}
    rows.append(dict(T=T, K=K, mu=mu, L=round(L, 2), **{f'{k}_mine': v[0] for k, v in pairs.items()}, **{f'{k}_mtlib': v[1] for k, v in pairs.items()},
                     max_z=round(max(z.values()), 2)))
json.dump(rows, open(sys.argv[1], 'w'), indent=1); [print(r) for r in rows]
