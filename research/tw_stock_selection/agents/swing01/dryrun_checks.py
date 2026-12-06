#!/usr/bin/env python3
"""SWING-01 乾跑檢查（只用 swinglib.make_synth 的合成資料；不讀任何真實價格、財報、籌碼）。python3 -I -B dryrun_checks.py
檢查引擎不變式：無訊號＝0050、零成本單筆交易手算、漲停不買、跌停延後賣、停損、時間出場天數、整股限制、下市結清、成本×2 單調。"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import swinglib as S

D = S.make_synth()
IDX = D['IDX']; T, N = D['C'].shape
tS = int(np.searchsorted(IDX.values, np.datetime64(S.T_START), side='left'))
ok = {}
e50 = pd.Series(D['E50C'], index=IDX).iloc[tS:]; e50 = e50 / e50.iloc[0] * 1e6
none = np.zeros((T, N), bool); rk = np.zeros((T, N))
for cost in ('zero', 'strict', 'x2'):
    nav, lg, st = S.simulate(D, none, rk, 10, 0.08, cost=cost, t_start=tS)
    ok[f'無訊號＝0050（{cost}）'] = float((nav - e50).abs().max()) < 1e-6
# 單筆零成本：挑一檔流動、未停牌的股票
j = 3
t_sig = tS + 50
while not (np.isfinite(D['O'][t_sig + 1, j]) and D['O'][t_sig + 1, j] < D['LIMUP'][t_sig + 1, j] - 1e-9):
    t_sig += 1
sig = none.copy(); sig[t_sig, j] = True
nav, lg, st = S.simulate(D, sig, rk, 10, 0.99, cost='zero', t_start=tS, slots=10)
row = lg.iloc[0]
e = t_sig + 1; x = int(row['exit_t'])
manual = (D['CF'][e, j] / D['O'][e, j]) * np.prod(1 + D['R'][e + 1:x, j]) * (D['O'][x, j] / D['REF'][x, j])
ok['零成本單筆報酬＝手算'] = abs(row['proceeds'] / row['cost'] - manual) < 1e-9
ok['時間出場＝第 e+10 日開盤（無延後時）'] = (x - e == 10) or st['sell_defer_noopen'] + st['sell_defer_limdn'] > 0
ok['2020-10-26 前整股'] = int(round(row['buyv'] / D['O'][e, j])) % 1000 == 0
# 漲停開盤不買
D2 = dict(D); D2['O'] = D['O'].copy(); D2['O'][t_sig + 1, j] = D['LIMUP'][t_sig + 1, j]
nav, lg, st = S.simulate(D2, sig, rk, 10, 0.99, cost='zero', t_start=tS)
ok['開盤漲停不買'] = st['blk_limup'] == 1 and st['n_buy'] == 0
# 跌停開盤延後賣
D3 = dict(D); D3['O'] = D['O'].copy(); D3['O'][e + 10, j] = D['LIMDN'][e + 10, j]
nav, lg, st = S.simulate(D3, sig, rk, 10, 0.99, cost='zero', t_start=tS)
ok['開盤跌停延後賣'] = st['sell_defer_limdn'] >= 1 and int(lg.iloc[0]['exit_t']) > e + 10
# 停損：把 R 改成大跌
D4 = dict(D); D4['R'] = D['R'].copy(); D4['R'][e + 2, j] = -0.2
nav, lg, st = S.simulate(D4, sig, rk, 10, 0.08, cost='zero', t_start=tS)
ok['停損觸發→次日開盤賣'] = lg.iloc[0]['why'] == 'stop' and int(lg.iloc[0]['exit_t']) == e + 3
# 成本單調：全訊號格
SG = S.build_signals(D)
res = {}
for k in 'ETFV':
    a = S.simulate(D, *SG[k], 10, 0.08, cost='zero', t_start=tS)[0].iloc[-1]
    b = S.simulate(D, *SG[k], 10, 0.08, cost='strict', t_start=tS)[0].iloc[-1]
    c = S.simulate(D, *SG[k], 10, 0.08, cost='x2', t_start=tS)[0].iloc[-1]
    res[k] = (a, b, c)
    ok[f'成本單調 {k}（零≥嚴≥×2）'] = a >= b >= c
# 下市結清（合成第 7 檔 2500 列後下市）
sig5 = none.copy(); t7 = 2490
while not (np.isfinite(D['O'][t7 + 1, 7]) and D['O'][t7 + 1, 7] < D['LIMUP'][t7 + 1, 7]):
    t7 -= 1
sig5[t7, 7] = True
nav, lg, st = S.simulate(D, sig5, rk, 60, 0.99, cost='zero', t_start=tS)
ok['下市結清'] = st['n_delist'] == 1
# 股池排除
U = SG['U']
ok['股池排除 91xx／0050'] = not U[:, list(D['COLS']).index('9101')].any() and not U[:, list(D['COLS']).index('0050')].any()
ok['股池排除處置／全額交割'] = not (U & (D['DISP_X'] | D['FD_X'])).any()
ok['財報訊號只在上傳日之後'] = bool((D['EV']['s'].to_numpy() > D['EV']['u0'].to_numpy()).all())
for k, v in ok.items():
    print(('PASS ' if v else 'FAIL ') + k)
print('合成資料四訊號末值（零／嚴／×2）', {k: [round(x) for x in v] for k, v in res.items()})
print('全部通過' if all(ok.values()) else '有失敗')
