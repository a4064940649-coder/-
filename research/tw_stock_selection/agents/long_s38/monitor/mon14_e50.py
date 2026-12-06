#!/usr/bin/env python3
"""MON-14：nav_main 的 0050含息 欄與 e50_spliced.csv、官方 etf_0050_tr.csv（2015 起）、舊來源 jonatw etf_0050.csv（2015 前）抽 12 日比對。python3 -I -B mon14_e50.py"""
from pathlib import Path
import numpy as np, pandas as pd
D = Path(__file__).resolve().parent.parent; RS = D.parents[1]
nm = pd.read_csv(D / 'nav_main.csv.gz', index_col=0, parse_dates=True, usecols=['date', '0050含息'])['0050含息']
sp = pd.read_csv(D.parent / 's75_continuous_2008_2026' / 'v2_2026-11-21' / 'e50_spliced.csv', index_col=0, parse_dates=True)['adj']
of = pd.read_csv(RS / 'raw' / 'e50_tr_official' / 'etf_0050_tr.csv', index_col=0, parse_dates=True)['adj']
old = pd.read_csv('/home/user/jonatw/finlab-txd/data/raw/etf_0050.csv', index_col=0, parse_dates=True)['adj']
d0 = nm.index[0]
days = ['2008-01-02', '2008-05-19', '2008-11-20', '2011-08-09', '2013-06-25', '2014-12-31', '2015-01-05', '2015-08-24', '2018-10-11', '2020-03-19', '2022-10-25', '2026-10-22']
k_sp = 1e6 / sp[d0]; k_of = nm['2015-01-05'] / of['2015-01-05']; k_old = nm[d0] / old[d0]
print('日期 nav_main 0050 | e50_spliced×k | 官方(2015起)×k | 舊來源(2015前)×k')
for d in days:
    v = nm[d]
    print(d, round(v, 4), round(sp[d] * k_sp / v - 1, 9), (round(of[d] * k_of / v - 1, 9) if d >= '2015-01-05' else '-'), (round(old[d] * k_old / v - 1, 9) if d < '2015-01-05' else '-'))
print('全期 vs spliced 最大相對差', float(np.max(np.abs(sp.reindex(nm.index) * k_sp / nm - 1))))
print('2015 起 vs 官方 最大相對差', float(np.max(np.abs((of.reindex(nm.loc['2015-01-05':].index).ffill() * k_of / nm.loc['2015-01-05':] - 1)))))
print('2015 前 vs 舊來源 最大相對差', float(np.max(np.abs(old.reindex(nm.loc[:'2014-12-31'].index) * k_old / nm.loc[:'2014-12-31'] - 1))))
