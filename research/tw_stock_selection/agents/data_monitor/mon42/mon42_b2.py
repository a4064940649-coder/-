#!/usr/bin/env python3
"""MON-42 B2：選中格 15 筆交易的進場／出場開盤價，panel_cs 對 data_panel（不同上游拼接）比對。python3 -I -B mon42_b2.py"""
from pathlib import Path
import numpy as np, pandas as pd
RS = Path('/home/user/-/research/tw_stock_selection'); OUT = Path(__file__).resolve().parent
z = np.load('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont/panel_cs.npz')
I = pd.DatetimeIndex(z['IDX']); COLS = list(z['COLS'].astype(str)); O = z['O']
dpo = pd.read_parquet(RS / 'data_panel/panel/open.parquet'); src = pd.read_parquet(RS / 'data_panel/panel/src.parquet')
t = pd.read_csv(RS / 'agents/new07/trades_main.csv.gz', dtype={'code': str}, parse_dates=['ent_date', 'exit_date']).sample(15, random_state=5)
rows = []
for r in t.itertuples():
    for k, d in (('進', r.ent_date), ('出', r.exit_date)):
        p = O[I.get_loc(d), COLS.index(r.code)]
        q = dpo[r.code].get(d, np.nan) if r.code in dpo else np.nan
        s = src[r.code].get(d, np.nan) if r.code in src else np.nan
        rows.append((r.code, k, str(d.date()), p, q, s, abs(p - q) if np.isfinite(q) else np.nan))
df = pd.DataFrame(rows, columns=['code', 'side', 'date', 'open_panel_cs', 'open_data_panel', 'dp_src', 'absdiff'])
df.to_csv(OUT / 'b2_open_sample.csv', index=False)
print(df.to_string()); print('有第二來源', int(df.absdiff.notna().sum()), '／', len(df), '；差 0 的', int((df.absdiff < 1e-9).sum()))
