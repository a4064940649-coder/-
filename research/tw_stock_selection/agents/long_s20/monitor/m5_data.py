#!/usr/bin/env python3
"""MON-26：B 項。B2 營收／價格抽查（第二來源）、B3 訊號日 vs 申報期限與特徵視窗、B4 360 條路徑單日極端報酬。python3 -I -B m5_data.py"""
import sys, glob
import numpy as np, pandas as pd
AG = '/home/user/-/research/tw_stock_selection/agents/'; H = AG + 'long_s20/'; RAW = '/home/user/-/research/tw_stock_selection/raw/'
sys.path.insert(0, AG + 'long_tool')
import longtool as T
from longtool import K, cslib
P, U = T.panel(); IDX = P.IDX
REV = K.S71.stlib.REV_CSV; print('REV_CSV', REV)
rv = pd.read_csv(REV, dtype={'code': str}); rv['m'] = rv['month'].str[:7]
print('revenue months', rv['m'].min(), rv['m'].max())
picks = [('3443', '2021-09'), ('3443', '2019-10'), ('2408', '2025-07'), ('2408', '2012-11'), ('1325', '2020-01'), ('2603', '2008-09'), ('2603', '2013-02'),
         ('3047', '2024-03'), ('6442', '2024-03'), ('3653', '2018-04'), ('2344', '2015-06'), ('2059', '2010-08'), ('3017', '2025-04')]
nd = 0
print('== B2 revenue: code month | tw_revenue.csv(sii) | raw first-published')
for c, m in picks:
    a = rv[(rv.code == c) & (rv.m == m)].sort_values('market', key=lambda s: s != 'sii')['revenue_k_twd']; a = float(a.iloc[0]) if len(a) else None
    f = (RAW + f'tsd_extra/revenue_raw/first/early/revenue/{m}_twse.csv.gz') if m < '2015' else (RAW + f'tsd_extra/revenue_raw/first/mops/revenue_hist/{m}_twse.csv.gz')
    try:
        b = pd.read_csv(f, dtype={'stock_id': str}); b = b[b.stock_id == c]['當月營收']; b = float(b.iloc[0]) if len(b) else None
    except FileNotFoundError:
        b = 'nofile'
    ok = a is not None and isinstance(b, float) and abs(a - b) <= 0.5; nd += 0 if ok else 1
    print(c, m, a, b, 'OK' if ok else 'DIFF')
print('revenue mismatches', nd)
pp = [('2408', '2008-06-12'), ('2603', '2010-06-14'), ('1325', '2012-03-12'), ('3443', '2013-08-13'), ('2344', '2014-11-12'), ('3653', '2018-05-14'),
      ('1325', '2020-03-12'), ('2603', '2020-12-14'), ('3047', '2024-04-12'), ('6442', '2024-05-13'), ('2408', '2025-09-12'), ('3017', '2026-01-14')]
a = pd.read_csv(RAW + 'pre2015/asoul_twse_2007_2015H1.csv.gz', usecols=['date', 'code', 'close'], dtype={'code': str})
a = a[a.code.isin([x[0] for x in pp])]; a['date'] = a['date'].astype(str)
bs = []
for y in ('2018', '2020', '2024', '2025', '2026'):
    for f in glob.glob(RAW + f'tsd_extra/daily/{y}/*.parquet'):
        d = pd.read_parquet(f, columns=['date', 'code', 'close']); d = d[d.code.isin([x[0] for x in pp])]; d['date'] = d['date'].astype(str); bs.append(d)
b = pd.concat(bs)
npm = 0
print('== B2 price: code date | panel close | raw close')
for c, dt in pp:
    t = int(np.searchsorted(IDX.values, np.datetime64(dt))); dd = str(IDX[t].date())
    pc = float(P.C[t, P.ci[c]]); src = a if dd < '2015-01-01' else b
    x = src[(src.code == c) & (src.date.str[:10] == dd)]['close']; xc = float(x.iloc[0]) if len(x) else None
    ok = xc is not None and abs(pc - xc) < 1e-6; npm += 0 if ok else 1
    print(c, dd, pc, xc, 'OK' if ok else 'DIFF')
print('price mismatches', npm)
RT = T.surge_rt('B2'); av = RT['av']; bad = []
ext = cslib.deadline_exceptions()
for m, k in av.items():
    if k >= P.T or m < pd.Period('2008-01', 'M'): continue
    dl = (m + 1).to_timestamp() + pd.Timedelta(days=9)
    if m in ext: dl = max(dl, ext[m])
    if not IDX[k] > dl: bad.append((str(m), str(IDX[k].date())))
print('B3 signal rows with signal date <= deadline:', len(bad), bad[:5])
NP = pd.read_csv(H + 'nav_paths_v3.csv.gz', index_col=0, parse_dates=True)
R = NP.pct_change().iloc[1:]
e = pd.read_csv(H + 'nav_main.csv.gz', index_col=0, parse_dates=True)['e0050'].pct_change()
big = R.max(axis=1); sm = R.min(axis=1)
print('B4 days any path > +9%:', [(str(d.date()), round(v * 100, 2), round(e.loc[d] * 100, 2)) for d, v in big[big > 0.09].items()])
print('B4 days any path < -9%:', [(str(d.date()), round(v * 100, 2), round(e.loc[d] * 100, 2)) for d, v in sm[sm < -0.09].items()])
print('B4 fresh paths before 2019: max |daily ret - 0050 ret|*stock', float((R[[c for c in R.columns if c.startswith('fresh')]].loc[:'2018-12-28'].sub(e.loc[R.index].loc[:'2018-12-28'], axis=0)).abs().max().max()))
