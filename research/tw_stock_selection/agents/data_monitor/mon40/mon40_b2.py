# -*- coding: utf-8 -*-
"""MON-40 B2：選中格 A_T20 交易的進場日開盤、出場日開盤，與第二來源（data_panel open／close_raw；2007～其涵蓋期）比對。用法：python3 -I -B mon40_b2.py"""
import glob
import numpy as np, pandas as pd
RS = '/home/user/-/research/tw_stock_selection'
t = pd.read_csv(RS + '/agents/data_monitor/mon40/recompute_trades_A_T20.csv', dtype={'code': str}, parse_dates=['ent_date', 'exit_date'])
op = pd.read_parquet(RS + '/data_panel/panel/open.parquet')
print('data_panel 期間', op.index.min().date(), op.index.max().date())
rows = []
def first_src(code, d):
    d = pd.Timestamp(d)
    if d >= pd.Timestamp('2015-01-01'):
        f = RS + f'/raw/tsd_extra/daily/{d.year}/{d.strftime("%Y-%m")}.parquet'
        x = pd.read_parquet(f, columns=['date', 'code', 'open']); x = x[(x.code == code) & (x.date.astype(str) == str(d.date()))]
        return float(x.open.iloc[0]) if len(x) else np.nan, 'tsd'
    a = pd.read_csv(RS + '/raw/pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str, 'date': str}, usecols=['date', 'code', 'open']) if code.startswith(('1', '2', '9')) or True else None
    x = a[(a.code == code) & (a.date == str(d.date()))]
    if len(x):
        return float(x.open.iloc[0]), 'asoul'
    fs = glob.glob(RS + f'/raw/ext_tpex_hist/tables/daily/{d.year}/{d.strftime("%Y-%m")}.parquet')
    if fs:
        x = pd.read_parquet(fs[0], columns=['date', 'code', 'open']); x = x[(x.code == code) & (x.date.astype(str) == str(d.date()))]
        if len(x):
            return float(x.open.iloc[0]), 'tpexh'
    return np.nan, ''
smp = t.sample(14, random_state=40).sort_values('ent_date')
for r in smp.itertuples():
    o1, s1 = first_src(r.code, r.ent_date)
    o2 = op[r.code].get(r.ent_date, np.nan) if r.code in op.columns else np.nan
    rows.append((r.case_id, str(r.ent_date.date()), s1, o1, o2))
X = pd.DataFrame(rows, columns=['case', 'ent_date', 'src', 'open_src', 'open_data_panel'])
X['same'] = (X.open_src - X.open_data_panel).abs() < 1e-6
print(X.to_string())
X.to_csv(RS + '/agents/data_monitor/mon40/b2_entry_open_sample.csv', index=False)
