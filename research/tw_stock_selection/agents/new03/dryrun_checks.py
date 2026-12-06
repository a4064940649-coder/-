#!/usr/bin/env python3
"""NEW-03 乾跑不變式檢查：只用 uslib.make_synth 的合成資料；不讀任何真實價格、0050、美股、SURGE。python3 -I -B dryrun_checks.py <輸出資料夾>
檢查：
  A 引擎與 swing02 原引擎逐位相同（同一合成資料、多種訊號／續抱／閒置／禁買）；無訊號＝0050；零成本單筆手算；時間出場第 e+20 日；整股；漲停不買；跌停延後；
    續抱延長；禁買遮罩；成本單調（6 格）。
  B 美股對齊：u＝收盤比、n=0→0、連假累計、美股日期早於台股日；U_K 手算。
  C 牽動統計 β、相關、樣本數＝逐格手算（numpy 最小平方）。
  D 訊號：條件逐條手算（股池、β>0、相關百分位 ≥0.7、gap>0、U_K>0、前 40 名、排序＝gap）；beta_zero＝−R_K；mode all。
  E 前視：把 t* 之後的 R、G、u 全部換成亂數，t* 以前（含）的 β、相關、訊號逐位不變。"""
import sys, importlib.util
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import uslib as S

out = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / 'dry'
out.mkdir(parents=True, exist_ok=True)
spec = importlib.util.spec_from_file_location('swing02_orig', str(HERE / 'swinglib_orig_copy.py'))
O2 = importlib.util.module_from_spec(spec); spec.loader.exec_module(O2)

D = S.make_synth()
IDX = D['IDX']; T, N = D['C'].shape
tS = int(np.searchsorted(IDX.values, np.datetime64(S.T_START), side='left'))
ok = {}
e50 = pd.Series(D['E50C'], index=IDX).iloc[tS:]; e50 = e50 / e50.iloc[0] * S.CAPITAL
U = S.universe(D)
ok['股池＝原 universe 定義'] = bool(np.array_equal(U, O2.universe(D)))

# ---------------- C 牽動統計
u = D['US']['SOX']
beta, corr, nobs = S.link_stats(D, u)
rng = np.random.default_rng(5)
M = D['has'] & (D['MK'] > 0)
bad = 0; checked = 0
for _ in range(60):
    t = int(rng.integers(S.EST_WIN + 5, T)); j = int(rng.integers(0, N))
    m = M[t - S.EST_WIN + 1:t + 1, j]
    y = D['R'][t - S.EST_WIN + 1:t + 1, j][m]; x = u[t - S.EST_WIN + 1:t + 1][m]
    if m.sum() < S.EST_MIN:
        bad += int(np.isfinite(beta[t, j])); continue
    b = np.polyfit(x, y, 1)[0]; c = np.corrcoef(x, y)[0, 1]
    checked += 1
    bad += int(not (abs(b - beta[t, j]) < 1e-8 and abs(c - corr[t, j]) < 1e-8 and nobs[t, j] == m.sum()))
ok[f'β／相關／樣本數＝逐格手算（{checked} 格）'] = bad == 0 and checked >= 30
ok['估計窗未滿時 β 為 NaN'] = bool(np.isnan(beta[:S.EST_WIN - 1]).all())

# ---------------- B 美股對齊
al = D['SYN']['align'].set_index('tw_date'); px = D['SYN']['px']['SOX']
bad = 0
for t in rng.integers(1, T, 200):
    d = str(IDX[t].date()); r = al.loc[d]
    n = float(r['n_new_us_sessions'])
    want = 0.0 if n == 0 else px[pd.Timestamp(r['us_close_date'])] / px[pd.Timestamp(r['us_prev_close_date_for_return'])] - 1
    bad += int(abs(want - u[t]) > 1e-12)
    bad += int(pd.Timestamp(r['us_close_date']) >= IDX[t])
ok['美股對齊報酬＝手算（200 日，含 n=0）'] = bad == 0
ok['合成對齊表含 n=0 與 n≥2'] = D['US_INFO']['SOX']['n_zero'] > 0 and D['US_INFO']['SOX']['n_multi'] > 0
for K in (5, 10, 20):
    UK = S.us_cum(u, K); t = 1000
    ok[f'U_K 手算（K={K}）'] = abs(UK[t] - (np.prod(1 + u[t - K + 1:t + 1]) - 1)) < 1e-12

