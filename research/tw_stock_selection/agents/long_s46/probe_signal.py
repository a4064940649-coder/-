#!/usr/bin/env python3
"""LONG-S46 寫 PREREG 前的「只看訊號、不看報酬」探查（不跑任何帳戶模擬、不算任何淨值或報酬）。python3 -I -B probe_signal.py
目的：(1) 確認連續面板的 P.RET20 ＝ 還原收盤 G ÷ 20 日前 G − 1（逐位）；(2) 回看 10／40 日在第一個訊號列是否都有值（2007 年暖機是否足夠）；
(3) 現行格 (10%, 20, 10) 用 selector 重寫的名單與 longtool 原版名單（default_targets）逐列、逐順序相同（4 個位移）；名單內 SURGE 分數有無平手；
(4) 每格每段的名單平均檔數、0 檔月數（訊號層描述）；(5) 門檻邊界 |RET_L − g| < 1e-9 的個數（平手提醒）。
只印計數與名單長度；不印、不算任何價格報酬以外的帳戶結果（RET_L 是訊號本身）。"""
import sys, time, itertools
from pathlib import Path
import numpy as np

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H.parent / 'long_tool'))
import longtool as T                                    # noqa: E402
from longtool import cslib                              # noqa: E402

t0 = time.time()
P, U = T.panel()
RT = T.surge_rt('B2')
print('panel', P.T, P.N, str(P.IDX[0].date()), str(P.IDX[P.t0].date()), str(P.IDX[-1].date()), f'{time.time()-t0:.0f}s', T.rss_mb(), 'MB', flush=True)
r20 = P.G / cslib.shift(P.G, 20) - 1
print('RET20 逐位相同:', bool(np.array_equal(r20, P.RET20, equal_nan=True)))
del r20
RET = {20: P.RET20, 10: P.G / cslib.shift(P.G, 10) - 1, 40: P.G / cslib.shift(P.G, 40) - 1}
GATES = (0.0, 0.05, 0.10, 0.15, 0.20); LBS = (10, 20, 40); DEPTHS = (8, 10, 12)
REC = {}


def make_probe(shift):
    def sel(c):
        k = c.k; o = c.ranked_ma
        mine = [int(j) for j in o[:10][RET[20][k, o[:10]] > 0.10][:10]]
        REC.setdefault(shift, []).append(dict(k=k, date=str(c.date.date()), o=o.copy(), mine=mine, dflt=list(c.default_targets),
                                              tie=int(len(c.default_targets) - len(set(np.round(c.score[c.default_targets], 15))))))
        return None
    return sel


for s in range(4):
    T._signal(P, U, RT, s, make_probe(s))
    rows = REC[s]
    neq = sum(r['mine'] != r['dflt'] for r in rows)
    print(f'shift {s}: 訊號列 {len(rows)}，第一列 {rows[0]["date"]}，最後 {rows[-1]["date"]}；selector 重寫名單 ≠ 原版（含順序）列數 {neq}；名單內分數平手列數 {sum(r["tie"] > 0 for r in rows)}', flush=True)
rows = REC[0]
k1 = rows[0]['k']
for L in LBS:
    o = rows[0]['o'][:12]
    print(f'第一訊號列 {rows[0]["date"]} 回看 {L}：L_MA 前 12 名 RET_L 缺值 {int(np.isnan(RET[L][k1, o]).sum())}／12；全股池缺值 {int(np.isnan(RET[L][k1][U[k1]]).sum())}／{int(U[k1].sum())}')
per = lambda d: 'A' if d < '2015-07-01' else ('B' if d < '2019-01-01' else 'V')
print('名單平均檔數（位移 0；A＝2008-01～2015-06 訊號日、B＝2015-07～2018-12、V＝2019 起）與 0 檔月數；邊界 |RET−g|<1e-9 個數')
for g, L, D in itertools.product(GATES, LBS, DEPTHS):
    n = {'A': [], 'B': [], 'V': []}; tie = 0
    for r in rows:
        o = r['o'][:D]; x = RET[L][r['k'], o]
        n[per(r['date'])].append(int((x > g).sum()) if D <= 10 else min(10, int((x > g).sum())))
        tie += int((np.abs(x - g) < 1e-9).sum())
    print(f'g{int(g*100):02d} L{L:02d} D{D:02d} ' + ' '.join(f'{p}:{np.mean(v):.2f}/{sum(1 for z in v if z == 0)}' for p, v in n.items()) + f' tie {tie}')
print('done', f'{time.time()-t0:.0f}s', T.rss_mb(), 'MB')
