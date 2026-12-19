import sys; sys.path.insert(0, '/home/user/-/research/tw_stock_selection/agents/s158_monitor'); sys.path.insert(0, sys.argv[1] + '/bin')
import pandas as pd
import s158_monitor as M
sys.path.insert(0, '/home/user/-/research/tw_stock_selection/agents/s158_monitor')
import test_s158_monitor as TT
from pathlib import Path
log = Path(sys.argv[1]) / 'stuck.csv'
rows = TT.synth_rows(40); M.write_rows(log, rows)
r = M.read_log(log); bad = TT.next_row(r, None, None, status=M.INSUFF); M.append_row(log, bad)       # m 資料不足（例如未確認的停市日）
r = M.read_log(log); nxt = TT.next_row(r, 0.01, 0.04); M.append_row(log, nxt)                         # m+1 正常、但 M＝資料不足
r = M.read_log(log); fix = TT.next_row([x for x in r if x['rev_month'] < bad['rev_month']], 0.01, 0.04); print('補算 m:', M.append_row(log, fix))
r = M.read_log(log); nxt2 = TT.next_row([x for x in M.latest_by_month(r) if x['rev_month'] < nxt['rev_month']], 0.01, 0.04, month=nxt['rev_month'])
print('m+1 重算後 M2 =', nxt2['M2'], '；紀錄檔 m+1 M2 =', M.latest_by_month(M.read_log(log))[-1]['M2'])
try: print(M.append_row(log, nxt2))
except M.Refuse as e: print('m+1 補算被拒：', e)
log.unlink()