# ---------------- D 訊號
cpct = S.pct_rank_rows(corr, U)
t = 1500; m = U[t] & np.isfinite(corr[t])
rk = pd.Series(corr[t, m]).rank().to_numpy() / m.sum()
ok['相關百分位＝手算'] = bool(np.allclose(cpct[t, m], rk))
for K in (5, 20):
    sig, rank, info = S.sig_us(D, U, beta, cpct, u, K)
    UK = S.us_cum(u, K)
    RK = np.full((T, N), np.nan); RK[K:] = D['G'][K:] / D['G'][:-K] - 1
    bad = 0; nrow = 0
    for t in range(S.EST_WIN + 30, T, 37):
        with np.errstate(invalid='ignore'):
            L = U[t] & (beta[t] > 0) & (cpct[t] >= S.LINK_Q)
            gap = beta[t] * UK[t] - RK[t]
            c = L & (gap > 0) & (UK[t] > 0)
        js = np.flatnonzero(np.nan_to_num(c, nan=0).astype(bool))
        js = js[np.lexsort((js, -gap[js]))][:S.TOPM * S.SLOTS]
        bad += int(set(js) != set(np.flatnonzero(sig[t])))
        bad += int(not np.allclose(rank[t, js], gap[js]))
        nrow += 1
    ok[f'訊號逐條手算（K={K}，{nrow} 天）'] = bad == 0
    ok[f'每天訊號 ≤ 40 檔（K={K}）'] = int(sig.sum(1).max()) <= S.TOPM * S.SLOTS
    ok[f'美股 K 日下跌日無訊號（up，K={K}）'] = not sig[np.nan_to_num(UK, nan=-1) <= 0].any()
    ok[f'有訊號（K={K}）'] = info['days_with_signal'] > 100
sigA, rankA, _ = S.sig_us(D, U, beta, cpct, u, 10, mode='all')
sigU, rankU, _ = S.sig_us(D, U, beta, cpct, u, 10, mode='up')
UK = S.us_cum(u, 10)
ok['mode all 在美股下跌日也有訊號'] = bool(sigA[np.nan_to_num(UK, nan=-1) <= 0].any())
sigZ, rankZ, _ = S.sig_us(D, U, beta, cpct, u, 10, beta_zero=True)
RK = np.full((T, N), np.nan); RK[10:] = D['G'][10:] / D['G'][:-10] - 1
ok['beta_zero：rank＝−R_K'] = bool(np.allclose(rankZ[sigZ], -RK[sigZ]))

# ---------------- E 前視
ts = 3000
D2 = dict(D); D2['R'] = D['R'].copy(); D2['R'][ts + 1:] = rng.normal(0, 0.05, D2['R'][ts + 1:].shape)
D2['G'] = D['G'].copy(); D2['G'][ts + 1:] = D2['G'][ts] * np.cumprod(1 + D2['R'][ts + 1:], axis=0)
u2 = u.copy(); u2[ts + 1:] = rng.normal(0, 0.05, T - ts - 1)
b2, c2, n2 = S.link_stats(D2, u2)
cp2 = S.pct_rank_rows(c2, U)
s1, r1, _ = S.sig_us(D, U, beta, cpct, u, 10); s2, r2, _ = S.sig_us(D2, U, b2, cp2, u2, 10)
eqn = lambda a, b: bool(np.array_equal(np.nan_to_num(a, nan=-9e9), np.nan_to_num(b, nan=-9e9)))
ok['前視：t* 以前 β 逐位不變'] = eqn(beta[:ts + 1], b2[:ts + 1])
ok['前視：t* 以前相關百分位逐位不變'] = eqn(cpct[:ts + 1], cp2[:ts + 1])
ok['前視：t* 以前訊號逐位不變'] = eqn(s1[:ts + 1], s2[:ts + 1]) and eqn(r1[:ts + 1], r2[:ts + 1])
ok['前視：t* 之後確實改變（檢查有效）'] = not eqn(s1[ts + 1:], s2[ts + 1:])

# ---------------- A 引擎
sig, rank, _ = S.sig_us(D, U, beta, cpct, u, 10)
for kw in (dict(cost='strict', idle='e50', extend=False), dict(cost='x2', idle='e50', extend=True), dict(cost='zero', idle='cash', extend=True)):
    a = S.simulate(D, sig, rank, S.H_HOLD, S.STOP_NONE, capital=S.CAPITAL, t_start=tS, slots=S.SLOTS, **kw)
    b = O2.simulate(D, sig, rank, S.H_HOLD, S.STOP_NONE, capital=S.CAPITAL, t_start=tS, slots=S.SLOTS, **kw)
    ok[f'引擎與 swing02 原引擎逐位相同（{kw}）'] = bool(np.array_equal(a[0].to_numpy(), b[0].to_numpy())) and a[2] == b[2] and len(a[1]) == len(b[1])
none = np.zeros((T, N), bool); rk0 = np.zeros((T, N))
for cost in ('zero', 'strict', 'x2'):
    nav, lg, st = S.simulate(D, none, rk0, S.H_HOLD, S.STOP_NONE, capital=S.CAPITAL, cost=cost, t_start=tS)
    ok[f'無訊號＝0050（{cost}）'] = float((nav - e50).abs().max()) < 1e-4
j = 3; t_sig = tS + 50
while not (np.isfinite(D['O'][t_sig + 1, j]) and D['O'][t_sig + 1, j] < D['LIMUP'][t_sig + 1, j] - 1e-9 and all(np.isfinite(D['O'][t_sig + 21:t_sig + 22, j]))):
    t_sig += 1
