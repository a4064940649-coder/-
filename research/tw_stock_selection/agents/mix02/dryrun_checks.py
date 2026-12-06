#!/usr/bin/env python3
"""MIX-02 乾跑檢查：只用 mixlib.make_synth 合成資料（不讀任何真實檔）。python3 -I -B dryrun_checks.py"""
import sys, copy
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mixlib as M  # noqa: E402

ok_all = True


def chk(name, cond, info=''):
    global ok_all
    ok_all &= bool(cond)
    print(('通過' if cond else '失敗'), name, info, flush=True)


D = M.make_synth()
P = M.prepare(D); M.add_trend_sign(D, P)
IDX = D['IDX']; S = P['S']
t0 = int(np.searchsorted(IDX.values, np.datetime64(M.T0)))
chk('訊號日為月底最後交易日、首日 2007-12-31', str(IDX[S[0]].date()) == '2007-12-31' and all(IDX[s].month != IDX[s + 1].month for s in S if s + 1 < len(IDX)))
# 1 無訊號＝定存
r = M.simulate(D, P, np.full(P['U'].shape, np.nan), 20)
exp = M.CAPITAL * np.cumprod(np.r_[1.0, 1 + D['RATE'][t0 + 1:]])
chk('無訊號＝定存複利', np.allclose(r['nav'].to_numpy(), exp), f"末值 {r['nav'].iloc[-1]:.2f} vs {exp[-1]:.2f}")
# 2 零成本單檔：進場後淨值日報酬＝個股含息日報酬×股票比例（現金極小）
j = int(np.nanargmax(np.nansum(P['U'], 0)))
sc = np.full(P['U'].shape, np.nan); sc[:, j] = 1.0
sc[~P['U']] = np.nan
r0 = M.simulate(D, P, sc, 1, cost_k=0.0)
nav = r0['nav']; fr = r0['frac']
k = int(np.where(np.isfinite(sc[:, j]))[0][0]); te = S[k] + 1
seg = range(te + 2, min(te + 300, len(IDX)))
dev = []
for t in seg:
    if fr.iloc[t - t0 - 1] > 0.9 and not any(t == s + 1 for s in S):
        rr = nav.iloc[t - t0] / nav.iloc[t - t0 - 1] - 1
        w = fr.iloc[t - t0 - 1]
        dev.append(abs(rr - (w * D['R'][t, j] + (1 - w) * D['RATE'][t])))
