# MON-23 m6：2014-05-14～16 6133 的開盤、成交值、5% 上限（判斷 2014-05-15 仍持股的原因）。python3 -I -B m6_6133.py
import sys, numpy as np, pandas as pd
sys.path.insert(0, '/home/user/-/research/tw_stock_selection/agents/long_tool'); import longtool as T
P, U = T.panel(); j = P.ci['6133']
for d in ('2014-05-13', '2014-05-14', '2014-05-15', '2014-05-16'):
    t = P.IDX.get_loc(pd.Timestamp(d)); print(d, 'O', P.O[t, j], 'C', P.C[t, j], 'AMT', P.AMT[t, j], '5%', 0.05 * np.nan_to_num(P.AMT[t, j]), 'LIMDN', P.LIMDN[t, j])
