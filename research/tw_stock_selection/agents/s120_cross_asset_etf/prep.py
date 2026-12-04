#!/usr/bin/env python3
"""S120 資料準備：從官方日 K（raw/tsd_extra/daily）抽出 ETF（代號 00 開頭），加上除權息事件（上市 raw/twt49u、上櫃 otc_exright）。
輸出 etf_daily.parquet（未還原 OHLC）、etf_events.csv、data_inventory.json。只讀本機資料。"""
import glob, json, os
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent
RAW = HERE.parents[1] / 'raw'
fs = sorted(glob.glob(str(RAW / 'tsd_extra/daily/*/*.parquet')))
parts = []
for f in fs:
    d = pd.read_parquet(f, columns=['date', 'code', 'name', 'market', 'open', 'high', 'low', 'close', 'volume', 'amount', 'price_basis'])
    d = d[d.code.str.match(r'^00\d') & d.market.isin(['twse', 'tpex'])]
    parts.append(d)
df = pd.concat(parts, ignore_index=True)
df['date'] = pd.to_datetime(df['date'])
df.to_parquet(HERE / 'etf_daily.parquet', index=False)
ev = []
for f in sorted(glob.glob(str(RAW / 'twt49u/twse-exright/*/*.csv.gz'))):
    e = pd.read_csv(f, dtype={'code': str}); e['src'] = 'twt49u'; ev.append(e[e.code.str.match(r'^00\d')])
for f in sorted(glob.glob(str(RAW / 'tsd_extra/otc_exright/*/*.parquet'))):
    e = pd.read_parquet(f); e = e[e.code.str.match(r'^00\d')][['date', 'code', 'prev_close', 'ref_price', 'value', 'type']].copy(); e['src'] = 'otc_exright'; ev.append(e)
ev = pd.concat(ev, ignore_index=True); ev['date'] = pd.to_datetime(ev['date'].astype(str))
ev = ev.drop_duplicates(['date', 'code']).sort_values(['code', 'date'])
ev.to_csv(HERE / 'etf_events.csv', index=False)
g = df[df.close.notna()].groupby('code')
inv = {}
for c, x in g:
    e = ev[ev.code == c]
    inv[c] = {'name': x.name.iloc[-1], 'market': x.market.iloc[-1], 'first': str(x.date.min().date()), 'last': str(x.date.max().date()),
              'days': int(len(x)), 'median_amount_mn': round(float(x.amount.median()) / 1e6, 2), 'n_dividend_events': int(len(e)),
              'event_types': sorted(e.type.astype(str).unique().tolist())}
json.dump({'n_etf': len(inv), 'daily_range': [str(df.date.min().date()), str(df.date.max().date())], 'etf': inv}, open(HERE / 'etf_list_raw.json', 'w'), ensure_ascii=False, indent=1)
print(len(inv), df.date.min(), df.date.max(), len(ev))
