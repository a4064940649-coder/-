#!/usr/bin/env python3
"""S107 第 0 步（登記前）：
(1) 原樣重現正式基準：2015-07 起 34.46%、2019 起 48.86%、最大回撤 −31.61%、已出場 381 筆、20 條路徑中位數 46.42%、與 xq_scripts/site/navs_official.csv.gz 逐日差 0。對不上就停（assert）。
(2) data_check：ROIC／研發強度的涵蓋率、時點檢查（每個用到的季都在訊號日前公告；沒有跳過更新的可用季）、資料齡、IC ≤ 0 筆數、兩種 IC 定義的等級相關、抽查。
(3) 各格（標準路徑、位移 0）只數「擋掉幾檔、遞補幾檔、平均持股比例、部位數」——不印、不存任何變體的報酬。
用法：python3 -I -B step0.py → step0.json、data_check.json"""
import sys, json, time, resource, gc
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import s107lib as L
from s107lib import stlib, s10lib
t0 = time.time(); rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
P, U, RT = L.load()
D0, DE = P.IDX[P.t0], P.IDX[-1]
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
D19 = lastb('2019-01-01'); TA, TB = lastb('2016-02-01'), lastb('2022-01-01')
out = dict(panel=dict(T=int(P.T), N=int(P.N), start=str(D0.date()), end=str(DE.date())), target=L.TARGET)
print('載入', f'{time.time()-t0:.0f}s', rss(), 'MB', flush=True)

# ---------------- (1) 基準
paths = {}
for s in L.SHIFTS:
    S = L.signal(P, U, RT, s)
    if s == 0:
        nav, lg, st = L.sim(P, S, U)
        cl = lg[lg['why'] != 'open_end']
        ref = pd.read_csv('/home/user/-/xq_scripts/site/navs_official.csv.gz', index_col=0, parse_dates=True)['E0|W10_70']
        mine = nav.round(2); same = bool(mine.index.equals(ref.index))
        sf = st['stockfrac']
        out['std'] = dict(since2019=stlib.cagr(nav, D19, DE), full=stlib.cagr(nav, D0, DE), maxdd=stlib.maxdd(nav, D0, DE), n_closed=int(len(cl)), n_all=int(len(lg)),
                          nav_same_index=same, nav_max_abs_diff=float((mine - ref).abs().max()) if same else None, nav_last=str(nav.index[-1].date()),
                          avg_stockfrac=float(np.nanmean(sf.to_numpy())), avg_stockfrac_train=float(np.nanmean(sf.loc[TA:TB].to_numpy())), avg_stockfrac_valid=float(np.nanmean(sf.loc[TB:DE].to_numpy())))
        S0 = S; LG0 = lg
        del nav, st
    for cap in L.CAPS:
        paths[f'{int(cap/1e4)}萬|+{s}'] = stlib.cagr(L.sim(P, S, U, cap=cap)[0], D19, DE)
    if s:
        del S
    gc.collect()
out['paths_since2019'] = paths; out['paths_median'] = float(np.median(list(paths.values())))
a = out['std']
acc = dict(since2019=abs(a['since2019'] - L.TARGET['since2019']) < 1e-9, full=abs(a['full'] - L.TARGET['full']) < 1e-9, maxdd=abs(a['maxdd'] - L.TARGET['maxdd']) < 1e-9,
           n_closed=a['n_closed'] == 381, nav_diff0=a['nav_max_abs_diff'] == 0, paths_median=abs(out['paths_median'] - L.TARGET['paths_median']) < 1e-9)
acc['pass'] = bool(all(acc.values())); out['acceptance'] = acc
print(json.dumps(dict(std=a, paths_median=out['paths_median'], acceptance=acc), ensure_ascii=False, default=str), flush=True)
assert acc['pass'], '基準重現失敗：停止'

