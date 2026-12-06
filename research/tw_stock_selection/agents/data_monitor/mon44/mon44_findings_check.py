#!/usr/bin/env python3
"""MON-44 FINDINGS 數字核對（逐年、七段空頭、相關範圍、W2／W4 權重、估計窗首日敏感度）。python3 -I -B mon44_findings_check.py
只讀 MON-44 自己重算的 recon_bodies_mon44.csv、研究員 nav_mix.csv.gz（已由 mon44_recompute.py 證實與自算逐日差 ≤1.2e-7）與 results.json。"""
import json
from pathlib import Path
import numpy as np
import pandas as pd

AG = Path('/home/user/-/research/tw_stock_selection/agents'); OUT = AG / 'data_monitor' / 'mon44'
nm = pd.read_csv(AG / 'mix01' / 'nav_mix.csv.gz', parse_dates=['date']).set_index('date')
cols = ['e50', 'W1_EW', 'W2_INVVOL', 'W3_ERC', 'W4_MINVAR40', 'W5_EW_IDLE_GAPUP', 'W6_EW_IDLE_0050']
ye = nm[cols].groupby(nm.index.year).last(); prev = nm[cols].iloc[0]
yr = []
for y, row in ye.iterrows():
    yr.append((row / prev - 1) * 100); prev = row
yr = pd.DataFrame(yr, index=ye.index).round(2)
print('=== 逐年（%）'); print(yr.to_string())
yr.to_csv(OUT / 'yearly_check.csv')
print('W3 勝 0050 年份：', [int(y) for y in yr.index if yr.loc[y, 'W3_ERC'] > yr.loc[y, 'e50']])
print('W5 勝 0050 年份：', [int(y) for y in yr.index if yr.loc[y, 'W5_EW_IDLE_GAPUP'] > yr.loc[y, 'e50']])
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
         '2018': ('2018-01-01', '2018-12-31'), '2020H1': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-07~2025-04': ('2024-07-01', '2025-04-30')}
print('\n=== 七段空頭（段內 MDD／段報酬，%）')
for c in ['e50', 'W1_EW', 'W3_ERC', 'W5_EW_IDLE_GAPUP', 'W6_EW_IDLE_0050']:
    s = nm[c]; out = []
    for k, (a, b) in BEARS.items():
        x = pd.concat([s.loc[:pd.Timestamp(a) - pd.Timedelta(days=1)].iloc[-1:], s.loc[a:b]])
        out.append(f'{k} {(x / x.cummax() - 1).min()*100:.1f}／{(x.iloc[-1]/x.iloc[0]-1)*100:+.1f}')
    print(f'{c:18s} ' + '  '.join(out))

rb = pd.read_csv(OUT / 'recon_bodies_mon44.csv', parse_dates=['date']).set_index('date')
B = rb[[c for c in rb.columns if c.startswith('body_')]]; B.columns = [c[5:] for c in B.columns]
for seg, (a, b) in (('train', ('2008-01-01', '2019-03-31')), ('valid', ('2019-04-01', '2026-10-31'))):
    cm = B.loc[a:b].corr(min_periods=60)
    off = cm.where(~np.eye(len(cm), dtype=bool))
    vals = off.stack().dropna()
    print(f'\n=== 本體兩兩相關 {seg}：{len(vals)//2} 對；0～0.5 之間 {(vals.between(0, 0.5)).sum()//2} 對、>0.5 {(vals > 0.5).sum()//2} 對、<0 {(vals < 0).sum()//2} 對')
    for k in ('N5', 'N4', 'N1'):
        print(f'  {k} 對其他成分最大 {off[k].max():.3f}、最小 {off[k].min():.3f}')

R = json.load(open(AG / 'mix01' / 'results.json'))
for m in ('W2_INVVOL', 'W4_MINVAR40'):
    for d, w in R['methods'][m]['weights'].items():
        print(m, d, ' '.join(f'{k.split("_")[0]} {v*100:.1f}%' for k, v in sorted(w.items(), key=lambda x: -x[1])))
print('S2 本體驗證 MDD（results）：', R['component_stats']['S2_SWING02_EI40X']['body']['valid']['maxDD'])
print('W1 驗證 DSR（results）：', R['methods']['W1_EW']['strict']['valid']['dsr'])

# 估計窗首日：PREREG 寫 2008-01-02／2014-05-02 起，程式用「首個有值日之後」（2008-01-03／2014-05-05）。ERC 權重敏感度（自寫循環座標法）
import math
def erc(S):
    n = len(S); x = 1 / np.sqrt(np.diag(S))
    for _ in range(20000):
        x0 = x.copy()
        for i in range(n):
            c = S[i] @ x - S[i, i] * x[i]; x[i] = (-c + math.sqrt(c * c + 4 * S[i, i] / n)) / (2 * S[i, i])
        if np.max(np.abs(x - x0)) < 1e-15:
            break
    return x / x.sum()
for lab, cols_, s_inc, s_exc in (('A', ['N1', 'N3', 'N4', 'N5', 'N6', 'N7', 'N9'], '2008-01-02', '2008-01-03'),
                                 ('B', ['S1', 'S2', 'N1', 'N3', 'N4', 'N5', 'N6', 'N7', 'N9'], '2014-05-02', '2014-05-05')):
    w1 = erc(B.loc[s_inc:'2019-03-31', cols_].dropna().cov().to_numpy() * 245); w0 = erc(B.loc[s_exc:'2019-03-31', cols_].dropna().cov().to_numpy() * 245)
    print(f'ERC 集合 {lab}：含首日 vs 程式窗 權重最大差 {np.abs(w1 - w0).max():.5f}')
