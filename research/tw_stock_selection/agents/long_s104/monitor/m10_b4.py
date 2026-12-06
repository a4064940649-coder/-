#!/usr/bin/env python3
"""MON-25：B4 單日淨值極端值（K1 主路徑放空腿、20 條、K2 主路徑），看是否有假報酬。python3 -I -B m10_b4.py > m10_out.txt"""
from pathlib import Path
import pandas as pd, numpy as np
H = Path(__file__).resolve().parent
nk = pd.read_csv(H.parent / 'nav_k1_paths.csv.gz', index_col=0, parse_dates=True)
nm = pd.read_csv(H.parent / 'nav_main.csv.gz', index_col=0, parse_dates=True)
r = nk.pct_change()
st = r.stack()
print('K1 20 條單日報酬 最大', st.nlargest(5).round(4).to_dict()); print('最小', st.nsmallest(5).round(4).to_dict())
e = nm['e0050'].pct_change()
for d in list(st.nlargest(3).index) + list(st.nsmallest(3).index):
    print('  ', d[0].date(), d[1], round(st[d], 4), '0050 同日', round(e.loc[d[0]], 4))
for c in ('K2_long', 'K2_short', 'K1_combo_w0.3'):
    x = nm[c].pct_change(); print(c, '最大', x.nlargest(2).round(4).to_dict(), '最小', x.nsmallest(2).round(4).to_dict())
print('K1 20 條最低淨值', float(nk.min().min()), '（>0）')
