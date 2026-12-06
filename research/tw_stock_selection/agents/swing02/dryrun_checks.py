#!/usr/bin/env python3
"""SWING-02 乾跑檢查（複製自 agents/swing01/dryrun_checks.py，前半 17 項原樣；後半加 SWING-02 新功能檢查）。
只用 swinglib.make_synth 的合成資料；不讀任何真實價格、財報、籌碼。python3 -I -B dryrun_checks.py
原 17 項引擎不變式：無訊號＝0050、零成本單筆交易手算、漲停不買、跌停延後賣、停損、時間出場天數、整股限制、下市結清、成本×2 單調、股池排除、財報訊號在上傳日後。
新增：預設參數與 SWING-01 原引擎逐位相同、閒置放現金、續抱、禁買遮罩、sig_E2 條件子集與法人合計手算。"""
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
# ================= SWING-02 新增檢查
import importlib.util
spec = importlib.util.spec_from_file_location('swinglib01', str(Path(__file__).resolve().parent.parent / 'swing01' / 'swinglib.py'))
S1 = importlib.util.module_from_spec(spec); spec.loader.exec_module(S1)
D1 = S1.make_synth()
ok['合成資料與 SWING-01 相同（價格）'] = bool(np.array_equal(np.nan_to_num(D1['C'], nan=-1), np.nan_to_num(D['C'], nan=-1)))
SG1 = S1.build_signals(D1)
same = True
for k in 'ETFV':
    for cost in ('strict', 'x2'):
        for H, stp in ((10, 0.08), (40, 0.15)):
            a = S.simulate(D, *SG[k], H, stp, cost=cost, t_start=tS)
            b = S1.simulate(D1, *SG1[k], H, stp, cost=cost, t_start=tS)
            same &= bool(np.array_equal(a[0].to_numpy(), b[0].to_numpy())) and len(a[1]) == len(b[1])
ok['預設參數（idle=e50、extend=False、ban=None）與 SWING-01 引擎逐位相同（4 訊號×2 成本×2 持有）'] = same
sE2, rE2, iE2 = S.sig_E2(D, U)
ok['sig_E2 無條件＝SWING-01 sig_E'] = bool(np.array_equal(sE2, SG['E'][0]))
sO, _, _ = S.sig_E2(D, U, op_confirm=True); sI, _, _ = S.sig_E2(D, U, inst_confirm=True); sOI, _, iOI = S.sig_E2(D, U, True, True)
ok['本業確認、法人同向皆為子集；兩者＝交集'] = bool((~sO | sE2).all() and (~sI | sE2).all() and np.array_equal(sOI, sO & sI)) and iOI['n_sel'] == int(sOI.sum())
ev = D['EV']; k0 = int(np.flatnonzero(np.isfinite(ev['ear'].to_numpy()))[100])
s0, j0, u00 = int(ev['s'][k0]), int(ev['j'][k0]), int(ev['u0'][k0])
man = float((D['FO'] + D['TR'])[u00:s0 + 1, j0].sum())
INS = D['FO'] + D['TR']; cs = np.vstack([np.zeros((1, N)), np.cumsum(INS, axis=0)])
ok['法人合計（u0～s 含兩端）＝手算'] = abs((cs[s0 + 1, j0] - cs[u00, j0]) - man) < 1e-6 * max(1, abs(man))
# 閒置放現金
for cost in ('zero', 'strict', 'x2'):
    nav, lg, st = S.simulate(D, none, rk, 10, 0.08, cost=cost, t_start=tS, idle='cash')
    ok[f'閒置現金＋無訊號＝本金不動（{cost}）'] = float((nav - 1e6).abs().max()) < 1e-9
