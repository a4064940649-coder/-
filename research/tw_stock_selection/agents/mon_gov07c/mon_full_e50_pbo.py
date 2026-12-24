#!/usr/bin/env python3
"""MON：全期版 0050 兩種建法與 PBO 捨去端（D-400 之後；只讀已提交序列與基準程式，不跑引擎）。輸出印在畫面。"""
import sys, math, json
from itertools import combinations
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent; AG = H.parent; FD = AG / 'r2008_full'
sys.path.insert(0, str(FD)); import fulllib as F
R = F.R; B = R.benchlib(); S0, S1 = pd.Timestamp('2008-01-02'), pd.Timestamp('2026-10-22')
dd = pd.read_csv(FD / 'series' / 'full_U1_d.csv.gz', index_col=0, parse_dates=True); ix = pd.DatetimeIndex([S0]).append(dd.index)
D = B._truncate_data(B.Data(start=S0), S1); C = pd.Series(np.asarray(D.C, float), index=pd.DatetimeIndex(D.IDX)).loc[S0:S1].reindex(ix).ffill()
b = B.b_0050(D, cost_mult=0)['nav']; b = b.reindex(b.index.union(ix)).ffill().reindex(ix)
st = lambda n: dict(cagr245=float((n.iloc[-1] / n.iloc[0]) ** (245 / (len(n) - 1)) - 1), cagr_cal=float((n.iloc[-1] / n.iloc[0]) ** (365.25 / (n.index[-1] - n.index[0]).days) - 1), mdd=float((n / n.cummax() - 1).min()), y2008=float(n[n.index.year == 2008].iloc[-1] / n.iloc[0] - 1))
print('直接用含息序列', st(C)); print('依基準規則建倉', st(b)); q = (C.pct_change() - b.pct_change()).abs(); print('日報酬不同的日子', [(str(k.date()), float(C.pct_change()[k]), float(b.pct_change()[k])) for k in q[q > 1e-9].index[:6]], int((q > 1e-9).sum()))
M0 = dd.to_numpy(float)


def pbo(M):
    n0 = len(M) // 16; bl = [M[i * n0:(i + 1) * n0] for i in range(16)]; s1 = np.array([x.sum(0) for x in bl]); s2 = np.array([(x * x).sum(0) for x in bl]); neg = t = 0
    for c in combinations(range(16), 8):
        o = [i for i in range(16) if i not in c]; pf = []
        for i in (list(c), o):
            n = n0 * 8; mu = s1[i].sum(0) / n; pf.append(mu / np.sqrt((s2[i].sum(0) - n * mu * mu) / (n - 1)))
        j = int(np.argmax(pf[0])); neg += (1 + (pf[1] < pf[1][j]).sum()) / 37 <= 0.5; t += 1
    return neg / t


k = len(M0) % 16; print('總日數', len(M0), '餘', k)
for a in range(k + 1):
    print('捨最早', a, '日、最後', k - a, '日：', round(pbo(M0[a:len(M0) - (k - a)]), 4), flush=True)
