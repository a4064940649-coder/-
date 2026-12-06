#!/usr/bin/env python3
"""MON-37：檢查「有收盤但無筆數／無開盤」的怪列，看引擎（TR＝收盤與開盤都 >0）會不會把它當成交。python3 -I -B m01b_oddrows.py"""
import glob, pandas as pd
RS = '/home/user/-/research/tw_stock_selection'
d = pd.concat([pd.read_csv(f, dtype={'cb_id': str}) for f in sorted(glob.glob(f'{RS}/raw/ext_cb/cb_daily/cb_daily_*.csv.gz'))], ignore_index=True)
e = d[d['trade_type'] == '等價']
hc = e['close'].notna() & (e['close'] > 0); ho = e['open'].notna() & (e['open'] > 0)
tr = pd.to_numeric(e['trades'], errors='coerce').fillna(0); un = pd.to_numeric(e['units'], errors='coerce').fillna(0)
a = e[hc & (tr == 0)]
print('有收盤、筆數 0：', len(a), '其中有開盤', int((a['open'].notna() & (a['open'] > 0)).sum()), '年份', pd.to_datetime(a['date']).dt.year.value_counts().sort_index().to_dict())
print(a.head(5).to_string())
b = e[~hc & (tr > 0)]
print('無收盤、筆數>0：', len(b)); print(b.head(5).to_string())
c = e[hc & ~ho]
print('有收盤無開盤：', len(c), '其中筆數>0', int((pd.to_numeric(c['trades'], errors='coerce').fillna(0) > 0).sum()))
print(c[pd.to_numeric(c['trades'], errors='coerce').fillna(0) > 0].head(5).to_string())
ok = e[hc & ho]
print('引擎 TR 列（收開都>0）中 單位=0：', int((pd.to_numeric(ok['units'], errors='coerce').fillna(0) == 0).sum()))
