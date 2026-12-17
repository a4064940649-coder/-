#!/usr/bin/env python3
"""S151 資料檢查（不算任何訊號格的報酬、不算任何依本題訊號分組的報酬）：
正式 E0 重建驗收；投信資料覆蓋（缺日）；季底列；各格每季剔除檔數、剔除權重、上櫃占比、季間留存、W 之間名單重疊、2330 是否被剔除；
REP 骨架本身（不含訊號）在訓練窗對 0050 的差與換手（基準數字）。python3 -I -B data_check.py"""
import sys, json, time
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s151lib as L
from s151lib import s10lib, stlib
H = Path(__file__).resolve().parent
t0 = time.time()
X = L.Ctx(); P = X.P
out = dict(P0=[P.T, P.N, str(P.IDX[-1].date())])
S0 = s10lib.make_signal_s10(P, X.UT, X.RT, shift=0)
nav, lg, st = L.B.sim(P, S0, X.UT)
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
out['E0'] = dict(since2019=stlib.cagr(nav, lastb('2019-01-01'), P.IDX[-1]), full=stlib.cagr(nav, P.IDX[P.t0], P.IDX[-1]), maxdd=stlib.maxdd(nav, P.IDX[P.t0], P.IDX[-1]),
                 n_closed=int((lg['why'] != 'open_end').sum()), n_all=int(len(lg)))
assert abs(out['E0']['since2019'] - L.TARGET['since2019']) < 1e-12 and out['E0']['n_closed'] == L.TARGET['n_closed'] and out['E0']['n_all'] == L.TARGET['n_all']
assert out['E0']['full'] == L.TARGET['full'] and out['E0']['maxdd'] == L.TARGET['maxdd'], 'E0 非逐位相同'
out['E0']['bitwise_equal'] = True
# 含息指數一致性
with np.errstate(invalid='ignore', divide='ignore'):
    d = np.abs(P.G[1:] / P.G[:-1] - 1 - P.R[1:])
out['G_vs_R_max_abs_diff'] = float(np.nanmax(d))
# 投信資料覆蓋
ds = pd.DatetimeIndex(P.IDX).strftime('%Y-%m-%d')
out['inst'] = dict(rows=X.rows, twse_missing_days=[x for x in ds if x not in X.inst_dates['inst_twse']][:30], tpex_missing_days=[x for x in ds if x not in X.inst_dates['inst_tpex']][:30],
                   n_twse_missing=int(sum(x not in X.inst_dates['inst_twse'] for x in ds)), n_tpex_missing=int(sum(x not in X.inst_dates['inst_tpex'] for x in ds)))
TA, TB = X.lastb(L.TRAIN_START), X.lastb(L.TRAIN_END_BEFORE)
qtr = X.q_in(TA + 1, TB - 60); qva = X.q_in(TB, P.T - 2)
out['windows'] = dict(TA=str(P.IDX[TA].date()), TB=str(P.IDX[TB].date()), q_train=[str(P.IDX[q].date()) for q in qtr], q_valid=[str(P.IDX[q].date()) for q in qva],
                      rows_after_last_q=int(P.T - 1 - qva[-1]))
missq = [str(P.IDX[q - i].date()) for q in qtr + qva for i in range(60) if ds[q - i] not in X.inst_dates['inst_twse'] or ds[q - i] not in X.inst_dates['inst_tpex']]
out['inst']['missing_days_inside_any_60d_signal_window'] = sorted(set(missq))
j2330 = X.cmap['2330']; tp = np.array([P.MK[q] for q in range(P.T)])
fl = {}
for per, ql in (('train', qtr), ('valid', qva)):
    for c in L.CELLS:
        p, W, Hh = L.parse(c)
        if Hh != 10:
            continue
        rec = []; prev = None
        for q in ql:
            js, w = X.pool(q, p); f = X.flags(q, c)
            wf = float(w[np.isin(js, f)].sum())
            rec.append(dict(n=len(f), w=wf, has2330=bool(j2330 in f), tpex=float(np.mean(P.MK[q, f] == 2)) if len(f) else np.nan,
                            keep=float(len(set(f) & prev) / max(len(f), 1)) if prev is not None else np.nan, n_pool=len(js),
                            n_pos=int((X.trustw(q, W)[js] > 0).sum()), tw_med_pct=float(np.median(X.trustw(q, W)[f]) * 100) if len(f) else np.nan))
            prev = set(f)
        df = pd.DataFrame(rec)
        fl[f'{per}|{p}|W{W}'] = dict(n_q=len(df), n_mean=float(df.n.mean()), n_min=int(df.n.min()), w_mean=float(df.w.mean()), w_max=float(df.w.max()), q_2330=int(df.has2330.sum()),
                                     tpex_share=float(df.tpex.mean()), keep_next_q=float(df.keep.mean()), n_pool_mean=float(df.n_pool.mean()), n_pos_trust_mean=float(df.n_pos.mean()),
                                     trustw_median_pct=float(df.tw_med_pct.mean()))
    for p in ('M300', 'T50'):
        ov = [len(set(X.flags(q, f'{p}|W10|H10')) & set(X.flags(q, f'{p}|W20|H10'))) for q in ql]
        ov2 = [len(set(X.flags(q, f'{p}|W20|H10')) & set(X.flags(q, f'{p}|W60|H10'))) for q in ql]
        fl[f'{per}|{p}|overlap'] = dict(W10_W20=float(np.mean(ov)), W20_W60=float(np.mean(ov2)))
out['flags'] = fl
out['market_codes_in_MK'] = sorted(int(v) for v in np.unique(P.MK))
# REP 骨架（不含訊號）：訓練窗主跑對 0050
E50 = pd.Series(P.E50, index=P.IDX)
rep = {}
for p in ('M300', 'T50'):
    nv, sx = L.simulate(X, L.build_events(X, f'REP|{p}', 0, 0, TA, TB, []), TA, TB)
    rep[p] = dict(cagr=L.cagr(nv), mdd=L.maxdd(nv), e50_cagr=L.cagr(E50.loc[nv.index]), turnover_per_year=sx['turnover_per_year'], cost_per_year=sx['cost_per_year'],
                  te_ann_pct=float((nv.pct_change() - E50.loc[nv.index].pct_change()).std() * np.sqrt(245) * 100), delist=sx['delist'], frozen=sx['frozen'])
out['rep_train_main'] = rep
out['sec'] = round(time.time() - t0)
(H / 'data_check.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
