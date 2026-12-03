#!/usr/bin/env python3
"""R110 主跑：step0 基準核對＋重疊率＋E_k（k=5,10）20 條路徑。用法：python3 -I -B run.py → step0.json、my_numbers.json"""
import sys, json, time, resource
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r110lib as L
t0 = time.time(); rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
P, U, RT = L.load()
from s19lib import s10lib, stlib, COSTS
D0, DE = P.IDX[P.t0], P.IDX[-1]
D19 = P.IDX[P.IDX < pd.Timestamp('2019-01-01')][-1]
ST = int(np.searchsorted(P.IDX.values, D19.to_datetime64())); assert ST == 980
cols = ['j', 'sig_t', 'ent_t', 'exit_t', 'cost', 'proceeds', 'why', 'shares']
SIG = {s: s10lib.make_signal_s10(P, U, RT, shift=s) for s in L.SHIFTS}

def off(S, cap):
    return s10lib.simulate_s10(P, S, U, sat_w=0.7, sizing='W10', lock=False, cost=COSTS['strict'], capital=cap)

# ---- step0 ----
s0 = {}; paths = {}; ident = []
for s in L.SHIFTS:
    for cap in L.CAPS2015:
        n1, l1, _ = off(SIG[s], cap)
        paths[f'{int(cap/1e4)}萬|+{s}'] = stlib.cagr(n1, D19, DE)
        if s == 0 and cap == 1e6:
            ref = pd.read_csv('/home/user/-/xq_scripts/site/navs_official.csv.gz', index_col=0, parse_dates=True)['E0|W10_70']
            mine = n1.round(2); cl = l1[l1['why'] != 'open_end']
            s0['std'] = dict(since2019=stlib.cagr(n1, D19, DE), full=stlib.cagr(n1, D0, DE), n_closed=int(len(cl)),
                             nav_same_index=bool(mine.index.equals(ref.index)), nav_max_abs_diff=float((mine - ref).abs().max()))
        if cap in (6e5, 1e6):   # 抽驗自複製引擎（start_t=None）
            n2, l2, _ = L.simulate_lot(P, SIG[s], U, lot='Z0', capital=cap, sweep_min=20000.0)
            ident.append(bool(np.array_equal(n1.to_numpy(), n2.to_numpy(), equal_nan=True) and l1[cols].equals(l2[cols])))
s0['paths_median'] = float(np.median(list(paths.values()))); s0['paths_since2019'] = paths
s0['copy_identical_8paths'] = bool(all(ident))
a = s0['std']
s0['acceptance'] = dict(since2019=abs(a['since2019'] - L.TARGET['since2019']) < 1e-9, full=abs(a['full'] - L.TARGET['full']) < 1e-9,
                        n_closed=a['n_closed'] == 381, nav_diff0=a['nav_same_index'] and a['nav_max_abs_diff'] == 0,
                        paths_median=abs(s0['paths_median'] - L.TARGET['paths_median']) < 1e-9, copy=s0['copy_identical_8paths'])
s0['acceptance']['pass'] = bool(all(s0['acceptance'].values()))
(HERE / 'step0.json').write_text(json.dumps(s0, ensure_ascii=False, indent=1, default=str))
print('step0', s0['acceptance'], f'{time.time()-t0:.0f}s', flush=True)
assert s0['acceptance']['pass']

# ---- 試算列 ----
TR = {(kb, s): L.trial_rows(P, U, RT, kb, shift=s) for kb in (5, 10) for s in L.SHIFTS}
out = dict(step0_pass=True, overlap={}, E={}, meta={})
# 檢查：試算營收月＝正式月的上一個月
chk = {}
for (kb, s), tr in TR.items():
    bad = [r for r in tr if r['m_trial'] is not None and pd.Period(r['m_trial']) != pd.Period(r['m_off']) - 1]
    chk[f'k{kb}|+{s}'] = dict(n=len(tr), n_trial_ok=sum(r['keep20'] is not None for r in tr), n_rev_not_prev_month=len(bad),
                              examples=[(r['m_off'], r['m_trial'], str(P.IDX[r['d']].date())) for r in bad[:5]])
out['meta']['trial_rev_month_check'] = chk

# ---- 1) 重疊率（位移 0；訊號日 2015-07-01～2026-10-31）----
for s in L.SHIFTS:
    RQ = SIG[s]['RQ']
    for kb in (5, 10):
        rows = []
        for r in TR[(kb, s)]:
            dk = P.IDX[r['k']]
            if not (pd.Timestamp('2015-07-01') <= dk <= pd.Timestamp('2026-10-31')) or r['keep20'] is None:
                continue
            T_ = set(r['tgt']); O_ = RQ[r['k']]
            rows.append(dict(sig=str(dk.date()), d=str(P.IDX[r['d']].date()), nT=len(T_), nO=len(O_), inter=len(T_ & O_),
                             T=[str(P.COLS[j]) for j in sorted(T_)], O=[str(P.COLS[j]) for j in sorted(O_)]))
        nt = [x for x in rows if x['nT'] > 0]; no = [x for x in rows if x['nO'] > 0]
        out['overlap'][f'k{kb}|+{s}'] = dict(
            n_months=len(rows), n_months_T_nonempty=len(nt), n_months_O_nonempty=len(no),
            trial_not_in_official_mean=float(np.mean([1 - x['inter'] / x['nT'] for x in nt])),
            official_covered_by_trial_mean=float(np.mean([x['inter'] / x['nO'] for x in no])),
            trial_not_in_official_pooled=1 - sum(x['inter'] for x in nt) / sum(x['nT'] for x in nt),
            official_covered_pooled=sum(x['inter'] for x in no) / sum(x['nO'] for x in no),
            avg_nT=float(np.mean([x['nT'] for x in rows])), avg_nO=float(np.mean([x['nO'] for x in rows])),
            months=rows if s == 0 else None)
