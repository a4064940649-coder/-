#!/usr/bin/env python3
"""MON-30 m6：乾跑輸出（研究員 scratchpad，只讀）對正式結果，確認乾跑沒有算到真實報酬（A2c）。python3 -I -B m6_dry.py > m6_out.txt"""
import json
from pathlib import Path
import numpy as np, pandas as pd
D = Path('/home/user/-/research/tw_stock_selection/agents/long_s133b')
S = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/long_s133b')
A = json.load(open(S / 'dry/results.json')); B = json.load(open(D / 'results.json'))
print('dry 旗標', A['dry'], B['dry'], '｜prereg sha 同', A['prereg_sha256'] == B['prereg_sha256'], '｜code sha 同', A['code_sha256'] == B['code_sha256'])
n = same = 0
for c in B['paths']:
    for k in B['paths'][c]:
        for p in B['paths'][c][k]:
            n += 1; same += abs(A['paths'][c][k][p]['final'] / B['paths'][c][k][p]['final'] - 1) < 1e-9
print(f'期末淨值 {n} 個（17 帳戶 × 4 口徑 × 20 條）乾跑＝正式：{same}')
print('0050 VA 年化 乾跑', round(A['bench_0050']['W']['VA']['CAGR'] * 100, 2), '正式', round(B['bench_0050']['W']['VA']['CAGR'] * 100, 2))
print('乾跑 A0', A['acceptance']['A0'])
na = pd.read_csv(S / 'dry/nav_main.csv.gz', index_col=0); nb = pd.read_csv(D / 'nav_main.csv.gz', index_col=0)
eq = [c for c in nb.columns if c in na.columns and np.allclose(na[c].values, nb[c].values, rtol=1e-6)]
print('nav_main 欄數', len(nb.columns), '乾跑與正式完全相同的欄', eq)
print('集中度 C2 前 3 檔 乾跑', A['concentration_main']['rerank|PLEDGE|1']['top5'][:3], '正式', B['concentration_main']['rerank|PLEDGE|1']['top5'][:3])
dd = [c for c in B['desc'] if A['desc'][c] == B['desc'][c]]
print('名單描述（不涉報酬）乾跑＝正式的格數', len(dd), '/', len(B['desc']))
print('乾跑 hook_warnings（假引擎不看 size 掛勾）', {c: v for c, v in A['hook_warnings_main_v3_strict'].items() if v})
