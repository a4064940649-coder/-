#!/usr/bin/env python3
"""LONG-S17 探查（寫 PREREG 之前；只到訊號層，沒有任何帳戶模擬、沒有任何報酬）。python3 -I -B probe_signal.py > probe_log.txt
印出：面板大小、營收檔起訖、7 定義 × {B2, MASK} 的分數矩陣核對（STD＝longtool 原分數逐格相同；MASK 版 2016-01 起＝原 S17 s17lib.rev_family 逐格相同）、
每個定義第一個「股池內有值 ≥ 50 檔」的訊號月、各段有值檔數、< 50 檔的訊號列數、σ＝0 格數、對 STD 截面 Spearman 中位數、
位移 0 的名單平均檔數／0 檔月數／與 STD 名單重疊率（分 2008-01～2015-06、2015-07～2018-12、2019 起）。"""
import sys, time, resource
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent
sys.path.insert(0, str(H.parent / 'long_tool')); sys.path.insert(0, str(H))
import longtool as T                                            # noqa: E402
import s17long as SL                                            # noqa: E402

t0 = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
P, U = T.panel()
print('panel', P.T, 'rows x', P.N, 'cols; first', P.IDX[0].date(), 't0', P.IDX[P.t0].date(), 'last', P.IDX[-1].date(), rss(), 'MB', flush=True)
F = {r: SL.family(P, r) for r in ('B2', 'MASK')}
Rv = F['B2']['Rv']
print('revenue months', Rv.index[0], '~', Rv.index[-1], 'cols', Rv.shape[1], 'non-null cols in panel', int(Rv.notna().any().sum()))
for r in ('B2', 'MASK'):
    RT = T.surge_rt(r)
    a = RT['S']; b = F[r]['S']['STD']
    same = a.index.equals(b.index) and list(a.columns) == list(b.columns) and np.array_equal(a.to_numpy(), b.to_numpy(), equal_nan=True)
    print(f'[{r}] STD bitwise equal to longtool surge_rt({r!r}):', same)
ref = SL.s17lib.rev_family(P)
for d in SL.DEFS:
    a = ref['S'][d]; b = F['MASK']['S'][d]
    m = a.index >= pd.Period('2016-01', 'M')
    same = a.index.equals(b.index) and np.array_equal(a.loc[m].to_numpy(), b.loc[m].to_numpy(), equal_nan=True)
    print(f'[MASK] {d} 2016-01+ bitwise equal to original s17lib.rev_family:', same, '| sigma0 B2', F['B2']['n_sigma0'][d], 'MASK', F['MASK']['n_sigma0'][d])
del ref
av = T.surge_rt('B2')['av']
PER = {'A_0801_1506': ('2008-01', '2015-06'), 'B_1507_1812': ('2015-07', '2018-12'), 'valid': ('2019-01', '2026-10')}
per_of = lambda m: next(k for k, (a, b) in PER.items() if pd.Period(a, 'M') <= m <= pd.Period(b, 'M'))
# 訊號列（longtool：STD B2 的訊號列，位移 0）
sg0 = T.s10lib.make_signal_s10(P, U, T.surge_rt('B2'), shift=0)
rows = [(pd.Period(x['month'], 'M'), x['k']) for x in sg0['info']]
print('signal rows (B2 STD, shift 0):', len(rows), 'first', rows[0][0], 'last', rows[-1][0])
for r in ('B2', 'MASK'):
    print(f'--- rule {r}: valid-in-universe counts at signal rows (k0)')
    for d in SL.DEFS:
        Z = F[r]['S'][d]
        cnt = {m: int((U[k] & np.isfinite(Z.loc[m].to_numpy())).sum()) for m, k in rows}
        first = next((str(m) for m, c in cnt.items() if c >= 50), None)
        lt50 = {p: sum(1 for m, c in cnt.items() if c < 50 and per_of(m) == p) for p in PER}
        mean = {p: round(float(np.mean([c for m, c in cnt.items() if per_of(m) == p])), 1) for p in PER}
        print(f'  {d:5s} first>=50 {first} | <50 rows by period {lt50} | mean valid {mean}')
print('--- Spearman (cross-section, universe at k0) vs STD, B2, median by period')
for d in SL.DEFS[1:]:
    out = {}
    for p in PER:
        v = []
        for m, k in rows:
            if per_of(m) != p:
                continue
            a = F['B2']['S']['STD'].loc[m].to_numpy(); b = F['B2']['S'][d].loc[m].to_numpy()
            ok = U[k] & np.isfinite(a) & np.isfinite(b)
            if ok.sum() >= 50:
                v.append(pd.Series(a[ok]).rank().corr(pd.Series(b[ok]).rank()))
        out[p] = (round(float(np.median(v)), 3) if v else None, len(v))
    print(f'  {d:5s}', out)
print('--- shift-0 lists via selector (signal only; T._signal, no account simulation)')
lists = {}
for r in ('B2', 'MASK'):
    RT = T.surge_rt(r)
    for d in SL.DEFS:
        lg = []
        S2, _, _ = T._signal(P, U, RT, 0, SL.make_selector(F[r]['S'][d], P, U, log=lg))
        lists[(r, d)] = {x['month']: set(x['targets']) for x in S2['info']}
        o = {}
        for p in PER:
            ms = [m for m in lists[(r, d)] if per_of(pd.Period(m, 'M')) == p]
            n = [len(lists[(r, d)][m]) for m in ms]
            ov = [len(lists[(r, d)][m] & lists[(r, 'STD')][m]) / max(1, len(lists[(r, 'STD')][m])) for m in ms if len(lists[(r, 'STD')][m])]
            o[p] = dict(months=len(ms), mean_list=round(float(np.mean(n)), 2) if n else None, zero=int(sum(1 for z in n if z == 0)),
                        overlap_vs_STD=round(float(np.mean(ov)), 3) if ov else None)
        print(f'  [{r}] {d:5s} no-rebalance(<50) months {len(lg)} {[x["month"] for x in lg][:3]}{"..." if len(lg) > 3 else ""} |', o, flush=True)
# 現行 STD 用 selector 重寫的名單＝原版（位移 0～3）
for s in (0, 1, 2, 3):
    RT = T.surge_rt('B2')
    S2, _, sg = T._signal(P, U, RT, s, SL.make_selector(F['B2']['S']['STD'], P, U))
    diff = sum(1 for a, b in zip(S2['info'], sg['info']) if a['targets'] != b['targets'])
    xd = int((S2['X'][S2['sigrows']] != sg['XV']['E0'][S2['sigrows']]).sum())
    print(f'STD selector rewrite shift {s}: rows {len(S2["info"])}, target-list rows different (incl. order) {diff}, keep(X) cells different on signal rows {xd}')
print('done', round(time.time() - t0, 1), 's', rss(), 'MB')
