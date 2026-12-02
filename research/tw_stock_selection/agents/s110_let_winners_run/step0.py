#!/usr/bin/env python3
"""S110 第 0 步（登記前）：
(1) 原樣重現正式基準（2015-07 起全期 34.46%、2019 起 48.86%、381 筆、與 navs_official 逐日差 0、20 條路徑中位數 46.42%）；
(2) 驗收 A1：s110sim.simulate_u(wr=None) 與 s10lib.simulate_s10 逐日逐筆相同；A2：s110core.make_signal 與 make_signal_s10 的 sig／rank／X／sigrows 相同；
    A3：keep_ma60 ＝ fin & F_MA60 且 E0 續抱名單 ⊆ keep_top40；F_MA20 定義檢查；
(3) 描述（不計入試驗、只用訓練期 2016-02～2021-12 的訊號日）：現行標準路徑（及 4 個位移）在訊號日因「掉出前 20 名」被標記出場、但當天仍在季線上（且在股池、SURGE 有值）的部位，
    依出場時浮盈（g − 1）分組 <0、0～30%、30～60%、≥60%，看出場後 1／2 期（訊號日收盤 → 下一／下二個訊號日收盤，還原收盤）的報酬與對 0050 超額；
    另列「同時跌破季線」者作對照；
(4) 各格（標準路徑）只數筆數、放寬續抱次數、平均持股比例——不印、不存任何變體的報酬。
用法：python3 -I -B step0.py → step0.json"""
import sys, json, time, resource, gc
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import s110lib as L
from s110lib import stlib, s10lib, COSTS
import s110sim
t0 = time.time(); rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
P, U, RT = L.load()
D0, DE = P.IDX[P.t0], P.IDX[-1]
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
D19 = lastb('2019-01-01'); TA, TB = lastb('2016-02-01'), lastb('2022-01-01')
out = dict(panel=dict(T=int(P.T), N=int(P.N), start=str(D0.date()), end=str(DE.date())), target=L.TARGET)
paths = {}; counts = {}; desc_rows = []
kw = dict(sat_w=0.7, sizing='W10', lock=False, cost=COSTS['strict'], capital=1e6)
E50 = P.E50; G = P.G


def describe_rows(S, fl, s):
    sk = np.flatnonzero(S['sigrows'])
    for r in fl.itertuples():
        t, j = int(r.t), int(r.j)
        d = P.IDX[t]
        if not (TA < d <= TB):
            continue
        i = int(np.searchsorted(sk, t))
        assert sk[i] == t
        fin = bool(S['fin'][t][j]); ma = bool(P.F_MA60[t, j])
        o = dict(shift=s, t=t, date=str(d.date()), code=str(P.COLS[j]), gain=float(r.gain), fin=fin, above_ma60=ma)
        for h in (1, 2):
            if i + h < len(sk):
                t2 = int(sk[i + h])
                g2 = G[t2, j]
                if not np.isfinite(g2):                       # 期間下市／停牌：用 t2 前最後一個有效還原收盤
                    col = G[t:t2 + 1, j]; ok = np.flatnonzero(np.isfinite(col)); g2 = col[ok[-1]] if len(ok) else np.nan
                rr = g2 / G[t, j] - 1; rb = E50[t2] / E50[t] - 1
                o[f'ret{h}'] = float(rr); o[f'ex{h}'] = float(rr - rb)
        desc_rows.append(o)


for s in L.SHIFTS:
    S = L.signal(P, U, RT, s)
    if s == 0:
        S10 = s10lib.make_signal_s10(P, U, RT, shift=0)
        a2 = bool(np.array_equal(S['sig'], S10['sig']) and np.array_equal(S['rank'], S10['rank'], equal_nan=True) and np.array_equal(S['X'], S10['X'])
                  and np.array_equal(S['sigrows'], S10['sigrows']) and [x['k'] for x in S['info']] == [x['k'] for x in S10['info']])
        a3 = all(np.array_equal(S['keep_ma60'][k], S['fin'][k] & P.F_MA60[k]) and not (~S['X'][k] & ~S['keep_top40'][k]).any()
                 and S['keep_top40'][k].sum() == min(40, S['keep_ma60'][k].sum()) for k in S['keep_ma60'])
        ma20 = stlib.rmean(P.G, 20)
        with np.errstate(invalid='ignore'):
            a3 = bool(a3 and np.array_equal(P.F_MA20, P.G > ma20)); del ma20
        nav, lg, st = L.sim(P, S10, U)
        cl = lg[lg['why'] != 'open_end']
        ref = pd.read_csv('/home/user/-/xq_scripts/site/navs_official.csv.gz', index_col=0, parse_dates=True)['E0|W10_70']
        mine = nav.round(2); same = bool(mine.index.equals(ref.index))
        sf = st['stockfrac']
        out['std'] = dict(since2019=stlib.cagr(nav, D19, DE), full=stlib.cagr(nav, D0, DE), maxdd=stlib.maxdd(nav, D0, DE), n_closed=int(len(cl)), n_all=int(len(lg)),
                          nav_same_index=same, nav_max_abs_diff=float((mine - ref).abs().max()) if same else None, n_signal_months=len(S['info']),
                          avg_stockfrac=float(np.nanmean(sf.to_numpy())), avg_stockfrac_train=float(np.nanmean(sf.loc[TA:TB].to_numpy())), avg_stockfrac_valid=float(np.nanmean(sf.loc[TB:DE].to_numpy())),
                          hold_periods=L.hold_periods(lg, S['sigrows']), top5pct=L.top5_share(lg))
        n2, l2, s2 = s110sim.simulate_u(P, S, U, **kw)
        cols = ['j', 'sig_t', 'ent_t', 'exit_t', 'cost', 'proceeds', 'why', 'shares']
        a1 = bool(np.array_equal(nav.to_numpy(), n2.to_numpy(), equal_nan=True) and lg[cols].equals(l2[cols]))
        out['A1_sim_copy_identical'] = a1; out['A2_signal_copy_identical'] = a2; out['A3_keep_lists'] = a3
        del n2, l2, S10
        for c in L.CELLS:
            nv, lgc, stc = L.sim(P, S, U, cell=c)
            f = stc['stockfrac']; fl = stc['flaglog']
            counts[c] = dict(n_positions=int(len(lgc)), avg_stockfrac=float(np.nanmean(f.to_numpy())), avg_stockfrac_train=float(np.nanmean(f.loc[TA:TB].to_numpy())),
                             avg_stockfrac_valid=float(np.nanmean(f.loc[TB:DE].to_numpy())), wr_checks=int(stc['wr_checks']), wr_saved=int(stc['wr_saved']),
                             wr_extra_exit=int(stc['wr_extra_exit']), hold_periods_mean=L.hold_periods(lgc, S['sigrows'])['mean'], noslot=int(stc['noslot']))
            del nv, lgc, stc; gc.collect()
        del nav, lg, st
    n3, l3, s3 = s110sim.simulate_u(P, S, U, **kw)               # 描述用：現行（wr=None）每個位移 100 萬
    describe_rows(S, s3['flaglog'], s)
    del n3, l3, s3
    for cap in L.CAPS:
        nav = L.sim(P, S, U, cap=cap)[0]
        paths[f'{int(cap/1e4)}萬|+{s}'] = stlib.cagr(nav, D19, DE); del nav
    del S; gc.collect()