s1 = none.copy(); s1[t_sig, j] = True
nav, lg, st = S.simulate(D, s1, rk0, S.H_HOLD, S.STOP_NONE, capital=S.CAPITAL, cost='zero', t_start=tS)
row = lg.iloc[0]; e = t_sig + 1; x = int(row['exit_t'])
manual = (D['CF'][e, j] / D['O'][e, j]) * np.prod(1 + D['R'][e + 1:x, j]) * (D['O'][x, j] / D['REF'][x, j])
ok['零成本單筆報酬＝手算'] = abs(row['proceeds'] / row['cost'] - manual) < 1e-9
ok['時間出場＝第 e+20 日開盤'] = (x - e == 20)
ok['2020-10-26 前整股'] = int(round(row['buyv'] / D['O'][e, j])) % 1000 == 0
ok['不設停損：交易沒有 stop'] = 'stop' not in set(S.simulate(D, sig, rank, S.H_HOLD, S.STOP_NONE, capital=S.CAPITAL, t_start=tS)[1]['why'])
Dx = dict(D); Dx['O'] = D['O'].copy(); Dx['O'][e, j] = D['LIMUP'][e, j]
ok['開盤漲停不買'] = S.simulate(Dx, s1, rk0, S.H_HOLD, S.STOP_NONE, capital=S.CAPITAL, cost='zero', t_start=tS)[2]['blk_limup'] == 1
Dx = dict(D); Dx['O'] = D['O'].copy(); Dx['O'][e + 20, j] = D['LIMDN'][e + 20, j]
nv, lgx, stx = S.simulate(Dx, s1, rk0, S.H_HOLD, S.STOP_NONE, capital=S.CAPITAL, cost='zero', t_start=tS)
ok['開盤跌停延後賣'] = stx['sell_defer_limdn'] >= 1 and int(lgx.iloc[0]['exit_t']) > e + 20
s3 = s1.copy(); s3[e + 10, j] = True                       # 持有中再出現訊號 → 續抱：出場延到 (e+11)+20
nv, lgx, stx = S.simulate(D, s3, rk0, S.H_HOLD, S.STOP_NONE, capital=S.CAPITAL, cost='zero', t_start=tS, extend=True)
ok['續抱：出場日＝再訊號次日起 20 日'] = int(lgx.iloc[0]['exit_t']) == e + 11 + 20 and stx['n_extend'] == 1
ban = np.zeros((T, N), bool); ban[:, j] = True
ok['禁買遮罩：被禁的股票不買'] = S.simulate(D, s1, rk0, S.H_HOLD, S.STOP_NONE, capital=S.CAPITAL, cost='zero', t_start=tS, ban=ban)[2]['n_buy'] == 0
lgA = S.simulate(D, sig, rank, S.H_HOLD, S.STOP_NONE, capital=S.CAPITAL, t_start=tS, extend=True)[1]
banned = lgA.sort_values('pnl', ascending=False).head(5)
Mb = np.zeros((T, N), bool)
for jj, a_, b_ in zip(banned['j'], banned['ent_t'], banned['exit_t']):
    Mb[max(int(a_) - 1, 0):int(b_), int(jj)] = True
lgB = S.simulate(D, sig, rank, S.H_HOLD, S.STOP_NONE, capital=S.CAPITAL, t_start=tS, extend=True, ban=Mb)[1]
hit = 0
for jj, a_, b_ in zip(banned['j'], banned['ent_t'], banned['exit_t']):
    hit += int(((lgB['j'] == jj) & (lgB['ent_t'] >= a_) & (lgB['ent_t'] <= b_)).sum())
ok['D4 禁買期間內沒有買進被禁股'] = hit == 0
for name, (ser, K) in S.CELLS.items():
    uu = D['US'][ser]; bb, cc, _ = S.link_stats(D, uu); cp = S.pct_rank_rows(cc, U)
    sg, rr, _ = S.sig_us(D, U, bb, cp, uu, K)
    v = [S.simulate(D, sg, rr, S.H_HOLD, S.STOP_NONE, capital=S.CAPITAL, cost=c, t_start=tS, extend=True)[0].iloc[-1] for c in ('zero', 'strict', 'x2')]
    ok[f'成本單調 {name}（零≥嚴≥×2）'] = v[0] >= v[1] >= v[2]

lines = [f"{'PASS' if v else 'FAIL'}  {k}" for k, v in ok.items()]
txt = '\n'.join(lines) + f"\n合計 {sum(ok.values())}/{len(ok)} 通過（合成資料；T={T}, N={N}）\n"
print(txt)
with open(out / 'dryrun_checks_log.txt', 'a', encoding='utf-8') as f:
    f.write('=' * 20 + ' ' + pd.Timestamp.now('UTC').strftime('%Y-%m-%d %H:%M:%S UTC') + '\n' + txt)
sys.exit(0 if all(ok.values()) else 1)
