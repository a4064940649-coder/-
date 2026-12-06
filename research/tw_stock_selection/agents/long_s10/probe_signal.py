#!/usr/bin/env python3
"""LONG-S10 探查（寫 PREREG 前）：只看面板結構與訊號層，不跑任何帳戶模擬、不算任何報酬。python3 -I -B probe_signal.py
印出：面板屬性、成本字典、F_MA20 是否存在、停牌日與除權息日 G／R／F_MA60／F_MA20 的行為（抽事件）、A2 拆法不符格數。"""
import sys, time, resource
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'long_tool'))
import longtool as T
from longtool import s10lib, cslib, COSTS
stlib = s10lib.stlib
t0 = time.time()
P, U = T.panel()
print('panel', P.T, P.N, str(P.IDX[0].date()), str(P.IDX[P.t0].date()), str(P.IDX[-1].date()), 'load_s', round(time.time() - t0, 1))
print('attrs', sorted(a for a in vars(P) if not a.startswith('_')))
print('has F_MA20', hasattr(P, 'F_MA20'))
print('COSTS keys', list(COSTS)); print('strict', COSTS['strict']); print('strict_x2', COSTS['strict_x2'])
t0b = P.t0
G, R, MK = P.G, P.R, P.MK
MA60 = stlib.rmean(G, 60)
f60_alt = (G > MA60)
print('F_MA60 == (G>rmean60) from t0:', int((P.F_MA60[t0b:] != f60_alt[t0b:]).sum()))
# 交易中的股票（MK==1）G 缺值的格數
live = (MK[t0b:] == 1)
print('MK==1 & G NaN cells from t0:', int((live & ~np.isfinite(G[t0b:])).sum()), ' MK==1 & MA60 NaN:', int((live & ~np.isfinite(MA60[t0b:])).sum()))
# 無開盤價（停牌或無成交）但 MK==1 的格
noopen = live & ~(np.isfinite(P.O[t0b:]) & (P.O[t0b:] > 0))
print('MK==1 & no open cells from t0:', int(noopen.sum()))
print('on those: G finite share', float(np.isfinite(G[t0b:][noopen]).mean()) if noopen.sum() else None,
      ' R==0 share', float((R[t0b:][noopen] == 0).mean()) if noopen.sum() else None,
      ' R NaN share', float(np.isnan(R[t0b:][noopen]).mean()) if noopen.sum() else None)
# G 在無開盤日是否等於前一日（沿用）
tt, jj = np.nonzero(noopen); tt = tt + t0b
same = np.isclose(G[tt, jj], G[tt - 1, jj], rtol=0, atol=0, equal_nan=True)
print('no-open days with G == G[t-1]:', float(same.mean()) if len(tt) else None, 'n', len(tt))
for a in ('XF', 'XFLAG', 'EXR', 'DIV', 'CF'):
    print('has', a, hasattr(P, a))

# ---- 第二部分：停牌日（MK==1、無開盤）上 F_MA60／F_MA20 由 True 翻 False 的格數（＝停牌日可能產生的假出場）
F60, F20 = P.F_MA60, P.F_MA20
nt = np.zeros_like(MK, dtype=bool); nt[t0b:] = noopen
flip60 = nt & ~F60 & np.vstack([np.zeros((1, P.N), bool), F60[:-1]])
flip20 = nt & ~F20 & np.vstack([np.zeros((1, P.N), bool), F20[:-1]])
print('no-open days where F_MA60 flips True->False:', int(flip60.sum()), ' F_MA20:', int(flip20.sum()))
# 連續停牌期間（停牌第 2 天起）F_MA60 為 False 的格（續在季線下不算新訊號，只看翻轉）
print('exright_info type', type(P.exright_info).__name__, (list(P.exright_info)[:5] if hasattr(P.exright_info, '__iter__') else P.exright_info))
# 除權息：原始收盤 C 相對前一日 CF 跌 > 5% 但 R 與 G 變化 > -1%（＝除權息日已還原）的格
Cr = P.C
with np.errstate(invalid='ignore', divide='ignore'):
    rawchg = Cr[1:] / P.CF[:-1] - 1
    gchg = G[1:] / G[:-1] - 1
ex = np.zeros_like(MK, dtype=bool); ex[1:] = (rawchg < -0.05) & (gchg > -0.01) & np.isfinite(rawchg)
ex[:t0b] = False
print('cells raw close drop >5% but G change > -1% (likely ex-right days) from t0:', int(ex.sum()))
flipx = ex & ~F60 & np.vstack([np.zeros((1, P.N), bool), F60[:-1]])
print('  of which F_MA60 flips True->False on that day:', int(flipx.sum()))
def show(code, d0, n=3):
    j = P.ci[code]; t = int(np.searchsorted(P.IDX.values, np.datetime64(d0)))
    for u in range(t - n, t + n + 1):
        print('   ', code, str(P.IDX[u].date()), 'O', P.O[u, j], 'C', Cr[u, j], 'CF', round(float(P.CF[u, j]), 4), 'R', round(float(R[u, j]), 5), 'G', round(float(G[u, j]), 5),
              'MA60', round(float(MA60[u, j]), 5), 'F60', bool(F60[u, j]), 'F20', bool(F20[u, j]), 'MK', int(MK[u, j]))
# 抽事件：除權息（2014 年前一個、2014 年後一個）、停牌一個
exi = np.argwhere(ex)
pre = [x for x in exi if P.IDX[x[0]] < pd.Timestamp('2014-01-01')]
post = [x for x in exi if P.IDX[x[0]] >= pd.Timestamp('2016-01-01')]
rng = np.random.default_rng(10)
for lab, L_ in (('ex pre2014', pre), ('ex post2016', post)):
    x = L_[int(rng.integers(len(L_)))]
    print(lab); show(str(P.COLS[x[1]]), str(P.IDX[x[0]].date()))
# 停牌：連續 ≥ 5 天無開盤的段，挑一段
runs = []
for j in range(P.N):
    col = nt[:, j]
    if col.sum() < 5: continue
    d = np.diff(np.r_[0, col.astype(int), 0]); st_, en_ = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
    for a, b in zip(st_, en_):
        if b - a >= 5: runs.append((j, a, b))
print('suspension runs >=5 days:', len(runs))
j, a, b = runs[int(rng.integers(len(runs)))]
print('suspension'); show(str(P.COLS[j]), str(P.IDX[a].date()), n=2); print('   ... resume'); show(str(P.COLS[j]), str(P.IDX[b].date()), n=2)
# A2：MA60 拆法對 L_MA 前 20 名（位移 0～3）
RT = T.surge_rt('B2')
for s in range(4):
    sg = s10lib.make_signal_s10(P, U, RT, shift=s)
    print('shift', s, 'A2_mismatch', sg['A2_mismatch'], 'n_sig', len(sg['info']), 'first', sg['info'][0]['sig_date'], 'RQ months', len(sg['RQ']))
    del sg
print('maxrss_mb', round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024))
