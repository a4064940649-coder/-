#!/usr/bin/env python3
"""MON-25：C1 多頭部分＝長期基底：longtool.run（v3 嚴、v3×2、v2 嚴；100 萬、位移 0、無掛勾）對 long_base_v3 base_daily navC 逐日到分；nav_main 的 base_v3 欄對 base 檔。python3 -I -B m8_base.py > m8_out.txt"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent; AG = H.parent.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T
for ver, cost, f in (('v3', 'strict', 'base_daily_v3.csv.gz'), ('v3', 'x2', 'base_daily_v3_x2.csv.gz'), ('v2', 'strict', 'base_daily_v2.csv.gz')):
    b = pd.read_csv(AG / 'long_base_v3' / f, parse_dates=['date']).set_index('date')['navC']
    r = T.run(version=ver, cost=cost).nav.reindex(b.index)
    print(ver, cost, '天數', len(b), '到分最大差', float((r.round(2) - b.round(2)).abs().max()), '期末', round(float(b.iloc[-1]), 2))
nm = pd.read_csv(H.parent / 'nav_main.csv.gz', index_col=0, parse_dates=True)
b = pd.read_csv(AG / 'long_base_v3' / 'base_daily_v3.csv.gz', parse_dates=['date']).set_index('date')['navC']
print('nav_main base_v3 對 base 檔（nav_main 存 6 位小數）最大差', float((nm['base_v3'] - b).abs().max()))
