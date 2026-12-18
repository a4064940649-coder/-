#!/usr/bin/env python3
"""S156 上櫃補充（SPEC 第一節末、第二節「上櫃補充」）：官方面板（2015-01-05 起），F1、F2，訊號日 2015-07 起；同一面板的上市並列當核對。
python3 -I -B s2_otc.py → results_otc.json、monthly_otc.csv"""
import sys, json, hashlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
from scipy.stats import rankdata
import s156lib as X
from s156lib import K, cslib, stlib, t_iid, nw_t, welch
HERE = X.HERE
assert hashlib.sha256((HERE / 'SPEC.txt').read_bytes()).hexdigest() in (HERE / 'SPEC.sha256').read_text()
cslib.E50_SOURCE = X.V2 / 'e50_spliced.csv'; cslib.REDUCE_FIX = True
K.R.point_cache(K.TMP / 'cache_is'); stlib.START = pd.Timestamp('2015-07-01')
P = K.s20lib.load(); INNOV, _ = K.s4lib.innov_panel(P)
assert P.N == 2142 and str(P.IDX[0].date()) == '2015-01-05'
UU = dict(otc=P.liq & (P.MK == 2) & ~INNOV, twse=P.liq & (P.MK == 1) & ~INNOV)
F = K.S71.rev_rule(P, 'B2', '2008-01'); Z = F['S']['STD']; av = F['av']; G = P.G
rows = []
for m in Z.index:
    k = av[m]; k2 = av.get(m + 1, P.T)
    if not (61 <= k < P.T) or k2 >= P.T or P.IDX[k] < pd.Timestamp('2015-07-01'): continue
    s = cslib.ins15_mask_row(P, m, k, Z.loc[m].to_numpy()); r = G[k2] / G[k] - 1
    row = dict(month=str(m), sig_date=str(P.IDX[k].date()), year=int(P.IDX[k].year))
    for mk, U in UU.items():
        fin = U[k] & np.isfinite(s)
        if fin.sum() < 50: continue
        ss, rr = s[fin], r[fin]; lo, hi = np.quantile(ss, 0.2), np.quantile(ss, 0.8)
        row.update({f'n_{mk}': int(fin.sum()), f'F1_{mk}': float(rr[ss >= hi].mean() - rr[ss <= lo].mean()), f'F2_{mk}': float(np.corrcoef(rankdata(ss), rankdata(rr))[0, 1]), f'sd_{mk}': float(rr.std(ddof=1))})
    rows.append(row)
d = pd.DataFrame(rows); d.to_csv(HERE / 'monthly_otc.csv', index=False)
dt = pd.to_datetime(d['sig_date'])
def st(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    return dict(n=int(len(x)), mean_pct=float(x.mean() * 100), t=t_iid(x), t_nw6=nw_t(x), pos=float((x > 0).mean())) if len(x) else dict(n=0)
out = {}
for c in ('F1_otc', 'F2_otc', 'F1_twse', 'F2_twse', 'sd_otc', 'sd_twse'):
    out[c] = {'2015-07～2018-12': st(d[c][dt <= '2018-12-31']), '2019 起': st(d[c][dt >= '2019-01-01']), '2015-07 起': st(d[c]),
              'welch_2019起_vs_之前': welch(d[c][dt >= '2019-01-01'], d[c][dt <= '2018-12-31']), 'by_year': {int(y): float(g.mean() * 100) for y, g in d.groupby('year')[c]}}
out['n'] = {c: float(d[c].mean()) for c in ('n_otc', 'n_twse')}
m = pd.read_csv(HERE / 'monthly_B2.csv'); j = d.merge(m[['month', 'F1_A', 'F2_A']], on='month')
out['check_twse_vs_main'] = dict(months=int(len(j)), F1_max_abs_diff=float((j['F1_twse'] - j['F1_A']).abs().max()), F2_max_abs_diff=float((j['F2_twse'] - j['F2_A']).abs().max()), F1_corr=float(np.corrcoef(j['F1_twse'], j['F1_A'])[0, 1]))
(HERE / 'results_otc.json').write_text(json.dumps(out, ensure_ascii=False, indent=1)); print(json.dumps(out, ensure_ascii=False, indent=1))
