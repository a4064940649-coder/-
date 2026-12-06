#!/usr/bin/env python3
"""MON-25：K2 凍結格 K2|v20M|slope5|short_small 主路徑（起跑位移 0）獨立重算（不 import 研究員程式與 s104lib／s104cells）。
市值：2013-01-01 前 foreign_holding 上市 issued_shares 月底快照、之後 shares_full，都 ffill 後落後 63 日（MC[t]＝股數[t−63]×收盤[t−63]×G[t]/G[t−63]，缺值退回當期）。
指標：還原收盤 G（股池外且無開盤者設 NaN）、布林 20,2（母體標準差）、20MA 5 日斜率；20 日均成交值 ≥ 2,000 萬；小型＝市值 < 當日股池中位數。
帳戶：自寫多／空通用帳戶（同 PREREG 第三節規則）。python3 -I -B m5_k2.py > m5_out.txt"""
import sys, glob, math
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent
AG = H.parent.parent; RAW = AG.parent / 'raw'
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                       # noqa: E402
P, U = T.panel(); T._set_version('v3')
IDX = P.IDX; TA = int(P.t0); TE = P.T - 1
O, CF, R, REF, LU, LD = P.O, P.CF, P.R, P.REF, P.LIMUP, P.LIMDN
FEE, TAX, XS, SBL = 0.001425 * 0.28, 0.003, 0.003, 0.0008


def tick(p):
    return 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1.0 if p < 1000 else 5.0


# 市值
fs = [f for f in sorted(glob.glob(str(RAW / 'ext_ownership/upstream_tsd/data/meta/foreign_holding/foreign_holding_20*.csv.gz'))) if 2006 <= int(Path(f).name[16:20]) <= 2013]
fh = pd.concat([pd.read_csv(f, usecols=['date', 'market', 'stock_id', 'issued_shares'], dtype={'stock_id': str}) for f in fs])
fh = fh[fh.market == 'twse']; fh['date'] = pd.to_datetime(fh['date'])
W = fh.pivot_table(index='date', columns='stock_id', values='issued_shares', aggfunc='last')
cols = list(P.COLS)
FHs = W.reindex(W.index.union(IDX)).ffill().reindex(IDX).reindex(columns=cols).to_numpy(float)
sf = pd.read_parquet(AG / 'o_lc_sector_rotation_pit/data/shares_full.parquet')
SFs = sf.reindex(sf.index.union(IDX)).ffill().reindex(IDX).reindex(columns=cols).to_numpy(float)
cut = int(np.searchsorted(IDX.values, np.datetime64('2013-01-01')))
SH = SFs.copy(); SH[:cut] = FHs[:cut]
del FHs, SFs
now = SH * CF
MC = np.full_like(now, np.nan)
with np.errstate(invalid='ignore', divide='ignore'):
    MC[63:] = now[:-63] * (P.G[63:] / P.G[:-63])
MC = np.where(np.isfinite(MC), MC, now)
cov = (np.isfinite(MC) & U).sum(1) / np.maximum(U.sum(1), 1)
print('股池內有市值比例 2008～2012 最小', float(cov[TA:cut].min()), '2013 起最小（年平均）',
      min(float(cov[(IDX.year == y)].mean()) for y in range(2013, 2027)), '切換日', IDX[cut].date())
# 指標
G = pd.DataFrame(np.where(U | np.isfinite(O), P.G, np.nan))
mid = G.rolling(20, min_periods=20).mean().to_numpy(); sd = G.rolling(20, min_periods=20).std(ddof=0).to_numpy(); Gv = G.to_numpy()
up, lo = mid + 2 * sd, mid - 2 * sd
sl = np.full_like(mid, np.nan); sl[5:] = mid[5:] - mid[:-5]
with np.errstate(invalid='ignore'):
    med = np.nanmedian(np.where(U & np.isfinite(MC), MC, np.nan), axis=1)
    small = U & np.isfinite(MC) & (MC < med[:, None])
    A = np.where(np.isfinite(P.AMT), P.AMT, 0.0)
    amt20 = pd.DataFrame(A).rolling(20, min_periods=20).mean().to_numpy()
    liq = amt20 >= 2e7
    cL = U & small & liq & (sl > 0) & (Gv > up)
    cS = U & small & liq & (sl < 0) & (Gv < lo)
    xL = ~((sl > 0) & (Gv >= mid)); xS = ~((sl < 0) & (Gv <= mid))


