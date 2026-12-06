#!/usr/bin/env python3
"""MIX-03 乾跑檢查：只用合成資料（mix03lib.make_synth），不讀任何真實價格、營收、財報、貨幣、利率。python3 -I -B dryrun_checks.py"""
import sys, time
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mix03lib as L  # noqa: E402
MX, GL = L.MX, L.GL

ok_all = True


def chk(name, cond, info=''):
    global ok_all
    ok_all &= bool(cond)
    print(f"{'通過' if cond else '失敗'}  {name}  {info}", flush=True)


t = time.time()
D = L.make_synth()
IDX = D['IDX']
P = MX.prepare(D)
SC = L.sel_scores(P)
sig = L.gap_signal(D)
chk('合成資料：GAPUP 執行日數與在場數', len(sig) > 200 and 0 < sum(sig.values()) < len(sig), f'{len(sig)}／{sum(sig.values())}')

# 1) 純選股＝MIX-02 原引擎（凍結格）逐日相同
ref = MX.simulate(D, P, SC, 10, 'Q', (1.0, 1.0, 1.0))['nav']
cs = L.simulate(D, P, SC, L.CELLS['C_SEL'], sig)
d = float((cs['nav'] - ref).abs().max())
chk('C_SEL 與 MIX-02 simulate 逐日淨值相同', d < 1e-4, f'最大差 {d:.2e} 元')

# 2) 全部格跑得動、淨值有限且為正、部位比例在 [0,1]
R = {}
for n, c in L.CELLS.items():
    R[n] = L.simulate(D, P, SC, c, sig)
    nv = R[n]['nav'].dropna()
    fs, fe = R[n]['frac'].dropna(), R[n]['frac_e'].dropna()
    chk(f'{n} 淨值有限為正、比例合理', np.isfinite(nv).all() and (nv > 0).all() and fs.between(-1e-9, 1 + 1e-9).all()
        and fe.between(-1e-9, 1 + 1e-9).all() and (fs + fe <= 1 + 1e-6).all(), f'終值 {nv.iloc[-1]:,.0f}')

# 3) 狀態與部位一致
st = R['H_CASH']['state']
x = pd.DataFrame({'s': st, 'f': R['H_CASH']['frac'], 'e': R['H_CASH']['frac_e']}).dropna()
off_lag = x['s'].shift(2).eq(0) & x['s'].shift(1).eq(0) & x['s'].eq(0)
chk('H_CASH 離場（連續 ≥3 日）時股票比例 ≈0（可有賣不掉部位）', (x.loc[off_lag, 'f'] < 0.02).mean() > 0.97, f'{(x.loc[off_lag, "f"] < 0.02).mean():.3f}')
chk('H_CASH 從不持有 0050', (x['e'] == 0).all())
on_lag = x['s'].shift(2).eq(1) & x['s'].eq(1)
chk('H_CASH 在場時股票比例 > 50%（容量限制下）', x.loc[on_lag, 'f'].median() > 0.5, f'中位 {x.loc[on_lag, "f"].median():.3f}')
x = pd.DataFrame({'s': R['H_E50']['state'], 'e': R['H_E50']['frac_e'], 'f': R['H_E50']['frac']}).dropna()
offl = x['s'].shift(2).eq(0) & x['s'].eq(0)
chk('H_E50 離場時 0050 比例 > 95%', x.loc[offl, 'e'].median() > 0.95, f'中位 {x.loc[offl, "e"].median():.3f}')
x = pd.DataFrame({'s': R['H_MIX']['state'], 'e': R['H_MIX']['frac_e'], 'f': R['H_MIX']['frac']}).dropna()
onl = x['s'].shift(2).eq(1) & x['s'].eq(1)
chk('H_MIX 在場時 0050 比例約 50%', x.loc[onl, 'e'].between(0.4, 0.62).mean() > 0.95, f'中位 {x.loc[onl, "e"].median():.3f}')
x = pd.DataFrame({'e': R['C_5050']['frac_e'], 'f': R['C_5050']['frac']}).dropna().iloc[5:]
chk('C_5050 每月再平衡：0050 比例在 40～62%', x['e'].between(0.40, 0.62).mean() > 0.97, f'{x["e"].between(0.40, 0.62).mean():.3f}')
x = pd.DataFrame({'s': R['H_HALF']['state'], 'f': R['H_HALF']['frac']}).dropna()
offl = x['s'].shift(2).eq(0) & x['s'].eq(0)
chk('H_HALF 離場時股票比例 ≤ 60%', (x.loc[offl, 'f'] <= 0.60).mean() > 0.95, f'中位 {x.loc[offl, "f"].median():.3f}')

