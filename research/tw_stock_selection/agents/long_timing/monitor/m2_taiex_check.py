# MON-24：加權指數資料核對（B1/B2/B3）：taiex_twii vs TAIEX__cnyes／TAIEX__local，0050 走勢合理性，2026-09-20
import pandas as pd, numpy as np, hashlib
R = '/home/user/-/research/tw_stock_selection/'
A = pd.read_csv(R + 'agents/integrate_o6/data/taiex_twii.csv', parse_dates=['date']).set_index('date')
C = pd.read_csv(R + 'raw/ext_usmkt/tables/by_source/TAIEX__cnyes.csv.gz', parse_dates=['date']).set_index('date')
L = pd.read_csv(R + 'raw/ext_usmkt/tables/by_source/TAIEX__local.csv.gz', parse_dates=['date']).set_index('date')
print('sha', hashlib.sha256(open(R + 'agents/integrate_o6/data/taiex_twii.csv', 'rb').read()).hexdigest()[:12], 'rows', len(A), A.index[0].date(), A.index[-1].date())
print('cnyes rows', len(C), C.index[0].date(), C.index[-1].date(), ' local rows', len(L), L.index[0].date(), L.index[-1].date())
c = A.close.to_frame('a').join(C.close.rename('c'), how='outer')
both = c.dropna(); onlyA = c[c.c.isna() & c.a.notna()]; onlyC = c[c.a.isna() & c.c.notna() & (c.index >= A.index[0]) & (c.index <= A.index[-1])]
rel = (both.a / both.c - 1).abs()
print('共同日', len(both), '最大相對差', rel.max(), '相對差>1e-4 日數', int((rel > 1e-4).sum()), ' 只在 twii', [str(d.date()) for d in onlyA.index], ' 只在 cnyes（同期間）', len(onlyC), [str(d.date()) for d in onlyC.index[:10]])
lc = A.close.to_frame('a').join(L.close.rename('l'), how='outer')
print('local：共同', int(lc.dropna().shape[0]), '最大相對差', float((lc.dropna().a / lc.dropna().l - 1).abs().max()), '只在 twii', [str(d.date()) for d in lc[lc.l.isna()].index])
# 抽 20 個日期
rng = np.random.default_rng(24)
pick = sorted(rng.choice(both.index[both.index >= '2007-01-01'], 17, replace=False).tolist() + [pd.Timestamp(x) for x in ('2008-11-20', '2020-03-19', '2026-09-18')])
print('抽查日期 twii / cnyes / 相對差')
for d in pick:
    print(' ', d.date(), round(both.a[d], 2), round(both.c[d], 2), f'{both.a[d] / both.c[d] - 1:.2e}')
print('2026-09-17～23 twii:'); print(A.loc['2026-09-17':'2026-09-23', ['open', 'high', 'low', 'close']] if 'open' in A else A.loc['2026-09-17':'2026-09-23'])
print('2026-09-17～23 cnyes:'); print(C.loc['2026-09-17':'2026-09-23', ['close']])
# 0050 含息（基底 e50C）日報酬 vs TAIEX 日報酬
b = pd.read_csv(R + 'agents/long_base_v3/base_daily_v3.csv.gz', parse_dates=['date']).set_index('date')
j = pd.concat([b.e50C.pct_change(), A.close.pct_change()], axis=1, keys=['e', 't']).dropna().loc['2008-01-03':]
j = j[j.index.isin(b.index)]
print('0050 含息 vs TAIEX 日報酬相關', round(j.corr().iloc[0, 1], 4), ' |差|>3% 日數', int(((j.e - j.t).abs() > 0.03).sum()))
print(j[(j.e - j.t).abs() > 0.03].head(12))
yr = pd.DataFrame({'e50C': b.e50C.groupby(b.index.year).last().pct_change(), 'TAIEX': A.close[A.index.isin(b.index)].groupby(A.index[A.index.isin(b.index)].year).last().pct_change()})
yr['diff_pp'] = (yr.e50C - yr.TAIEX) * 100
print('年報酬（0050 含息 − 加權價格指數，應為正 2～5pp 左右的股息差）'); print(yr.round(4).to_string())
# 2026-09-20 處理：若不刪，MA200 最後一個月訊號會否不同
tx = A.close; tx2 = tx.drop(pd.Timestamp('2026-09-20'))
for nm, s in (('含 09-20', tx), ('刪 09-20', tx2)):
    m = s.rolling(200).mean(); print(nm, 'MA200 2026-09-18', round(m.get(pd.Timestamp('2026-09-18')), 2), '2026-10-22', round(m.iloc[-1], 2), ' 2026-09 起 close<MA200 日數', int((s.loc['2026-09-01':] < m.loc['2026-09-01':]).sum()))