def acct(side, cand, ex, borrow=0.02):
    cash = 1.0; pos = {}; nav = np.full(P.T, np.nan); nav[TA] = 1.0; pend = []; n_tr = 0
    for t in range(TA + 1, TE + 1):
        for j in list(pos):
            p = pos[j]
            if not p['mark']:
                continue
            o = O[t, j]
            if not (o > 0):
                if t - p['last'] > 20:
                    val = p['v']; slp = XS
                else:
                    continue
            else:
                if side > 0 and o <= LD[t, j] + 1e-9:
                    continue
                if side < 0 and o >= LU[t, j] - 1e-9:
                    continue
                val = p['v'] * o / REF[t, j] if (np.isfinite(REF[t, j]) and REF[t, j] > 0) else p['v']
                slp = 0.5 * tick(o) / o + XS
            if side > 0:
                cash += val * (1 - FEE - TAX - slp)
            else:
                cash += p['n0'] - val * (1 + FEE + slp)
            n_tr += 1
            del pos[j]
        if pend:
            tgt = nav[t - 1] / 10
            for j in pend:
                if len(pos) >= 10:
                    break
                if j in pos:
                    continue
                o = O[t, j]
                if not (o > 0):
                    continue
                slp = 0.5 * tick(o) / o + XS
                if side > 0:
                    if o >= LU[t, j] - 1e-9 or cash < tgt * 0.5:
                        continue
                    n = min(tgt, cash); cash -= n
                    pos[j] = dict(n0=n, v=n / (1 + FEE + slp) * CF[t, j] / o, e=t, mark=False, last=t)
                else:
                    if o <= LD[t, j] + 1e-9:
                        continue
                    cash -= tgt * (FEE + TAX + SBL + slp)
                    pos[j] = dict(n0=tgt, v=tgt * CF[t, j] / o, e=t, mark=False, last=t)
            pend = []
        tot = cash
        for j, p in pos.items():
            if p['e'] < t:
                if np.isfinite(R[t, j]):
                    p['v'] *= 1 + R[t, j]
                if O[t, j] > 0:
                    p['last'] = t
            if side > 0:
                tot += p['v']
            else:
                b = p['v'] * borrow / 252; cash -= b; tot += p['n0'] - p['v'] - b
        nav[t] = tot
        if t == TE:
            break
        for j, p in pos.items():
            if not p['mark'] and ex[t, j]:
                p['mark'] = True
        idx = np.flatnonzero(cand[t])
        if len(idx):
            key = Gv[t, idx] / up[t, idx] if side > 0 else lo[t, idx] / Gv[t, idx]
            pend = [int(j) for j in idx[np.argsort(-key, kind='stable')] if int(j) not in pos]
    return nav, n_tr


nL, ntL = acct(+1, cL, xL); nS, ntS = acct(-1, cS, xS)
s = lambda x: pd.Series(x[TA:TE + 1], index=IDX[TA:TE + 1])
sL, sS = s(nL), s(nS)
rL, rS = sL.pct_change().fillna(0), sS.pct_change().fillna(0)
dual = (1 + 0.5 * rL + 0.5 * rS).cumprod()
nm = pd.read_csv(H.parent / 'nav_main.csv.gz', index_col=0, parse_dates=True)
b3 = nm['base_v3']
combo = (1 + 0.7 * b3.pct_change().fillna(0) + 0.3 * dual.pct_change().fillna(0)).cumprod() * b3.iloc[0]
for nmn, x in (('K2_long', sL), ('K2_short', sS), ('K2_dual', dual)):
    print(nmn, '與研究員 nav_main 最大絕對差', float(np.nanmax(np.abs(x.round(6).to_numpy() - nm[nmn].to_numpy()))))
print('K2_combo 最大相對差', float(np.nanmax(np.abs(combo.to_numpy() / nm['K2_combo'].to_numpy() - 1))))


def cg(x, a, b):
    w = (x.index >= pd.Period(a, 'M').start_time) & (x.index <= pd.Period(b, 'M').end_time)
    i0 = max(np.flatnonzero(w)[0] - 1, 0); i1 = np.flatnonzero(w)[-1]
    v = x.iloc[i0:i1 + 1].to_numpy()
    return (v[-1] / v[0]) ** (245 / (len(v) - 1)) - 1


for k, (a, b) in {'TR': ('2008-01', '2018-12'), 'VA': ('2019-01', '2026-10'), 'FULL': ('2008-01', '2026-10')}.items():
    print(k, '多', round(cg(sL, a, b) * 100, 2), '空', round(cg(sS, a, b) * 100, 2), '雙向', round(cg(dual, a, b) * 100, 2))
print('交易筆數（不含期末未平）多', ntL, '空', ntS)