# ---------------- (2) data_check
FN = L.Fund(P)
ks = [x['k'] for x in S0['info']]
IND, inames = L.industry_rows(P, ks)
FT = L.Feat(P, U, FN, IND)
print('財報矩陣', f'{time.time()-t0:.0f}s', rss(), 'MB', flush=True)
rows = []; viol = 0; skipped_newer = 0; nchk = 0
for x in S0['info']:
    k = x['k']; d = P.IDX[k]; d64 = np.datetime64(d.date(), 'D')
    F = FT.get(k)
    tgt = np.flatnonzero(S0['sig'][k]); o, s = L.order_ma(P, U, RT, x); top = o[:20]
    u = U[k]
    for which, M, key in (('x', F['roic'], 'mx'), ('r', F['rdi'], 'mr')):
        idx = FN.pick(d, which)
        for j in np.flatnonzero(u & (idx >= 0)):
            i = idx[j]; nchk += 1
            Fi = FN.FD[j, i]
            okd = (Fi < d64) if not np.isnat(Fi) else (FN.DL[i] < d64)
            viol += int(not okd)
            # 更新的季若已可用且有資料卻沒用 → 錯
            has = FN.has_x if which == 'x' else FN.has_r
            for i2 in range(i + 1, min(i + 6, len(FN.ks))):
                if FN.QE[i2] >= d64 or not has[j, i2]:
                    continue
                F2 = FN.FD[j, i2]
                if (F2 < d64) if not np.isnat(F2) else (FN.DL[i2] < d64):
                    skipped_newer += 1
    mx, mr = F['mx'], F['mr']
    rows.append(dict(month=x['month'], k=int(k), date=str(d.date()), n_univ=int(u.sum()),
                     univ_roic_cov=float(np.isfinite(F['roic'][u]).mean()), univ_rdi_cov=float(np.isfinite(F['rdi'][u]).mean()),
                     univ_ci=float((np.isfinite(F['roic']) | (FN.take(FN.is_ci.astype(float), FN.pick(d, 'x')) == 1))[u].mean()),
                     n_tgt=int(len(tgt)), tgt_roic_cov=float(np.isfinite(F['roic'][tgt]).mean()) if len(tgt) else None,
                     tgt_rdi_cov=float(np.isfinite(F['rdi'][tgt]).mean()) if len(tgt) else None,
                     top20_roic_cov=float(np.isfinite(F['roic'][top]).mean()) if len(top) else None,
                     tgt_roic_low3=int(np.nansum(F['roic_pct'][tgt] <= 1 / 3)) if len(tgt) else 0, tgt_roic_neg=int(np.nansum(F['roic'][tgt] < 0)) if len(tgt) else 0,
                     tgt_rd_low3=int(np.sum(F['rd_ind'][tgt] & (np.nan_to_num(F['rdi_pct'][tgt], nan=9) <= 1 / 3))) if len(tgt) else 0,
                     n_rd_ind_univ=int((u & F['rd_ind']).sum()),
                     age_med_x=float(np.nanmedian(mx['age_days'][u])), age_med_r=float(np.nanmedian(mr['age_days'][u])),
                     fd_share_x=float(mx['used_filing_date'][u & np.isfinite(mx['kq'])].mean()), fd_share_r=float(mr['used_filing_date'][u & np.isfinite(mr['kq'])].mean()),
                     tgt_age_x=[float(v) for v in mx['age_days'][tgt]], tgt_since_x=[float(v) for v in mx['since_avail'][tgt]],
                     ic_le0_univ=int((F['ic_le0'] & u).sum()),
                     spearman_roic_ic2=float(pd.Series(F['roic'][u]).corr(pd.Series(F['roic2'][u]), method='spearman'))))
DF = pd.DataFrame(rows)
tr = DF[(DF['date'] > str(TA.date())) & (DF['date'] <= str(TB.date()))]; va = DF[DF['date'] > str(TB.date())]
agex = np.concatenate([np.array(v, float) for v in DF['tgt_age_x']]) if len(DF) else np.array([])
sincex = np.concatenate([np.array(v, float) for v in DF['tgt_since_x']]) if len(DF) else np.array([])
# 抽查：2330 台積電、2408 南亞科、2317 鴻海 在幾個訊號日的 ROIC／研發強度
spot = []
for code in ('2330', '2408', '2317', '3008', '1301'):
    if code not in set(map(str, P.COLS)):
        continue
    j = list(map(str, P.COLS)).index(code)
    for x in S0['info'][::12]:
        F = FT.get(x['k'])
        spot.append(dict(code=code, date=x['sig_date'], kq=F['mx']['kq'][j], roic=F['roic'][j], roic_pct=F['roic_pct'][j], rdi=F['rdi'][j], rd_ind=bool(F['rd_ind'][j]),
                         since_avail=F['mx']['since_avail'][j], used_fd=bool(F['mx']['used_filing_date'][j])))