print('overlap', {k: (round(v['trial_not_in_official_mean'], 4), round(v['official_covered_by_trial_mean'], 4)) for k, v in out['overlap'].items()}, flush=True)

# ---- 2) E_k ----
def summarize(base, var):
    dif = np.array([var[k] - base[k] for k in base])
    return dict(median_diff_pp=float(np.median(dif) * 100), mean_diff_pp=float(dif.mean() * 100), min_diff_pp=float(dif.min() * 100),
                max_diff_pp=float(dif.max() * 100), n_win=int((dif > 0).sum()), n_paths=len(dif),
                base_median=float(np.median(list(base.values()))), var_median=float(np.median(list(var.values()))))

# A：S62/S108 慣例＝2018-12-28 全現金新起跑、本金 100 萬 ×{0.8..1.2}、閒錢門檻＝本金 2%
def gridA(Sfun):
    r = {}
    for s in L.SHIFTS:
        for m in L.MULTS:
            cap = 1e6 * m
            n, lg, st = L.simulate_lot(P, Sfun(s), U, lot='Z0', start_t=ST, capital=cap, sweep_min=cap * 0.02)
            r[f'{m}|+{s}'] = stlib.cagr(n, D19, DE)
    return r
# B：正式 2015-07 起跑 20 條（本金 60/80/100/150/200 萬，門檻固定 2 萬，正式 simulate_s10）
def gridB(Sfun):
    r = {}; full = None
    for s in L.SHIFTS:
        for cap in L.CAPS2015:
            n, lg, st = off(Sfun(s), cap)
            r[f'{int(cap/1e4)}萬|+{s}'] = stlib.cagr(n, D19, DE)
            if s == 0 and cap == 1e6:
                full = dict(full=stlib.cagr(n, D0, DE), since2019=stlib.cagr(n, D19, DE), maxdd=stlib.maxdd(n, D0, DE),
                            n_closed=int((lg['why'] != 'open_end').sum()))
    return r, full

baseA = gridA(lambda s: SIG[s]); baseB, fullB0 = gridB(lambda s: SIG[s])
out['E']['base'] = dict(A_paths=baseA, A_median=float(np.median(list(baseA.values()))), A_main=baseA['1.0|+0'], B_median=float(np.median(list(baseB.values()))), B_main=fullB0)
for kb in (5, 10):
    for rebal in ('both', 'trial', 'official'):
        AUG = {s: L.augment(P, SIG[s], TR[(kb, s)], rebal=rebal) for s in L.SHIFTS}
        vA = gridA(lambda s: AUG[s])
        e = dict(A=summarize(baseA, vA), A_main=vA['1.0|+0'], A_main_diff_pp=(vA['1.0|+0'] - baseA['1.0|+0']) * 100, A_paths=vA)
        if rebal == 'both':
            vB, fB = gridB(lambda s: AUG[s])
            e.update(B=summarize(baseB, vB), B_main=fB, B_main_diff_pp=(fB['since2019'] - fullB0['since2019']) * 100, B_paths=vB)
        out['E'][f'k{kb}|{rebal}'] = e
        print(kb, rebal, {x: round(y, 3) if isinstance(y, float) else y for x, y in e['A'].items()}, round(e['A_main'] * 100, 3),
              (round(e['B']['median_diff_pp'], 3), e['B']['n_win']) if 'B' in e else '', f'{time.time()-t0:.0f}s', rss(), 'MB', flush=True)
        del AUG
out['meta'].update(D19=str(D19.date()), start_row=ST, end=str(DE.date()), runtime_s=round(time.time() - t0, 1), maxrss_mb=rss(),
                   path_def_A='2018-12-28（列 980）全現金新起跑；本金 100 萬×{0.8,0.9,1.0,1.1,1.2}；位移 0～3（只移訊號列）；閒錢門檻＝本金×2%；2019 起年化＝2018-12-28→資料末日',
                   path_def_B='正式 2015-07 起跑；本金 {60,80,100,150,200} 萬；位移 0～3；門檻 2 萬；正式 s10lib.simulate_s10；2019 起年化同上',
                   rebal_note='both＝d+1、k+1 兩天都做拉回檢查（主跑）；trial＝只 d+1；official＝只 k+1')
(HERE / 'my_numbers.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print('done', f'{time.time()-t0:.0f}s')
