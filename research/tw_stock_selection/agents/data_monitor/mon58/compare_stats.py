#!/usr/bin/env python3
"""MON-58：以獨立實作（indep_lib）對照 benchlib／mtlib 的統計函式（合成＋0050 真實資料）。只 import 標的庫來比對，不修改。"""
import sys, json, math, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
TS = HERE.parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(1, str(TS / 'benchmark')); sys.path.insert(2, str(TS / 'governance'))
import numpy as np, pandas as pd
import indep_lib as I
import benchlib as B
import mtlib as M
R = {}
rng = np.random.default_rng(58)

# ---------- 合成：GARCH(1,1)＋相關
def garch(T, rho, rng):
    z = rng.standard_normal((T, 2)); z[:, 1] = rho * z[:, 0] + math.sqrt(1 - rho ** 2) * z[:, 1]
    h = np.full(2, 1e-4); out = np.empty((T, 2))
    for t in range(T):
        out[t] = np.sqrt(h) * z[t]; h = 1e-6 + 0.08 * out[t] ** 2 + 0.9 * h
    return out
lw_rows = []
for rep in range(20):
    T = int(rng.choice([300, 1000, 1900, 4600])); rho = float(rng.choice([0.3, 0.7, 0.95]))
    X = garch(T, rho, rng); a = X[:, 0] + 3e-4; b = X[:, 1] + 1e-4
    mine = I.lw_sharpe_diff(a, b); theirs = B.sharpe_diff_lw(a, b)
    m1 = I.nw_t(a - b); t1 = B.hac_mean_t(a - b)
    lw_rows.append(dict(T=T, rho=rho, z_mine=mine['z'], z_bench=theirs['z'], p_mine=mine['p_one'], p_bench=theirs['p_one'],
                        nwt_mine=m1[2], nwt_bench=t1[2]))
df = pd.DataFrame(lw_rows)
R['lw_synthetic'] = dict(n=len(df), max_abs_dz=float((df.z_mine - df.z_bench).abs().max()), max_abs_dp=float((df.p_mine - df.p_bench).abs().max()),
                         max_abs_dnwt=float((df.nwt_mine - df.nwt_bench).abs().max()))
# 文獻交叉核對：q=0 時 LW 退化為 iid delta method；與 Memmel 近似比較（常態 iid）
X = rng.standard_normal((5000, 2)) * 0.01; X[:, 1] = 0.6 * X[:, 0] + 0.8 * X[:, 1]; a, b = X[:, 0] + 5e-4, X[:, 1]
R['lw_q0_vs_memmel_iid'] = dict(z_lw_q0=I.lw_sharpe_diff(a, b, q=0)['z'], z_memmel=B.sharpe_diff_jk_memmel(a, b)['z'])

# ---------- 0050 真實：B-0050 對 B-VOL15 / B-VOL10（只用基準，不涉候選）
bd = pd.read_csv(TS / 'benchmark/out/bench_daily.csv', parse_dates=['date']).set_index('date')
real = []
for (s, e) in [('2008-01-02', '2026-11-20'), ('2008-01-02', '2012-12-31'), ('2019-01-02', '2026-11-20'), ('2015-01-05', '2018-12-28')]:
    w = bd.loc[s:e]
    for other in ('BVOL10', 'BVOL15', 'BVOL20'):
        a = (w['B0050'] - w['rf']).to_numpy(); b = (w[other] - w['rf']).to_numpy()
        mi = I.lw_sharpe_diff(a, b); th = B.sharpe_diff_lw(a, b)
        n1 = I.nw_t((w['B0050'] - w[other]).to_numpy()); n2 = B.hac_mean_t((w['B0050'] - w[other]).to_numpy())
        real.append(dict(win=f'{s}~{e}', pair=f'B0050-{other}', T=len(w), z_mine=mi['z'], z_bench=th['z'], p_mine=mi['p_one'], p_bench=th['p_one'],
                         nwt_mine=n1[2], nwt_bench=n2[2]))
rd = pd.DataFrame(real)
R['lw_real_0050'] = dict(rows=rd.round(6).to_dict('records'), max_abs_dz=float((rd.z_mine - rd.z_bench).abs().max()),
                         max_abs_dnwt=float((rd.nwt_mine - rd.nwt_bench).abs().max()))

# ---------- DSR
dsr_rows = []
sr = 2.5 / math.sqrt(250); V = 0.5 / 250
mi = I.dsr(sr, 1250, 100, V, -3, 10); th = M.dsr(sr, 1250, 100, V, -3, 10)
dsr_rows.append(dict(case='BLdP2014 例', dsr_mine=mi[0], dsr_mtlib=th['dsr'], sr0_mine=mi[1], sr0_mtlib=th['sr0']))
for N in (4766, 4922, 9654, 9857):
    for Va in (0.04, 0.25):
        x = rng.standard_t(5, 1900) * 0.01 + 0.0008
        s_, g3, g4, T = I.moments(x)
        mi = I.dsr(s_, T, N, Va / 252, g3, g4); th = M.dsr(s_, T, N, Va / 252, g3, g4)
        dsr_rows.append(dict(case=f'N{N} V{Va}', dsr_mine=mi[0], dsr_mtlib=th['dsr'], sr0_ann=mi[1] * math.sqrt(252)))
