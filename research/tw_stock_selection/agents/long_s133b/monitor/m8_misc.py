#!/usr/bin/env python3
"""MON-30 m8：PREREG 第十三節引用檔 sha、results 內 sha、B4 大幅單日報酬、成本常數。python3 -I -B m8_misc.py > m8_out.txt"""
import json, hashlib, glob, re, sys
from pathlib import Path
import numpy as np, pandas as pd
D = Path('/home/user/-/research/tw_stock_selection/agents/long_s133b'); AG = D.parent
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
R = json.load(open(D / 'results.json'))
print('results prereg_sha256 = PREREG.sha256：', R['prereg_sha256'] == (D / 'PREREG.sha256').read_text().split()[0])
print('results code_sha256 = CODE.sha256：', R['code_sha256'] == {l.split()[1]: l.split()[0] for l in (D / 'CODE.sha256').read_text().split('\n') if l})
for line in (D / 'PREREG.txt').read_text(encoding='utf-8').split('\n'):
    m = re.match(r'^(code|ref|data)\s+(\S+?)(（.*）)?\s*([0-9a-f]{64})$', line.strip())
    if not m:
        continue
    p = m.group(2)
    if '*' in p:
        fs = sorted(glob.glob(str((D / p).resolve().parent / Path(p).name)))
        h = hashlib.sha256(b''.join(Path(f).read_bytes() for f in fs)).hexdigest()
    else:
        h = sha(D / p)
    print(f'  {"同" if h == m.group(4) else "變"} {p} {m.group(4)[:8]} 現 {h[:8]}')
NP = pd.read_csv(D / 'nav_paths_v3.csv.gz', index_col=0, parse_dates=True)
r = NP.pct_change().iloc[1:]
big = r[(r.abs() > 0.09).any(axis=1)]
b50 = pd.read_csv(D / 'nav_main.csv.gz', index_col=0, parse_dates=True)['0050'].pct_change()
print('B4：340 條路徑單日 |報酬| > 9% 的日期：')
for d, row in big.iterrows():
    print(f'  {d.date()} 路徑最小 {row.min() * 100:.2f}% 最大 {row.max() * 100:.2f}% 條數 {(row.abs() > 0.09).sum()}｜0050 {b50.loc[d] * 100:.2f}%')
sys.path.insert(0, str(AG / 'long_tool')); import longtool as T
print('COSTS strict', T.COSTS['strict'], '｜strict_x2', T.COSTS['strict_x2'])
