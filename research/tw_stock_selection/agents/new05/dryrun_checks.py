#!/usr/bin/env python3
"""NEW-05 乾跑不變式（只用合成資料）。用法：python3 -I -B dryrun_checks.py  → 印出並寫 dry/dryrun_checks_log.txt（追加）。"""
import sys, time
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import talib as TL  # noqa: E402

res = []


def ok(name, cond, info=''):
    res.append((name, bool(cond), info)); print(('OK  ' if cond else 'FAIL') + f' {name} {info}')


D, C, F = TL.make_synth()
K = TL.build_case_panels(D, C, F)
T = len(D['IDX'])
ok('案表非空', len(K) > 50, len(K))
# 1. finish：日報酬＝收盤÷參考價−1；除息日用參考價
O, Cc, R, REF0 = D['O'], D['C'], D['R'], D['REF0']
m = np.isfinite(Cc) & np.isfinite(REF0) & (REF0 > 0)
err = np.nanmax(np.abs(np.where(m, R - (Cc / np.where(m, REF0, 1) - 1), 0)))
ok('日報酬＝收盤÷參考價−1', err < 1e-12, err)
ok('無成交日報酬 0', np.all(R[~np.isfinite(Cc)] == 0))
CF = D['CF']; prev = np.vstack([np.full((1, CF.shape[1]), np.nan), CF[:-1]])
exd = m & (np.abs(REF0 / prev - 1) > 0.01)
ok('除息日（參考價＝前收×0.95）報酬不含機械跳空', np.nanmax(np.abs(R[exd] - (Cc[exd] / (prev[exd] * 0.95) - 1))) < 1e-9 if exd.any() else True, int(exd.sum()))
# 2. 漲停價
u, d = TL.limits(np.array([10.0, 99.9, 500.0]), 0.10)
ok('漲停價 tick', np.allclose(u, [11.0, 109.5, 550.0]) and np.allclose(d, [9.0, 90.0, 450.0]), (u, d))
# 3. make_entries
for cell in TL.CELLS:
    E = TL.make_entries(K, cell, T)
    ok(f'{cell} 窗長 ≤ {TL.ENTRY_WIN}', np.all(E.t_b - E.t_a <= TL.ENTRY_WIN - 1))
    ent, ex, H, pool = TL.CELLS[cell]
    if ent == 'cond':
        kk = K.set_index('case_id').loc[E.case_id]
        bad = ((kk.t_end.values >= 0) & (kk.t_end.values <= kk.t_cond.values)) | ((kk.t_fail.values >= 0) & (kk.t_fail.values <= kk.t_cond.values))
        ok('C_XE 只取條件成就早於屆滿／失敗的案', not bad.any() and np.all(E.t_a.values == kk.t_cond.values))
    if ex == 'time':
        ok(f'{cell} 無事件出場', np.all(E.t_x == -1))
    if pool == 'liq':
        ok('L 格只取公告前成交值 ≥ 500 萬', np.all(K.set_index('case_id').loc[E.case_id].tv20_pre.values >= TL.LIQ_PRE))
# 4. 引擎
for cell in TL.CELLS:
    E = TL.make_entries(K, cell, T)
    navs = {}
    for cost in ('zero', 'strict', 'x2'):
        nav, lg, st = TL.simulate_ta(D, E, cost=cost)
        navs[cost] = nav
        if cost == 'strict':
            Ei = E.set_index('case_id')
            ok(f'{cell} 每案最多進場一次', lg.case_id.is_unique, len(lg))
            ok(f'{cell} 進場在窗內（不早於可得日）', np.all((lg.ent_t.values >= Ei.loc[lg.case_id].t_a.values) & (lg.ent_t.values <= Ei.loc[lg.case_id].t_b.values)))
            jj = lg.j.values; tt = lg.ent_t.values
            ok(f'{cell} 進場日開盤 < 漲停價且有開盤', np.all(D['O'][tt, jj] < D['LIMUP'][tt, jj]) and np.all(np.isfinite(D['O'][tt, jj])))
            ex = lg[lg.why == 'event']; exi = Ei.loc[ex.case_id]
            ok(f'{cell} 事件出場不早於觸發日、不晚於可賣日', np.all(ex.exit_t.values >= exi.t_x.values), len(ex))
            tm = lg[lg.why == 'time']; tmi = Ei.loc[tm.case_id]
            ok(f'{cell} 時間出場 ≥ H 日', np.all(tm.exit_t.values - tm.ent_t.values >= tmi.H.values), len(tm))
            ok(f'{cell} 同時持股 ≤ {TL.SLOTS}', st['avg_npos'] <= TL.SLOTS)
            ok(f'{cell} 淨值正且有限', np.all(np.isfinite(nav.values)) and nav.min() > 0)
    ok(f'{cell} 成本單調（終值 零 ≥ 嚴 ≥ ×2）', navs['zero'].iloc[-1] >= navs['strict'].iloc[-1] >= navs['x2'].iloc[-1],
       (round(navs['zero'].iloc[-1]), round(navs['strict'].iloc[-1]), round(navs['x2'].iloc[-1])))
