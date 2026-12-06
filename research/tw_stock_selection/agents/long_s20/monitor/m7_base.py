#!/usr/bin/env python3
"""MON-26 C1：long_base_v3 navC 對 nav_main cont|CUR 與 nav_paths cont|CUR|100萬|+0 到分逐日比對。python3 -I -B m7_base.py"""
import pandas as pd
A = '/home/user/-/research/tw_stock_selection/agents/'
b = pd.read_csv(A + 'long_base_v3/base_daily_v3.csv.gz', index_col=0, parse_dates=True)['navC']
m = pd.read_csv(A + 'long_s20/nav_main.csv.gz', index_col=0, parse_dates=True)['cont|CUR']
p = pd.read_csv(A + 'long_s20/nav_paths_v3.csv.gz', index_col=0, parse_dates=True, usecols=['date', 'cont|CUR|100萬|+0'])['cont|CUR|100萬|+0']
print('days', len(b), len(m), 'same index', b.index.equals(m.index), 'cent diffs', int((b.round(2) != m.round(2)).sum()), 'max abs', float((b - m).abs().max()), 'paths vs main diffs', int((p != m).sum()))
