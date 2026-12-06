# MON-23 m2：寬度第二種算法（滑動視窗、相對容差 1e-9 處理 G 平盤＝均線的情形），對 P.F_MA60、nav_main br、900 訊號列弱旗標；
# B3 前視：把 t 之後的資料全改成 NaN 後重算 br[t]，應不變；B2 抽查收盤價；官方漲跌家數抽查。python3 -I -B m2_breadth.py
import sys, glob, json
import numpy as np, pandas as pd
from numpy.lib.stride_tricks import sliding_window_view as swv
AG = '/home/user/-/research/tw_stock_selection/agents/'; RAW = '/home/user/-/research/tw_stock_selection/raw/'
sys.path.insert(0, AG + 'long_tool'); import longtool as T
P, U = T.panel(); IDX = P.IDX; TT = P.T; t0 = P.t0
RT = T.surge_rt('B2'); s10lib = T.s10lib
G = np.asarray(P.G, float)
def br_at(Gm, Um, t):
    w = Gm[t - 59:t + 1]; ma = w.mean(0); g = Gm[t]
    ab = np.isfinite(ma) & np.isfinite(g) & (g > ma * (1 + 1e-9))
    n = Um[t].sum(); return ((Um[t] & ab).sum() / n if n >= 50 else np.nan), ab
nm = pd.read_csv(AG + 'long_s80/nav_main.csv.gz', parse_dates=['date']).set_index('date')
o = {}; rows = 0; mx = 0.0; fd = 0; mxf = 0.0; cell = 0
for s in range(4):
    ks = np.flatnonzero(s10lib.make_signal_s10(P, U, RT, shift=s)['sigrows'])
    for k in ks[ks >= t0]:
        b, ab = br_at(G, U, k); rows += 1
        cell += int((ab != P.F_MA60[k]).sum())
        if s == 0:
            mxf = max(mxf, abs(round(b, 6) - nm['br'].loc[IDX[k]]))
            fd += int((b < 0.4) != bool(nm['weak_state'].loc[IDX[k]]))
o['rows'] = rows; o['F_MA60_cell_diff_on_signal_rows'] = cell; o['shift0_br_vs_nav_main_max'] = float(mxf); o['shift0_weak_vs_state_diff'] = fd
# B3：截斷未來
k = int(np.flatnonzero(IDX >= pd.Timestamp('2008-06-11'))[0])
Gc = G.copy(); Gc[k + 1:] = np.nan
o['trunc_2008_06_11'] = (br_at(G, U, k)[0], br_at(Gc, U, k)[0], str(IDX[k].date()))
k2 = int(np.flatnonzero(IDX >= pd.Timestamp('2025-04-10'))[0]); Gc = G.copy(); Gc[k2 + 1:] = np.nan
o['trunc_2025_04_10'] = (br_at(G, U, k2)[0], br_at(Gc, U, k2)[0], str(IDX[k2].date()))
print(o)
# B2：收盤價抽查（2008～2025，含弱勢出場日附近）
pp = [('2330', '2008-06-12'), ('2317', '2008-10-27'), ('2454', '2008-12-11'), ('1301', '2009-01-13'), ('2882', '2011-08-09'), ('2002', '2012-11-14'),
      ('2412', '2014-05-15'), ('2498', '2015-08-24'), ('3008', '2016-05-12'), ('2603', '2018-10-11'), ('2330', '2020-03-19'), ('2454', '2022-10-25'), ('2382', '2025-04-09')]
a = pd.read_csv(RAW + 'pre2015/asoul_twse_2007_2015H1.csv.gz', usecols=['date', 'code', 'close'], dtype={'code': str})
a = a[a.code.isin([x[0] for x in pp])]; a['date'] = a['date'].astype(str)
bs = []
for y in ('2015', '2016', '2018', '2020', '2022', '2025'):
    for f in glob.glob(RAW + f'tsd_extra/daily/{y}/*.parquet'):
        d = pd.read_parquet(f, columns=['date', 'code', 'close']); d = d[d.code.isin([x[0] for x in pp])]; d['date'] = d['date'].astype(str); bs.append(d)
b = pd.concat(bs); bad = 0
for c, dt in pp:
    t = int(np.searchsorted(IDX.values, np.datetime64(dt))); assert str(IDX[t].date()) == dt
    pc = float(P.C[t, P.ci[c]]); src = a if dt < '2015-07-01' else b
    x = src[(src.code == c) & (src.date.str[:10] == dt)]['close']; xc = float(x.iloc[0]) if len(x) else None
    ok = (xc is not None and abs(pc - xc) < 1e-6); bad += 0 if ok else 1
    print('PX', c, dt, pc, xc, 'OK' if ok else 'DIFF')
print('price mismatches', bad)
# 官方漲跌家數：parquet sha 對 _parts.tsv；抽 10 天自算上市有成交家數 vs 官方
import hashlib
off = []; shab = 0
for f in sorted(glob.glob(RAW + 'tsd_extra/breadth_twse/*/*.parquet')):
    pt = pd.read_csv(f.rsplit('/', 1)[0] + '/_parts.tsv', sep='\t'); pt.columns = [c.lstrip('#') for c in pt.columns]
    h = hashlib.sha256(open(f, 'rb').read()).hexdigest(); shab += int(h not in set(pt['sha256']))
    off.append(pd.read_parquet(f))
off = pd.concat(off); off['date'] = pd.to_datetime(off['date']); off = off.set_index('date')
print('breadth parquet files sha mismatches vs _parts.tsv', shab, 'rows', len(off), off.index.min().date(), off.index.max().date())
for dt in ['2015-01-05', '2015-08-24', '2016-06-24', '2018-10-11', '2020-03-19', '2021-05-12', '2022-10-25', '2024-08-05', '2025-04-07', '2026-10-22']:
    t = IDX.get_loc(pd.Timestamp(dt)); m = (P.MK[t] == 1) & np.isfinite(P.C[t]) & (P.C[t] > 0); r = P.R[t]
    print('ADV', dt, 'self up/down', int((m & (r > 0)).sum()), int((m & (r < 0)).sum()), 'off', int(off.loc[dt, 'up']), int(off.loc[dt, 'down']))
