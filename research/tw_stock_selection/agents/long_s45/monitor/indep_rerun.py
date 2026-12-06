#!/usr/bin/env python3
"""MON-31 獨立重算（LONG-S45 C2／B3）。python3 -I -B indep_rerun.py
不 import run_long_s45.py、不用 longtool.run()／_STATE['U'] 替換機制：
  面板＝longtool.panel()（只為載入同一份連續面板），v3 漲跌停陣列＝longtool._set_version('v3')；SURGE 排名＝longtool.surge_rt('B2')（與股池無關）。
  股池＝自己由 P.AMT／P.listed 重算 V60（尾隨 60 日、min_periods 60）後套公式；
  訊號＝s10lib.make_signal_s10（原檔）＋variant_S('E0')；引擎＝s10lib.simulate_s10（原檔，非 longtool 字串替換版 simulate_lt）。
  年化（245 日）、MDD、七段空頭由本檔自寫函式計算，不用 longlib。
輸出：monitor/indep_rerun.json"""
import sys, json, time, resource, gzip
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; S45 = HERE.parent; AG = S45.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T
from longtool import K, COSTS
from s75lib import s10lib, s4lib
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
t0 = time.time()
P, U0 = T.panel(); T._set_version('v3')
RT = T.surge_rt('B2')
INNOV, _ = s4lib.innov_panel(P)
out = {}
# ---- B3：V60 自己重算（尾隨窗）＋前視檢查
amt = np.where(P.listed, np.nan_to_num(P.AMT), np.nan)
V60 = pd.DataFrame(amt).rolling(60, min_periods=60).mean().to_numpy()
out['V60_equal_panel'] = bool(np.allclose(V60, P.V60, rtol=0, atol=1e-6, equal_nan=True))
rng = np.random.default_rng(31); chk = []
for _ in range(12):
    t = int(rng.integers(P.t0, P.T)); j = int(rng.choice(np.flatnonzero(np.isfinite(P.V60[t]))))
    man = float(np.mean(amt[t - 59:t + 1, j]))           # 只用 t-59..t（含當日收盤後已知的成交金額）
    chk.append(dict(date=str(P.IDX[t].date()), code=str(P.COLS[j]), V60=float(P.V60[t, j]), manual_trailing=man, equal=bool(abs(man - P.V60[t, j]) < 1e-3)))
out['V60_spot'] = chk
def U_of(adv, px):
    return (V60 >= adv) & (P.C >= px) & P.has & P.not91[None, :] & (P.MK == 1) & ~INNOV
out['U_cur_equal_U0'] = bool(np.array_equal(U_of(1e7, 10.0), U0))
# ---- 自寫統計
def seg(nav, a, b):
    idx = nav.index; pa, pb = pd.Period(a, 'M'), pd.Period(b, 'M')
    w = idx[(idx >= pa.to_timestamp()) & (idx <= pb.to_timestamp(how='end'))]
    pre = idx[idx < w[0]]; d0 = pre[-1] if len(pre) else w[0]
    s = nav.loc[d0:w[-1]]; n = len(s) - 1
    cagr = (s.iloc[-1] / s.iloc[0]) ** (245 / n) - 1
    mdd = float((s / s.cummax() - 1).min())
    return float(cagr), mdd
BEAR = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'), '2018': ('2018-01-01', '2018-12-31'),
        '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'), '2024-07～2025-04': ('2024-07-01', '2025-04-30')}
def bears(nav):
    return {k: float((nav.loc[a:b] / nav.loc[a:b].cummax() - 1).min()) for k, (a, b) in BEAR.items()}
SEG = {'train': ('2008-01', '2018-12'), 'valid': ('2019-01', '2026-10'), 'full': ('2008-01', '2026-10')}
def sim(U, shift=0, capital=1e6, cost='strict', cap_pct=0.05):
    sg = s10lib.make_signal_s10(P, U, RT, shift=shift)
    S2, ekw = s10lib.variant_S(sg, 'E0'); assert not ekw
    nav, lg, st = s10lib.simulate_s10(P, S2, U, cost=COSTS[cost], capital=capital, cap_pct=cap_pct, sat_w=0.7, sizing='W10', lock=False, band=0.10, slots=10)
    return nav, lg, st, sg
R = json.loads((S45 / 'results.json').read_text())
fam = pd.read_csv(S45 / 'navs_family.csv.gz', index_col=0, parse_dates=True)
base = pd.read_csv(AG / 'long_base_v3' / 'base_daily_v3.csv.gz', index_col=0, parse_dates=True)['navC']
# ---- 自己的管線跑現行格：應與 long_base_v3 逐日到分相同
nav, lg, st, sg = sim(U0)
out['current_vs_base_v3'] = dict(same_index=bool(nav.index.equals(base.index)), n_diff_cents=int((nav.round(2).values != base.round(2).values).sum()),
                                 max_abs=float((nav - base).abs().max()))
