# MON-28 m7b：Q 主路徑交易報酬與還原開盤比差最大的 5 筆（查是否假報酬）
import sys, numpy as np, pandas as pd
AG = '/home/user/-/research/tw_stock_selection/agents/'
sys.path.insert(0, AG + 'long_tool'); import longtool as T
P, U = T.panel(); IDX = P.IDX
t = pd.read_csv(AG + 'long_s11/trades_main.csv.gz', dtype={'code': str}); q = t[(t.run == 'Q') & (t.why != 'open_end')]
rows = []
for r in q.itertuples():
    j = P.ci[r.code]; e = IDX.get_loc(pd.Timestamp(r.ent_date)); x = IDX.get_loc(pd.Timestamp(r.exit_date))
    adj = (P.O[x, j] * P.G[x, j] / P.C[x, j]) / (P.O[e, j] * P.G[e, j] / P.C[e, j]) - 1
    rows.append((abs(r.ret - adj), r.code, r.ent_date, r.exit_date, r.why, round(r.ret, 4), round(adj, 4), r.hold_days))
rows.sort(reverse=True); [print(x[1:]) for x in rows[:6]]
