#!/usr/bin/env python3
"""MON-29 m5：外資持股（foreign_holding）與董監 IRB110 資料逐筆抽查、內部一致性、PIT（發行股數）、FH 混入股本變動。只讀。python3 -I -B"""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd
R = Path('/home/user/-/research/tw_stock_selection/raw/ext_ownership')
META = R / 'upstream_tsd/data/meta'
OA = Path('/home/user/trend-radar/trade-force-radar/app/data/insider-holdings')
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 30)

fh = pd.concat([pd.read_csv(f, dtype={'stock_id': str}) for f in sorted(glob.glob(str(META / 'foreign_holding/foreign_holding_*.csv.gz')))], ignore_index=True)
fh = fh[fh.market == 'twse'].copy(); fh['date'] = pd.to_datetime(fh['date'])
i110 = pd.concat([pd.read_csv(f, dtype={'stock_id': str}) for f in sorted(glob.glob(str(META / 'insider_holding/irb110_*.csv.gz')))], ignore_index=True)
i110 = i110[i110.market == 'sii'].copy(); i110['published'] = pd.to_datetime(i110['published']); i110['ym'] = pd.PeriodIndex(i110['data_ym'], freq='M')
print('FH twse rows', len(fh), 'dup(date,stock)', int(fh.duplicated(['date', 'stock_id']).sum()))
print('IRB110 sii rows', len(i110), 'dup(ym,stock)', int(i110.duplicated(['ym', 'stock_id']).sum()))

# ---- 1. FH 內部一致：foreign_shares / issued_shares ×100 ≈ foreign_pct（兩位小數）
x = fh.dropna(subset=['foreign_shares', 'issued_shares', 'foreign_pct'])
calc = x.foreign_shares / x.issued_shares * 100
bad = (calc - x.foreign_pct).abs() > 0.0051
print('\n[1] FH foreign_pct vs foreign_shares/issued: rows', len(x), 'mismatch>0.005pp', int(bad.sum()))
if bad.sum(): print(x[bad].head(8)[['date', 'stock_id', 'issued_shares', 'foreign_shares', 'foreign_pct']])

# ---- 2. FH 對第二來源 FinMind（6 檔逐日）：月底當天比較
fm = pd.concat([pd.read_csv(f, dtype={'stock_id': str}) for f in sorted(glob.glob(str(R / 'finmind_shareholding/*.csv.gz')))], ignore_index=True)
fm['date'] = pd.to_datetime(fm['date'])
m = fh.merge(fm, on=['date', 'stock_id'], how='inner')
print('\n[2] FH vs FinMind common month-end rows', len(m),
      'pct mismatch', int(((m.foreign_pct - m.ForeignInvestmentSharesRatio).abs() > 0.0051).sum()),
      'shares mismatch', int((m.foreign_shares != m.ForeignInvestmentShares).sum()),
      'issued mismatch', int((m.issued_shares != m.NumberOfSharesIssued).sum()))
samp = [('2330', '2008-06-30'), ('2330', '2015-07-31'), ('2317', '2009-03-31'), ('2317', '2020-12-31'), ('2454', '2011-08-31'), ('2454', '2024-01-31'),
        ('3008', '2012-10-31'), ('3008', '2018-05-31'), ('3661', '2016-02-26'), ('3661', '2025-09-30'), ('7769', '2025-06-30'), ('2330', '2026-10-30'),
        ('2330', '2010-03-31'), ('2317', '2013-11-29'), ('2454', '2017-06-30'), ('3008', '2021-04-30'), ('3661', '2019-08-30'), ('2317', '2008-01-31')]
rows = []
for s, d in samp:
    d = pd.Timestamp(d)
    a = fh[(fh.stock_id == s) & (fh.date.dt.to_period('M') == d.to_period('M'))]
    if not len(a): rows.append((s, str(d.date()), 'no FH row')); continue
    a = a.iloc[-1]
    b = fm[(fm.stock_id == s) & (fm.date == a.date)]
    rows.append((s, str(a.date.date()), a.foreign_pct, (b.ForeignInvestmentSharesRatio.iloc[0] if len(b) else None), a.issued_shares, (b.NumberOfSharesIssued.iloc[0] if len(b) else None)))
