#!/usr/bin/env python3
"""MIX-04 乾跑檢查：只用合成資料（mix04lib.make_synth），不讀任何真實價格、營收、財報、利率。
python3 -I -B dryrun_checks.py 2>&1 | tee -a dry/dryrun_log.txt"""
import sys, copy, time
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mix04lib as L  # noqa: E402
MX = L.MX

ok_all = True


def chk(name, cond, info=''):
    global ok_all
    ok_all &= bool(cond)
    print(f"[{'通過' if cond else '失敗'}] {name} {info}", flush=True)


print('=== MIX-04 dryrun_checks', time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), '（合成資料）')
D = L.make_synth()
IDX = D['IDX']
P = MX.prepare(D)
SC = L.sel_scores(P)
reg = L.regime_daily(D['E50C'])
t0 = int(np.searchsorted(IDX.values, np.datetime64(MX.T0)))

# 1 環境定義與 MIX-02 prepare 相同
chk('1 環境＝MIX-02 reg_daily', np.array_equal(reg, P['reg_daily']), f"多頭比例 {(reg == 0).mean():.2f}")

# 2 環境無前視：截斷到 t 重算，t 以前不變
bad = 0
for t in (500, 1500, 3000, 4500):
    r2 = L.regime_daily(D['E50C'][:t + 1])
    bad += int(not np.array_equal(r2, reg[:t + 1]))
chk('2 環境截斷重算相同', bad == 0)

# 3 純選股對照＝MIX-02 simulate（逐日）
rs = L.simulate(D, P, SC, L.C_SEL, reg)
rm = MX.simulate(D, P, SC, 10, 'Q', (1.0, 1.0, 1.0))
d = float((rs['nav'] - rm['nav']).abs().max())
chk('3 C_SEL 與 MIX-02 simulate 逐日差 0', d < 1e-6, f'最大差 {d:.3e}；交易數 {len(rs["trades"])} vs {len(rm["trades"])}')

# 4 引擎無前視：第 t 日之後的股票價格、0050 價格全部擾動，t 以前淨值不變
res = {n: L.simulate(D, P, SC, W, reg) for n, W in L.CELLS.items()}
for tcut in (2000, 3800):
    D2 = dict(D)
    rng = np.random.default_rng(1)
    for k in ('O', 'C'):
        A = D[k].copy(); A[tcut + 1:] *= rng.uniform(0.7, 1.3, A[tcut + 1:].shape); D2[k] = A
    D2['REF'] = D['REF'].copy(); D2['R'] = D['R'].copy()
    E = D['E50C'].copy(); E[tcut + 1:] *= np.exp(np.cumsum(rng.normal(0, 0.02, len(E) - tcut - 1))); D2['E50C'] = E
    EO = D['E50O'].copy(); EO[tcut + 1:] = E[tcut:-1] * (1 + rng.normal(0, 0.01, len(E) - tcut - 1)); D2['E50O'] = EO
    P2 = MX.prepare(D2); SC2 = L.sel_scores(P2); reg2 = L.regime_daily(E)
    mx = 0.0
    for n in ('B1', 'B4', 'B6'):
        a = L.simulate(D2, P2, SC2, L.CELLS[n], reg2)['nav']
        mx = max(mx, float((a.iloc[:tcut - t0] - res[n]['nav'].iloc[:tcut - t0]).abs().max()))
    chk(f'4 引擎截斷（t={IDX[tcut].date()}）之前淨值不變', mx < 1e-6, f'最大差 {mx:.2e}')

# 5 B3：前一日非多頭的日子，股票與 0050 比例（容許跌停賣不掉的少數日）
r3 = res['B3']; lab = r3['reg']
nb = lab.iloc[1:] != 0
fs = r3['frac'].iloc[1:][nb]; fe = r3['frac_e'].iloc[1:][nb]
chk('5 B3 非多頭日股票≈0、0050＝0', (fs < 0.01).mean() > 0.97 and fe.abs().max() < 1e-9, f'股票<1% 日比例 {(fs < 0.01).mean():.3f}、0050 最大 {fe.abs().max():.2e}')

# 6 B1：非多頭日 0050 ≥ 95%（停牌、賣不掉例外）；多頭日 0050＝0
r1 = res['B1']; lab = r1['reg'].iloc[1:]
fe = r1['frac_e'].iloc[1:]
chk('6 B1 非多頭 0050≥95%、多頭 0050＝0', (fe[lab != 0] > 0.95).mean() > 0.95 and fe[lab == 0].abs().max() < 1e-9,
    f'非多頭 0050>95% 比例 {(fe[lab != 0] > 0.95).mean():.3f}')

