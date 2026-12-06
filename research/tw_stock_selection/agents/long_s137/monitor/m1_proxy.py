#!/usr/bin/env python3
"""MON-06 監控員：自己從原始檔重算美債／黃金代理，抽年比 proxy_tr.csv.gz；查接縫、時差、匯率時點。python3 -I -B m1_proxy.py
不 import 研究員程式。輸出 m1_proxy.json（同資料夾）。"""
import glob, json, math
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent; T = H.parent; RAW = T.parents[1] / 'raw'
O = {}
# --- 原始資料
Y = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(str(RAW / 'ext_usmkt/raw_dl/ustreasury/par_yield_*.csv')))])
Y['Date'] = pd.to_datetime(Y['Date']); Y = Y.drop_duplicates('Date').set_index('Date').sort_index()
Y = Y[['3 Mo', '10 Yr', '20 Yr', '30 Yr']].apply(pd.to_numeric, errors='coerce').loc['2006':].ffill()
al = pd.read_csv(RAW / 'ext_usmkt/tables/tw_us_alignment.csv.gz', parse_dates=['tw_date', 'us_close_date']).set_index('tw_date')
P = pd.read_csv(T / 'proxy_tr.csv.gz', parse_dates=['date']).set_index('date')
cal = P.index
fx = pd.read_csv(RAW / 'ext_macro/cbc/7232_銀行間市場新臺幣對美元收盤匯率/FTDOpenData015.csv.gz', encoding='utf-8-sig')
fx.columns = ['d', 'fx']; fx['d'] = pd.to_datetime(fx['d'].astype(str)); fx = fx.set_index('d')['fx'].astype(float)
g = pd.read_csv(RAW / 'ext_usmkt/tables/best/GOLD_FUT.csv.gz', parse_dates=['date']).set_index('date')['close'].astype(float).loc['2006':]

# --- 美債：自己寫的平價債公式（迴圈，逐日）
def bond_level(col, M):
    y = Y[col].values / 100; d = Y.index
    lv = [1.0]
    for i in range(1, len(y)):
        c, yy = y[i - 1], y[i]; dt = (d[i] - d[i - 1]).days / 365.25
        if np.isnan(c) or np.isnan(yy): lv.append(lv[-1]); continue  # 30 年期 2006-02 前沒發行
        v = (1 + yy / 2) ** (-2 * M); price = c / yy * (1 - v) + v
        lv.append(lv[-1] * (price + c * dt))
    return pd.Series(lv, index=d)
L20, L30 = bond_level('20 Yr', 20), bond_level('30 Yr', 30)
usd_dates = al['us_close_date'].reindex(cal)
def to_tw(level):  # 台股日 d 的值＝≤ us_close_date(d) 的最後一個美國值
    v = level.reindex(pd.DatetimeIndex(usd_dates.values), method='ffill').values
    return pd.Series(v, index=cal)
r20 = to_tw(L20).pct_change(); r30 = to_tw(L30).pct_change(); rb_usd = (r20 + r30) / 2
fxd = fx.reindex(cal, method='ffill')
bnd = (1 + rb_usd) * fxd / fxd.shift(1) - 1 - 0.0015 / 245
O['bond_daily_maxabs_diff_vs_BND_P_2008_2017'] = float((bnd - P['BND_P']).loc['2008-01-03':'2017-01-17'].abs().max())
yr = lambda s, y: float((1 + s.loc[str(y)]).prod() - 1)
O['bond_year'] = {y: dict(mine_twd=yr(bnd, y), file_BND_P=yr(P['BND_P'], y), mine_usd=yr(rb_usd, y), file_usd=yr(P['B2030_USD'], y),
                          mine_B20_usd=yr(r20, y), mine_B30_usd=yr(r30, y)) for y in [2008, 2011, 2022]}
# 粗估 2008：存續期間×殖利率變化＋凸性＋票息（美國日曆年殖利率）
def rough(col, M, a='2007-12-31', b='2008-12-31'):
    y0 = Y[col].loc[:a].iloc[-1] / 100; y1 = Y[col].loc[:b].iloc[-1] / 100
    # 平價債修正存續期間與凸性（數值微分）
    pr = lambda yy: y0 / yy * (1 - (1 + yy / 2) ** (-2 * M)) + (1 + yy / 2) ** (-2 * M)
    h = 1e-4; D = -(pr(y0 + h) - pr(y0 - h)) / (2 * h); C = (pr(y0 + h) - 2 + pr(y0 - h)) / h / h
    dy = y1 - y0
    return dict(y0=y0, y1=y1, mod_dur=D, convexity=C, dur_part=-D * dy, conv_part=0.5 * C * dy * dy, coupon=y0,
                one_shot_total=pr(y1) - 1 + y0)
O['bond_2008_rough'] = {'20Y': rough('20 Yr', 20), '30Y': rough('30 Yr', 30)}
O['bond_2008_usd_calendar_mine'] = {'B20': float(L20.loc['2008-12-31'] / L20.loc['2007-12-31'] - 1),
                                    'B30': float(L30.loc['2008-12-31'] / L30.loc['2007-12-31'] - 1)}