print(pd.DataFrame(rows, columns=['stock', 'FH_date', 'FH_pct', 'FinMind_pct', 'FH_issued', 'FinMind_issued']).to_string())
# FH 月底日＝該月最後交易日？（FinMind 有交易日）
fmd = fm.groupby(fm.date.dt.to_period('M'))['date'].max()
fhd = pd.Series(sorted(fh.date.unique())); fhd.index = fhd.dt.to_period('M')
cm = fhd.index.intersection(fmd.index)
print('FH month-end date == FinMind last date in month:', int((fhd.loc[cm].values == fmd.loc[cm].values).sum()), '/', len(cm),
      [ (str(p), str(fhd.loc[p].date()), str(fmd.loc[p].date())) for p in cm if fhd.loc[p] != fmd.loc[p]][:5])

# ---- 3. IRB110 對第二來源：證交所 OpenAPI t187ap11_L（董監持股明細，2026-08～10 三個資料月；不在 DATA_MAP）
def oa_load(fn):
    d = json.load(open(OA / fn)); df = pd.DataFrame(d['rows'], columns=d['columns'])
    df['目前持股'] = pd.to_numeric(df['目前持股'].str.replace(',', ''), errors='coerce')
    return d, df
out = {}
for fn in ['t187ap11-L-2026-08-out-2026-09-18.json', 't187ap11-L-2026-09-out-2026-10-20.json', 't187ap11-L-2026-10-out-2026-11-20.json']:
    d, df = oa_load(fn)
    # IRB110「董監持股」＝職稱含「董事」且為「本人」的列，同公司同名同股數去重（兼任兩席的法人只算一次）；
    # 這個定義是 MON-29 試出來的（1,072／1,088 家逐股相同），法人代表人個人持股不計
    ds = df[df['職稱'].str.contains('董事') & df['職稱'].str.endswith('本人')].drop_duplicates(['公司代號', '姓名', '目前持股'])
    out[d['dataMonth']] = (d, df, ds.groupby('公司代號')['目前持股'].sum())
    print('\n[3] OpenAPI', fn, 'issuedOn', d['issuedOn'], 'rows', len(df), 'roles(sample)', df['職稱'].value_counts().head(12).to_dict())
for ym, (d, df, agg) in out.items():
    ii = i110[i110.data_ym == ym].set_index('stock_id')
    c = agg.index.intersection(ii.index)
    eq = (agg.loc[c] == ii.loc[c, 'ds_shares'])
    print(f'IRB110 {ym} published', sorted(ii.published.dt.date.unique())[:3], 'vs OpenAPI issuedOn', d['issuedOn'],
          '| ds_shares == OpenAPI 董監目前持股合計:', int(eq.sum()), '/', len(c), ' rel diff>1%:', int(((agg.loc[c] / ii.loc[c, 'ds_shares'] - 1).abs() > 0.01).sum()))
# 逐筆 ≥15 筆：2026-10 與 2026-09 的持股與變化
ii10 = i110[i110.data_ym == '2026-10'].set_index('stock_id'); ii09 = i110[i110.data_ym == '2026-09'].set_index('stock_id')
a10, a09 = out['2026-10'][2], out['2026-09'][2]
codes = ['1101', '1216', '1301', '2002', '2303', '2308', '2317', '2330', '2382', '2412', '2454', '2603', '2881', '3008', '3711', '6505', '2059', '3017', '2344', '6442']
rows = []
for s in codes:
    if s not in ii10.index: rows.append((s, 'no irb')); continue
    rows.append((s, int(ii10.loc[s, 'ds_shares']), int(a10.get(s, -1)), int(ii10.loc[s, 'ds_increase'] - ii10.loc[s, 'ds_decrease']),
                 int(a10.get(s, 0) - a09.get(s, 0)), int(ii10.loc[s, 'ds_shares'] - ii09.loc[s, 'ds_shares']) if s in ii09.index else None, int(ii10.loc[s, 'issued_shares'])))
T3 = pd.DataFrame(rows, columns=['stock', 'IRB_ds_shares_2610', 'OA_sum_2610', 'IRB_net(inc-dec)_2610', 'OA_change_2609to10', 'IRB_ds_shares_change', 'IRB_issued'])
print(T3.to_string())
c = a10.index.intersection(a09.index).intersection(ii10.index)
net = (ii10.loc[c, 'ds_increase'] - ii10.loc[c, 'ds_decrease']); oach = a10.loc[c] - a09.loc[c]
print('all companies 2026-10: IRB net == OpenAPI change', int((net == oach).sum()), '/', len(c), ' sign agree', int((np.sign(net) == np.sign(oach)).sum()))

