#!/usr/bin/env python3
"""REP-MON-GOV07 診斷：S4（滾動 12 個月為正的比例）在 6 年格與 MON 差 2.4～4.0pp 的原因試探。小型（每格 10,000 次），只試幾種月底格點定義。"""
import json, math
from pathlib import Path
import numpy as np
import rep_sim as R
H = Path(__file__).resolve().parent
out = {}
for scen in ['I_full', 'N0_full']:
    X, _ = R.build_pool('V_BRIDGE', scen)
    for yrs in (4, 6, 10):
        T = R.HORIZ[yrs]; rng = np.random.default_rng([99, yrs])
        rs = X[R.boot_idx(rng, 10000, len(X), T, 21)][:, :, 0]
        nav = np.concatenate([np.ones((len(rs), 1)), np.cumprod(1 + rs, 1)], 1)
        res = {}
        grids = {'每21日＋末日殘段（REP 口徑A）': np.unique(np.r_[np.arange(0, T + 1, 21), T]),
                 '每21日、不含殘段': np.arange(0, T + 1, 21),
                 '把T等分成12×年數個月': np.round(np.linspace(0, T, 12 * yrs + 1)).astype(int),
                 '從末日往回每21日': np.sort(T - np.arange(0, T + 1, 21))}
        for nm, me in grids.items():
            m = nav[:, me]; r12 = m[:, 12:] / m[:, :-12] - 1
            res[nm] = float(((r12 > 0).mean(1) >= 0.8).mean())
        # 不含基期（只用第 1 個月底起）
        me = np.arange(21, T + 1, 21); m = nav[:, me]; r12 = m[:, 12:] / m[:, :-12] - 1
        res['每21日、不含基期'] = float(((r12 > 0).mean(1) >= 0.8).mean())
        out[f'{scen}|{yrs}'] = res; print(scen, yrs, {k: round(100 * v, 1) for k, v in res.items()})
json.dump(out, open(H / 'rep_diag_s4.json', 'w'), ensure_ascii=False, indent=1)