dc = dict(
    timing=dict(rule='季 kq 可用 ⇔ filing_dates 該季所有文件最早上傳「日期」< 訊號日；無公告日 → 法定期限 < 訊號日（＝期限後第一個交易日起）。由季底 < 訊號日的最新一季往回最多 4 季，取第一個可用且有資料者。',
                n_checked_stock_signal=int(nchk), violations_used_before_announce=int(viol), skipped_newer_available_quarter=int(skipped_newer),
                tgt_age_days_median=float(np.nanmedian(agex)), tgt_age_days_p90=float(np.nanpercentile(agex, 90)),
                tgt_days_since_announce_median=float(np.nanmedian(sincex)), tgt_days_since_announce_min=float(np.nanmin(sincex)),
                univ_share_using_filing_date_x=dict(train=float(tr['fd_share_x'].mean()), valid=float(va['fd_share_x'].mean())),
                univ_share_using_filing_date_r=dict(train=float(tr['fd_share_r'].mean()), valid=float(va['fd_share_r'].mean())),
                note='TTM 用到的去年季、四季前 IC 都是同一檔更早的季，公告日必早於本季；fs_xbrl／rd_hist 可能含更正後數字（無版本史）。'),
    coverage=dict(train=dict(univ_roic=float(tr['univ_roic_cov'].mean()), univ_rdi=float(tr['univ_rdi_cov'].mean()), tgt_roic=float(tr['tgt_roic_cov'].mean()),
                             tgt_rdi=float(tr['tgt_rdi_cov'].mean()), top20_roic=float(tr['top20_roic_cov'].mean()), n_rd_ind_univ_median=float(tr['n_rd_ind_univ'].median())),
                  valid=dict(univ_roic=float(va['univ_roic_cov'].mean()), univ_rdi=float(va['univ_rdi_cov'].mean()), tgt_roic=float(va['tgt_roic_cov'].mean()),
                             tgt_rdi=float(va['tgt_rdi_cov'].mean()), top20_roic=float(va['top20_roic_cov'].mean()), n_rd_ind_univ_median=float(va['n_rd_ind_univ'].median()))),
    current_list_flags=dict(train=dict(n_tgt=int(tr['n_tgt'].sum()), roic_low3=int(tr['tgt_roic_low3'].sum()), roic_neg=int(tr['tgt_roic_neg'].sum()), rd_low3=int(tr['tgt_rd_low3'].sum())),
                            valid=dict(n_tgt=int(va['n_tgt'].sum()), roic_low3=int(va['tgt_roic_low3'].sum()), roic_neg=int(va['tgt_roic_neg'].sum()), rd_low3=int(va['tgt_rd_low3'].sum()))),
    ic_definition=dict(used='IC＝權益總計＋非流動負債−現金（上游無借款科目；流動負債全視為營運負債）', ic_le0_univ_median=float(DF['ic_le0_univ'].median()),
                       spearman_vs_IC2_all_liabilities_median=float(DF['spearman_roic_ic2'].median()), spearman_vs_IC2_min=float(DF['spearman_roic_ic2'].min())),
    spot_check=spot, per_signal=DF.drop(columns=['tgt_age_x', 'tgt_since_x']).to_dict('records'))
assert viol == 0 and skipped_newer == 0, ('時點檢查失敗', viol, skipped_newer)

# ---------------- (3) 各格只數筆數與曝險
counts = {}
inwin = lambda d, a, b: (d > a) & (d <= b)
for c in L.CELL_ORDER:
    Sc, rec = L.apply_cell(P, U, RT, S0, FT, c)
    nv, lgc, stc = L.sim(P, Sc, U)
    f = stc['stockfrac']
    rm, ad = L.rec_sets(rec)
    kd = lambda kk: P.IDX[kk]
    counts[c] = dict(n_positions=int(len(lgc)), avg_stockfrac=float(np.nanmean(f.to_numpy())), avg_stockfrac_train=float(np.nanmean(f.loc[TA:TB].to_numpy())),
                     avg_stockfrac_valid=float(np.nanmean(f.loc[TB:DE].to_numpy())),
                     n_removed_train=int(sum(1 for j, k in rm if TA < kd(k) <= TB)), n_removed_valid=int(sum(1 for j, k in rm if kd(k) > TB)),
                     n_added_train=int(sum(1 for j, k in ad if TA < kd(k) <= TB)), n_added_valid=int(sum(1 for j, k in ad if kd(k) > TB)),
                     months_changed=int(sum(1 for r in rec if r['removed'] or r['added'])))
    del Sc, nv, lgc, stc; gc.collect()
    print(c, counts[c], flush=True)
dc['cell_counts_shift0_std（只數筆數與持股比例，未算報酬）'] = counts
out['meta'] = dict(runtime_s=round(time.time() - t0, 1), maxrss_mb=rss())
dc['meta'] = out['meta']
(HERE / 'step0.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
(HERE / 'data_check.json').write_text(json.dumps(dc, ensure_ascii=False, indent=1, default=str))
print(json.dumps({k: v for k, v in dc.items() if k not in ('per_signal', 'spot_check')}, ensure_ascii=False, indent=1, default=str))
print(out['meta'])
