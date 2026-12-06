#!/usr/bin/env python3
"""MON-38 m10：B2 台股價格抽查。以 m04 抽到的 18 筆 NDX_K5 交易的（進場日×代號）與（出場日×代號）開盤／收盤／成交值，對原始日 K
（2015-01-05 前 raw/pre2015/asoul_twse_2007_2015H1、之後 raw/tsd_extra/daily）逐筆比對面板 panel_cs.npz。python3 -I -B"""
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent; RAW = Path('/home/user/-/research/tw_stock_selection/raw')
z = np.load('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont/panel_cs.npz')
IDX = pd.DatetimeIndex(z['IDX']); COLS = list(z['COLS'].astype(str))
s = pd.read_csv(H / 'm04_trade_sample.csv', dtype={'code': str})
pts = [(r.ent, r.code) for r in s.itertuples()][:12] + [(r.exit, r.code) for r in s.itertuples()][12:18]
a = pd.read_csv(RAW / 'pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, parse_dates=['date'])
rows = []
for d, c in pts:
    d = pd.Timestamp(d); i = IDX.get_loc(d); j = COLS.index(c)
    if d < pd.Timestamp('2015-01-05'):
        x = a[(a.date == d) & (a.code == c)].iloc[0]; src = 'asoul'
    else:
        x = pd.read_parquet(RAW / f'tsd_extra/daily/{d.year}/{d:%Y-%m}.parquet'); x = x[(pd.to_datetime(x.date) == d) & (x.code.astype(str) == c) & (x.market == 'twse')].iloc[0]; src = 'daily'
    p = (z['O'][i, j], z['C'][i, j], z['AMT'][i, j])
    rows.append(dict(date=str(d.date()), code=c, src=src, raw_O=x.open, pan_O=p[0], raw_C=x.close, pan_C=p[1], raw_AMT=x.amount, pan_AMT=p[2],
                     same=bool(np.allclose([x.open, x.close, x.amount], p, rtol=1e-9))))
df = pd.DataFrame(rows); df.to_csv(H / 'm10_price_sample.csv', index=False)
pd.set_option('display.width', 250); print(df.to_string(index=False)); print('一致', int(df.same.sum()), '/', len(df))
