#!/usr/bin/env python3
"""MON-06：ETF 收盤價抽查（原始日 K vs proxy_tr 的 r_cc 反推）、匯率抽查、2008-05-20～11-20 區間報酬、results.json 抽數。python3 -I -B m3_spot.py"""
import json
from pathlib import Path
import pandas as pd, numpy as np
H = Path(__file__).resolve().parent; T = H.parent; RAW = T.parents[1] / 'raw'
P = pd.read_csv(T / 'proxy_tr.csv.gz', parse_dates=['date']).set_index('date')
O = {}
rows = []
for d in ['2017-03-15', '2018-10-11', '2019-08-05', '2020-03-16', '2020-08-07', '2021-06-01', '2022-09-27', '2023-10-20', '2024-08-05', '2025-04-09', '2026-03-02', '2016-06-24']:
    d = pd.Timestamp(d)
    f = RAW / f'tsd_extra/daily/{d.year}/{d.strftime("%Y-%m")}.parquet'
    x = pd.read_parquet(f)
    if not rows: O['daily_cols'] = list(x.columns)
    cc = [c for c in x.columns if c.lower() in ('code', 'stock_id', 'symbol', '證券代號')][0]
    dc = [c for c in x.columns if c.lower() in ('date', '日期')][0]
    clc = [c for c in x.columns if c.lower() in ('close', '收盤價')][0]
    x[dc] = pd.to_datetime(x[dc])
    for code in ['00679B', '00635U']:
        s = x[x[cc].astype(str) == code].set_index(dc)[clc].astype(float).sort_index()
        if d not in s.index: continue
        prv = s[s.index < d]
        if len(prv) == 0:  # 前一天在上個月檔
            pm = d - pd.Timedelta(days=d.day)
            y = pd.read_parquet(RAW / f'tsd_extra/daily/{pm.year}/{pm.strftime("%Y-%m")}.parquet'); y[dc] = pd.to_datetime(y[dc])
            prv = y[y[cc].astype(str) == code].set_index(dc)[clc].astype(float).sort_index()
        r_raw = s.loc[d] / prv.iloc[-1] - 1
        rows.append(dict(date=str(d.date()), code=code, raw_close=s.loc[d], prev_close=prv.iloc[-1], r_raw=r_raw, r_cc_file=float(P.loc[d, f'A{code}_cc']), diff=float(P.loc[d, f'A{code}_cc'] - r_raw)))
O['etf_spot'] = rows
# 匯率抽查：proxy_tr FX vs 央行原檔 vs 鉅亨 USDTWD
fx = pd.read_csv(RAW / 'ext_macro/cbc/7232_銀行間市場新臺幣對美元收盤匯率/FTDOpenData015.csv.gz', encoding='utf-8-sig'); fx.columns = ['d', 'fx']
fx['d'] = pd.to_datetime(fx['d'].astype(str)); fx = fx.set_index('d')['fx']
cn = pd.read_csv(RAW / 'ext_usmkt/tables/best/USDTWD.csv.gz', parse_dates=['date']).set_index('date')['close']
O['fx_spot'] = {str(d.date()): dict(file_FX=float(P.loc[d, 'FX']), cbc=float(fx.get(d, np.nan)), cnyes=float(cn.get(d, np.nan))) for d in pd.to_datetime(['2008-03-20', '2008-10-27', '2011-08-09', '2015-08-24', '2022-10-25'])}
# 2008-05-20～11-20 區間（FINDINGS 寫美債 +20.7%、黃金 −19.2%）
bond = np.where(P.index < pd.Timestamp('2017-01-18'), P['BND_P'], P['A00679B_cc'])
gold = np.where(P.index < pd.Timestamp('2015-04-16'), P['GLD_P'], P['A00635U_cc'])
S = pd.DataFrame({'bond': bond, 'gold': gold}, index=P.index)
O['2008-05-20_to_11-20'] = (1 + S.loc["2008-05-20":"2008-11-20"]).prod().sub(1).to_dict()
O['2008-11-21_to_12-31_bond'] = float((1 + S.loc['2008-11-21':'2008-12-31', 'bond']).prod() - 1)
O['year_seam'] = {y: (1 + S.loc[str(y)]).prod().sub(1).round(4).to_dict() for y in [2008, 2011, 2015, 2018, 2022]}
O['seg_cagr'] = {k: ((1 + S.loc[a:b]).prod() ** (245 / len(S.loc[a:b])) - 1).round(4).to_dict() for k, (a, b) in {'08-15H1': ('2008-01-03', '2015-06-30'), '15H2-18': ('2015-07-01', '2018-12-31'), '19-26': ('2019-01-01', '2026-10-22')}.items()}
json.dump(O, open(H / 'm3_spot.json', 'w'), ensure_ascii=False, indent=1, default=float)
print(json.dumps(O, ensure_ascii=False, indent=1, default=float))
# 黃金「乘匯率」舊版 vs 主口徑（判斷 3.4 改動對假設有利還是不利）
gfx = P['GF_ER'] - P['GLD_P']  # 只為確認兩者差異來源
O['gold_fx_vs_nofx'] = {k: dict(GLD_P=float((1 + P['GLD_P'].loc[a:b]).prod() - 1), GF_ER_withFX=float((1 + P['GF_ER'].loc[a:b]).prod() - 1))
                        for k, (a, b) in {'2008-05-20~11-20': ('2008-05-20', '2008-11-20'), '2008': ('2008-01-02', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'),
                                          '2008-01~2015-04-15': ('2008-01-03', '2015-04-15')}.items()}
json.dump(O, open(H / 'm3_spot.json', 'w'), ensure_ascii=False, indent=1, default=float)
print(O['gold_fx_vs_nofx'])
