#!/usr/bin/env python3
"""S150 第 0 步（PREREG 之前）：引擎驗收（正式 E0 2019 起 48.86%、381 筆）、訊號涵蓋率、時點檢查（是否提前使用）、資料齡、
資本支出空白／正值比例、TTM 抽查（2330）、市值面板檢查（股數是否逐日變動）、訊號分布、股池大小、名單結構（換手、上櫃占比、與 SURGE 重疊、
名單內訊號水準、資本支出空白檔數）、訊號間等級相關。不算任何訊號策略報酬、不依訊號分組算任何報酬。輸出 data_check.json。"""
import sys, json, time, resource
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s150lib as L
from s150lib import s10lib, stlib

H = Path(__file__).resolve().parent
t0 = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
P, UA, UT, RT = L.load()
S0 = s10lib.make_signal_s10(P, UT, RT, shift=0)
nav, lg, _ = L.sim(P, S0, UT)
D0, DE = P.IDX[P.t0], P.IDX[-1]; D19 = P.IDX[P.IDX < pd.Timestamp('2019-01-01')][-1]
acc = dict(since2019=stlib.cagr(nav, D19, DE), full=stlib.cagr(nav, D0, DE), maxdd=stlib.maxdd(nav, D0, DE), n_closed=int((lg['why'] != 'open_end').sum()), n_all=int(len(lg)))
acc['ok'] = bool(abs(acc['since2019'] - L.TARGET['since2019']) < 1e-9 and abs(acc['full'] - L.TARGET['full']) < 1e-9 and abs(acc['maxdd'] - L.TARGET['maxdd']) < 1e-9
                 and acc['n_closed'] == L.TARGET['n_closed'] and acc['n_all'] == L.TARGET['n_all'])
assert acc['ok'], acc
del nav, lg
FU = L.FCF(P)
rows = L.signal_rows(P, RT, 0)
codes = [str(c) for c in P.COLS]
out = dict(acceptance=acc, n_signal_rows=len(rows))
# ---- 來源欄位概況（面板內、一般業）
ci = FU.ci
out['source'] = dict(ci_firm_quarters=int(ci.sum()), capex_blank_frac=float((FU.capex_blank & ci).sum() / ci.sum()), capex_positive_frac=float((FU.capex_pos & ci).sum() / ci.sum()),
                     nonci_firm_quarters=int((FU.has_x & ~ci).sum()),
                     ttm_fcf_available=int(np.isfinite(FU.X['FCF']).sum()), ttm_fcf2_available=int(np.isfinite(FU.X['FCF2']).sum()))
# ---- TTM 抽查：2330 2025Q4（全年）與 2026Q2（＝2026Q2 累計＋2025 全年−2025Q2 累計）
j = codes.index('2330'); kk = lambda y, q: y * 4 + q - 1 - FU.kmin
out['spot_2330'] = dict(FCF_2025Q4=float(FU.X['FCF'][j, kk(2025, 4)]), CFO_2025Q4=float(FU.X['CFO'][j, kk(2025, 4)]), CAPX_2025Q4=float(FU.X['CAPX'][j, kk(2025, 4)]),
                        FCF_2026Q2=float(FU.X['FCF'][j, kk(2026, 2)]), expect_FCF_2026Q2=float((1.482341e12 - 8.467647e11) + (2.274976e12 - 1.272411e12) - (1.122638e12 - 6.280525e11)),
                        mc_last=float(FU.MC[-1, j]), shares_last=float(FU.SH[-1, j]))
# ---- 市值面板：股數是否逐日（point-in-time）而非單一錨點
sh = FU.SH
chg = (np.diff(sh, axis=0) != 0) & np.isfinite(sh[1:]) & np.isfinite(sh[:-1])
nd = np.array([len(np.unique(sh[np.isfinite(sh[:, c]), c])) for c in range(P.N)])
out['shares_panel'] = dict(stocks_with_data=int((nd > 0).sum()), stocks_with_gt1_distinct=int((nd > 1).sum()), median_distinct_values=float(np.median(nd[nd > 0])),
                           change_days_by_year={str(y): int(chg[(P.IDX[1:].year == y)].sum()) for y in range(P.IDX[0].year, P.IDX[-1].year + 1)})