# ---- 4. IRB110 內部一致：ds_shares(m) − ds_shares(m−1) 對 ds_increase − ds_decrease（逐年）
g = i110.sort_values(['stock_id', 'ym']).copy()
g['prev'] = g.groupby('stock_id')['ds_shares'].shift(1); g['prev_ym'] = g.groupby('stock_id')['ym'].shift(1)
g = g[(g.prev_ym.notna())]
g = g[g.ym == g.prev_ym + 1]
g['d'] = g.ds_shares - g.prev; g['net'] = g.ds_increase - g.ds_decrease
g['eq'] = g.d == g.net
g['y'] = g.ym.dt.year
print('\n[4] IRB110 ds_shares change == increase−decrease, by year (share equal; sign agree when net!=0):')
print(g.groupby('y').apply(lambda z: pd.Series(dict(n=len(z), eq=z['eq'].mean(), net_nz=(z.net != 0).mean(), sign_agree=(np.sign(z.d[z.net != 0]) == np.sign(z.net[z.net != 0])).mean()))).round(3).to_string())

# ---- 5. 發行股數 PIT：IRB110 issued_shares(ym) 對 外資月底快照 issued_shares（同月）
fh['ym'] = fh.date.dt.to_period('M')
mm = i110.merge(fh[['ym', 'stock_id', 'issued_shares']].rename(columns={'issued_shares': 'iss_fh'}), on=['ym', 'stock_id'], how='inner')
mm['y'] = mm.ym.dt.year
mm['eq'] = mm.issued_shares == mm.iss_fh
mm['near'] = (mm.issued_shares / mm.iss_fh - 1).abs() < 0.005
print('\n[5] IRB110 issued == foreign_holding month-end issued (same month), by year:')
print(mm.groupby('y').agg(n=('eq', 'size'), eq=('eq', 'mean'), within_0p5pct=('near', 'mean')).round(4).to_string())
# 是否等於「下一個月」的外資快照（＝事後回填的跡象）
fh2 = fh[['ym', 'stock_id', 'issued_shares']].copy(); fh2['ym'] = fh2.ym - 1
mm2 = i110.merge(fh2.rename(columns={'issued_shares': 'iss_next'}), on=['ym', 'stock_id'], how='inner')
mm2 = mm2.merge(fh[['ym', 'stock_id', 'issued_shares']].rename(columns={'issued_shares': 'iss_fh'}), on=['ym', 'stock_id'])
dif = mm2[mm2.iss_next != mm2.iss_fh]
print('months where FH issued changes next month:', len(dif), ' IRB==same-month', round(float((dif.issued_shares == dif.iss_fh).mean()), 3),
      ' IRB==next-month', round(float((dif.issued_shares == dif.iss_next).mean()), 3))
# 對 shares_full（2013 前非 PIT）
try:
    sf = pd.read_parquet('/home/user/-/research/tw_stock_selection/agents/o_lc_sector_rotation_pit/data/shares_full.parquet')
    print('shares_full shape', sf.shape, 'index', sf.index[:2].tolist())
except Exception as e:
    print('shares_full skip', e)

# ---- 6. 公開日：同一資料月 published 的分散；以及 OpenAPI 出表日
pp = i110.groupby('ym')['published'].agg(['min', 'max', 'nunique'])
print('\n[6] IRB110 published per ym: months with >1 distinct published', int((pp['nunique'] > 1).sum()), '/', len(pp), ' max spread days', int((pp['max'] - pp['min']).dt.days.max()))
print(pp[pp['nunique'] > 1].head(8).to_string())
for ym in ['2026-08', '2026-09', '2026-10']:
    print(ym, 'IRB published', pp.loc[pd.Period(ym)].tolist()[:2], 'OpenAPI issuedOn', out[ym][0]['issuedOn'])

# ---- 7. 已知錯誤（6945 2026-06）與極端 DSNET
e = i110[(i110.stock_id == '6945')].sort_values('ym').tail(6)[['data_ym', 'published', 'issued_shares', 'ds_increase', 'ds_decrease', 'ds_shares', 'ds_pct_of_issued']]
print('\n[7] 6945 rows:\n', e.to_string())

