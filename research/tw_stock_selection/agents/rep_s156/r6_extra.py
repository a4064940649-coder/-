#!/usr/bin/env python3
"""REP-S156 步驟 6（接手複核員補做）：前一位複核員沒算的幾項。只依 S156 SPEC／FINDINGS 文字；不讀 S156 程式。
重用 r1_main.py 的資料載入與分數段落（exec 到 'def tstat' 之前；r1 已複跑逐位相同）。
1. 引擎面板欄位 F_MA60、RET20 自己由收盤價／含息指數重算，對照（r1 直接用了這兩欄）。
2. (d) 覆蓋差的 L2 項：2006-02～2010-12，口徑 B 的 L2 − 口徑 A 的 L2（都對各自股池等權？依 S156 文字：L2 對股池等權）。
3. F5～F7 規模三層、T1～T3 時間剖面（只算 PRE／LATE 與差）。
→ r6_extra.json"""
import json, math, sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
src = (HERE / 'r1_main.py').read_text().split('def tstat(x):')[0]; exec(compile(src, 'r1_head', 'exec'))
def tstat(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]; return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x))))
def welch(a, b):
    a = np.asarray(a, float); b = np.asarray(b, float); a = a[np.isfinite(a)]; b = b[np.isfinite(b)]
    return float((a.mean() - b.mean()) / math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)))
O = {}
# 1. 欄位檢查：季線＝收盤 > 60 日收盤均線（以有值收盤計）；RET20＝含息指數 20 個交易日報酬
Cs = pd.DataFrame(C); ma = Cs.rolling(60, min_periods=60).mean().to_numpy()
my_ma = C > ma
my_r20 = G / np.vstack([np.full((20, N), np.nan), G[:-20]]) - 1
ms = [m for m in MONTHS if m >= pd.Period('2006-01')]
ks = [sigday(m) for m in ms]
chk = dict(ma_cells=0, ma_diff=0, r20_cells=0, r20_maxabs=0.0, r20_side_diff=0)
for m, k in zip(ms, ks):
    if k < 61 or k >= T: continue
    u = U[k]
    a = MA60ok[k][u].astype(bool); b = np.nan_to_num(my_ma[k][u]).astype(bool)
    chk['ma_cells'] += int(u.sum()); chk['ma_diff'] += int((a != b).sum())
    x, y = RET20[k][u], my_r20[k][u]; ok = np.isfinite(x) & np.isfinite(y)
    chk['r20_cells'] += int(ok.sum()); chk['r20_maxabs'] = max(chk['r20_maxabs'], float(np.max(np.abs(x[ok] - y[ok])) if ok.any() else 0))
    chk['r20_side_diff'] += int(((x[ok] > 0.10) != (y[ok] > 0.10)).sum())
O['field_check'] = chk
# 2～3
rows = []
for a_, m in enumerate(ms[:-1]):
    k, k2 = ks[a_], ks[a_ + 1]
    if k < 61 or k2 >= T: continue
    zrow = Z_B2.loc[m].to_numpy(float).copy(); h = hidden(m, k)
    if h: zrow[h] = np.nan
    okA = U[k] & np.isfinite(zrow)
    if okA.sum() < 50: continue
    r = np.prod(1 + R[k + 1:k2 + 1], axis=0) - 1
    d = dict(sig=IDX[k])
    for tag, ok in (('A', okA), ('B', okA & ALIVE)):
        okM = ok & MA60ok[k].astype(bool); zM = np.where(okM, zrow, -np.inf); L2 = [j for j in np.argsort(-zM, kind='stable')[:10] if okM[j]]
        d[f'L2x_{tag}'] = float(r[L2].mean() - r[ok].mean())
    zz = zrow[okA]
    q2, q8 = np.quantile(zz, 0.2), np.quantile(zz, 0.8); top = okA & (zrow >= q8); bot = okA & (zrow <= q2)
    for nm, rr in (('T1', np.prod(1 + R[k - 9:k + 1], axis=0) - 1), ('T2', np.prod(1 + R[k + 1:k + 6], axis=0) - 1), ('T3', np.prod(1 + R[k + 6:k2 + 1], axis=0) - 1)):
        d[nm] = float(rr[top].mean() - rr[bot].mean())
    v = V60[k][okA]; rk = pd.Series(v).rank(method='first').to_numpy(); n = len(v); idx = np.flatnonzero(okA)
    for nm, lo, hi in (('F7_small', 0, n / 3), ('F6_mid', n / 3, 2 * n / 3), ('F5_large', 2 * n / 3, n + 1)):
        sel = idx[(rk > lo) & (rk <= hi)]; z3 = zrow[sel]; r3 = r[sel]; a2, a8 = np.quantile(z3, 0.2), np.quantile(z3, 0.8)
        d[nm] = float(r3[z3 >= a8].mean() - r3[z3 <= a2].mean())
    rows.append(d)
df = pd.DataFrame(rows)
pre = df[df.sig < '2019-01-01']; late = df[df.sig >= '2019-01-01']; e = df[(df.sig >= '2006-02-01') & (df.sig <= '2010-12-31')]
dd = (e['L2x_B'] - e['L2x_A']).to_numpy()
O['d_cov_L2_2006_2010'] = dict(n=int(len(dd)), mean=float(dd.mean()), paired_t=tstat(dd), gap_G_L2A_LATE_minus_PRE=float(late['L2x_A'].mean() - pre['L2x_A'].mean()))
O['d_cov_L2_2006_2010']['share_of_gap'] = O['d_cov_L2_2006_2010']['mean'] / O['d_cov_L2_2006_2010']['gap_G_L2A_LATE_minus_PRE']
for c in ('L2x_A', 'T1', 'T2', 'T3', 'F5_large', 'F6_mid', 'F7_small'):
    O[c] = dict(PRE=float(pre[c].mean()), PRE_t=tstat(pre[c]), LATE=float(late[c].mean()), LATE_t=tstat(late[c]), welch_t=welch(late[c], pre[c]))
O['T1_share'] = dict(PRE=float(pre['T1'].mean() / (pre['T1'] + pre['T2'] + pre['T3']).mean()), LATE=float(late['T1'].mean() / (late['T1'] + late['T2'] + late['T3']).mean()))
json.dump(O, open(HERE / 'r6_extra.json', 'w'), ensure_ascii=False, indent=1); print(json.dumps(O, ensure_ascii=False, indent=1))