# 7 B4 盤整：0050 約 50%（切換／季對齊後偏離 ≤2% 再加漂移）
r4 = res['B4']; lab = r4['reg'].iloc[1:]
fe = r4['frac_e'].iloc[1:][lab == 1]
chk('7 B4 盤整 0050 平均約 0.5', abs(fe.mean() - 0.5) < 0.08, f'平均 {fe.mean():.3f}')

# 8 切換在環境改變的次一交易日開盤：swlog 的 t 滿足 reg[t-1] != reg[t-2]，且 0050 交易發生在 t（非停牌）
sw = r1['swlog']; el = r1['elog']
okc = all(reg[t - 1] != reg[t - 2] for t in sw['t'])
etd = set(el['t'])
miss = [t for t in sw['t'] if D['E50_OK'][t] and t not in etd]
chk('8 B1 切換＝環境改變次一交易日、0050 同日開盤成交', okc and len(miss) == 0, f'切換 {len(sw)} 次、未同日成交 {len(miss)}')

# 9 0050 停牌日不交易
stop = set(np.where(~D['E50_OK'])[0])
chk('9 停牌日沒有 0050 交易', all((t not in stop) for n in L.CELLS for t in res[n]['elog']['t']))

# 10 成本×2 淨值較低；現金不為負
r2x = L.simulate(D, P, SC, L.CELLS['B2'], reg, cost_k=2.0)
neg = min(float(res[n]['frac_fc'].min()) for n in L.CELLS)
negs = min(float(res[n]['frac_sc'].min()) for n in L.CELLS)
chk('10 成本×2 期末較低、自由現金／子帳戶現金不為負', r2x['nav'].iloc[-1] < res['B2']['nav'].iloc[-1] and neg > -1e-6 and negs > -1e-6,
    f'{r2x["nav"].iloc[-1]:.0f} < {res["B2"]["nav"].iloc[-1]:.0f}；最小 {neg:.2e}／{negs:.2e}')

# 11 zigzag 玩具例
pz = L.zigzag([100, 80, 120, 90, 130], 0.2)
chk('11 zigzag 玩具例', pz == [(0, 'P'), (1, 'T'), (2, 'P'), (3, 'T')], str(pz))

# 12 判定落後玩具例：e 先跌後漲再跌；reg 由規則給定
e = np.array([10, 9, 8, 9, 10, 11, 12, 13, 12, 11, 10], float)
rg = np.array([1, 1, 1, 1, 1, 0, 0, 0, 0, 1, 1])
ep = L.lag_by_episode(e, rg, 0)
r0 = ep.iloc[0]
chk('12 判定段落後玩具例', len(ep) == 1 and r0['trough'] == 2 and r0['entry_lag'] == 3 and r0['peak'] == 7 and r0['exit_lag'] == 2
    and abs(r0['missed'] - (11 / 8 - 1)) < 1e-12 and abs(r0['giveback'] - (11 / 13 - 1)) < 1e-12, ep.to_dict('records'))
sw = L.lag_by_swing(e, rg, 0, 0.2)
chk('13 波段落後玩具例', len(sw) == 1 and sw.iloc[0]['entry_lag'] == 3 and sw.iloc[0]['exit_lag'] == 2, sw.to_dict('records'))

# 14 容量版本可跑：100 萬、無上限；無上限的股票比例 ≥ 正式版
rn = L.simulate(D, P, SC, L.C_SEL, reg, cap_pct=np.inf)
ra = L.simulate(D, P, SC, L.C_SEL, reg, capital=1e6)
chk('14 容量版本', rn['frac'].iloc[300:].mean() >= rs['frac'].iloc[300:].mean() - 1e-9 and np.isfinite(ra['nav'].iloc[-1]),
    f'股票比例 無上限 {rn["frac"].iloc[300:].mean():.3f} 正式 {rs["frac"].iloc[300:].mean():.3f}')

# 15 鄰近定義 8 組
chk('15 K5 鄰近定義 8 組且不含原定義', len(L.ALT_DEFS) == 8 and (200, 60) not in L.ALT_DEFS, str(L.ALT_DEFS))

print('=== 結果：', '全部通過' if ok_all else '有失敗')