nav, lg, st = S.simulate(D, sig, rk, 10, 0.99, cost='strict', t_start=tS, idle='cash')
ok['閒置現金單筆：期末淨值＝本金−買進成本＋賣出淨額'] = abs(nav.iloc[-1] - (1e6 - lg.iloc[0]['cost'] + lg.iloc[0]['proceeds'])) < 1e-6
ok['閒置現金單筆報酬＝閒置 0050 單筆報酬（零成本）'] = abs(S.simulate(D, sig, rk, 10, 0.99, cost='zero', t_start=tS, idle='cash')[1].iloc[0]['ret']
                                             - S.simulate(D, sig, rk, 10, 0.99, cost='zero', t_start=tS)[1].iloc[0]['ret']) < 1e-12
# 續抱：持有中第 5 日再出訊號
sigX = sig.copy(); t2 = t_sig + 5; sigX[t2, j] = True
a = S.simulate(D, sigX, rk, 10, 0.99, cost='zero', t_start=tS, extend=False)
b = S.simulate(D, sigX, rk, 10, 0.99, cost='zero', t_start=tS, extend=True)
xa, xb = int(a[1].iloc[0]['exit_t']), int(b[1].iloc[0]['exit_t'])
dfa = a[2]['sell_defer_noopen'] + a[2]['sell_defer_limdn']; dfb = b[2]['sell_defer_noopen'] + b[2]['sell_defer_limdn']
ok['不續抱：持有中新訊號忽略、第 e+10 日賣'] = (xa == e + 10 or dfa > 0) and len(a[1]) == 1
ok['續抱：時間鐘重設，第 (t2+1)+10 日賣、只一筆交易'] = (xb == t2 + 1 + 10 or dfb > 0) and len(b[1]) == 1 and b[2]['n_extend'] == 1 and int(b[1].iloc[0]['n_extend']) == 1
ok['續抱零成本單筆報酬＝手算'] = abs(1 + b[1].iloc[0]['ret'] - (D['CF'][e, j] / D['O'][e, j]) * np.prod(1 + D['R'][e + 1:xb, j]) * (D['O'][xb, j] / D['REF'][xb, j])) < 1e-9
# 續抱後停損基準改為重設日收盤市值
D5 = dict(D); D5['R'] = D['R'].copy(); D5['R'][e + 1:t2 + 1, j] = 0.03; D5['R'][t2 + 2, j] = -0.10   # 先漲 ~16%，重設後跌 10%
c5 = S.simulate(D5, sigX, rk, 10, 0.08, cost='zero', t_start=tS, extend=True)
d5 = S.simulate(D5, sigX, rk, 10, 0.08, cost='zero', t_start=tS, extend=False)
ok['續抱後停損以重設日市值為基準（跌 10% 觸發）；不續抱時以買進金額為基準（不觸發）'] = c5[1].iloc[0]['why'] == 'stop' and int(c5[1].iloc[0]['exit_t']) == t2 + 3 and d5[1].iloc[0]['why'] != 'stop'
# 禁買遮罩
ban = np.zeros((T, N), bool); ban[t_sig, j] = True
nb = S.simulate(D, sig, rk, 10, 0.99, cost='zero', t_start=tS, ban=ban)
ok['禁買遮罩：被遮訊號不買、淨值＝0050'] = nb[2]['n_buy'] == 0 and float((nb[0] - e50).abs().max()) < 1e-6
sig2 = sig.copy(); j2 = 4
sig2[t_sig, j2] = True; rk2 = rk.copy(); rk2[t_sig, j] = 2; rk2[t_sig, j2] = 1
nb2 = S.simulate(D, sig2, rk2, 10, 0.99, cost='zero', t_start=tS, ban=ban, slots=1)
ok['禁買遮罩：名單遞補下一名'] = nb2[2]['n_buy'] == 1 and nb2[1].iloc[0]['j'] == j2
for k, v in ok.items():
    print(('PASS ' if v else 'FAIL ') + k)
print('合成資料四訊號末值（零／嚴／×2）', {k: [round(x) for x in v] for k, v in res.items()})
print('全部通過' if all(ok.values()) else '有失敗')