O['bond_2008_usd_calendar_mine']['B2030_avg_of_daily'] = float((1 + (L20.pct_change() + L30.pct_change()) / 2).loc['2008-01-01':'2008-12-31'].prod() - 1)
O['bond_2008_usd_tw_aligned_2008_last_day_effect'] = {'20Y_2008-12-30': float(Y.loc['2008-12-30', '20 Yr']), '20Y_2008-12-31': float(Y.loc['2008-12-31', '20 Yr']),
    '30Y_2008-12-30': float(Y.loc['2008-12-30', '30 Yr']), '30Y_2008-12-31': float(Y.loc['2008-12-31', '30 Yr'])}
# --- 黃金：近月期貨 − 3 個月國庫券×Δ − 1%/245，不乘匯率
y3 = Y['3 Mo'].reindex(g.index, method='ffill') / 100
gl = [1.0]; gi = g.index; gv = g.values; y3v = y3.values
for i in range(1, len(gv)):
    dt = (gi[i] - gi[i - 1]).days / 365.25
    if np.isnan(y3v[i - 1]): gl.append(gl[-1]); continue
    gl.append(gl[-1] * (gv[i] / gv[i - 1] - y3v[i - 1] * dt))
gld = to_tw(pd.Series(gl, index=gi)).pct_change() - 0.01 / 245
O['gold_daily_maxabs_diff_vs_GLD_P_2008_2015'] = float((gld - P['GLD_P']).loc['2008-01-03':'2015-04-15'].abs().max())
O['gold_year'] = {y: dict(mine=yr(gld, y), file_GLD_P=yr(P['GLD_P'], y), raw_fut_usd=float(g.loc[:f'{y}-12-31'].iloc[-1] / g.loc[:f'{y-1}-12-31'].iloc[-1] - 1))
                  for y in [2008, 2011, 2013]}
# 黃金期貨日報酬極端值（換月跳動檢查）
gr = g.pct_change().loc['2008':'2015-04']
O['gold_fut_extreme_days_2008_2015'] = {str(k.date()): float(v) for k, v in gr[gr.abs() > 0.06].items()}
# --- 匯率：當天 vs 前一天（只看 2008～2016 代理期美債）
fxl = pd.Series([fx[fx.index < d].iloc[-1] if (fx.index < d).any() else np.nan for d in cal], index=cal)
O['fx_same_day_note'] = '央行 7232 是台北 16:00 收盤；台股 13:30 收盤；catalog.csv 可得日規則＝次一交易日開盤'
O['fx_lag_bond_year_diff'] = {y: dict(fx_now=yr(P['BND_P'], y), fx_lag=yr(P['B2030_FXL'], y)) for y in [2008, 2011]}
# --- 時差：proxy 的 day d 美國部分是否等於 us_close_date(d) 那天的美國報酬
chk = []
for d in ['2008-10-10', '2008-10-14', '2011-08-08', '2011-08-09', '2017-01-17', '2008-11-24']:
    d = pd.Timestamp(d)
    if d not in cal: continue
    u = al.loc[d, 'us_close_date']; prev = cal[cal.get_loc(d) - 1]; up = al.loc[prev, 'us_close_date']
    chk.append(dict(tw=str(d.date()), us_close=str(u.date()), us_prev=str(up.date()),
                    B30_usd_file=float(P.loc[d, 'B30_USD']), B30_usd_from_raw=float(L30.loc[:u].iloc[-1] / L30.loc[:up].iloc[-1] - 1),
                    gold_raw_us=float(g.loc[:u].iloc[-1] / g.loc[:up].iloc[-1] - 1), GF_RAW_USD_file=float(P.loc[d, 'GF_RAW_USD'])))
O['alignment_spot'] = chk
# --- 接縫：前後 5 天
for code, cut, prx in [('00679B', '2017-01-18', 'BND_P'), ('00635U', '2015-04-16', 'GLD_P')]:
    i = cal.get_loc(pd.Timestamp(cut))
    w = P.iloc[i - 4:i + 4][[prx, f'A{code}_cc', f'A{code}_on', f'A{code}_id']]
    O[f'seam_{code}'] = {str(k.date()): {c: (None if pd.isna(v) else float(v)) for c, v in row.items()} for k, row in w.iterrows()}
    O[f'seam_{code}_first_valid'] = str(P[f'A{code}_cc'].first_valid_index().date())
json.dump(O, open(H / 'm1_proxy.json', 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps(O, ensure_ascii=False, indent=1, default=str))
dd = (bnd - P['BND_P']).loc['2008-01-03':'2017-01-17']
print('bond diff top', dd.abs().sort_values().tail(5).to_dict(), 'n>1e-8', int((dd.abs() > 1e-8).sum()))
print('gold check day 2008 extreme', {k: v for k, v in O['gold_fut_extreme_days_2008_2015'].items()})
