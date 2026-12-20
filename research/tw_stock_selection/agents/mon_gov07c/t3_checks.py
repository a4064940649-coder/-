#!/usr/bin/env python3
"""MON-GOV07c-3 工具：(1) 規則文字檔 E-7（賣 0050 補現金）數值核對——把 s10lib.e50_net 的賣出段算式照抄成獨立函式，掃描缺口與價位；
(2) E-4：以 ast 列出 s10lib.simulate_s10 內所有讀寫 p['sh'] 的行號；(3) 2027-01 營收月的期限列、訊號日、成交日（排定行事曆檔）；
(4) D-200 ③ 參考：官方日 K 封存各日檔「上市四碼普通股列數」對前 20 日中位數的比值分布（只數列數，不讀價格、不算績效）。
用法：python3 -I -B t3_checks.py   不執行引擎、不讀前推資料。"""
import sys, os, re, ast, json, subprocess, io
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path('/home/user/-/research/tw_stock_selection'); AG = ROOT / 'agents'
out = {}
# (1) E-7
FEE, MINFEE, TAXE = 0.001425 * 0.28, 20.0, 0.001
def sell(need, v50, po):
    sl = 0.5 * (0.01 if po < 50 else 0.05) / po
    x = min(v50, (need + MINFEE) / ((1 - sl) * (1 - FEE - TAXE)))
    for _ in range(3):
        g = x * (1 - sl); f = max(MINFEE, g * FEE); net = g - f - g * TAXE
        if net >= need or x >= v50:
            break
        x = min(v50, x + (need - net) * 1.002)
    g = x * (1 - sl); f = max(MINFEE, g * FEE); net = g - f - g * TAXE
    return x, net
mx = -1; mn = 1e9; short = 0
for need in np.r_[np.logspace(-5.9, 7, 400), 50125.0, 50126.0]:
    for po in (30.0, 49.99, 50.0, 60.0, 200.0):
        x, net = sell(need, 1e12, po)
        s = net - need; mx = max(mx, s); mn = min(mn, s)
        short += int(s < 0)
x, net = sell(5e4, 3e4, 60.0)
out['E7'] = dict(surplus_max=mx, surplus_min=mn, n_short_when_enough_0050=short, capped_case=dict(x=x, net=net, need=5e4))
print('E-7 淨得款−缺口：最大 %.6f、最小 %.6f 元；0050 足夠時不足次數 %d；0050 不足時賣到 0（x＝%.0f）、現金仍為負' % (mx, mn, short, x))
# (2) E-4
src = (AG / 's10_exit_details' / 's10lib.py').read_text()
tree = ast.parse(src); uses = []
for nd in ast.walk(tree):
    if isinstance(nd, ast.Subscript) and isinstance(nd.slice, ast.Constant) and nd.slice.value in ('sh', 'sh0'):
        uses.append((nd.lineno, nd.slice.value, type(nd.ctx).__name__))
out['E4_sh_lines'] = sorted(set(uses))
print("E-4 p['sh']／p['sh0'] 出現行：", sorted(set((l, k) for l, k, _ in uses)))
# (3) 2027-02
cal = pd.read_csv(ROOT / 'data_official/calendar/tpex_scheduled_calendar_2008_2027.csv')
op = pd.DatetimeIndex(cal.loc[cal['scheduled_status'] == 'open', 'date'])
k = int(np.searchsorted(op.values, np.datetime64('2027-02-10'), side='left'))
out['first_signal'] = [str(op[k + i].date()) for i in range(3)]
print('2027-01 營收月：期限列、訊號日、成交日＝', out['first_signal'])
# (4) 日 K 列數
RAW = ROOT / 'raw/jb7k6295r7-bot_tw-stock-data'
env = dict(os.environ, GIT_NO_LAZY_FETCH='1')
ls = subprocess.run(['git', '--no-optional-locks', '-C', str(RAW), 'ls-tree', 'HEAD', 'data/universe/daily/'], capture_output=True, text=True, check=True, env=env).stdout
items = [(l.split()[2], l.split('\t')[1]) for l in ls.strip().split('\n') if l.endswith('.csv')]
p = subprocess.Popen(['git', '--no-optional-locks', '-C', str(RAW), 'cat-file', '--batch'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env)
pat = re.compile(rb'^[^,]*,[^,]*,([1-9]\d{3}),[^,]*,(twse|tpex),', re.M)
rows = []
for sha, path in items:
    p.stdin.write((sha + '\n').encode()); p.stdin.flush()
    h = p.stdout.readline().split(); n = int(h[2]); data = p.stdout.read(n); p.stdout.read(1)
    m = pat.findall(data)
    rows.append((path.split('/')[-1][:10], sum(1 for a, b in m if b == b'twse'), sum(1 for a, b in m if b == b'tpex')))
p.stdin.close(); p.wait()
d = pd.DataFrame(rows, columns=['date', 'twse', 'tpex']).sort_values('date').reset_index(drop=True)
for c in ('twse', 'tpex'):
    med = d[c].rolling(20, min_periods=20).median().shift(1)
    r = (d[c] / med).dropna()
    q = r.quantile([0, 0.001, 0.01, 0.05, 0.5, 1]).round(4).to_dict()
    low = d.loc[r[r < 0.98].index, ['date', c]].assign(ratio=r[r < 0.98].round(4)).values.tolist()
    out['dailyK_' + c] = dict(n_days=int(len(r)), quantiles={str(k_): v for k_, v in q.items()}, n_below_0_98=int((r < 0.98).sum()), n_below_0_90=int((r < 0.90).sum()), below_0_98=low[:40])
    print(c, '列數÷前 20 日中位數：', q, '；<0.98 的日數', int((r < 0.98).sum()), '；<0.90 的日數', int((r < 0.90).sum()), low[:8])
json.dump(out, open(Path(__file__).with_name('t3_checks.json'), 'w'), ensure_ascii=False, indent=1, default=str)