dd = pd.DataFrame(dsr_rows)
R['dsr'] = dict(rows=dd.round(8).to_dict('records'), max_abs_diff=float((dd.dsr_mine - dd.dsr_mtlib).abs().max()))
# 規格 2.4 量級表重算：達 DSR 0.95 所需年化 SR（T 1900、常態）
def need(N, Va, T=1900):
    lo, hi = 0.0, 1.0
    for _ in range(60):
        m = (lo + hi) / 2
        (lo, hi) = (m, hi) if I.dsr(m, T, N, Va / 252)[0] < 0.95 else (lo, m)
    return hi * math.sqrt(252)
R['dsr_threshold_table'] = {f'N{N}_V{Va}': round(need(N, Va), 3) for N in (4766, 4922, 9654, 9857) for Va in (0.25, 0.04)}

# ---------- PBO
pbo_rows = []
for rep in range(3):
    Mx = rng.standard_normal((1600, 12)) * 0.01
    if rep == 1: Mx[:, 0] += 0.003
    if rep == 2: Mx = Mx + np.linspace(0, 0.002, 12)
    t0 = time.time(); mi, lm = I.pbo(Mx, 16); th = M.pbo_cscv(Mx, 16)
    pbo_rows.append(dict(rep=rep, pbo_mine=mi, pbo_mtlib=th['pbo'], logit_med_mine=float(np.median(lm)), logit_med_mtlib=th['logit_median'], combos=th['n_combos']))
R['pbo'] = pbo_rows

# ---------- RC / SPA（Monte Carlo 比對：不同亂數，同區塊長度；差異須在 MC 誤差內）
spa_rows = []
for rep, (T, K, mu_best) in enumerate([(1000, 30, 0.0), (1000, 30, 0.0012), (1900, 60, 0.0006), (1900, 60, 0.0)]):
    d = garch(T, 0.0, rng)[:, :1].repeat(K, 1) * 0.3 + rng.standard_normal((T, K)) * 0.008 - 0.0002
    d[:, 0] += mu_best
    L = float(np.median([M.optimal_block_length(d[:, k]) for k in range(K)]))
    Bn = 4000
    mi = I.rc_spa(d, Bn, L, 1000 + rep)
    th_s = M.spa(d, B=Bn, mean_block=L, seed=2000 + rep); th_r = M.reality_check(d, B=Bn, mean_block=L, seed=3000 + rep)
    se = lambda p: math.sqrt(max(p * (1 - p), 1e-4) / Bn) * math.sqrt(2)
    spa_rows.append(dict(T=T, K=K, mu_best=mu_best, L=round(L, 2),
                         rc_mine=mi['p_rc'], rc_mtlib=th_r['p'], spa_c_mine=mi['p_c'], spa_c_mtlib=th_s['p_c'],
                         spa_l_mine=mi['p_l'], spa_l_mtlib=th_s['p_l'], spa_u_mine=mi['p_u'], spa_u_mtlib=th_s['p_u'],
                         stat_mine=mi['stat'], stat_mtlib=th_s['stat'],
                         within_3se=bool(all(abs(a - b) <= 3 * se((a + b) / 2) for a, b in
                                             [(mi['p_rc'], th_r['p']), (mi['p_c'], th_s['p_c']), (mi['p_l'], th_s['p_l']), (mi['p_u'], th_s['p_u'])]))))
R['rc_spa'] = spa_rows
# 平穩拔靴區塊長度分布核對
idx = M.stationary_bootstrap_indices(5000, 50, 8.0, seed=1)
brk = (np.diff(idx, axis=1) % 5000 != 1).sum() / idx.size
R['sb_block_check'] = dict(target_mean_block=8.0, implied_mean_block=float(1 / brk))
# PW 區塊長度：mtlib 只用前 50 欄中位數（欄位排序敏感度）
K = 120; T = 1500
dd2 = np.empty((T, K))
for k in range(K):
    phi = 0.0 if k < 60 else 0.6
    e = rng.standard_normal(T); y = np.empty(T); y[0] = e[0]
    for t in range(1, T): y[t] = phi * y[t - 1] + e[t]
    dd2[:, k] = y * 0.005
dd2[:, 0] += 0.0004
L_first50 = float(np.median([M.optimal_block_length(dd2[:, k]) for k in range(50)]))
L_rev50 = float(np.median([M.optimal_block_length(dd2[:, ::-1][:, k]) for k in range(50)]))
L_all = float(np.median([M.optimal_block_length(dd2[:, k]) for k in range(K)]))
pA = M.spa(dd2, B=2000, seed=5)['p_c']; pB = M.spa(np.concatenate([dd2[:, :1], dd2[:, 1:][:, ::-1]], 1), B=2000, seed=5)['p_c']
R['spa_column_order'] = dict(L_auto_order_A=L_first50, L_auto_order_B=L_rev50, L_spec_all_columns=L_all, p_c_order_A=pA, p_c_order_B=pB)
json.dump(R, open(sys.argv[1], 'w'), ensure_ascii=False, indent=1, default=float)
print(json.dumps(R, ensure_ascii=False, indent=1, default=float)[:6000])
