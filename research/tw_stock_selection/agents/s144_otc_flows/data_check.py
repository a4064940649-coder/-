#!/usr/bin/env python3
"""S144 第 0 步（PREREG 之前）：引擎驗收（正式 E0 2019 起 48.86%）、資料涵蓋（上櫃逐日外資持股、月底外資持股、法人買賣超）、
月底列對日曆、股池大小、訊號間等級相關、各格前 10 名與 SURGE 重疊。不算任何訊號策略報酬。輸出 data_check.json。"""
import sys, json, time, resource
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s144lib as L
from s144lib import B, s10lib, stlib

H = Path(__file__).resolve().parent
t0 = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
P, UA, UT, RT = L.load()
S0 = s10lib.make_signal_s10(P, UT, RT, shift=0)
nav, lg, _ = L.sim(P, S0, UT)
D0, DE = P.IDX[P.t0], P.IDX[-1]; D19 = P.IDX[P.IDX < pd.Timestamp('2019-01-01')][-1]
acc = dict(since2019=stlib.cagr(nav, D19, DE), full=stlib.cagr(nav, D0, DE), maxdd=stlib.maxdd(nav, D0, DE), n_closed=int((lg['why'] != 'open_end').sum()), n_all=int(len(lg)))
acc['ok'] = bool(abs(acc['since2019'] - L.TARGET['since2019']) < 1e-9 and acc['n_closed'] == L.TARGET['n_closed'] and acc['n_all'] == L.TARGET['n_all'])
assert acc['ok'], acc
del nav, lg
FU = L.FLOW(P)
idx = pd.DatetimeIndex(P.IDX)
# 月底檔日期是否都在日曆上、是否每個月都有
me = set()
for f in sorted(L.FH.glob('foreign_holding_*.csv.gz')):
    q = pd.read_csv(f, dtype=str, usecols=['date']); me |= set(q['date'].unique())
me = sorted(d for d in me if str(idx[0].date()) <= d <= str(idx[-1].date()))
cal = set(idx.strftime('%Y-%m-%d'))
out = dict(acceptance=acc, rows_loaded=FU.rows, month_ends=dict(n=len(me), off_calendar=[d for d in me if d not in cal], n_rows_used=int(len(FU.me_rows))))
# 上櫃逐日：日曆缺日
otc_days = np.isfinite(FU.FPD).any(axis=1)
first = int(np.argmax(otc_days))
out['otc_daily'] = dict(first=str(idx[first].date()), missing_days_after_first=[str(idx[t].date()) for t in range(first, P.T) if not otc_days[t]][:30],
                        n_missing=int((~otc_days[first:]).sum()))
rows = L.signal_rows(P, RT, 0)
cov, cor, ovl, psz = [], [], [], []
for m_, k in rows:
    F = FU.feats(k)
    u = UA[k]; o = u & (P.MK[k] == 2)
    rec = dict(month=str(m_), n_M=int(u.sum()), n_O=int(o.sum()))
    for c in L.SIGNALS:
        rec[f'{c}_M'] = float(np.isfinite(F[c][u]).mean()); rec[f'{c}_O'] = float(np.isfinite(F[c][o]).mean())
    cov.append(rec)
    for cell in L.CELLS:
        sg, pl = cell.split('|')
        psz.append(dict(month=str(m_), cell=cell, n=int(L.pools(P, UA, F, k, sg)[pl].sum())))
    if str(m_)[5:7] in ('03', '06', '09', '12'):
        cor.append(pd.DataFrame({c: F[c][o] for c in L.SIGNALS}).corr(method='spearman'))
    tg = set(np.flatnonzero(S0['sig'][k]))
    ovl.append({cell: len(tg & set(L.order_cell(P, UA, F, k, cell)[0][:10])) for cell in L.CELLS})
cv = pd.DataFrame(cov); ps = pd.DataFrame(psz)
out['coverage_by_year'] = {y: g.drop(columns='month').mean().round(3).to_dict() for y, g in cv.groupby(cv['month'].str[:4])}
out['pool_size_median_by_cell'] = {c: dict(train=float(g[g['month'] <= '2021-11']['n'].median()), valid=float(g[g['month'] >= '2021-12']['n'].median()), min=int(g['n'].min()))
                                   for c, g in ps.groupby('cell')}
out['signal_spearman_otc_quarterly_mean'] = (sum(cor) / len(cor)).round(3).to_dict()
out['overlap_with_surge_top10_total'] = pd.DataFrame(ovl).sum().astype(int).to_dict()
out['surge_targets_total'] = int(sum(len(np.flatnonzero(S0['sig'][k])) for _, k in rows))
out['meta'] = dict(runtime_s=round(time.time() - t0, 1), maxrss_mb=rss())
(H / 'data_check.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print(json.dumps({k: v for k, v in out.items() if k != 'coverage_by_year'}, ensure_ascii=False, indent=1, default=str))
print(json.dumps({y: out['coverage_by_year'][y] for y in ('2016', '2021', '2025')}, ensure_ascii=False))