chk('零成本單檔日報酬＝個股含息報酬（非換股日）', len(dev) > 50 and max(dev) < 1e-9, f'n={len(dev)} max={max(dev) if dev else None}')
# 3 成本單調
f0 = M.simulate(D, P, M.composite(P, 'TMV', dict(L=120, mom='M52', gr='GR')), 10, cost_k=0.0)['nav'].iloc[-1]
f1 = M.simulate(D, P, M.composite(P, 'TMV', dict(L=120, mom='M52', gr='GR')), 10, cost_k=1.0)['nav'].iloc[-1]
f2 = M.simulate(D, P, M.composite(P, 'TMV', dict(L=120, mom='M52', gr='GR')), 10, cost_k=2.0)['nav'].iloc[-1]
chk('成本單調（0 > 1 > 2）', f0 > f1 > f2, f'{f0:.0f} {f1:.0f} {f2:.0f}')
# 4 曝險 E4：空頭訊號日之後換股日股票比例 ≈ 0
sc4 = M.composite(P, 'TMV', dict(L=120, mom='M52', gr='GR'))
r4 = M.simulate(D, P, sc4, 10, expo=M.EXPO['E4'])
bear_exec = [S[k] + 1 for k in range(len(S)) if P['reg'][k] == 2 and S[k] + 1 < len(IDX)]
pend = [r4['frac'].iloc[t - t0] for t in bear_exec]
chk('E4 空頭換股日後股票比例 ≈0（跌停賣不掉者除外）', len(bear_exec) > 0 and np.median(pend) < 1e-9, f'n={len(bear_exec)} 中位 {np.median(pend) if pend else None} 最大 {max(pend) if pend else None}')
bull_exec = [S[k] + 1 for k in range(len(S)) if P['reg'][k] == 0 and S[k] + 1 < len(IDX)]
chk('E4 多頭換股日股票比例 > 0.8', np.median([r4['frac'].iloc[t - t0] for t in bull_exec]) > 0.8)
# 5 漲停開盤買不到
D5 = copy.copy(D); D5['O'] = D['O'].copy()
k5 = 50; te5 = S[k5] + 1
D5['O'][te5, j] = D5['LIMUP'][te5, j]
sc5 = np.full(P['U'].shape, np.nan); sc5[k5, j] = 1.0
r5 = M.simulate(D5, P, sc5, 1)
chk('開盤漲停不買', abs(r5['frac'].iloc[te5 - t0]) < 1e-12 and len(r5['trades']) == 0)
# 6 下市結清
jd = 7                      # 合成第 7 檔 3000 日後下市
sc6 = np.full(P['U'].shape, np.nan)
ks = [k for k in range(len(S)) if P['U'][k, jd]]
sc6[ks[-1], jd] = 1.0
r6 = M.simulate(D, P, sc6, 1)
chk('下市股結清（交易紀錄 closed、期末無持股）', len(r6['trades']) == 1 and bool(r6['trades']['closed'].iloc[0]) and r6['frac'].iloc[-1] == 0)
# 7 PIT：營收、財報、價值、環境改未來資料不改當期分數
kk = 120; s = S[kk]; pm = pd.Period(IDX[s], 'M')
D7 = copy.copy(D); D7['REV'] = D['REV'].copy(); D7['REV'].loc[pm:] = D7['REV'].loc[pm:] * 7.0
D7['FIN'] = D['FIN'].copy(); fut = D7['FIN']['avail'] > s; D7['FIN'].loc[fut, 'g'] = -D7['FIN'].loc[fut, 'g'] * 9
for key in ('PER', 'PBR', 'YLD', 'E50C', 'G', 'AMT0'):
    D7[key] = D[key].copy()
    D7[key][s + 1:] = D7[key][s + 1:] * 1.7
P7 = M.prepare(D7)
same = all(np.allclose(np.nan_to_num(P['R'][x][kk], nan=-1), np.nan_to_num(P7['R'][x][kk], nan=-1)) for x in P['R'])
chk('PIT：改訊號月及以後的營收、未來財報、未來價格／估值／0050 → 當期因子不變', same and P['reg'][kk] == P7['reg'][kk] and np.array_equal(P['U'][kk], P7['U'][kk]))
chk('營收 2013 遮罩：2013-02～2014-01 訊號 GR 全缺', all(not np.isfinite(P['R']['GR'][k]).any() for k in range(len(S)) if pd.Period('2013-02', 'M') <= pd.Period(IDX[S[k]], 'M') <= pd.Period('2014-01', 'M')))
chk('價值 2012 前不可得', not P['avail']['V'][IDX[S] < pd.Timestamp('2012-01-01')].any() and P['avail']['V'][IDX[S] >= pd.Timestamp('2012-02-01')].all())
# 8 禁買
sc8 = M.composite(P, 'TMV', dict(L=120, mom='M52', gr='GR'))
r8 = M.simulate(D, P, sc8, 10)
tr = r8['trades']; top = tr.assign(p=tr.proceeds - tr.cost).sort_values('p', ascending=False).iloc[0]
ban = {int(top.j): [(int(top.t_in), int(top.t_out))]}
r8b = M.simulate(D, P, sc8, 10, ban=ban)
tb = r8b['trades']
chk('禁買期間內不買該檔', not ((tb.j == top.j) & (tb.t_in >= top.t_in) & (tb.t_in <= top.t_out)).any())
# 9 PBO 健全性
rng = np.random.default_rng(1)
pb_noise = float(np.mean([M.pbo_cscv(np.random.default_rng(sd).normal(0, 1, (120, 30)), S=8)['pbo'] for sd in range(20)]))   # 單一實現變異大，取 20 個亂數種子平均
Mx = rng.normal(0, 1, (120, 30)); Mx[:, 0] += 1.0
pb_sig = M.pbo_cscv(Mx, S=8)['pbo']
chk('PBO 純雜訊（20 種子平均）≈0.5、有真訊號 ≈0', 0.4 < pb_noise < 0.6 and pb_sig < 0.05, f'{pb_noise:.3f} {pb_sig:.3f}')
print('全部檢查', '通過' if ok_all else '有失敗')
