# MON-27 m5：B2 價格抽查（D 主路徑交易的進出場開盤價、訊號日收盤 vs 原始檔）、B4 假報酬抽查（最賺 5 筆、單日極端）。
import glob, numpy as np, pandas as pd
RAW = '/home/user/-/research/tw_stock_selection/raw/'; AG = '/home/user/-/research/tw_stock_selection/agents/'
t = pd.read_csv(AG + 'long_s14/trades_main.csv.gz', dtype={'code': str})
d = t[t.run == 'D'].copy()
rng = np.random.default_rng(2714)
pick = pd.concat([d[pd.to_datetime(d.ent_date).dt.year < 2015].head(3), d.iloc[rng.choice(len(d), 9, replace=False)], d.sort_values('pnl', ascending=False).head(5)]).drop_duplicates(['code', 'ent_date'])
codes = set(pick.code)
a = pd.read_csv(RAW + 'pre2015/asoul_twse_2007_2015H1.csv.gz', usecols=['date', 'code', 'open', 'close'], dtype={'code': str}); a = a[a.code.isin(codes)]
bs = [a]
for y in range(2015, 2027):
    for f in glob.glob(RAW + f'tsd_extra/daily/{y}/*.parquet'):
        x = pd.read_parquet(f, columns=['date', 'code', 'open', 'close']); bs.append(x[x.code.isin(codes)])
raw = pd.concat(bs); raw['date'] = pd.to_datetime(raw['date'].astype(str)); raw = raw.drop_duplicates(['date', 'code'], keep='last').set_index(['code', 'date']).sort_index()
import sys; sys.path.insert(0, AG + 'long_tool'); import longtool as T
P, U = T.panel(); IDX = P.IDX
bad = 0
for r in pick.itertuples():
    j = P.ci[r.code]; e = IDX.get_loc(pd.Timestamp(r.ent_date)); x = IDX.get_loc(pd.Timestamp(r.exit_date)); k = IDX.get_loc(pd.Timestamp(r.sig_date))
    ro = raw.loc[(r.code, pd.Timestamp(r.ent_date)), 'open']; rx = raw.loc[(r.code, pd.Timestamp(r.exit_date)), 'open']; rk = raw.loc[(r.code, pd.Timestamp(r.sig_date)), 'close']
    ok = abs(P.O[e, j] - ro) < 1e-6 and abs(P.O[x, j] - rx) < 1e-6 and abs(P.C[k, j] - rk) < 1e-6
    bad += not ok
    px_ratio = rx / ro
    print(f'{r.code} 訊號 {r.sig_date} 收盤 面板 {P.C[k,j]} 原始 {rk} | 進場 {r.ent_date} 開 面板 {P.O[e,j]} 原始 {ro} | 出場 {r.exit_date} 開 面板 {P.O[x,j]} 原始 {rx} | '
          f'交易報酬 {r.ret:+.3f} 原始開盤比 {px_ratio-1:+.3f} 持有 {r.hold_days} 天 ext {r.ext} why {r.why} {"OK" if ok else "不符"}')
print('不符筆數', bad, '／', len(pick))
# B4：D 主路徑淨值單日極端
nm = pd.read_csv(AG + 'long_s14/nav_main.csv.gz', parse_dates=['date']).set_index('date')
for c in ('D', 'C', 'Dn'):
    r = nm[c].pct_change(); print(c, '單日最大', r.idxmax().date(), round(r.max() * 100, 2), '最小', r.idxmin().date(), round(r.min() * 100, 2), '| 0050 同日', round(nm['0050'].pct_change().loc[r.idxmax()] * 100, 2), round(nm['0050'].pct_change().loc[r.idxmin()] * 100, 2))
# 交易報酬 vs 原始價格比：最大偏離（除權息、減資等造成假報酬的偵測）
dd = d.copy(); out = []
