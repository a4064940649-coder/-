# MON-45：eval_post.py 正式模式提早執行防護測試（不寫入 agents/new10）。
import subprocess, sys
import pandas as pd
P = '/home/user/-/research/tw_stock_selection/agents/new10/eval_post.py'
for w in ['3m', '6m']:
    r = subprocess.run([sys.executable, '-I', '-B', P, '--mode', 'real', '--window', w], capture_output=True, text=True)
    print(w, 'exit', r.returncode, '| stdout:', r.stdout.strip()[-200:], '| stderr:', r.stderr.strip()[-200:])
# 判斷式邏輯（照抄 eval_post 第 186-188 行）在邊界時間的結果
WIN_END = {'3m': pd.Timestamp('2027-03-06'), '6m': pd.Timestamp('2027-06-06')}
for w, ts in [('3m', '2027-03-06 23:59:59'), ('3m', '2027-03-07 00:00:01'), ('6m', '2027-06-06 23:59:59'), ('6m', '2027-06-07 00:00:01')]:
    now = pd.Timestamp(ts, tz='Asia/Taipei')
    earliest = WIN_END[w] + pd.Timedelta(days=1)
    print(w, ts, '拒絕' if now.tz_localize(None).normalize() < earliest else '放行')
# 日曆核對在「沒有新制後資料」時的行為：兩個空集合相等 → 通過
print('空集合相等：', set() == set())
