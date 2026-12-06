# -*- coding: utf-8 -*-
"""MON-40：asoul X 日（漲跌價差記 0 ⇒ 參考價＝當日收盤）在進場窗內是否影響「開盤是否漲停」判斷（同日收盤前視）；以及這些日子的出場。
用法：python3 -I -B mon40_xday.py"""
import sys
sys.path.insert(0, '/home/user/-/research/tw_stock_selection/agents/data_monitor/mon40')
import numpy as np, pandas as pd
import mon40_recompute as M
K = M.case_table()
rows = []
for cell in ('A_T20', 'A_XC', 'A_XE', 'A_T40', 'C_XE', 'L_XC'):
    for e in M.entries(K, cell):
        j = e['j']
        for t in range(e['ta'], e['tb'] + 1):
            if not (M.O[t, j] > 0):
                continue
            refsame = np.isfinite(M.RF[t, j]) and abs(M.RF[t, j] - M.C[t, j]) < 1e-9 and np.isfinite(M.PREV[t, j]) and abs(M.C[t, j] - M.PREV[t, j]) > 1e-9
            if refsame:
                lu_alt = M.lim(np.array([M.PREV[t, j]]), 0.07 if t < M.cut else 0.10)[0][0]
                rows.append((cell, e['cid'], str(M.IDX[t].date()), M.O[t, j], M.C[t, j], M.PREV[t, j], bool(M.O[t, j] >= M.LU[t, j] - 1e-9), bool(M.O[t, j] >= lu_alt - 1e-9)))
X = pd.DataFrame(rows, columns=['cell', 'case', 'date', 'open', 'close', 'prev_close', 'limup_by_close_ref', 'limup_by_prevclose'])
X = X.drop_duplicates(['case', 'date'])
flip = X[X.limup_by_close_ref != X.limup_by_prevclose]
print('進場窗內「參考價＝當日收盤且收盤≠前收」的日子', len(X), '；漲停判斷會改變的', len(flip))
print(X.to_string())
X.to_csv('/home/user/-/research/tw_stock_selection/agents/data_monitor/mon40/xday_entry_window.csv', index=False)
