#!/usr/bin/env python3
"""MON-26：m1 的 MS67 與研究員淨值不同（相對差 0.9%）→ 找出 F1 目標中 μ÷σ 貼近 MS67 門檻的格，比較 pandas rolling 與兩段式（numpy 精確）寫法。python3 -I -B"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
AG = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T
from longtool import s10lib, K
P, U = T.panel(); RT = T.surge_rt('B2')
r = pd.read_csv(K.S71.stlib.REV_CSV, dtype={'code': str}, parse_dates=['month'])
r['pri'] = (r['market'] != 'sii').astype(int)
r = r.sort_values(['month', 'code', 'pri']).drop_duplicates(['month', 'code'], keep='first')
R = r.pivot(index='month', columns='code', values='revenue_k_twd').sort_index(); R.index = pd.PeriodIndex(R.index, freq='M')
R = R.reindex(pd.period_range(R.index.min(), R.index.max(), freq='M')).reindex(columns=list(P.COLS)); R = R.where(R > 0)
D = R - R.shift(12)
sg = s10lib.make_signal_s10(P, U, RT, shift=0)
TH = 0.48267890943270125
for x in sg['info']:
    m = pd.Period(x['month'], 'M')
    if m < pd.Period('2016-01', 'M'): continue
    for c in x['targets']:
        i = R.index.get_loc(m); w = D[c].iloc[i - 24:i].to_numpy(float)
        mu = w.mean(); s = np.sqrt(((w - mu) ** 2).sum() / 23); ms_exact = mu / s
        W = D[c].shift(1).rolling(24, min_periods=24)
        ms_roll = float(W.mean().iloc[i] / W.std(ddof=1).iloc[i])
        if abs(ms_exact - TH) < 1e-6 or (ms_exact >= TH) != (ms_roll >= TH):
            print(x['month'], c, 'exact', repr(ms_exact), 'rolling', repr(ms_roll), 'thr', repr(TH), 'exact>=thr', ms_exact >= TH, 'rolling>=thr', ms_roll >= TH)
