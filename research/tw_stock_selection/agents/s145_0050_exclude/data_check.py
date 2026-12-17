#!/usr/bin/env python3
"""S145 資料與機制檢查（不算任何策略報酬）：成分、PIT 股數覆蓋、權重集中度、各訊號旗標頻率與剔除權重、2330 被剔除次數。
輸出 data_check.json。python3 -I -B data_check.py"""
import sys, json, time, resource
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import s145lib as L

t0 = time.time()
X = L.Ctx()
P = X.P
out = dict(membership_file=str(L.MEMBERSHIP), shares_file=str(L.SHARES), n_member_lists=len(X.mdates),
           first_list=str(X.mdates[0].date()), last_list=str(X.mdates[-1].date()), codes_missing_in_panel=X.missing_codes)
rows = L.rows_for(X, 0)
recs = []
j2330 = X.cmap['2330']
for m, k in rows:
    e = k + 1
    js = X.members(e)
    mc = X.mcap(k, js)
    r = dict(month=str(m), d=str(P.IDX[k].date()), n_members=len(js), n_mcap_ok=int((np.isfinite(mc) & (mc > 0)).sum()))
    ok = np.isfinite(mc) & (mc > 0)
    w = np.where(ok, mc, 0) / np.nansum(np.where(ok, mc, 0))
    r['w2330'] = float(w[js == j2330].sum()); r['top5'] = float(np.sort(w)[-5:].sum())
    for cell in L.CELLS:
        jj, ww, fl = X.plan(k, cell)
        mc2 = X.mcap(k, jj); w0 = mc2 / mc2.sum()
        r[f'{cell}|n'] = int(fl.sum()); r[f'{cell}|w'] = float(w0[fl].sum()); r[f'{cell}|2330'] = bool(fl[jj == j2330].any())
    accA = X.FU.feats(k)['ACC']
    r['acc_n_members'] = int(np.isfinite(accA[js]).sum())
    recs.append(r)
df = pd.DataFrame(recs)
df.to_csv(L.SCR / 'data_check_rows.csv', index=False)
per = {'train': df['month'] <= '2021-11', 'valid': df['month'] >= '2021-12'}
summ = {}
for p, msk in per.items():
    z = df[msk]
    s = dict(n_months=int(len(z)), members_min=int(z['n_members'].min()), mcap_ok_min=int(z['n_mcap_ok'].min()),
             w2330_mean=float(z['w2330'].mean()), top5_mean=float(z['top5'].mean()), acc_members_mean=float(z['acc_n_members'].mean()))
    for cell in L.CELLS:
        s[cell] = dict(n_mean=float(z[f'{cell}|n'].mean()), w_mean=float(z[f'{cell}|w'].mean()), w_max=float(z[f'{cell}|w'].max()),
                       months_2330=int(z[f'{cell}|2330'].sum()), months_any=int((z[f'{cell}|n'] > 0).sum()))
    summ[p] = s
out['flags'] = summ
out['clr_events_total'] = int(len(X.EV))
out['rss_mb'] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
out['sec'] = round(time.time() - t0)
(HERE / 'data_check.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps(out, ensure_ascii=False, indent=1))