# 4) 0050 停牌日不交易
el = R['H_E50']['elog']
halt = set(np.where(~D['E50_OK'])[0])
chk('0050 停牌日沒有任何 0050 交易', not any(int(tt) in halt for tt in el['t']), f'0050 交易 {len(el)} 筆')

# 5) 成本×2 較差；零擾動＝原訊號
r2 = L.simulate(D, P, SC, L.CELLS['H_CASH'], sig, cost_k=2.0)
chk('成本×2 終值較低', r2['nav'].iloc[-1] < R['H_CASH']['nav'].iloc[-1])
sg0 = L.gap_signal(D, L.noisy_money(D['MONEY'], 0.0, np.random.default_rng(1)))
chk('σ=0 擾動訊號＝原訊號', sg0 == sig)
sg2 = L.gap_signal(D, L.noisy_money(D['MONEY'], 0.2, np.random.default_rng(1)))
chk('σ=0.2 擾動會翻轉部分訊號', 0 < sum(sg2[k] != sig[k] for k in sig) < len(sig) / 2, f'{sum(sg2[k] != sig[k] for k in sig)} 個')

# 6) 前視：改動執行月 m 與 m−1 的貨幣資料，不影響 m 月（含以前）的訊號
mon = pd.PeriodIndex(IDX, freq='M')
xs = sorted(sig); xm = xs[150]; m = mon[xm]
mm = D['MONEY'].copy(); mm.loc[mm.index >= m - 1, 'm1b_yoy'] += 50.0
sgf = L.gap_signal(D, mm)
chk('前視：資料月 ≥ m−1 改動不影響 ≤ m 月訊號', all(sgf[k] == sig[k] for k in xs if mon[k] <= m), str(m))

# 7) GAPUP 本引擎版與 NEW-06 原引擎（合成）方向一致
g = GL.simulate(D['GAPD'], 'gapup', 0.0, 'strict')[0]
e = L.simulate(D, P, SC, L.DESC_ENGINE_GAP, sig)['nav']
a = pd.concat([g.pct_change(), e.pct_change()], axis=1).dropna()
chk('本引擎 GAPUP 與 NEW-06 引擎日報酬相關 > 0.9', a.corr().iloc[0, 1] > 0.9, f'{a.corr().iloc[0, 1]:.4f}')

# 8) D4 ban 會改變結果；容量 1 億可跑
trs = R['H_CASH']['trades']; trs = trs.assign(pnl=trs['proceeds'] - trs['cost']).sort_values('pnl', ascending=False)
ban = {}
for _, r in trs.head(5).iterrows():
    ban.setdefault(int(r['j']), []).append((int(r['t_in']), int(r['t_out'])))
rb = L.simulate(D, P, SC, L.CELLS['H_CASH'], sig, ban=ban)
chk('D4 禁買前 5 大贏家改變淨值', abs(rb['nav'].iloc[-1] - R['H_CASH']['nav'].iloc[-1]) > 1)
rc = L.simulate(D, P, SC, L.CELLS['H_CASH'], sig, capital=1e8)
chk('1 億帳戶可跑', np.isfinite(rc['nav'].iloc[-1]))

# 9) 會計：子帳戶初始時零 0050；起始淨值＝本金
chk('起始淨值＝本金', all(abs(R[n]['nav'].iloc[0] - L.CAPITAL) < 1e-6 for n in R))
print(f"{'全部通過' if ok_all else '有失敗'}；{time.time() - t:.1f} 秒")