cov, tim, cor, ovl, struct = [], [], [], [], []
early = 0
prev = {}
for m_, k in rows:
    F = FU.feats(k); mt = FU.meta(k)
    u = UA[k]
    rec = dict(month=str(m_), n_UA=int(u.sum()), mc_missing_in_UA=float((~np.isfinite(F['MC'][u])).mean()))
    for c in L.SIGNALS + L.DESC_SIGNALS:
        rec[c] = float(np.isfinite(F[c][u]).mean())
    for c in L.CELLS:
        s, p, g = c.split('|'); rec['n_' + c] = int(L.pools(P, UA, F, k, s, g)[p].sum())
    okm = u & np.isfinite(F['FCFY'])
    rec.update(FCFY_p01=float(np.nanpercentile(F['FCFY'][okm], 1)), FCFY_p50=float(np.nanmedian(F['FCFY'][okm])), FCFY_p90=float(np.nanpercentile(F['FCFY'][okm], 90)),
               FCFY_p99=float(np.nanpercentile(F['FCFY'][okm], 99)), FCFY_neg_frac=float((F['FCFY'][okm] < 0).mean()), SUS_frac=float(F['SUS'][okm].mean()))
    cov.append(rec)
    ii = np.flatnonzero(u & (mt['idx'] >= 0))
    tim.append(dict(month=str(m_), age_med=float(np.median(mt['age'][ii])), used_fd=float(mt['used_fd'][ii].mean()), since_med=float(np.median(mt['since'][ii]))))
    d64 = np.datetime64(P.IDX[k].date(), 'D'); idx = mt['idx']
    for jx in ii:
        f = FU.FD[jx, idx[jx]]
        av = FU.DL[idx[jx]] if np.isnat(f) else f
        early += int(not (av < d64))
    if str(m_)[5:7] in ('03', '06', '09', '12'):
        df = pd.DataFrame({c: F[c][okm] for c in L.SIGNALS + L.DESC_SIGNALS}); df['logMC'] = np.log(F['MC'][okm])
        cor.append(df.corr(method='spearman'))
    tg = set(np.flatnonzero(S0['sig'][k]))
    o, st = {}, dict(month=str(m_))
    for cell in L.CELLS:
        oo, sc = L.order_cell(P, UA, F, k, cell)
        top = list(oo[:10]); o[cell] = len(tg & set(top))
        st['n10_' + cell] = len(top)
        st['keep10_' + cell] = len(set(top) & prev.get(cell, (set(), set()))[0]) if cell in prev else np.nan
        st['keep30_' + cell] = len(prev[cell][0] & set(oo[:30])) if cell in prev else np.nan
        st['score_med_' + cell] = float(np.median(sc[top])) if top else np.nan
        st['score_max_' + cell] = float(np.max(sc[top])) if top else np.nan
        st['blankcapex_' + cell] = int(sum(bool(FU.capex_blank[jx, F['_ix'][jx]]) for jx in top))
        st['mcrank_med_' + cell] = float(np.median(pd.Series(-F['MC'][u]).rank().reindex(range(int(u.sum()))).to_numpy()[np.searchsorted(np.flatnonzero(u), top)])) if top else np.nan
        prev[cell] = (set(top), None)
    for a_, b_ in (('FCFY|M|RAW', 'CFOY|M|RAW'), ('FCFY|M|RAW', 'FCFY2|M|RAW'), ('FCFY|M|RAW', 'FCFY|M|SUS'), ('FCFY|M|SUS', 'CFOY|M|SUS'), ('FCFY|M|SUS', 'FCFY2|M|SUS'), ('FCFY|M300|RAW', 'CFOY|M300|RAW')):
        st[f'common10_{a_}~{b_}'] = len(set(L.order_cell(P, UA, F, k, a_)[0][:10]) & set(L.order_cell(P, UA, F, k, b_)[0][:10]))
    ovl.append(o); struct.append(st)
cv = pd.DataFrame(cov); tm = pd.DataFrame(tim); sd = pd.DataFrame(struct)
out['coverage'] = dict(by_year={y: g.drop(columns='month').mean().round(4).to_dict() for y, g in cv.groupby(cv['month'].str[:4])},
                       pool_min={c: int(cv['n_' + c].min()) for c in L.CELLS}, pool_median={c: float(cv['n_' + c].median()) for c in L.CELLS})
out['timing'] = dict(early_use=early, by_year={y: g.drop(columns='month').median().round(3).to_dict() for y, g in tm.groupby(tm['month'].str[:4])})
out['signal_spearman_quarterly_mean'] = (sum(cor) / len(cor)).round(3).to_dict()
out['overlap_with_surge_top10_total'] = pd.DataFrame(ovl).sum().astype(int).to_dict()
out['surge_targets_total'] = int(sum(len(np.flatnonzero(S0['sig'][k])) for _, k in rows))
tr = sd['month'] <= '2021-11'
out['list_structure'] = {per: sd[msk].drop(columns='month').mean().round(3).to_dict() for per, msk in (('train', tr), ('valid', ~tr))}
out['list_structure']['months_with_lt10'] = {c: int((sd['n10_' + c] < 10).sum()) for c in L.CELLS}
out['meta'] = dict(runtime_s=round(time.time() - t0, 1), maxrss_mb=rss())
(H / 'data_check.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
