#!/usr/bin/env python3
"""S140 第 0 步（PREREG 之前）：引擎驗收（正式 E0 重建 2019 起 48.86%）、借券資料涵蓋率、各格股池大小與名單周轉。
不算任何借券訊號策略的報酬。輸出 data_check.json。python3 -I -B data_check.py"""
import sys, json, time, resource
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s140lib as L
from s140lib import s10lib, stlib

H = Path(__file__).resolve().parent
t0 = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
P, UA, UT, RT = L.load()
print('載入', f'{time.time()-t0:.0f}s', rss(), 'MB', flush=True)
SB = L.SBL(P)
print('借券面板', SB.rows, f'{time.time()-t0:.0f}s', rss(), 'MB', flush=True)

# ---- 驗收：正式 E0（只上市）
S0 = s10lib.make_signal_s10(P, UT, RT, shift=0)
nav, lg, st = L.sim(P, S0, UT)
D0, DE = P.IDX[P.t0], P.IDX[-1]
D19 = P.IDX[P.IDX < pd.Timestamp('2019-01-01')][-1]
acc = dict(since2019=stlib.cagr(nav, D19, DE), full=stlib.cagr(nav, D0, DE), maxdd=stlib.maxdd(nav, D0, DE),
           n_closed=int((lg['why'] != 'open_end').sum()), n_all=int(len(lg)))
acc['ok'] = bool(abs(acc['since2019'] - L.TARGET['since2019']) < 1e-9 and abs(acc['full'] - L.TARGET['full']) < 1e-9 and
                 abs(acc['maxdd'] - L.TARGET['maxdd']) < 1e-9 and acc['n_closed'] == L.TARGET['n_closed'] and acc['n_all'] == L.TARGET['n_all'])
site = pd.read_csv('/home/user/-/xq_scripts/site/navs_official.csv.gz', index_col=0, parse_dates=True)
col = 'E0|W10_70'
cmn = site.index.intersection(nav.index)
acc['site_nav_max_abs_diff'] = float(np.abs(site.loc[cmn, col].to_numpy() - nav.loc[cmn].to_numpy()).max()) if col in site.columns else None
acc['site_days'] = int(len(cmn))
print('驗收', acc, flush=True)
assert acc['ok'], '正式 E0 重建失敗'
surge_rows = {x['k']: set(x['targets']) for x in S0['info']}
del nav, lg, st

# ---- 借券涵蓋率
cov = {}
for y in range(2015, 2027):
    rows = np.flatnonzero(pd.DatetimeIndex(P.IDX).year == y)
    u = UA[rows]
    has = np.isfinite(SB.BAL[rows]) & u
    pos = has & (SB.BAL[rows] > 0)
    lim = np.isfinite(SB.LIM[rows]) & (SB.LIM[rows] > 0) & u
    cov[y] = dict(pool_cells=int(u.sum()), has_row=float(has.sum() / max(u.sum(), 1)), bal_gt0=float(pos.sum() / max(u.sum(), 1)),
                  limit_gt0=float(lim.sum() / max(u.sum(), 1)),
                  twse_has=float((has & (P.MK[rows] == 1)).sum() / max((u & (P.MK[rows] == 1)).sum(), 1)),
                  tpex_has=float((has & (P.MK[rows] == 2)).sum() / max((u & (P.MK[rows] == 2)).sum(), 1)))

# ---- 各格：股池大小、名單、周轉、與 SURGE 重疊、訊號分佈
rows = L.signal_rows(P, RT, 0)
cellstat = {}
for cell in L.CELLS:
    S = L.make_signal(P, UA, SB, RT, cell, 0)
    npool = [x['n_pool'] for x in S['info']]
    tg = [set(x['targets']) for x in S['info']]
    turn = [len(b - a) / max(len(b), 1) for a, b in zip(tg[:-1], tg[1:])]
    ov = [len(set(x['targets']) & surge_rows.get(x['k'], set())) for x in S['info']]
    mk = []
    for x in S['info']:
        j = np.flatnonzero(S['sig'][x['k']]); mk.append(float((P.MK[x['k'], j] == 2).mean()) if len(j) else np.nan)
    tr = [x for x in S['info'] if x['month'] <= '2021-11']
    cellstat[cell] = dict(n_rows=len(S['info']), pool_min=int(min(npool)), pool_median=float(np.median(npool)), pool_max=int(max(npool)),
                          n_tgt_min=int(min(x['n_tgt'] for x in S['info'])), new_name_frac_median=float(np.median(turn)),
                          overlap_surge_total=int(sum(ov)), tpex_frac_mean=float(np.nanmean(mk)), n_rows_train=len(tr),
                          first=S['info'][0]['sig_date'], last=S['info'][-1]['sig_date'], example_2019_01=[x['targets'] for x in S['info'] if x['month'] == '2019-01'])
    del S
dist = {}
for m, k in rows[::12]:
    F = SB.feats(k)
    A = L.pools(P, UA, F, k)['A']
    dist[str(P.IDX[k].date())] = {c: dict(n=int(np.isfinite(F[c][A]).sum()), zero=float((F[c][A] == 0).mean()), q10=float(np.nanquantile(F[c][A], 0.1)),
                                         q50=float(np.nanquantile(F[c][A], 0.5)), q90=float(np.nanquantile(F[c][A], 0.9))) for c in ('LVL', 'D20', 'D60', 'DTC')}
    A_ = F['LVL'][A]; D_ = F['D20'][A]; ok = np.isfinite(A_) & np.isfinite(D_)
    dist[str(P.IDX[k].date())]['spearman_LVL_D20'] = float(pd.Series(A_[ok]).rank().corr(pd.Series(D_[ok]).rank()))
out = dict(acceptance=acc, sbl_rows=SB.rows, coverage_by_year=cov, cells=cellstat, signal_dist=dist, n_signal_rows=len(rows),
           signal_rows_first_last=[str(P.IDX[rows[0][1]].date()), str(P.IDX[rows[-1][1]].date())],
           meta=dict(runtime_s=round(time.time() - t0, 1), maxrss_mb=rss()))
(H / 'data_check.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print(json.dumps(dict(cov=cov, cells={c: {k: v for k, v in s.items() if k != 'example_2019_01'} for c, s in cellstat.items()}), ensure_ascii=False, indent=0, default=str)[:6000])
print(out['meta'])
