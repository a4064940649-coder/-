#!/usr/bin/env python3
"""REP-S156 步驟 7（接手複核員補做）：資料缺口對「IC 前後沒變」「五分位差 2019 後較大」方向的極端界。
缺口＝股池內、後來下市、沒有 Z 的公司（2011 起主要因營收檔缺）。把它們的 Z 設成「全部最低」或「全部最高」放回當月，重算 IC 與 F1，
看 LATE − PRE 的方向與 Welch t 是否翻轉。只是界，不是估計。→ r7_gap_bounds.json"""
import json, math
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
src = (HERE / 'r1_main.py').read_text().split('def tstat(x):')[0]; exec(compile(src, 'r1_head', 'exec'))
def tstat(x):
    x = np.asarray(x, float); return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x))))
def welch(a, b):
    a = np.asarray(a, float); b = np.asarray(b, float); return float((a.mean() - b.mean()) / math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)))
sp = lambda a, b: float(np.corrcoef(pd.Series(a).rank().to_numpy(), pd.Series(b).rank().to_numpy())[0, 1])
ms = [m for m in MONTHS if m >= pd.Period('2006-01')]; ks = [sigday(m) for m in ms]; rows = []
for a_, m in enumerate(ms[:-1]):
    k, k2 = ks[a_], ks[a_ + 1]
    if k < 61 or k2 >= T: continue
    zrow = Z_B2.loc[m].to_numpy(float).copy(); h = hidden(m, k)
    if h: zrow[h] = np.nan
    okA = U[k] & np.isfinite(zrow)
    if okA.sum() < 50: continue
    r = np.prod(1 + R[k + 1:k2 + 1], axis=0) - 1
    miss = U[k] & ~np.isfinite(zrow) & ~ALIVE
    d = dict(sig=IDX[k], n_miss=int(miss.sum()), IC=sp(zrow[okA], r[okA]))
    for nm, fill in (('lo', -1e9), ('hi', 1e9)):
        z2 = zrow.copy(); z2[miss] = fill; ok = okA | miss; zz, rr = z2[ok], r[ok]
        q2, q8 = np.quantile(zz, 0.2), np.quantile(zz, 0.8)
        d[f'IC_{nm}'] = sp(zz, rr); d[f'F1_{nm}'] = float(rr[zz >= q8].mean() - rr[zz <= q2].mean())
    rows.append(d)
df = pd.DataFrame(rows); pre = df[df.sig < '2019-01-01']; late = df[df.sig >= '2019-01-01']
O = {c: dict(PRE=float(pre[c].mean()), LATE=float(late[c].mean()), welch_t=welch(late[c], pre[c])) for c in ('IC', 'IC_lo', 'IC_hi', 'F1_lo', 'F1_hi')}
O['n_miss_mean'] = dict(PRE=float(pre.n_miss.mean()), LATE=float(late.n_miss.mean()), X2=float(df[(df.sig >= '2013-01-01') & (df.sig < '2019-01-01')].n_miss.mean()))
json.dump(O, open(HERE / 'r7_gap_bounds.json', 'w'), ensure_ascii=False, indent=1); print(json.dumps(O, ensure_ascii=False, indent=1))
