#!/usr/bin/env python3
"""MON-30 m7：傾斜格 size_min_frac_skip 警告的 m 值（加碼或減碼）與基底同一批事件。python3 -I -B m7_warn.py > m7_out.txt"""
import sys, pickle
from pathlib import Path
import numpy as np
AG = Path('/home/user/-/research/tw_stock_selection/agents')
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T
O = pickle.load(open(AG / 'long_s133b/monitor/m1_out.pkl', 'rb'))
P, U = T.panel()
cols = [str(c) for c in P.COLS]
for c in [x for x in O['WARN'] if x.startswith('tilt')]:
    for w in O['WARN'][c]:
        j = cols.index(str(w['code'])); m = O['DESC'][c]['WM'].get((int(w['t']) - 1, j))
        lot = '整張限制期（2020-10-26 前）' if str(w['date']) < '2020-10-26' else '零股可買'
        print(f"{c:18s} {w['date']} {w['code']} m={m:.6f}（{'加碼' if m > 1 + 1e-9 else ('減碼' if m < 1 - 1e-9 else '不變')}） 目標 {w['target']:,.0f} 實買 {w['bought_value']:,.0f}（{w['bought_value'] / w['target']:.4f}） {lot}")
# 傾斜 α=0（m 全 1）跑一次，看引擎自己的 blk_min 是哪兩筆
r = T.run(size=lambda c: c.u * 1.0)
print('tilt α0（size＝u）警告：', [(w['date'], w['code'], round(w['target']), round(w['bought_value'])) for w in r.hook_warnings])
print('基底 stats blk_min：', T.run().stats.get('blk_min'))
