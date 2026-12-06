# MON-23 m7：B4 單日淨值極端變動（規則主路徑四口徑、DATA-05 兩版、20 條路徑），對照 0050 同日。python3 -I -B m7_b4.py
import pandas as pd, numpy as np
A = '/home/user/-/research/tw_stock_selection/agents/long_s80/'
m = pd.read_csv(A + 'nav_main.csv.gz', parse_dates=['date']).set_index('date'); e = m['e0050'].pct_change()
cols = [c for c in m.columns if c.startswith('rule') or c.startswith('base')]
r = m[cols].pct_change()
for c in cols:
    print(c, 'max', round(r[c].max() * 100, 2), r[c].idxmax().date(), '0050', round(e[r[c].idxmax()] * 100, 2), '| min', round(r[c].min() * 100, 2), r[c].idxmin().date(), '0050', round(e[r[c].idxmin()] * 100, 2))
p = pd.read_csv(A + 'nav_paths_v3.csv.gz', parse_dates=['date']).set_index('date').pct_change()
print('paths max', round(p.max().max() * 100, 2), 'min', round(p.min().min() * 100, 2), 'min nav', round(pd.read_csv(A + 'nav_paths_v3.csv.gz').drop(columns='date').min().min()))
