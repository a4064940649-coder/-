#!/usr/bin/env python3
"""S109 第 0 步：原樣重現正式基準（2015-07 起全期 34.46%、2019 起 48.86%、381 筆、與 navs_official 逐日差 0、20 條路徑中位數 46.42%）；
驗收 A2：make_signal_f(mode=None) 與 make_signal_s10 的 sig／rank／X／sigrows／info.k 相同；A3：三格 X、sigrows 不變；F3 的 sig 與現行相同。
只數「名單內首次／連續檔數、各格部位數、平均持股比例、F3 與現行買進不同的筆數」——不印、不存任何變體的報酬。
用法：python3 -I -B step0.py  → step0.json"""
import sys, json, time, resource, gc
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import s109lib as L
from s109lib import stlib, s10lib
t0 = time.time(); rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
P, U, RT = L.load()
D0, DE = P.IDX[P.t0], P.IDX[-1]
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
D19 = lastb('2019-01-01'); TA, TB = lastb('2016-02-01'), lastb('2022-01-01')
out = dict(panel=dict(T=int(P.T), N=int(P.N), start=str(D0.date()), end=str(DE.date())), target=L.TARGET)
paths = {}; counts = {}
inwin = lambda d, a, b: (d > a) & (d <= b)
for s in L.SHIFTS:
    S = L.signal(P, U, RT, s)
    if s == 0:
        S10 = s10lib.make_signal_s10(P, U, RT, shift=0)
        a2 = bool(np.array_equal(S['sig'], S10['sig']) and np.array_equal(S['rank'], S10['rank'], equal_nan=True) and np.array_equal(S['X'], S10['X'])
                  and np.array_equal(S['sigrows'], S10['sigrows']) and [x['k'] for x in S['info']] == [x['k'] for x in S10['info']])
        nav, lg, st = L.sim(P, S10, U)
        cl = lg[lg['why'] != 'open_end']
        ref = pd.read_csv('/home/user/-/xq_scripts/site/navs_official.csv.gz', index_col=0, parse_dates=True)['E0|W10_70']
        mine = nav.round(2); same = bool(mine.index.equals(ref.index))
        sf = st['stockfrac']
        # 名單內首次／連續檔數（訓練窗、驗證窗）
        inf = pd.DataFrame(S['info']); inf['d'] = pd.to_datetime(inf['sig_date'])
        tr = inf[(inf['d'] > TA) & (inf['d'] <= TB)]; va = inf[inf['d'] > TB]
        ff = L.fresh_flag(lg, S)
        out['std'] = dict(since2019=stlib.cagr(nav, D19, DE), full=stlib.cagr(nav, D0, DE), maxdd=stlib.maxdd(nav, D0, DE), n_closed=int(len(cl)), n_all=int(len(lg)),
                          nav_same_index=same, nav_max_abs_diff=float((mine - ref).abs().max()) if same else None, n_signal_months=len(S['info']),
                          avg_stockfrac=float(np.nanmean(sf.to_numpy())), avg_stockfrac_train=float(np.nanmean(sf.loc[TA:TB].to_numpy())), avg_stockfrac_valid=float(np.nanmean(sf.loc[TB:DE].to_numpy())))
        out['list_counts（名單檔數，不含報酬）'] = dict(
            train=dict(n_months=int(len(tr)), n_names=int(tr['n_orig'].sum()), n_fresh=int(tr['n_fresh'].sum()), n_cont=int((tr['n_orig'] - tr['n_fresh']).sum())),
            valid=dict(n_months=int(len(va)), n_names=int(va['n_orig'].sum()), n_fresh=int(va['n_fresh'].sum()), n_cont=int((va['n_orig'] - va['n_fresh']).sum())),
            trades_current_all=dict(n=int(len(lg)), n_fresh=int(ff.sum()), n_cont=int((~ff).sum())),
            trades_current_train=dict(n=int(inwin(lg['sig_date'], TA, TB).sum()), n_fresh=int((ff & inwin(lg['sig_date'], TA, TB).to_numpy()).sum())))
        out['A2_signal_copy_identical'] = a2
        keyC = set(zip(lg['j'], lg['sig_t']))
        del S10
        for c in L.CELLS:
            Sc = L.signal(P, U, RT, 0, c)
            nv, lgc, stc = L.sim(P, Sc, U, cell=c)
            f = stc['stockfrac']
            keyF = set(zip(lgc['j'], lgc['sig_t']))
            o = dict(n_positions=int(len(lgc)), avg_stockfrac=float(np.nanmean(f.to_numpy())), avg_stockfrac_train=float(np.nanmean(f.loc[TA:TB].to_numpy())), avg_stockfrac_valid=float(np.nanmean(f.loc[TB:DE].to_numpy())),
                     n_positions_train=int(inwin(lgc['sig_date'], TA, TB).sum()), n_positions_valid=int((lgc['sig_date'] > TB).sum()), noslot=int(stc['noslot']),
                     n_entries_not_in_current=int(len(keyF - keyC)), n_current_entries_dropped=int(len(keyC - keyF)),
                     A3_X_unchanged=bool(np.array_equal(Sc['X'], S['X']) and np.array_equal(Sc['sigrows'], S['sigrows'])))
            if c == 'F3':
                o['A3_sig_same_as_current'] = bool(np.array_equal(Sc['sig'], S['sig']))
            counts[c] = o
            del Sc, nv, lgc, stc; gc.collect()
        del nav, lg, st
    for cap in L.CAPS:
        nav = L.sim(P, S, U, cap=cap)[0]
        paths[f'{int(cap/1e4)}萬|+{s}'] = stlib.cagr(nav, D19, DE); del nav
    del S; gc.collect()
out['paths_since2019'] = paths; out['paths_median'] = float(np.median(list(paths.values())))
out['variant_counts_shift0_std（只數筆數與持股比例，未算報酬）'] = counts
a = out['std']
out['acceptance'] = dict(since2019=abs(a['since2019'] - L.TARGET['since2019']) < 1e-9, full=abs(a['full'] - L.TARGET['full']) < 1e-9, maxdd=abs(a['maxdd'] - L.TARGET['maxdd']) < 1e-9,
                         n_closed=a['n_closed'] == 381, nav_diff0=a['nav_max_abs_diff'] == 0, paths_median=abs(out['paths_median'] - L.TARGET['paths_median']) < 1e-9,
                         A2=out['A2_signal_copy_identical'], A3=all(v['A3_X_unchanged'] for v in counts.values()) and counts['F3']['A3_sig_same_as_current'])
out['acceptance']['pass'] = bool(all(out['acceptance'].values()))
out['meta'] = dict(runtime_s=round(time.time() - t0, 1), maxrss_mb=rss())
(HERE / 'step0.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print(json.dumps({k: out[k] for k in ('panel', 'std', 'paths_median', 'acceptance', 'list_counts（名單檔數，不含報酬）', 'meta')}, ensure_ascii=False, default=str))
for c, v in counts.items():
    print(c, v)
assert out['acceptance']['pass'], '基準重現或驗收失敗'