out['paths_since2019'] = paths; out['paths_median'] = float(np.median(list(paths.values())))
out['variant_counts_shift0_std（只數筆數與持股比例，未算報酬）'] = counts

# ---- 描述統計
D = pd.DataFrame(desc_rows)
D.to_csv(HERE / 'describe_train_exits.csv.gz', index=False)
bins = [(-np.inf, 0.0, '<0'), (0.0, 0.30, '0~30%'), (0.30, 0.60, '30~60%'), (0.60, np.inf, '>=60%')]


def grp(x):
    o = dict(n=int(len(x)))
    for h in (1, 2):
        y = x[f'ex{h}'].dropna(); r = x[f'ret{h}'].dropna()
        if len(y):
            o[f'p{h}'] = dict(n=int(len(y)), ret_mean=float(r.mean()), ret_median=float(r.median()), ex_mean=float(y.mean()), ex_median=float(y.median()),
                              ex_win=float((y > 0).mean()), ex_t=float(y.mean() / (y.std(ddof=1) / np.sqrt(len(y)))) if len(y) > 2 else None)
    return o


desc = {}
for lab, sub in (('shift0', D[D['shift'] == 0]), ('shift0_3_pooled', D)):
    o = {}
    a = sub[sub['fin'] & sub['above_ma60']]
    for lo, hi, nm in bins:
        o[f'rank_drop_above_ma60|{nm}'] = grp(a[(a['gain'] >= lo) & (a['gain'] < hi)])
    o['rank_drop_above_ma60|all'] = grp(a)
    o['rank_drop_above_ma60|>=30%'] = grp(a[a['gain'] >= 0.30]); o['rank_drop_above_ma60|>=50%'] = grp(a[a['gain'] >= 0.50])
    b = sub[~sub['above_ma60']]
    o['below_ma60（對照）|all'] = grp(b); o['below_ma60（對照）|>=30%'] = grp(b[b['gain'] >= 0.30])
    o['not_fin（離開股池／SURGE 缺值）|all'] = grp(sub[sub['above_ma60'] & ~sub['fin']])
    desc[lab] = o
out['describe_train'] = dict(note='訓練期訊號日（2016-01-30 < 訊號日 ≤ 2021-12-30）現行被標記出場的部位；浮盈＝g−1（進場日開盤起含息、未扣成本）；後續報酬＝訊號日收盤 → 下 1／2 個訊號日收盤（還原收盤；0050 官方含息）。不計入試驗。',
                             groups=desc)
a = out['std']
out['acceptance'] = dict(since2019=abs(a['since2019'] - L.TARGET['since2019']) < 1e-9, full=abs(a['full'] - L.TARGET['full']) < 1e-9, maxdd=abs(a['maxdd'] - L.TARGET['maxdd']) < 1e-9,
                         n_closed=a['n_closed'] == 381, nav_diff0=a['nav_max_abs_diff'] == 0, paths_median=abs(out['paths_median'] - L.TARGET['paths_median']) < 1e-9,
                         A1=out['A1_sim_copy_identical'], A2=out['A2_signal_copy_identical'], A3=out['A3_keep_lists'])
out['acceptance']['pass'] = bool(all(out['acceptance'].values()))
out['meta'] = dict(runtime_s=round(time.time() - t0, 1), maxrss_mb=rss())
(HERE / 'step0.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print(json.dumps({k: out[k] for k in ('panel', 'std', 'paths_median', 'acceptance', 'meta')}, ensure_ascii=False, default=str))
for c, v in counts.items():
    print(c, v)
print(json.dumps(desc, ensure_ascii=False, indent=0))
assert out['acceptance']['pass'], '基準重現或驗收失敗'
