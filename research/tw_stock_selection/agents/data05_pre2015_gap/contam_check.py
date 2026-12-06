#!/usr/bin/env python3
"""DATA-05 part C：轉上市股在 asoul 檔裡「轉上市前」的列（其實是上櫃行情，被當成上市、s75 面板 MK=1）。
比對 DATA-03 上櫃日 K 同日收盤；並看這些格有沒有碰到 s75 訊號日（signals.csv 的 sig_date）。
python3 -I -B contam_check.py → contam_rows.csv、contam.json"""
import json, glob
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent
RS = Path('/home/user/-/research/tw_stock_selection')
g = pd.read_csv(HERE / 'gap_list.csv', dtype={'code': str})
g = g[g['kind'].str.startswith('轉上市') & g['tpex_last'].notna()]
a = pd.read_csv(RS / 'raw/pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, usecols=['date', 'code', 'close'])
a = a[a['code'].isin(g['code'])]
a = a.merge(g[['code', 'list_date', 'tpex_last']], on='code')
c = a[a['date'] < a['list_date']].copy()
tp = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'close']) for f in sorted(glob.glob(str(RS / 'raw/ext_tpex_hist/tables/daily/*/*.parquet')))])
tp['date'] = tp['date'].astype(str).str[:10]
c = c.merge(tp.rename(columns={'close': 'tpex_close'}), on=['date', 'code'], how='left')
c['same_as_tpex'] = (c['close'] - c['tpex_close']).abs() < 1e-9
c.to_csv(HERE / 'contam_rows.csv', index=False, encoding='utf-8-sig')
sig = pd.read_csv(RS / 'agents/s75_continuous_2008_2026/signals.csv')
hit = c[c['date'].isin(set(sig['sig_date']))]
out = dict(rows=int(len(c)), codes=int(c['code'].nunique()), same_as_tpex_close=int(c['same_as_tpex'].sum()),
           tpex_close_missing=int(c['tpex_close'].isna().sum()), on_signal_dates=hit[['date', 'code']].to_dict('records'))
(HERE / 'contam.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps(out, ensure_ascii=False, indent=1))
