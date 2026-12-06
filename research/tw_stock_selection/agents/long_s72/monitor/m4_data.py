# MON-21：B2 價格／營收抽查（面板 vs 原始檔）、B3 訊號日 vs 營收申報期限、0050 2026-07-31 單日 +10% 查證。python3 -I -B m4_data.py
import sys, glob
import numpy as np, pandas as pd
AG = '/home/user/-/research/tw_stock_selection/agents/'; RAW = '/home/user/-/research/tw_stock_selection/raw/'
sys.path.insert(0, AG + 'long_tool')
import longtool as T
from longtool import cslib
P, U = T.panel(); IDX = P.IDX
REV = '/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv'
rv = pd.read_csv(REV, dtype={'code': str}); rv['m'] = rv['month'].str[:7]
picks = [('2303', '2008-06'), ('2891', '2009-11'), ('2357', '2010-09'), ('1216', '2011-03'), ('2105', '2012-05'), ('2324', '2013-06'), ('2207', '2014-11'),
         ('2474', '2015-08'), ('2609', '2017-02'), ('3711', '2019-04'), ('2345', '2021-10'), ('2059', '2023-06'), ('3231', '2025-02')]
nd = 0
for c, m in picks:
    a = rv[(rv.code == c) & (rv.m == m) & (rv.market == 'sii')]['revenue_k_twd']; a = float(a.iloc[0]) if len(a) else None
    f = (RAW + f'tsd_extra/revenue_raw/first/early/revenue/{m}_twse.csv.gz') if m < '2015' else (RAW + f'tsd_extra/revenue_raw/first/mops/revenue_hist/{m}_twse.csv.gz')
    try:
        b = pd.read_csv(f, dtype={'stock_id': str}); b = b[b.stock_id == c]['當月營收']; b = float(b.iloc[0]) if len(b) else None
    except FileNotFoundError:
        b = 'nofile'
    ok = a is not None and isinstance(b, float) and abs(a - b) <= 0.5; nd += 0 if ok else 1
    print('REV', c, m, a, b, 'OK' if ok else 'DIFF')
print('revenue mismatches', nd)
pp = [('2303', '2008-09-17'), ('2891', '2009-02-10'), ('2357', '2010-05-20'), ('1216', '2011-08-09'), ('2105', '2012-11-14'), ('2324', '2013-07-18'),
      ('2207', '2014-12-10'), ('2474', '2016-08-17'), ('2609', '2018-02-22'), ('3711', '2020-03-19'), ('2345', '2022-10-25'), ('3231', '2024-07-11')]
a = pd.read_csv(RAW + 'pre2015/asoul_twse_2007_2015H1.csv.gz', usecols=['date', 'code', 'close'], dtype={'code': str})
a = a[a.code.isin([x[0] for x in pp])]; a['date'] = a['date'].astype(str)
bs = []
for y in ('2016', '2018', '2020', '2022', '2024'):
    for f in glob.glob(RAW + f'tsd_extra/daily/{y}/*.parquet'):
        d = pd.read_parquet(f, columns=['date', 'code', 'close']); d = d[d.code.isin([x[0] for x in pp])]; d['date'] = d['date'].astype(str); bs.append(d)
b = pd.concat(bs)
npm = 0
for c, dt in pp:
    t = int(np.searchsorted(IDX.values, np.datetime64(dt))); assert str(IDX[t].date()) == dt, (dt, IDX[t])
    pc = float(P.C[t, P.ci[c]]); src = a if dt < '2015-01-01' else b
    x = src[(src.code == c) & (src.date.str[:10] == dt)]['close']; xc = float(x.iloc[0]) if len(x) else None
    ok = (xc is not None and abs(pc - xc) < 1e-6) or (xc is None and not np.isfinite(pc)); npm += 0 if ok else 1   # 兩邊都沒有（停牌）也算一致
    print('PX', c, dt, pc, xc, 'OK' if ok else 'DIFF')
print('price mismatches', npm)
RT = T.surge_rt('B2'); av = RT['av']; bad = []; ext = cslib.deadline_exceptions(); n = 0
for m, k in av.items():
    if k >= P.T or m < pd.Period('2008-01', 'M'): continue
    n += 1; dl = (m + 1).to_timestamp() + pd.Timedelta(days=9)
    if m in ext: dl = max(dl, ext[m])
    if not IDX[k] > dl: bad.append((str(m), str(IDX[k].date())))
print('B3 signal rows', n, 'with signal date <= deadline:', len(bad), bad[:5])
# RET20 / F_MA60 只用 ≤ k：RET20[k] == G[k]/G[k-20]-1；F_MA60[k] == G[k] > mean(G[k-59..k])
k = 3000; G = P.G
with np.errstate(divide='ignore', invalid='ignore'):
    r = G[k] / G[k - 20] - 1; ma = np.nanmean(G[k - 59:k + 1], axis=0)
ok = np.isfinite(r) & np.isfinite(P.RET20[k])
print('RET20[k] vs G[k]/G[k-20]-1 max diff', float(np.nanmax(np.abs(r[ok] - P.RET20[k][ok]))))
fm = np.isfinite(ma) & np.isfinite(G[k]) & (np.abs(G[k] / ma - 1) > 1e-9)
print('F_MA60[k] vs G[k]>MA60(k-59..k) agree share', float((P.F_MA60[k][fm] == (G[k][fm] > ma[fm])).mean()), 'n', int(fm.sum()))
e = pd.Series(P.E50, index=IDX); t = IDX.get_loc(pd.Timestamp('2026-07-31'))
print('0050 E50 2026-07-29..08-04', e.iloc[t - 2:t + 3].round(4).to_dict())
