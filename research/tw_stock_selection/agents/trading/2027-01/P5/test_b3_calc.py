#!/usr/bin/env python3
"""b3_calc 測試（假資料）。用法：python3 -I -B test_b3_calc.py"""
import sys, subprocess
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from b3_calc import calc
R = []
def check(n, c): R.append(bool(c)); print(('通過 ' if c else '失敗 ') + n)

# STEPS 的例子：缺口 61,000、報價 60 → 61,040÷59.82＝1,020.39 → 1,021 股（1 張＋21 股）
o, rc = calc(buy=161000, buy_fee=0, sell_net=0, cash=100000, bid=60)
check('1 STEPS 例子：缺口 61,000、報價 60 → 1,021 股＝1 張＋21 股', o['缺口'] == 61000 and o['賣0050股數'] == 1021 and o['整股張數'] == 1 and o['零股股數'] == 21 and rc == 0)
o, rc = calc(buy=100000, buy_fee=142, sell_net=50000, cash=60000, bid=60)
check('2 缺口 ≤ 0 → 不用做', o['缺口'] < 0 and '不用做' in o['要做什麼'] and rc == 0)
o, rc = calc(buy=100000, buy_fee=0, sell_net=0, cash=90000, pending_odd=5000, bid=50)
check('3 掛著的零股買單算進買進：缺口 15,000', o['缺口'] == 15000)
o, rc = calc(buy=100000, buy_fee=0, sell_net=0, cash=90000, prepaid=10000, bid=50)
check('4 處置股預收加回現金：缺口 0 → 不用做', o['缺口'] == 0 and '不用做' in o['要做什麼'])
o, rc = calc(buy=200000, buy_fee=0, sell_net=0, cash=0, bid=60, hold=1000)
check('5 缺口比手上 0050 多 → 結束碼 3', rc == 3 and '聯絡工程' in o['要做什麼'])
try:
    calc(buy=200000, buy_fee=0, sell_net=0, cash=0); check('6 缺口 > 0 沒給報價 → 錯', False)
except ValueError:
    check('6 缺口 > 0 沒給報價 → 錯', True)
r = subprocess.run([sys.executable, '-I', '-B', str(HERE / 'b3_calc.py'), '--buy', '161000', '--buy-fee', '0', '--sell-net', '0', '--cash', '100000', '--bid', '60'], capture_output=True, text=True)
check('7 命令列：印出 1021 股、結束碼 0', r.returncode == 0 and '1021' in r.stdout)
r = subprocess.run([sys.executable, '-I', '-B', str(HERE / 'b3_calc.py'), '--buy', '-1', '--buy-fee', '0', '--sell-net', '0', '--cash', '0'], capture_output=True, text=True)
check('8 命令列：負數 → 結束碼 1', r.returncode == 1)
print('%d／%d 通過' % (sum(R), len(R))); sys.exit(0 if all(R) else 1)