del nav, lg, st, sg
# ---- 非現行格
def check_cell(cid, adv, px, paths):
    U = U_of(adv, px); o = {'paths': {}}
    for cap, s in paths:
        key = f'{int(cap / 1e4)}萬|+{s}'
        nav, lg, st, sg = sim(U, shift=s, capital=cap)
        col = fam[f'{cid}|{key}']
        mine = {k: seg(nav, a, b) for k, (a, b) in SEG.items()}
        rp = R['paths'][cid][key]
        d = dict(n_days=len(nav), n_diff_cents_vs_navs_family=int((nav.round(2).values != col.values).sum()), max_abs_vs_family=float((nav - col).abs().max()),
                 final_mine=float(nav.iloc[-1]), final_results=rp['final'])
        for k in SEG:
            d[k] = dict(cagr_mine=mine[k][0], cagr_results=rp[k]['CAGR'], diff_pp=(mine[k][0] - rp[k]['CAGR']) * 100,
                        mdd_mine=mine[k][1], mdd_results=rp[k]['maxDD'], mdd_diff_pp=(mine[k][1] - rp[k]['maxDD']) * 100)
        if s == 0 and cap == 1e6:
            bm = bears(nav); d['bears'] = {k: dict(mine=bm[k], results=rp['bears'][k], diff_pp=(bm[k] - rp['bears'][k]) * 100) for k in BEAR}
            # 股池條件抽查：每筆買進的訊號日 k＝ent_t−1（同引擎 cand＝sig[t−1] & U[t−1]）
            e = lg['ent_t'].to_numpy().astype(int); j = lg['j'].to_numpy().astype(int); k = e - 1
            d['buys'] = dict(n=int(len(lg)), all_V60_ge_adv=bool((V60[k, j] >= adv).all()), all_C_ge_px=bool((P.C[k, j] >= px).all()),
                             all_in_cellU=bool(U[k, j].all()), n_outside_current_U=int((~U0[k, j]).sum()),
                             min_V60=float(V60[k, j].min()), min_C=float(P.C[k, j].min()))
            # 訊號名單裡每一檔在訊號日都在該格股池
            sig = sg['sig']; kk, jj = np.nonzero(sig)
            d['signal_all_in_cellU'] = bool(U[kk, jj].all()); d['signal_n'] = int(len(kk)); d['signal_n_outside_current_U'] = int((~U0[kk, jj]).sum())
        o['paths'][key] = d
        del nav, lg, st, sg
    return o
out['A300_P5'] = check_cell('A300_P5', 3e6, 5.0, [(c, s) for s in (0, 1, 2, 3) for c in K.CAPS])
out['A3000_P20'] = check_cell('A3000_P20', 3e7, 20.0, [(c, s) for s in (0, 1, 2, 3) for c in K.CAPS])
out['A500_P20'] = check_cell('A500_P20', 5e6, 20.0, [(1e6, 0), (2e6, 3)])
for cid in ('A300_P5', 'A3000_P20'):
    ps = out[cid]['paths']
    for sg_ in ('train', 'valid', 'full'):
        mm = float(np.median([ps[p][sg_]['cagr_mine'] for p in ps]))
        out[cid][f'median20_{sg_}'] = dict(mine=mm, results=R['cells'][cid]['path_median'][sg_], diff_pp=(mm - R['cells'][cid]['path_median'][sg_]) * 100)
# ---- ×2 成本主路徑（A3000_P20）
nav, lg, st, sg = sim(U_of(3e7, 20.0), cost='strict_x2')
out['A3000_P20_x2_main'] = dict(n_diff_cents=int((nav.round(2).values != fam['A3000_P20|x2|100萬|+0'].values).sum()))
del nav, lg, st, sg
# ---- 容量：1,000 萬、無上限、位移 0（現行與 A300_P5）＋帳戶規模
cap = {}
for cid, adv, px in (('A1000_P10', 1e7, 10.0), ('A300_P5', 3e6, 5.0), ('A3000_P20', 3e7, 20.0)):
    nav, lg, st, sg = sim(U_of(adv, px), capital=1e7, cap_pct=0.0)
    e = lg['ent_t'].to_numpy().astype(int); j = lg['j'].to_numpy().astype(int)
    part = lg['shares'].to_numpy() * P.O[e, j] / P.AMT[e, j]; ed = pd.DatetimeIndex(P.IDX[e])
    def g5(m): return float((part[m] > 0.05).mean())
    acct = {d: float(nav.loc[:d].iloc[-1]) for d in ('2008-01-02', '2015-06-30', '2018-12-28', '2019-12-31', '2021-12-30', '2023-12-29', '2024-12-31', '2026-10-22')}
    yrs = {}
    for y in range(2008, 2027):
        m = ed.year == y
        if m.any():
            yrs[y] = dict(n=int(m.sum()), gt5=g5(m))
    s2015 = ed >= '2015-07-01'
    cap[cid] = dict(n_buy=int(len(part)), gt5_full=g5(np.ones(len(part), bool)), gt5_train=g5(ed < '2019-01-01'), gt5_valid=g5(ed >= '2019-01-01'),
                    gt5_from_2015_07=g5(s2015), results_gt5_full=R['cells'][cid]['capacity']['1000萬|cap0.00']['participation_day']['full']['gt5pct'],
                    account_value=acct, by_year=yrs)
    del nav, lg, st, sg
out['capacity'] = cap
out['runtime_s'] = round(time.time() - t0, 1); out['maxrss_mb'] = rss()
(HERE / 'indep_rerun.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps({k: v for k, v in out.items() if k not in ('A300_P5', 'A3000_P20', 'A500_P20', 'capacity', 'V60_spot')}, ensure_ascii=False))
print('done', out['runtime_s'], 's', out['maxrss_mb'], 'MB')
