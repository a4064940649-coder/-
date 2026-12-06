# MON-45 疑點 1：加權指數開盤值口徑 2014→2015 是否改變。自寫，不 import 研究員程式。
# 執行：python3 -I -B mon45_taiex_open.py
import numpy as np
import pandas as pd

R = '/home/user/-/research/tw_stock_selection/'
src = {
    'cnyes': R + 'raw/ext_usmkt/tables/by_source/TAIEX__cnyes.csv.gz',
    'local': R + 'raw/ext_usmkt/tables/by_source/TAIEX__local.csv.gz',
    'o6': R + 'agents/integrate_o6/data/taiex_twii.csv',
}
D = {}
for k, f in src.items():
    t = pd.read_csv(f)
    t['date'] = pd.to_datetime(t['date'])
    t = t[(t['date'] >= '2005-01-01') & (t['date'] <= '2026-12-04')].sort_values('date').reset_index(drop=True)
    t['pc'] = t['close'].shift()
    t['g'] = np.log(t['open'] / t['pc'])
    t['i'] = np.log(t['close'] / t['open'])
    D[k] = t.dropna(subset=['g'])

print('== 三個來源開盤值逐年不一致比例（|差|>0.01%）')
a = D['cnyes'][['date', 'open', 'close']]
for k in ['local', 'o6']:
    j = a.merge(D[k][['date', 'open', 'close']], on='date', suffixes=('', '_' + k))
    j['do'] = (j['open'] / j['open_' + k] - 1).abs() > 1e-4
    j['dc'] = (j['close'] / j['close_' + k] - 1).abs() > 1e-4
    print(k, '共同日', len(j), '迄', j['date'].max().date())
    print(j.groupby(j['date'].dt.year)[['do', 'dc']].mean().round(4).T.to_string())

print('\n== 逐年（cnyes）：VR＝var(i)/var(g)、跳空變異占比、corr(g,i)、開盤=前收比例、開盤=最高或最低比例')
t = D['cnyes']
rows = []
for y, x in t.groupby(t['date'].dt.year):
    rows.append(dict(y=y, n=len(x), VR=x['i'].var() / x['g'].var(), gapshare=x['g'].var() / (x['g'] + x['i']).var(),
                     corr=np.corrcoef(x['g'], x['i'])[0, 1], absg_bp=x['g'].abs().mean() * 1e4,
                     open_eq_pc=float(((x['open'] - x['pc']).abs() < 0.005).mean()),
                     open_is_hi_or_lo=float(((x['open'] == x['high']) | (x['open'] == x['low'])).mean())))
yr = pd.DataFrame(rows)
print(yr.round(3).to_string(index=False))
yr.to_csv(R + 'agents/data_monitor/mon45/taiex_open_by_year.csv', index=False, float_format='%.6g')

# 個股重建「真實開盤缺口」：每日前一日成交值前 50 大上市普通股，成交值加權 ln(開/前收)（只用無事件、前一市場日有成交者）
print('\n== 以個股重建的大型股開盤缺口 vs 加權指數 g：逐年斜率、相關')
aso = pd.read_csv(R + 'raw/pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str},
                  usecols=['date', 'code', 'open', 'close', 'amount', 'xflag'])
aso['date'] = pd.to_datetime(aso['date'])
aso = aso[(aso['date'] >= '2008-01-01') & (aso['date'] <= '2014-12-31')]
import glob
parts = []
for f in sorted(glob.glob(R + 'raw/tsd_extra/daily/*/*.parquet')):
    ym = f.split('/')[-1][:7]
    if ym < '2014-11' or ym > '2026-12':
        continue
    d = pd.read_parquet(f, columns=['date', 'code', 'market', 'open', 'close', 'amount'])
    d = d[d['market'] == 'twse'].drop(columns='market')
    parts.append(d)
