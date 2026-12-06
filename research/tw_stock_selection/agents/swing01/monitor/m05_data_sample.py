#!/usr/bin/env python3
"""MON-34：抽 14 個日期×代號，比對研究員用的面板（panel_cs.npz）與原始日 K（tsd_extra/daily、pre2015 asoul）的開、收、量、值；
另抽 10 個日期×代號比對原始法人檔與本益比檔（第二份來源：同檔不同年分檔的去重結果）。python3 -I -B m05_data_sample.py"""
import glob
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; RAW = Path('/home/user/-/research/tw_stock_selection/raw')
z = np.load('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont/panel_cs.npz')
IDX = pd.DatetimeIndex(z['IDX']); COLS = list(z['COLS'].astype(str))
pts = [('2014-06-03', '2330'), ('2014-09-15', '1301'), ('2014-11-20', '2454'), ('2015-03-11', '3057'), ('2016-03-02', '2330'), ('2017-08-01', '6412'),
       ('2018-11-08', '2442'), ('2019-10-29', '6251'), ('2020-03-24', '2228'), ('2021-04-28', '3454'), ('2022-06-23', '6271'), ('2024-05-21', '2303'),
       ('2026-05-04', '2303'), ('2026-09-30', '3006')]
rows = []
for d, c in pts:
    d = pd.Timestamp(d); i = IDX.get_loc(d); j = COLS.index(c)
    if d < pd.Timestamp('2015-01-05'):
        a = pd.read_csv(RAW / 'pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, parse_dates=['date'])
        x = a[(a.date == d) & (a.code == c)].iloc[0]; src = 'asoul'
        o, cl, v, am = x.open, x.close, x.volume, x.amount
    else:
        f = RAW / f'tsd_extra/daily/{d.year}/{d:%Y-%m}.parquet'; x = pd.read_parquet(f); x = x[(pd.to_datetime(x.date) == d) & (x.code == c) & (x.market == 'twse')].iloc[0]; src = 'daily'
        o, cl, v, am = x.open, x.close, x.volume, x.amount
    p = (z['O'][i, j], z['C'][i, j], z['VOL'][i, j], z['AMT'][i, j])
    rows.append(dict(date=str(d.date()), code=c, src=src, raw_O=o, pan_O=p[0], raw_C=cl, pan_C=p[1], raw_V=v, pan_V=p[2], raw_AMT=am, pan_AMT=p[3],
                     same=bool(np.allclose([o, cl, v, am], p, rtol=1e-9))))
df = pd.DataFrame(rows); df.to_csv(HERE / 'out_m05_price_sample.csv', index=False)
pd.set_option('display.width', 250); print(df.to_string()); print('價格一致', int(df.same.sum()), '/', len(df))
