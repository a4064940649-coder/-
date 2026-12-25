#!/usr/bin/env python3
"""帳尾序 443（N 6,818、N_upper 15,419）的三個 DSR，獨立複核自寫母體版（偏度、峰度除以 T；規格 2.2 mtlib.moments 的口徑）。
口徑同結案列：策略自身對數報酬、V 年化 0.25 ÷245、歐拉常數完整值（並列口徑，不是規格 2.3 的主值）。
序列：切窗版保留窗現行格＝agents/r2008_redo/HOLDOUT_NAVS.csv.gz 的 A1-B1-C3-D1|200萬|+0（2018-12-28～2026-10-22，不跑引擎）；
      全期版 G14、G01＝引擎重跑主跑（200 萬、位移 0；2008-01-02～2026-10-22），並核年化 Sharpe 與 FULL_RESULTS 相同。
用法：python3 -I -B dsr_seq443.py <out.json>"""
import sys, json, math, gc
from pathlib import Path
import numpy as np, pandas as pd
from statistics import NormalDist

ROOT = Path(__file__).resolve().parents[3]
ND = NormalDist(); EG = 0.5772156649015329; V = 0.25 / 245
NS = {'seq443': (6818, 15419), 'seq434': (6583, 12911)}


def dsr(r, N):
    r = np.asarray(r, float); T = len(r); sr = r.mean() / r.std(ddof=1)
    z = (r - r.mean()) / r.std(ddof=0); g3 = float((z ** 3).mean()); g4 = float((z ** 4).mean())
    sr0 = math.sqrt(V) * ((1 - EG) * ND.inv_cdf(1 - 1 / N) + EG * ND.inv_cdf(1 - 1 / (N * math.e)))
    return ND.cdf((sr - sr0) * math.sqrt(T - 1) / math.sqrt(1 - g3 * sr + (g4 - 1) / 4 * sr * sr))


def report(r):
    o = {'n': int(len(r)), 'sharpe245': float(np.mean(r) / np.std(r, ddof=1) * math.sqrt(245))}
    for k, (n, nu) in NS.items():
        o[f'{k}_N'] = dsr(r, n); o[f'{k}_Nupper'] = dsr(r, nu)
    return o


out = {}
H = pd.read_csv(ROOT / 'agents/r2008_redo/HOLDOUT_NAVS.csv.gz', index_col=0, parse_dates=True)
h = H['A1-B1-C3-D1|200萬|+0'].loc['2018-12-28':'2026-10-22']
out['holdout_current'] = report(np.log(h / h.shift(1)).dropna().to_numpy())
sys.path.insert(0, str(ROOT / 'agents' / 'r2008_redo')); import r2008lib as R   # noqa: E402
START, END = pd.Timestamp('2008-01-02'), pd.Timestamp('2026-10-22')
R.set_div('U1'); T = R.engine(); P0, U0 = T.panel()
P, U = (R.truncate(P0, U0, str(END.date())) if P0.IDX[-1] > END else (P0, U0))
Z, _F = R.scores(P0, 'B2'); del _F
FR = json.load(open(ROOT / 'agents/r2008_full/FULL_RESULTS.json'))
for g, cell in (('G14', 'A2-B1-C3-D2'), ('G01', 'A1-B1-C3-D1')):
    nav = R.run_cell(T, P, U, Z, cell, 2e6, 0).nav.loc[START:END]
    o = report(np.log(nav / nav.shift(1)).dropna().to_numpy())
    o['sharpe_matches_FULL_RESULTS'] = abs(o['sharpe245'] - FR['DSR']['cells'][cell]['sharpe']) < 1e-12
    out[f'full_{g}'] = o; gc.collect()
json.dump(out, open(sys.argv[1], 'w'), indent=1)
print(json.dumps(out, indent=1))
