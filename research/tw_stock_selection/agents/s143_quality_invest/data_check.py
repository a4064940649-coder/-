#!/usr/bin/env python3
"""S143 第 0 步（PREREG 之前）：引擎驗收（正式 E0 2019 起 48.86%）、因子涵蓋率、時點檢查（是否提前使用）、資料齡、
總資產 fs_xbrl vs bs_hist 一致性、股池大小、因子間等級相關、各格名單與 SURGE 重疊。不算任何因子策略報酬。輸出 data_check.json。"""
import sys, json, time, resource
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s143lib as L
from s143lib import B, s10lib, stlib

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
FU = L.FUND(P)
rows = L.signal_rows(P, RT, 0)
out = dict(acceptance=acc, ta_filled_from_bs_hist=FU.ta_fill, n_signal_rows=len(rows))
# 總資產一致性（fs_xbrl vs bs_hist，同季都有者）
x = L.tload('fs_xbrl', columns=['period', 'code', 'total_assets']); b = L.tload('bs_hist', columns=['code', 'period', 'item', 'value'])
b = b[b['item'] == 'total_assets'].drop_duplicates(['code', 'period'])
m = x.merge(b, on=['code', 'period']); m = m[(m['total_assets'] > 0) & (m['value'] > 0)]
rr = m['total_assets'] / (m['value'] * 1000.0)
out['ta_check'] = dict(n=int(len(m)), within_1pct=float((abs(rr - 1) < 0.01).mean()), within_5pct=float((abs(rr - 1) < 0.05).mean()))
del x, b, m
cov, tim, cor, ovl = [], [], [], []
early = 0
for m_, k in rows:
    F = FU.feats(k); mt = FU.meta(k)
    u = UA[k]
    rec = dict(month=str(m_), n_pool=int(u.sum()))
    for c in ('AG', 'GPA', 'ACC', 'CFOA', 'RDI'):
        rec[c] = float(np.isfinite(F[c][u]).mean())
    rec['COMP'] = int(L.pools(P, UA, F, k, 'COMP')['A'].sum())
    rec['B_COMP'] = int(L.pools(P, UA, F, k, 'COMP')['B'].sum())
    cov.append(rec)
    ii = np.flatnonzero(u & (mt['idx'] >= 0))
    tim.append(dict(month=str(m_), age_med=float(np.median(mt['age'][ii])), used_fd=float(mt['used_fd'][ii].mean()), since_med=float(np.median(mt['since'][ii]))))
    # 提前使用檢查：所用季的上傳日（或期限）必須 < 訊號日
    d64 = np.datetime64(P.IDX[k].date(), 'D'); idx = mt['idx']
    for j in ii:
        f = FU.FD[j, idx[j]]
        av = FU.DL[idx[j]] if np.isnat(f) else f
        early += int(not (av < d64))
    if str(m_)[5:7] in ('03', '06', '09', '12'):
        df = pd.DataFrame({c: L.SIGN[c] * F[c][u] for c in ('AG', 'GPA', 'ACC', 'CFOA', 'RDI')})
        cor.append(df.corr(method='spearman'))
    tg = set(np.flatnonzero(S0['sig'][k])) if k < P.T else set()
    o = {}
    for cell in L.CELLS:
        oo, _ = L.order_cell(P, UA, F, k, cell)
        o[cell] = len(tg & set(oo[:10]))
    ovl.append(o)
cv = pd.DataFrame(cov); tm = pd.DataFrame(tim)
out['coverage'] = dict(by_year={y: g.drop(columns='month').mean().round(3).to_dict() for y, g in cv.groupby(cv['month'].str[:4])})
out['timing'] = dict(early_use=early, by_year={y: g.drop(columns='month').median().round(3).to_dict() for y, g in tm.groupby(tm['month'].str[:4])})
out['factor_spearman_quarterly_mean'] = (sum(cor) / len(cor)).round(3).to_dict()
out['overlap_with_surge_top10_total'] = pd.DataFrame(ovl).sum().astype(int).to_dict()
out['surge_targets_total'] = int(sum(len(np.flatnonzero(S0['sig'][k])) for _, k in rows))
out['meta'] = dict(runtime_s=round(time.time() - t0, 1), maxrss_mb=rss())
(H / 'data_check.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
