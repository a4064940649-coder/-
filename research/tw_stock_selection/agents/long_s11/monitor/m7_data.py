# MON-28 m7：B2 價格／營收抽查、B4 假報酬抽查、C1 另兩口徑（v3×2、v2）、C3 成本常數
import glob, sys, numpy as np, pandas as pd
RAW = '/home/user/-/research/tw_stock_selection/raw/'; AG = '/home/user/-/research/tw_stock_selection/agents/'
sys.path.insert(0, AG + 'long_tool'); import longtool as T, longlib as LB
t = pd.read_csv(AG + 'long_s11/trades_main.csv.gz', dtype={'code': str})
q = t[t.run == 'Q'].copy()
rng = np.random.default_rng(2811)
pick = pd.concat([q[pd.to_datetime(q.ent_date).dt.year < 2016].head(3), q.iloc[rng.choice(len(q), 6, replace=False)], q.sort_values('pnl', ascending=False).head(5)]).drop_duplicates(['code', 'ent_date'])
pick = pick[pick.why != 'open_end']
codes = set(pick.code)
a = pd.read_csv(RAW + 'pre2015/asoul_twse_2007_2015H1.csv.gz', usecols=['date', 'code', 'open', 'close'], dtype={'code': str}); a = a[a.code.isin(codes)]
bs = [a]
for y in range(2015, 2027):
    for f in glob.glob(RAW + f'tsd_extra/daily/{y}/*.parquet'):
        x = pd.read_parquet(f, columns=['date', 'code', 'open', 'close']); bs.append(x[x.code.isin(codes)])
raw = pd.concat(bs); raw['date'] = pd.to_datetime(raw['date'].astype(str)); raw = raw.drop_duplicates(['date', 'code'], keep='last').set_index(['code', 'date']).sort_index()
P, U = T.panel(); IDX = P.IDX
bad = 0
for r in pick.itertuples():
    j = P.ci[r.code]; e = IDX.get_loc(pd.Timestamp(r.ent_date)); x = IDX.get_loc(pd.Timestamp(r.exit_date)); k = IDX.get_loc(pd.Timestamp(r.sig_date))
    ro = raw.loc[(r.code, pd.Timestamp(r.ent_date)), 'open']; rx = raw.loc[(r.code, pd.Timestamp(r.exit_date)), 'open']; rk = raw.loc[(r.code, pd.Timestamp(r.sig_date)), 'close']
    ok = abs(P.O[e, j] - ro) < 1e-6 and abs(P.O[x, j] - rx) < 1e-6 and abs(P.C[k, j] - rk) < 1e-6
    bad += not ok
    adj = (P.O[x, j] * P.G[x, j] / P.C[x, j]) / (P.O[e, j] * P.G[e, j] / P.C[e, j]) - 1
    print(f'{r.code} sig {r.sig_date} close panel {P.C[k,j]} raw {rk} | ent {r.ent_date} open {P.O[e,j]} raw {ro} | exit {r.exit_date} open {P.O[x,j]} raw {rx} | trade ret {r.ret:+.3f} raw open ratio {rx/ro-1:+.3f} adj-open ratio {adj:+.3f} {"OK" if ok else "MISMATCH"}')
print('price mismatches', bad, '/', len(pick))
# 營收：fin_long 單季 rev_s 對 fs_xbrl revenue_ytd 差分（第二來源，同為 MOPS XBRL；2014～2016 抽 12 筆）
f = pd.read_parquet(AG + 'o_pead_margin_surprise_low_attention/data/fin_long.parquet', columns=['code', 'y', 'q', 'rev_s', 'eps_s'])
xs = pd.concat([pd.read_parquet(p, columns=['period', 'code', 'report', 'revenue_ytd']) for y in (2014, 2015, 2016) for p in glob.glob(RAW + f'tsd_extra/fs_xbrl/{y}/*.parquet')])
print('fs_xbrl period sample', xs.period.unique()[:6], xs.report.unique())
smp = f[(f.y.between(2014, 2016)) & f.rev_s.notna() & f.code.str.match(r'^[1-9][0-9]{3}$')].sample(12, random_state=28)
for r in smp.itertuples():
    xx = xs[(xs.code == r.code)]
    print(r.code, r.y, r.q, 'fin_long rev_s', r.rev_s, '| fs_xbrl rows', xx[xx.period.astype(str).str.startswith(str(r.y))][['period', 'report', 'revenue_ytd']].values.tolist()[:8])
# B4：Q／C 主路徑單日極端
nm = pd.read_csv(AG + 'long_s11/nav_main.csv.gz', parse_dates=['date']).set_index('date')
for c in ('Q', 'QR', 'C'):
    r = nm[c].pct_change(); print(c, 'max day', r.idxmax().date(), round(r.max() * 100, 2), 'min day', r.idxmin().date(), round(r.min() * 100, 2), '| 0050 same days', round(nm['0050'].pct_change().loc[r.idxmax()] * 100, 2), round(nm['0050'].pct_change().loc[r.idxmin()] * 100, 2))
# 交易報酬 vs 還原開盤比：最大偏離 5 筆（除權息、減資）
qq = q[q.why != 'open_end'].copy(); dev = []
for r in qq.itertuples():
    j = P.ci[r.code]; e = IDX.get_loc(pd.Timestamp(r.ent_date)); x = IDX.get_loc(pd.Timestamp(r.exit_date))
    raw_r = P.O[x, j] / P.O[e, j] - 1; adj = (P.O[x, j] * P.G[x, j] / P.C[x, j]) / (P.O[e, j] * P.G[e, j] / P.C[e, j]) - 1
    dev.append((abs(raw_r - adj), r.code, r.ent_date, r.exit_date, round(r.ret, 4), round(raw_r, 4), round(adj, 4)))
dev.sort(reverse=True)
print('largest raw-vs-adjusted gaps (code, ent, exit, trade ret, raw open ratio, adj open ratio):'); [print(' ', d[1:]) for d in dev[:5]]
print('trade ret vs adj-open ratio: max |diff| (should be ~cost 0.3~1%)', round(max(abs(d[4] - d[6]) for d in dev), 4), 'median', round(float(np.median([d[4] - d[6] for d in dev])), 4))
# C1 另兩口徑、C3 成本
RT = T.surge_rt('B2'); SG = T._signal(P, U, RT, 0, None)[0]
for ver, cst, bk in (('v3', 'strict_x2', 'strict_x2'), ('v2', 'strict', 'strict')):
    T._set_version(ver)
    n = T.simulate_lt(P, SG, U, cost=T.COSTS[cst], capital=1e6, cap_pct=0.05, sat_w=0.7, sizing='W10', lock=False, band=0.10, slots=10, ndiv=None, idle='e50', H=None)[0]
    b = LB.load_base(ver, 'x2' if cst == 'strict_x2' else 'strict')
    print('C1', ver, cst, 'max abs diff cents', float(np.abs(np.round(n.values, 2) - np.round(b['navC'].values, 2)).max()), 'n', len(n))
print('C3 COSTS', T.COSTS)
