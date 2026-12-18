#!/usr/bin/env python3
"""REP-S156 步驟 3：兩處小差異的原因診斷（IC 的小數第 4 位；2011-10 的 ≥30% 檔數差 1 檔）。
做法：同一批分數與股池，持有期報酬分別用 (a) 日報酬連乘（本複核）、(b) 含息累積指數相除（S156 FINDINGS 第二節寫的算法），
並比較秩相關在「同值平均名次」與「把報酬四捨五入到 1e-9 再排名」下的差別。→ diag.json"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.argv = ['x']; src = (HERE / 'r1_main.py').read_text().split('def tstat(x):')[0]
exec(compile(src, 'r1_head', 'exec'))
th = pd.read_csv(HERE.parent / 's156_revenue_momentum_eras' / 'monthly_B2.csv', parse_dates=['sig_date']).set_index('sig_date')
rk = lambda a: pd.Series(a).rank().to_numpy(); sp = lambda a, b: float(np.corrcoef(rk(a), rk(b))[0, 1])
ms = [m for m in MONTHS if m >= pd.Period('2006-01')]; rows = []; edge = []
for a, m in enumerate(ms[:-1]):
    k, k2 = sigday(m), sigday(ms[a + 1])
    if k2 >= T or IDX[k] not in th.index: continue
    zrow = Z_B2.loc[m].to_numpy(float).copy(); h = hidden(m, k); zrow[h] = np.nan if h else zrow[h]
    ok = U[k] & np.isfinite(zrow)
    r1 = np.prod(1 + R[k + 1:k2 + 1], axis=0) - 1; r2 = G[k2] / G[k] - 1
    bad = ok & ~np.isfinite(r2)
    rows.append(dict(sig=IDX[k], ic_prod=sp(zrow[ok], r1[ok]), ic_G=sp(zrow[ok & ~bad], r2[ok & ~bad]), ic_round=sp(zrow[ok], np.round(r1[ok], 9)), ic_them=th.loc[IDX[k], 'F2_A'], n_bad_G=int(bad.sum()),
                     maxdiff_r=float(np.nanmax(np.abs(r1[ok] - r2[ok]))), n_tied_r=int(ok.sum() - len(np.unique(np.round(r1[ok], 9)))),
                     ge30_prod=int((r1[ok] >= 0.30).sum()), ge30_G=int((r2[ok] >= 0.30).sum()), ge30_them=round(th.loc[IDX[k], 'tail30_A'] * ok.sum())))
    for j in np.flatnonzero(ok & (np.abs(r1 - 0.30) < 1e-9)): edge.append(dict(sig=str(IDX[k].date()), code=COLS[j], r_prod=repr(r1[j]), r_G=repr(r2[j])))
d = pd.DataFrame(rows)
o = dict(n=len(d), max_abs_ic_prod_vs_them=float((d.ic_prod - d.ic_them).abs().max()), max_abs_ic_G_vs_them=float((d.ic_G - d.ic_them).abs().max()), max_abs_ic_round_vs_them=float((d.ic_round - d.ic_them).abs().max()),
         max_abs_ic_round_vs_prod=float((d.ic_round - d.ic_prod).abs().max()), max_r_diff_prod_vs_G=float(d.maxdiff_r.max()), mean_tied_returns_per_month=float(d.n_tied_r.mean()),
         months_ge30_prod_ne_them=int((d.ge30_prod != d.ge30_them).sum()), months_ge30_G_ne_them=int((d.ge30_G != d.ge30_them).sum()), edge_cases=edge,
         era_means=dict(prod=[float(d[d.sig < '2019'].ic_prod.mean()), float(d[d.sig >= '2019'].ic_prod.mean())], G=[float(d[d.sig < '2019'].ic_G.mean()), float(d[d.sig >= '2019'].ic_G.mean())],
                        rounded=[float(d[d.sig < '2019'].ic_round.mean()), float(d[d.sig >= '2019'].ic_round.mean())], them=[float(d[d.sig < '2019'].ic_them.mean()), float(d[d.sig >= '2019'].ic_them.mean())]))
json.dump(o, open(HERE / 'diag.json', 'w'), ensure_ascii=False, indent=1); print(json.dumps(o, ensure_ascii=False, indent=1))
