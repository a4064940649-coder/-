"""MON 複核 D-184 m-1：m 資料不足 → m+1、m+2 正常但 M＝資料不足 → 補算 m → --status 列待補 → --recompute-windows 追加兩列、舊列不動、再跑不追加。
合成資料（沿用 test_s158_monitor 的 synth_rows／next_row）。用法：python3 -I -B stuck2.py <暫存目錄>"""
import sys, json
from pathlib import Path
sys.path.insert(0, '/home/user/-/research/tw_stock_selection/agents/s158_monitor')
import s158_monitor as M
import test_s158_monitor as TT

d = Path(sys.argv[1]); d.mkdir(parents=True, exist_ok=True)
log = d / 'stuck2.csv'
M.write_rows(log, TT.synth_rows(40))
r = M.read_log(log); bad = TT.next_row(r, None, None, status=M.INSUFF); M.append_row(log, bad)
r = M.read_log(log); n1 = TT.next_row(r, 0.01, 0.04); M.append_row(log, n1)
r = M.read_log(log); n2 = TT.next_row(r, -0.02, 0.01); M.append_row(log, n2)
out = dict(before_fix_pending=M.pending_window_recompute(M.read_log(log)))
r = M.read_log(log); fix = TT.next_row([x for x in r if x['rev_month'] < bad['rev_month']], 0.01, 0.04)
out['fix_m'] = M.append_row(log, fix)
out['after_fix_pending'] = M.pending_window_recompute(M.read_log(log))
before = log.read_bytes()
out['recompute'] = M.recompute_windows(log)
out['prefix_unchanged'] = log.read_bytes()[:len(before)] == before
out['after_recompute_pending'] = M.pending_window_recompute(M.read_log(log))
out['recompute_again'] = M.recompute_windows(log)
# 依規格獨立重算 m+2 的 M2（最近 36 個月 F2 平均）
cur = M.latest_by_month(M.read_log(log)); w = cur[-M.WINDOW:]
import numpy as np
out['m2_spec'] = float(np.mean([float(x['F2']) for x in w])); out['m2_log'] = cur[-1]['M2']
out['last_rows_kind_datasha_same'] = all(a['kind'] == b['kind'] and a['data_sha'] == b['data_sha'] for a, b in
                                         zip([x for x in M.read_log(log) if x['rev_month'] == n2['rev_month']][:1], [cur[-1]]))
out['rows_total'] = len(M.read_log(log))
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
log.unlink()
