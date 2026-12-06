#!/usr/bin/env python3
"""MON-10 B2／B4：凍結格交易明細抽 14 筆，與原始日 K（2015-06 前 asoul、之後 tsd_extra/daily）的開盤價逐筆比對；
再看淨值日報酬極端值（假報酬檢查）。python3 -I -B b2_prices.py"""
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent.parent
RAW = H.parents[1] / 'raw'
tr = pd.read_csv(H / 'trades_frozen_v3.csv.gz', dtype={'code': str}, parse_dates=['ent_date', 'exit_date'])
tr = tr[tr['why'] != 'open_end']
pick = tr.groupby(tr['ent_date'].dt.year).head(1).head(14)
asoul = None
def opn(code, d):
    global asoul
    if d < pd.Timestamp('2015-07-01'):
        if asoul is None:
            asoul = pd.read_csv(RAW / 'pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, usecols=['date', 'code', 'open', 'close', 'xflag'], parse_dates=['date'])
        x = asoul[(asoul.code == code) & (asoul.date == d)]
    else:
        f = RAW / 'tsd_extra/daily' / str(d.year) / f'{d:%Y-%m}.parquet'
        x = pd.read_parquet(f, columns=['date', 'code', 'open', 'close']); x['date'] = pd.to_datetime(x['date'])
        x = x[(x.code == code) & (x.date == d)]
    return float(x['open'].iloc[0]) if len(x) else np.nan
rows = []
for y in pick.itertuples():
    oe = opn(y.code, y.ent_date); ox = opn(y.code, y.exit_date)
    rows.append(dict(code=y.code, ent=str(y.ent_date.date()), open_ent=oe, buy_px_ratio=y.cost / (y.shares * oe), exit=str(y.exit_date.date()), open_exit=ox,
                     sell_px_ratio=y.proceeds / (y.shares * ox)))
D = pd.DataFrame(rows)
print(D.to_string(index=False))
M = pd.read_csv(H / 'nav_main.csv.gz', parse_dates=['date']).set_index('date')
for c in ('BRD_STOP_Q20|v3|strict|B2', 'BASE|v3|strict|B2'):
    r = M[c].pct_change().dropna()
    print(c, '最大日報酬', r.nlargest(3).round(4).to_dict(), '最小', r.nsmallest(3).round(4).to_dict())
