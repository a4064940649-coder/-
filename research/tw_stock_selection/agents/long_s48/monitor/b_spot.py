#!/usr/bin/env python3
"""MON-35 B2／B4：Nnone_M20 主路徑（第二套跑法自建出場矩陣，rmean 均線＝PREREG 定義）抽 14 筆交易（各年分散）：
進場日開盤、出場日開盤（出場在開盤成交）、收盤、成交金額 與原始日 K 逐筆比對；0050 含息 P.E50 對 e50_spliced.csv 4 日。
B4：navs_family 504 欄每日報酬最大值；出場日剛好是除權息／停牌復牌的抽查由逐筆比對涵蓋。python3 -I -B b_spot.py → b_spot.json"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; AG = HERE.parent.parent; RAW = AG.parent / 'raw'
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T
from longtool import COSTS, K
from s75lib import s10lib, cslib
P, U = T.panel(); T._set_version('v3'); RT = T.surge_rt('B2')
with np.errstate(invalid='ignore'):
    F20 = P.G > K.stlib.rmean(P.G, 20)
sg = s10lib.make_signal_s10(P, U, RT, shift=0)
S, av = RT['S'], RT['av']; pmap = {str(p): p for p in S.index}
X = np.zeros((P.T, P.N), bool)
for x in sg['info']:
    k = int(x['k']); m = pmap[x['month']]
    s = cslib.ins15_mask_row(P, m, k, S.loc[m].to_numpy())
    X[k] = ~((U[k] & np.isfinite(s)) & F20[k])
S3 = dict(sig=sg['sig'], rank=sg['rank'], info=sg['info'], sigrows=sg['sigrows'], SD=None, max_hold=None, RQ={}, X=X)
nav, lg, st = s10lib.simulate_s10(P, S3, U, cost=COSTS['strict'], capital=1e6, cap_pct=0.05, sat_w=0.7, lock=False, band=0.10, slots=10, sizing='W10')
fam = pd.read_csv(HERE.parent / 'navs_family.csv.gz', index_col=0, parse_dates=True)
out = dict(main_nav_n_diff_cents=int((nav.round(2).to_numpy() != fam['Nnone_M20|100萬|+0'].to_numpy()).sum()), B2=[], B2_e50=[], B4={})
lg = lg[lg.why == 'rule'].assign(year=P.IDX[lg[lg.why == 'rule']['ent_t'].to_numpy()].year)
rng = np.random.default_rng(4835)
picks = []
for y in sorted(rng.choice(sorted(lg['year'].unique()), 14, replace=False)):
    x = lg[lg.year == y]; i = int(rng.integers(len(x))); picks.append(x.iloc[i])
pre = None; cache = {}
def raw(d, code):
    global pre
    if d < pd.Timestamp('2015-07-01'):
        if pre is None:
            pre = pd.read_csv(RAW / 'pre2015' / 'asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, parse_dates=['date'])
        rr = pre[(pre.date == d) & (pre.code == code)]
    else:
        f = RAW / 'tsd_extra' / 'daily' / str(d.year) / f'{d:%Y-%m}.parquet'
        if f not in cache:
            x = pd.read_parquet(f, columns=['date', 'code', 'open', 'close', 'amount']); x['date'] = pd.to_datetime(x['date']); cache[f] = x
        x = cache[f]; rr = x[(x.date == d) & (x.code == code)]
    return [float(rr[c].iloc[0]) if len(rr) else None for c in ('open', 'close', 'amount')]
for p in picks:
    j = int(p.j); code = str(P.COLS[j])
    for lab, t in (('entry', int(p.ent_t)), ('exit', int(p.exit_t))):
        d = P.IDX[t]; ro, rc, ra = raw(d, code)
        out['B2'].append(dict(kind=lab, date=str(d.date()), code=code, O_panel=float(P.O[t, j]), O_raw=ro, C_panel=float(P.C[t, j]), C_raw=rc, AMT_panel=float(P.AMT[t, j]), AMT_raw=ra,
                              exit_signal_row_X=bool(X[t - 1, j]) if lab == 'exit' else None,
                              match=bool(ro is not None and abs(ro - P.O[t, j]) < 1e-9 and abs(rc - P.C[t, j]) < 1e-9 and abs(ra - P.AMT[t, j]) < 0.5)))
sp = pd.read_csv(AG / 's75_continuous_2008_2026' / 'v2_2026-11-21' / 'e50_spliced.csv', parse_dates=['date']).set_index('date')['adj']
for ds in ('2009-06-15', '2013-02-18', '2021-05-12', '2026-03-12'):
    t = int(np.searchsorted(P.IDX.values, np.datetime64(ds)))
    out['B2_e50'].append(dict(date=str(P.IDX[t].date()), E50_panel=float(P.E50[t]), spliced=float(sp.loc[P.IDX[t]]), match=bool(abs(P.E50[t] - sp.loc[P.IDX[t]]) < 1e-6)))
rt = fam.pct_change().iloc[1:]; mx = rt.abs().max()
out['B4']['navs_family_max_abs_daily'] = dict(value=float(mx.max()), col=str(mx.idxmax()), date=str(rt[mx.idxmax()].abs().idxmax().date()))
out['B4']['n_cols_daily_gt_10pct'] = int((mx > 0.10).sum()); out['B4']['n_cols'] = int(len(mx))
(HERE / 'b_spot.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print('main nav diff', out['main_nav_n_diff_cents'], '| B2', sum(o['match'] for o in out['B2']), '/', len(out['B2']), '| e50', sum(o['match'] for o in out['B2_e50']), '/4')
for o in out['B2']: print(o['kind'], o['date'], o['code'], o['O_panel'], o['O_raw'], o['C_panel'], o['C_raw'], o['match'], o['exit_signal_row_X'])
print(json.dumps(out['B4'], ensure_ascii=False))
