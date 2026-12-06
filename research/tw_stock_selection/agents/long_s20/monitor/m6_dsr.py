#!/usr/bin/env python3
"""MON-26：自己寫 DSR（Bailey & López de Prado），N＝4,390（另試 4,382、4,398），主路徑連續 驗證／訓練／全期。python3 -I -B m6_dsr.py"""
import math
from statistics import NormalDist
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent
nav = pd.read_csv(H.parent / 'nav_main.csv.gz', index_col=0, parse_dates=True)
nd = NormalDist()
def dsr(r, N, v=0.25):
    sr = r.mean() / r.std(ddof=1); n = len(r)
    sk = float(((r - r.mean()) ** 3).mean() / r.std(ddof=0) ** 3); ku = float(((r - r.mean()) ** 4).mean() / r.std(ddof=0) ** 4)
    g = 0.5772156649; vv = v / 245
    em = math.sqrt(vv) * ((1 - g) * nd.inv_cdf(1 - 1 / N) + g * nd.inv_cdf(1 - 1 / (N * math.e)))
    return nd.cdf((sr - em) * math.sqrt(n - 1) / math.sqrt(1 - sk * sr + (ku - 1) / 4 * sr * sr)), sr * math.sqrt(245)
for c in ('CUR', 'NP6', 'MS33', 'LOW'):
    x = nav[f'cont|{c}']
    for name, a, b in (('VA', '2018-12-28', '2026-10-22'), ('TR', '2008-01-02', '2018-12-28'), ('FULL', '2008-01-02', '2026-10-22')):
        r = x.loc[a:b].pct_change().dropna()
        print(c, name, ' '.join(f'N={N}: dsr {dsr(r, N)[0]:.4f}' for N in (4382, 4390, 4398)), f'sharpe {dsr(r, 4390)[1]:.3f}')
