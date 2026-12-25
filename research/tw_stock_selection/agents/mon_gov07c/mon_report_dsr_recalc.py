#!/usr/bin/env python3
"""MON：完整報告 DSR（第 343～416、593 行）改用 N＝6,818、15,419 重算。只讀 agents/r107_report_replicate/my_numbers.json（已提交的獨立重算值），不讀價格、不跑回測。
原頁公式（r107 replicate.py dsr()）：z＝(SR−E[max]/√n)·√(n−1)/分母，即試驗間變異 V＝1/n。z 對 E[max] 是線性，所以用同一序列已存的兩個 N 解出斜率，再代入新的 N。
自我檢查：策略序列用 N＝10、4040 解出後，要重現已存的 50、200、1000、4500。"""
import json, math
from pathlib import Path
from statistics import NormalDist
nd = NormalDist()
def em(N):          # 原頁與 r107 用的近似式（expected_max），不是 mtlib 的式子
    a = math.sqrt(2 * math.log(N)); return a - (math.log(math.log(max(N, 3))) + math.log(4 * math.pi)) / (2 * a)
M = json.loads((Path(__file__).resolve().parents[1] / 'r107_report_replicate' / 'my_numbers.json').read_text(encoding='utf-8'))
def find(o, k):
    if isinstance(o, dict):
        if k in o: return o[k]
        for v in o.values():
            r = find(v, k)
            if r is not None: return r
d14 = find(M, 't14')['dsr']; ctl = find(M, 'control')
def line(N1, z1, N2, z2):
    b = (z1 - z2) / (em(N1) - em(N2)); return lambda N: z1 + b * (em(N) - em(N1))
f = line(10, d14['10']['z'], 4040, d14['4040']['z'])
for N in (10, 50, 200, 1000, 4040, 4500):
    s = d14[str(N)]; assert abs(em(N) - s['e_max']) < 1e-6 and abs(f(N) - s['z']) < 1e-6, (N, em(N), s, f(N))
print('自我檢查通過：重現已存的 6 個 N（誤差 < 1e-6）')
for N in (4040, 6818, 15419): print('策略 第388行', N, 'E[max] %.3f z %.3f 機率 %.2f%%' % (em(N), f(N), 100 * nd.cdf(f(N))))
for k in ('strategy', 'etf0050', 'excess'):
    c = ctl[k]; g = line(200, nd.inv_cdf(c['dsr_200']), 4040, nd.inv_cdf(c['dsr_4040']))
    print('第371～373行', k, {N: round(100 * nd.cdf(g(N)), 2) for N in (200, 4040, 6818, 15419)})