# ---- 1b. foreign_pct 是無條件捨去到 2 位（不是四捨五入）？
tr = np.floor(calc * 100 + 1e-6) / 100
print('\n[1b] foreign_pct == floor(foreign_shares/issued, 2dp):', int(((tr - x.foreign_pct).abs() < 0.0051).sum()), '/', len(x),
      ' |diff|<0.0101:', int(((calc - x.foreign_pct).abs() < 0.0101).sum()))

# ---- 5b. IRB110 issued 不等於同月外資快照時，第一個相等的外資月底落在第幾個月（負＝之前）
fhp = fh.pivot_table(index='ym', columns='stock_id', values='issued_shares', aggfunc='last')
lag = []
sub = mm[~mm['eq']].sample(4000, random_state=1) if (~mm['eq']).sum() > 4000 else mm[~mm['eq']]
for _, r in sub.iterrows():
    if r.stock_id not in fhp.columns: continue
    col = fhp[r.stock_id]
    hit = None
    for L in (1, 2, 3, -1, -2, 4, 5, 6, 9, 12):
        p = r.ym + L
        if p in col.index and col.loc[p] == r.issued_shares: hit = L; break
    lag.append(hit)
print('\n[5b] IRB issued != same-month FH (sample', len(lag), '): first matching FH month offset:', pd.Series(lag).value_counts(dropna=False).to_dict())
# 對 FinMind 逐日（6 檔）：IRB issued 與 published 當天、資料月底當天的發行股數
rows = []
for s in ['2330', '2317', '2454', '3008', '3661']:
    f = fm[fm.stock_id == s].set_index('date')['NumberOfSharesIssued']
    ii = i110[i110.stock_id == s]
    for _, r in ii.iterrows():
        e = r.ym.to_timestamp(how='end').normalize(); p = r.published
        fe = f.loc[:e].iloc[-1] if len(f.loc[:e]) else np.nan; fp = f.loc[:p - pd.Timedelta(days=1)].iloc[-1] if len(f.loc[:p - pd.Timedelta(days=1)]) else np.nan
        fl = f.loc[p:].iloc[:40]
        rows.append(dict(s=s, ym=str(r.ym), irb=r.issued_shares, at_month_end=fe, before_pub=fp, eq_me=r.issued_shares == fe, eq_pub=r.issued_shares == fp,
                         eq_later_only=(r.issued_shares != fe and r.issued_shares != fp and (fl == r.issued_shares).any())))
Q = pd.DataFrame(rows)
print('[5c] FinMind daily issued (5 stocks, %d IRB rows): IRB==month-end %d, IRB==day-before-published %d, neither %d, only equals a value AFTER published %d' %
      (len(Q), Q.eq_me.sum(), Q.eq_pub.sum(), (~Q.eq_me & ~Q.eq_pub).sum(), Q.eq_later_only.sum()))
print(Q[~Q.eq_me | ~Q.eq_pub].head(15).to_string())

# ---- 8. 歷史年份第二份報表：內部人轉讓 ≥100 萬股事件月報（insider_transfer）對 IRB110 ds_decrease（董監角色）
it = pd.read_csv(META / 'insider_monthly/insider_transfer.csv.gz', dtype={'stock_id': str})
it = it[(it.market == 'sii') & it.role.astype(str).str.contains('董事|監察')]
g2 = it.groupby(['data_ym', 'stock_id'])['shares'].sum().reset_index()
mg = g2.merge(i110[['data_ym', 'stock_id', 'ds_decrease', 'ds_increase']], on=['data_ym', 'stock_id'], how='left')
mg['y'] = mg.data_ym.str[:4].astype(int)
mg['ok'] = mg.ds_decrease >= mg.shares
print('\n[8] insider_transfer (董監, sii) months', len(mg), ' IRB row missing', int(mg.ds_decrease.isna().sum()), ' ds_decrease >= transfer shares', round(float(mg.ok.mean()), 4))
print(mg.groupby(mg.y // 5 * 5)['ok'].agg(['size', 'mean']).round(3).to_string())
print(mg[mg.y.between(2008, 2018)].sample(10, random_state=3)[['data_ym', 'stock_id', 'shares', 'ds_decrease', 'ds_increase', 'ok']].to_string())
