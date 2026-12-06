#!/usr/bin/env python3
"""MON-37：自寫 DSR（Bailey & López de Prado 2014，年化 Sharpe 變異數 0.25、N＝4517）與 D4 禁買重算（自寫引擎）。python3 -I -B m06_dsr_d4.py"""
import sys, math, json
sys.path.insert(0, '/home/user/-/research/tw_stock_selection/agents/new01/monitor')
from statistics import NormalDist
import numpy as np, pandas as pd
import m02_engine as E
R = json.load(open(E.RS / 'agents/new01/results.json'))
def dsr(r, N=4517, V=0.25):
    r = r.dropna(); n = len(r); sr = r.mean() / r.std(ddof=1); sk = r.skew(); ku = r.kurt() + 3
    nd = NormalDist(); g = 0.5772156649; v = V / 245
    em = math.sqrt(v) * ((1 - g) * nd.inv_cdf(1 - 1 / N) + g * nd.inv_cdf(1 - 1 / (N * math.e)))
    return nd.cdf((sr - em) * math.sqrt(n - 1) / math.sqrt(1 - sk * sr + (ku - 1) / 4 * sr * sr)), sr * math.sqrt(245)
def seg(nav, a, b):
    a0 = pd.Timestamp(a + '-01'); b1 = pd.Period(b, 'M').to_timestamp(how='end'); pre = nav[nav.index < a0]
    return nav.loc[pre.index[-1]:b1].pct_change().iloc[1:]
nav, tr, _ = E.run(101, 120)
for w in ('train', 'valid', 'full'):
    d, sh = dsr(seg(nav, *E.W[w])); print(f'P101_TP120 {w} DSR 我 {d:.4f}（年化 Sharpe {sh:.3f}）｜他 {R["cells"]["P101_TP120"]["strict"][w]["dsr"]:.4f}')
nr, trr, _ = E.run(101, 120, settle='ref'); d, sh = dsr(seg(nr, *E.W['valid'])); print(f'  結清用最後參考價 驗證 DSR {d:.4f}（Sharpe {sh:.3f}）')
# D4
T, M = E.C.shape
v = tr[tr.ent_date >= pd.Timestamp('2019-05-01')]
for by in ('pnl', 'ret'):
    for k in (5, 10):
        top = v.sort_values(by, ascending=False).head(k); B = np.zeros((T, M), bool)
        for j, a, b in zip(top['j'], top['ent'], top['ex']):
            B[max(int(a) - 1, 0):int(b) + 1, int(j)] = True
        n2, t2, _ = E.run(101, 120, ban=B)
        th = R['D4'][f'{by}_top{k}']
        print(f'D4 禁買 {by} 前 {k:2d}：驗證 我 {E.stats(n2,*E.W["valid"])["CAGR"]*100:.3f}% 他 {th["valid"]["CAGR"]*100:.3f}%；全期 我 {E.stats(n2,*E.W["full"])["CAGR"]*100:.3f}% 他 {th["full"]["CAGR"]*100:.3f}%')
# 3000 萬
n3, t3, _ = E.run(101, 120, cap=3e7)
print(f'3000 萬：驗證 我 {E.stats(n3,*E.W["valid"])["CAGR"]*100:.3f}% 他 {R["capacity_30m"]["valid"]["CAGR"]*100:.3f}%；全期 我 {E.stats(n3,*E.W["full"])["CAGR"]*100:.3f}% 他 {R["capacity_30m"]["full"]["CAGR"]*100:.3f}%')
# 2007-12-31 一天的淨值變動、初始 20 筆
print('2007-12-31 淨值', round(float(nav.iloc[1]), 0), '日報酬', round(float(nav.iloc[1] / nav.iloc[0] - 1) * 100, 3), '%；當日進場筆數', int((tr.ent_date == pd.Timestamp('2007-12-31')).sum()))
x = tr[tr.ent_date == pd.Timestamp('2007-12-31')]; print('  初始 20 筆損益合計', round(float(x.pnl.sum()), 0), '出場', x.why.value_counts().to_dict())
