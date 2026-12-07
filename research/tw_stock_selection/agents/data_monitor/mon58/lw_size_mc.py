#!/usr/bin/env python3
"""MON-58：以獨立 LW 實作做水準模擬（H0：兩序列 Sharpe 相同；GARCH(1,1) 共同衝擊；T＝1,900；單尾 α 0.05）。"""
import sys, json, math
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, indep_lib as I
rng = np.random.default_rng(5858); out = {}
for rho in (0.5, 0.9):
    rej = 0; n = 400
    for _ in range(n):
        T = 1900; z = rng.standard_normal((T, 2)); z[:, 1] = rho * z[:, 0] + math.sqrt(1 - rho ** 2) * z[:, 1]
        h = 1e-4; x = np.empty((T, 2))
        for t in range(T):
            x[t] = math.sqrt(h) * z[t]; h = 2e-6 + 0.08 * x[t, 0] ** 2 + 0.9 * h
        a = x[:, 0] * 1.0 + 4e-4; b = x[:, 1] * 0.5 + 2e-4      # 同一 Sharpe（尺度不同）
        rej += I.lw_sharpe_diff(a, b)['p_one'] < 0.05
    out[f'rho{rho}'] = dict(reps=n, reject_rate=rej / n, mc_se=math.sqrt(0.05 * 0.95 / n))
json.dump(out, open(sys.argv[1], 'w'), indent=1); print(out)
