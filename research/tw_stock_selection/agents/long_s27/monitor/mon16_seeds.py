#!/usr/bin/env python3
"""MON-16：FULL×B6_12×EFF 用 30 個自選種子重抽，估抽樣誤差（SD），並算最長水下期。python3 -I -B mon16_seeds.py"""
import json
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent; AG = H.parent.parent
rd = lambda f: pd.read_csv(f, parse_dates=['date']).set_index('date')
b3 = rd(AG / 'long_base_v3/base_daily_v3.csv.gz'); PP = rd(AG / 'long_s38/nav_paths_v3.csv.gz')
cols = [c for c in PP.columns if c.startswith('衛星70｜0050占100|')]; PP = PP[cols].astype(float)
DF = PP.copy(); DF['E'] = b3['e50C']
ME = pd.concat([DF.iloc[[0]], DF.groupby(DF.index.to_period('M')).tail(1)])
X = ME[cols].to_numpy(float); RS = (X[1:] / X[:-1] - 1).T; e = ME['E'].to_numpy(float); RB = e[1:] / e[:-1] - 1; T = len(RB)
assert T == 226
def run(seed):
    rng = np.random.default_rng(seed); pi = rng.integers(0, 20, 10000); I = np.empty((10000, 60), dtype=np.int64)
    for i in range(10000):
        p = 0
        while p < 60:
            bl = int(rng.integers(6, 13)); s0 = int(rng.integers(0, T)); k = min(bl, 60 - p); I[i, p:p + k] = (s0 + np.arange(k)) % T; p += k
    rs = RS[pi[:, None], I]; rb = RB[I]; o = {}
    for h in (12, 36, 60):
        NS = np.hstack([np.ones((10000, 1)), np.cumprod(1 + rs[:, :h], 1)]); NB = np.cumprod(1 + rb[:, :h], 1)
        c = NS[:, -1] - 1; cb = NB[:, -1] - 1; a = (1 + c) ** (12 / h) - 1
        dd = (NS / np.maximum.accumulate(NS, 1) - 1).min(1)
        o[h] = [np.percentile(a, k) for k in (5, 25, 50, 75, 95)] + [(c < 0).mean(), (c < cb).mean(), np.percentile(dd, 50), np.percentile(dd, 5)]
    return o
S = [run(1000 + s) for s in range(30)]
names = ['P5', 'P25', 'P50', 'P75', 'P95', 'p_loss', 'p_lose0050', 'dd_P50', 'dd_P5']
res = {}
for h in (12, 36, 60):
    A = np.array([s[h] for s in S]) * 100
    res[h] = {n: dict(mean=round(float(A[:, j].mean()), 2), sd=round(float(A[:, j].std(ddof=1)), 2), lo=round(float(A[:, j].min()), 2), hi=round(float(A[:, j].max()), 2)) for j, n in enumerate(names)}
    print(h, json.dumps(res[h], ensure_ascii=False))
# 最長水下期（全序列，日收盤）
def underwater(s):
    v = s.to_numpy(float); idx = s.index; best = []
    pk = 0; i = 1
    while i < len(v):
        if v[i] >= v[pk]: pk = i; i += 1; continue
        j = i
        while j < len(v) and v[j] < v[pk]: j += 1
        tr = pk + int(np.argmin(v[pk:j]))
        best.append(dict(peak=str(idx[pk].date()), trough=str(idx[tr].date()), rec=str(idx[j].date()) if j < len(v) else None,
                         dd=round(float(v[tr] / v[pk] - 1) * 100, 1), p2r=(j - pk) if j < len(v) else None, t2r=(j - tr) if j < len(v) else None))
        pk = j if j < len(v) else pk; i = j + 1
    return sorted([b for b in best if b['p2r']], key=lambda b: -b['p2r'])[:3], sorted([b for b in best if b['t2r']], key=lambda b: -b['t2r'])[:3]
uw = {'STD': underwater(b3['navC']), '0050': underwater(b3['e50C'])}
print(json.dumps(uw, ensure_ascii=False))
(H / 'mon16_seeds.json').write_text(json.dumps(dict(seed_sd=res, underwater=uw), ensure_ascii=False, indent=1), encoding='utf-8')