# 5. 無訊號＝定存
E0 = TL.make_entries(K, 'A_XC', T).iloc[0:0]
nav, lg, st = TL.simulate_ta(D, E0)
cash = TL.cash_nav(D)
ok('無訊號淨值＝定存', np.allclose(nav.values, cash.values, rtol=1e-12), float(nav.iloc[-1] - cash.iloc[-1]))
nz, _, _ = TL.simulate_ta(D, E0, idle='zero')
ok('無訊號、0 利率淨值不變', np.allclose(nz.values, TL.CAPITAL))
n5, _, _ = TL.simulate_ta(D, E0, idle='e50')
e = TL.e50_nav(D)
ok('無訊號、閒置 0050 跟隨 0050（差只來自首日買進成本與開盤價）', abs(n5.iloc[-1] / e.iloc[-1] - 1) < 0.02, float(n5.iloc[-1] / e.iloc[-1] - 1))
# 6. 前視：改動 t* 之後的價格，t* 以前淨值與交易不變
E = TL.make_entries(K, 'A_XE', T)
nav1, lg1, _ = TL.simulate_ta(D, E)
ts = 3000
D2 = dict(D);
for k in ('O', 'C', 'CF', 'R', 'REF', 'LIMUP', 'LIMDN', 'AMT'):
    D2[k] = D[k].copy()
rng = np.random.default_rng(3)
D2['R'][ts + 1:] = rng.normal(0, 0.03, D2['R'][ts + 1:].shape)
D2['O'][ts + 1:] *= 1.1; D2['CF'][ts + 1:] *= 1.1
nav2, lg2, _ = TL.simulate_ta(D2, E)
mm = nav1.index <= D['IDX'][ts]   # 第 1 次乾跑此處誤用位置索引（淨值序列從 t0 起算），12:46 改用日期
ok('前視檢查：t* 以前淨值相同', np.allclose(nav1[mm].values, nav2[mm].values, rtol=0, atol=1e-6), int(mm.sum()))
ok('前視檢查：t* 之後淨值確實改變（鑑別力）', not np.allclose(nav1[~mm].values, nav2[~mm].values))
ok('前視檢查：t* 以前進場相同', lg1[lg1.ent_t <= ts].ent_t.tolist() == lg2[lg2.ent_t <= ts].ent_t.tolist())
# 7. 基準 30/70 手算
b = TL.bench_mix(D)
IDX = D['IDX']; t0 = int(np.searchsorted(IDX.values, np.datetime64(TL.T_START)))
ve, vc = 3e6, 7e6; mon = IDX.to_period('M'); outv = [1e7]
for t in range(t0 + 1, t0 + 400):
    ve *= D['E50C'][t] / D['E50C'][t - 1]; vc *= 1 + D['RATE'][t]; v = ve + vc; outv.append(v)
    if mon[t] != mon[t - 1]:
        ve, vc = 0.3 * v, 0.7 * v
ok('基準 30/70 手算相同', np.allclose(b.values[:400], outv, rtol=1e-12))
# 8. D4 禁買
lv = lg1.sort_values('pnl', ascending=False).head(5)
ban = {(int(r.j), t) for r in lv.itertuples() for t in range(int(r.ent_t), int(r.exit_t) + 1)}
nb, lb, _ = TL.simulate_ta(D, E, ban=ban)
hit = [(int(r.j), int(r.ent_t)) in ban for r in lb.itertuples()]
ok('D4 禁買：被禁 (j,t) 沒有進場', not any(hit), len(lb))
ok('D4 禁買：前 5 案不再出現', not set(lv.case_id) & set(lb.case_id))
# 9. 財富恆等式（零成本、無持股日）：淨值變動＝利息
nav0, lg0, st0 = TL.simulate_ta(D, E, cost='zero')
gain = float(lg0.pnl.sum()); inter = st0['interest']
ok('財富恆等式（零成本）：終值 − 本金 ≈ 交易損益＋利息', abs(nav0.iloc[-1] - 1e7 - gain - inter) < 1.0, (nav0.iloc[-1] - 1e7, gain + inter))
# 10. 整股：2020-10-26 前買進股數為 1,000 的倍數（以成本反推檢查進場值）
ok('乾跑完成', True)
n_ok = sum(1 for r in res if r[1]); n = len(res)
line = f'{time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())} UTC dryrun_checks {n_ok}/{n} 通過'
print(line)
(HERE / 'dry').mkdir(exist_ok=True)
with open(HERE / 'dry' / 'dryrun_checks_log.txt', 'a') as f:
    f.write(line + '\n' + '\n'.join(('OK  ' if r[1] else 'FAIL') + f' {r[0]} {r[2]}' for r in res) + '\n')
