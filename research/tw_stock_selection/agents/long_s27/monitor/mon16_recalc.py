#!/usr/bin/env python3
"""MON-16 獨立重算 LONG-S27（不 import run_long_s27.py、longlib）。python3 -I -B mon16_recalc.py
只讀 long_base_v3 基底、long_s38/nav_paths_v3.csv.gz、long_s27/results.json；只寫 monitor/mon16_out.json。"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent; S = H.parent; AG = S.parent
R = json.loads((S / 'results.json').read_text(encoding='utf-8'))
rd = lambda f: pd.read_csv(f, parse_dates=['date']).set_index('date')
b3 = rd(AG / 'long_base_v3/base_daily_v3.csv.gz'); b2 = rd(AG / 'long_base_v3/base_daily_v2.csv.gz'); bx = rd(AG / 'long_base_v3/base_daily_v3_x2.csv.gz')
PP = rd(AG / 'long_s38/nav_paths_v3.csv.gz')
pref = '衛星70｜0050占100|'
cols = [c for c in PP.columns if c.startswith(pref)]
PP = PP[cols].astype(float); PP.columns = [c[len(pref):] for c in cols]; PATHS = list(PP.columns)
assert len(PATHS) == 20 and (PP.index == b3.index).all()
DF = PP.copy(); DF['STD'] = b3['navC']; DF['v2'] = b2['navC']; DF['x2'] = bx['navC']; DF['E'] = b3['e50C']
out = {'n_days': len(DF), 'k2_maxrel': float((PP['100萬|+0'] / DF['STD'] - 1).abs().max())}
ME = DF.groupby(DF.index.to_period('M')).tail(1); MP = ME.index.to_period('M')
PER = {'FULL': (None, '2008-01', '2026-10'), 'P1507': ('2015-06', '2015-07', '2026-10'), 'P1602': ('2016-01', '2016-02', '2026-10'),
       'P19': ('2018-12', '2019-01', '2026-10'), 'P0815': (None, '2008-01', '2015-06')}
PI = dict(FULL=0, P1507=1, P1602=2, P19=3, P0815=4); BL = {'B6_12': (6, 12), 'B12': (12, 12), 'B24': (24, 24)}; BI = dict(B6_12=0, B12=1, B24=2)

def mon(p):
    base, a, b = PER[p]
    first = DF.iloc[[0]] if base is None else ME[MP == pd.Period(base, 'M')]
    return pd.concat([first, ME[(MP >= pd.Period(a, 'M')) & (MP <= pd.Period(b, 'M'))]])

def q(x, ps=(5, 10, 25, 50, 75, 90, 95)):
    return {f'p{k}': float(np.percentile(x, k)) for k in ps}

def maxdd(N):  # rows
    return (N / np.maximum.accumulate(N, axis=-1) - 1).min(axis=-1)

# ---------------- 滾動窗（日／月）
def rolling(v, e, h, k):
    n = len(v) - h
    cs = v[h:] / v[:n] - 1; cb = e[h:] / e[:n] - 1
    md = np.array([maxdd(v[i:i + h + 1]) for i in range(n)])
    a = (1 + cs) ** (k / h) - 1; ab = (1 + cb) ** (k / h) - 1
    return dict(n=n, eff=(len(v) - 1) / h, ann=q(a), ann_min=float(a.min()), ann_max=float(a.max()), exc=q(a - ab), exc_min=float((a - ab).min()),
                p_loss=float((cs < 0).mean()), p_0050_loss=float((cb < 0).mean()), p_lose=float((cs < cb).mean()), dd=q(md), dd_min=float(md.min()))

RD, RM = {}, {}
for p in PER:
    m = mon(p); D = DF.loc[m.index[0]:m.index[-1]]
    RD[p] = {}; RM[p] = {}
    for h in (245, 735, 1225):
        RD[p][h] = rolling(D['STD'].to_numpy(float), D['E'].to_numpy(float), h, 245)
    for h in (12, 36, 60):
        RM[p][h] = rolling(m['STD'].to_numpy(float), m['E'].to_numpy(float), h, 12)
    sd = D['STD'].to_numpy(float); sm = m['STD'].to_numpy(float)
    RD[p]['mdd_daily'] = float(maxdd(sd)); RD[p]['mdd_me'] = float(maxdd(sm))
    RD[p]['cagr245'] = float((sd[-1] / sd[0]) ** (245 / (len(sd) - 1)) - 1)
    RD[p]['e_cagr245'] = float((D['E'].iloc[-1] / D['E'].iloc[0]) ** (245 / (len(sd) - 1)) - 1)
# pool20 全期日窗
D = DF; pool = {}
for h in (245, 735, 1225):
    A, L, M = [], [], []
    e = D['E'].to_numpy(float); n = len(e) - h; cb = e[h:] / e[:n] - 1
    for c in PATHS:
        v = D[c].to_numpy(float); cs = v[h:] / v[:n] - 1
        A.append((1 + cs) ** (245 / h) - 1); L.append(cs < cb)
    A = np.concatenate(A); pool[h] = dict(ann=q(A, (5, 50, 95)), p_lose=float(np.concatenate(L).mean()))
# 2008-2015 / 2015 後起點年化中位數（雙峰）
v = DF['STD'].to_numpy(float); idx = DF.index
bim = {}
for h in (735, 1225):
    n = len(v) - h; a = (v[h:] / v[:n]) ** (245 / h) - 1; st = idx[:n]
    bim[h] = dict(pre2015_07=q(a[st < '2015-07-01'], (5, 50, 95)), post=q(a[st >= '2015-07-01'], (5, 50, 95)),
                  lose_pre=float(((v[h:] / v[:n]) < (DF['E'].to_numpy()[h:] / DF['E'].to_numpy()[:n]))[st < '2015-07-01'].mean()),
                  lose_post=float(((v[h:] / v[:n]) < (DF['E'].to_numpy()[h:] / DF['E'].to_numpy()[:n]))[st >= '2015-07-01'].mean()),
                  frac_pre=float((st < '2015-07-01').mean()))
out['bimodal'] = bim

# ---------------- bootstrap（自己寫；種子照 PREREG）
def bidx(T, nsim, rng, b0, b1):
    I = np.empty((nsim, 60), dtype=np.int64)
    for i in range(nsim):
        p = 0
        while p < 60:
            bl = int(rng.integers(b0, b1 + 1)); s0 = int(rng.integers(0, T)); k = min(bl, 60 - p)
            I[i, p:p + k] = (s0 + np.arange(k)) % T; p += k
    return I

def boot(m, cs_, b0, b1, seed, shift=0.0):
    X = m[cs_].to_numpy(float); RS = (X[1:] / X[:-1] - 1).T; e = m['E'].to_numpy(float); RB = e[1:] / e[:-1] - 1; T = len(RB)
    rng = np.random.default_rng(seed)
    pi = rng.integers(0, RS.shape[0], 10000) if RS.shape[0] > 1 else np.zeros(10000, dtype=np.int64)
    I = bidx(T, 10000, rng, b0, b1)
    dbar = (RS - RB).mean(axis=1)
    rs = RS[pi[:, None], I] - shift * dbar[pi][:, None]; rb = RB[I]
    o = {}
    for h in (12, 36, 60):
        NS = np.hstack([np.ones((10000, 1)), np.cumprod(1 + rs[:, :h], 1)]); NB = np.hstack([np.ones((10000, 1)), np.cumprod(1 + rb[:, :h], 1)])
        c, cb = NS[:, -1] - 1, NB[:, -1] - 1; a = (1 + c) ** (12 / h) - 1; ab = (1 + cb) ** (12 / h) - 1
        o[h] = dict(ann=q(a), e_ann=q(ab, (5, 50, 95)), exc=q(a - ab, (5, 50, 95)), p_loss=float((c < 0).mean()), p_0050_loss=float((cb < 0).mean()),
                    p_lose=float((c < cb).mean()), dd=q(maxdd(NS), (5, 10, 25, 50)), dd_e=q(maxdd(NB), (5,)), cum=q(c, (5, 25, 50, 75, 95)))
    return o

B = {}; BALT = {}
for p in PER:
    m = mon(p); B[p] = {}
    for bk, (b0, b1) in BL.items():
        B[p][bk] = {'EFF': boot(m, PATHS, b0, b1, 20261206 + 100 * PI[p] + BI[bk])}
        if p == 'FULL' and bk == 'B6_12':
            B[p][bk]['HALF'] = boot(m, PATHS, b0, b1, 20261206, 0.5); B[p][bk]['ZERO'] = boot(m, PATHS, b0, b1, 20261206, 1.0)
    BALT[p] = {s: boot(m, PATHS, 6, 12, s) for s in (777, 31337)}
mF = mon('FULL'); SENS = {}
for i, c in enumerate(['STD', 'v2', 'x2']):
    SENS[c] = {'s900': boot(mF, [c], 6, 12, 20261206 + 900 + i), 'sFULL': boot(mF, [c], 6, 12, 20261206)}

# ---------------- 七段空頭
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'), '2018': ('2018-01-01', '2018-12-31'),
         '2020H1': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'), '2024': ('2024-07-01', '2025-04-30')}
def bears(s):
    pos = {d: i for i, d in enumerate(s.index)}; o = {}
    for k, (a, b) in BEARS.items():
        w = s.loc[a:b]; dd = w / w.cummax() - 1; tr = dd.idxmin(); pk = w.loc[:tr].idxmax()
        aft = s.loc[tr:]; rc = aft[aft >= w[pk]]; r = rc.index[0] if len(rc) else None
        o[k] = dict(pk=str(pk.date()), tr=str(tr.date()), mdd=float(w[tr] / w[pk] - 1), seg=float(w.iloc[-1] / w.iloc[0] - 1), p2t=pos[tr] - pos[pk],
                    rec=str(r.date()) if r is not None else None, t2r=(pos[r] - pos[tr]) if r is not None else None,
                    p2r=(pos[r] - pos[pk]) if r is not None else None, cal=(r - pk).days if r is not None else None)
    return o
BE = {c: bears(DF[c]) for c in ['STD', 'E', 'v2', 'x2']}
BP = {c: bears(DF[c]) for c in PATHS}
B20 = {k: dict(mdd_med=float(np.median([BP[c][k]['mdd'] for c in PATHS])), mdd_worst=min(BP[c][k]['mdd'] for c in PATHS),
               t2r_med=float(np.median([BP[c][k]['t2r'] for c in PATHS])), t2r_max=max(BP[c][k]['t2r'] for c in PATHS)) for k in BEARS}
# 2008 起單看 0050 輔助：歷史前高口徑
out.update(RD={p: {str(k): v for k, v in d.items()} for p, d in RD.items()}, RM={p: {str(k): v for k, v in d.items()} for p, d in RM.items()},
           pool20=pool, B={p: {bk: {sc: {str(h): v for h, v in d.items()} for sc, d in x.items()} for bk, x in y.items()} for p, y in B.items()},
           BALT={p: {str(s): {str(h): v for h, v in d.items()} for s, d in y.items()} for p, y in BALT.items()},
           SENS={c: {s: {str(h): v for h, v in d.items()} for s, d in y.items()} for c, y in SENS.items()}, BEARS=BE, BEARS20=B20)
(H / 'mon16_out.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
print('ok')
