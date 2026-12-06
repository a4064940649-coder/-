# MON-21：C1 基底重現——nav_main 現行三口徑（＝監控員引擎重跑，m1 已證到分相同）對 long_base_v3 基底檔 navC。python3 -I -B m5_base.py
import pandas as pd, numpy as np
H = '/home/user/-/research/tw_stock_selection/agents/'
FM = pd.read_csv(H + 'long_s72/nav_main.csv.gz', index_col=0, parse_dates=True)
for col, f in (('CUR_v3s', 'base_daily_v3.csv.gz'), ('CUR_v3x2', 'base_daily_v3_x2.csv.gz'), ('CUR_v2s', 'base_daily_v2.csv.gz')):
    b = pd.read_csv(H + 'long_base_v3/' + f, parse_dates=['date']).set_index('date')['navC']
    print(col, f, 'same index', b.index.equals(FM.index), 'n', len(b), 'max |diff| to cent', float(np.abs(FM[col].to_numpy() - np.round(b.to_numpy(), 2)).max()), 'final', round(b.iloc[-1], 2))
e = pd.read_csv(H + 'long_base_v3/base_daily_v3.csv.gz', parse_dates=['date']).set_index('date')['e50C']
print('e0050 vs base e50C rescaled max rel diff', float((FM['e0050'] / (e / e.iloc[0] * 1e6) - 1).abs().max()))