tsd = pd.concat(parts)
tsd['date'] = pd.to_datetime(tsd['date'])
tsd = tsd[tsd['date'] <= '2026-12-04']
tsd['xflag'] = 0
px = pd.concat([aso[aso['date'] < tsd['date'].min()], tsd])
px = px[px['code'].str.match(r'^[1-9]\d{3}$') & (px['open'] > 0) & (px['close'] > 0)]
cal = pd.DatetimeIndex(t['date'])
px = px[px['date'].isin(cal)].sort_values(['code', 'date'])
k = pd.Series(np.arange(len(cal)), index=cal)
px['k'] = k.reindex(px['date']).values
g = px.groupby('code')
px['pc'] = g['close'].shift()
px['pk'] = g['k'].shift()
px['pamt'] = g['amount'].shift()
# 剔除除權息事件日（twt49u 2014 起；2014 前用 xflag）
ex = pd.concat([pd.read_csv(f, dtype=str, usecols=['date', 'code']) for f in glob.glob(R + 'raw/twt49u/twse-exright/*/*.csv.gz')])
ex['date'] = pd.to_datetime(ex['date'])
ex['ev'] = 1
px = px.merge(ex.drop_duplicates(), on=['date', 'code'], how='left')
px = px[(px['pk'] == px['k'] - 1) & px['ev'].isna() & (px['xflag'] != 1)]
px['gg'] = np.log(px['open'] / px['pc'])
px = px[px['gg'].abs() < 0.1]
px['rk'] = px.groupby('date')['pamt'].rank(ascending=False)
top = px[px['rk'] <= 50]
rec = top.groupby('date').apply(lambda v: np.average(v['gg'], weights=v['pamt']), include_groups=False).rename('g_rec')
j = t.set_index('date')[['g']].join(rec, how='inner').dropna()
rows = []
for y, x in j.groupby(j.index.year):
    b = np.polyfit(x['g_rec'], x['g'], 1)[0]
    rows.append(dict(y=y, n=len(x), slope_taiex_on_rec=b, corr=np.corrcoef(x['g_rec'], x['g'])[0, 1],
                     sd_taiex_g_bp=x['g'].std() * 1e4, sd_rec_g_bp=x['g_rec'].std() * 1e4))
rr = pd.DataFrame(rows)
print(rr.round(3).to_string(index=False))
rr.to_csv(R + 'agents/data_monitor/mon45/taiex_open_vs_rebuilt.csv', index=False, float_format='%.6g')

# 補充：重建組合的盤中（成交值加權 ln(收/開)）與同組 VR；2330 逐年 VR；cnyes 與 local 開盤不一致的日子
print('\n== 重建大型股組合 VR（var(i)/var(g)）逐年；加權指數 var(i)、var(g) 逐年（bp²）')
top = top.copy()
top['ii'] = np.log(top['close'] / top['open'])
rec2 = top.groupby('date').apply(lambda v: pd.Series(dict(g=np.average(v['gg'], weights=v['pamt']),
                                                           i=np.average(v['ii'], weights=v['pamt']))), include_groups=False)
rows = []
for y, x in rec2.groupby(rec2.index.year):
    tx = t[t['date'].dt.year == y]
    rows.append(dict(y=y, VR_rebuilt=x['i'].var() / x['g'].var(), VR_taiex=tx['i'].var() / tx['g'].var(),
                     var_g_taiex=tx['g'].var() * 1e8, var_i_taiex=tx['i'].var() * 1e8,
                     var_g_rebuilt=x['g'].var() * 1e8, var_i_rebuilt=x['i'].var() * 1e8))
print(pd.DataFrame(rows).round(2).to_string(index=False))
s = px[px['code'] == '2330']
print('\n2330 逐年 VR（無事件日）：')
s = s.assign(ii=np.log(s['close'] / s['open']))
print(s.groupby(s['date'].dt.year).apply(lambda v: round(v['ii'].var() / v['gg'].var(), 3), include_groups=False).to_string())
j = D['cnyes'][['date', 'open', 'high', 'low', 'close']].merge(D['local'][['date', 'open']], on='date', suffixes=('', '_l'))
bad = j[(j['open'] / j['open_l'] - 1).abs() > 1e-4]
print('\ncnyes vs local 開盤不一致日（全部）：', len(bad))
print(bad.assign(rel=(bad['open'] / bad['open_l'] - 1)).to_string(index=False))
