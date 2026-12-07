#!/usr/bin/env python3
"""MON-58：獨立重建 B-0050、B-VOL10/15/20、rf、σ̂，與 benchmark/out/bench_daily.csv 逐日比對（不 import benchlib）。"""
import sys, json, math
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
import indep_lib as I
D = I.load(); cal = D['cal']
rf = I.rf_series(cal, D['rate'])
t0 = int(np.where(cal == pd.Timestamp('2007-12-31'))[0][0])
ref = pd.read_csv(I.TS / 'benchmark/out/bench_daily.csv', parse_dates=['date']).set_index('date')
out = {}
mine = {'rf': pd.Series(rf, index=cal).iloc[t0 + 1:], 'B0050': I.b0050(D, rf, t0)[0]}
for s in (10, 15, 20):
    r, x = I.bvol(D, rf, s / 100, t0); mine[f'BVOL{s}'] = r; mine[f'x_BVOL{s}'] = x.iloc[1:]
mine['vol_est_L63'] = pd.Series(I.sigma_hat(D['e'], cal), index=cal).iloc[t0 + 1:]
for k, v in mine.items():
    a = v.reindex(ref.index); dif = (a - ref[k]).abs()
    out[k] = dict(n=int(len(ref)), same_index=bool(v.index.equals(ref.index)), max_abs_diff=float(dif.max()))
def cagr(r, base):
    n = (1 + r).prod(); y = (r.index[-1] - base).days / 365.25; return n ** (1 / y) - 1
base = cal[t0]
for k in ('B0050', 'BVOL10', 'BVOL15', 'BVOL20'):
    r = mine[k]; ex = r - mine['rf']
    out[k].update(cagr=cagr(r, base), vol=r.std() * math.sqrt(252), sharpe=ex.mean() / ex.std() * math.sqrt(252),
                  mdd=float(((1 + r).cumprod() / (1 + r).cumprod().cummax() - 1).min()))
# 現金利率缺月：最後牌告月與之後
out['rate_last_month'] = max(D['rate'])
out['halt_days_after_base'] = [str(d.date()) for d, t in zip(cal[t0:], D['traded'][t0:]) if not t]
json.dump(out, open(sys.argv[1], 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
