#!/usr/bin/env python3
"""S147-B 蒙地卡羅（規格 SPEC.txt B 節）。用法：python3 -I -B mc.py"""
import json
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
AG = HERE.parent
NSIM = 10000
OFF = pd.read_csv('/home/user/-/xq_scripts/site/navs_official.csv.gz', index_col=0, parse_dates=True)
IDX = OFF.index; T = len(IDX)
NAV = OFF['E0|W10_70'].to_numpy(float); E = OFF['0050'].to_numpy(float)
r = NAV[1:] / NAV[:-1] - 1                                   # r[i]＝第 i+1 日報酬
z = np.load(HERE / 'out' / 'trade_paths.npz')
PATHS, P_T0, PIDX = z['paths'], int(z['t0']), z['idx']
assert PIDX[P_T0] == str(IDX[0].date()) and len(PIDX) - P_T0 == T
tr = pd.read_csv(AG / 'official_nav' / 'out' / 'trades_E0.csv', dtype={'code': str})
closed = (tr['why'] != 'open_end').to_numpy()
i19 = int(np.where(IDX == IDX[IDX.year == 2018][-1])[0][0])
yrs_full = (IDX[-1] - IDX[0]).days / 365.25; yrs19 = (IDX[-1] - IDX[i19]).days / 365.25


def stats(R):
    """R：(n, T-1) 逐日報酬 → 全期年化、2019 起年化、全期逐日最大回撤。"""
    R = np.atleast_2d(R)
    nav = np.concatenate([np.ones((R.shape[0], 1)), np.cumprod(1 + R, axis=1)], axis=1)
    mdd = (nav / np.maximum.accumulate(nav, axis=1) - 1).min(axis=1)
    return nav[:, -1] ** (1 / yrs_full) - 1, (nav[:, -1] / nav[:, i19]) ** (1 / yrs19) - 1, mdd


def q(x):
    a = np.percentile(x, [5, 50, 95])
    return dict(p5=float(a[0]), p50=float(a[1]), p95=float(a[2]), mean=float(np.mean(x)), min=float(np.min(x)), max=float(np.max(x)))


base_full, base19, base_mdd = [float(v[0]) for v in stats(r)]
res = dict(spec_sha256=open(HERE / 'SPEC.sha256').read().split()[0], nsim=NSIM,
           base=dict(cagr_full=base_full, cagr_2019=base19, mdd=base_mdd, n_closed=int(closed.sum()), n_open=int((~closed).sum())))
assert abs(base19 - 0.4886) < 5e-5 and abs(base_full - 0.3446) < 5e-5 and abs(base_mdd + 0.3161) < 5e-5 and closed.sum() == 381, res['base']

# ---------------- B3a 交易順序（每筆 7%）
tc = tr[closed].sort_values('exit_t', kind='stable')
ret = tc['ret'].to_numpy(float); F7 = 0.07
def seq_mdd(X):
    eq = np.concatenate([np.ones((X.shape[0], 1)), np.cumprod(1 + F7 * X, axis=1)], axis=1)
    return (eq / np.maximum.accumulate(eq, axis=1) - 1).min(axis=1), eq[:, -1]
rng = np.random.default_rng(14701)
perm = np.argsort(rng.random((NSIM, len(ret))), axis=1)
m3a, end3a = seq_mdd(ret[perm]); m3a0, end0 = seq_mdd(ret[None, :])
# 連續虧損筆數（順序運氣的另一面）
def max_losing_run(X):
    out = np.zeros(X.shape[0], int); cur = np.zeros(X.shape[0], int)
    for j in range(X.shape[1]):
        cur = np.where(X[:, j] < 0, cur + 1, 0); out = np.maximum(out, cur)
    return out
res['B3a_trade_order'] = dict(orig_mdd=float(m3a0[0]), end_multiple=float(end0[0]), end_invariant=bool(np.allclose(end3a, end0[0])), mdd=q(m3a),
                              share_worse_than_orig=float((m3a < m3a0[0]).mean()), orig_max_losing_run=int(max_losing_run(ret[None, :])[0]),
                              max_losing_run=q(max_losing_run(ret[perm])), win_rate=float((ret > 0).mean()))

# ---------------- B3b／B3c 逐日報酬區塊
def block_shuffle(bl_len, seed):
    rng = np.random.default_rng(seed)
    blocks = [r[i:i + bl_len] for i in range(0, len(r), bl_len)]
    out = np.empty((NSIM, len(r)))
    for s in range(NSIM):
        out[s] = np.concatenate([blocks[i] for i in rng.permutation(len(blocks))])
    cf, _, md = stats(out)
    return dict(block=bl_len, n_blocks=len(blocks), mdd=q(md), cagr_full_invariant=bool(np.allclose(cf, base_full)), share_worse_than_orig=float((md < base_mdd).mean()),
                share_worse_than_40=float((md < -0.40).mean()), share_worse_than_50=float((md < -0.50).mean()))
res['B3b_block21'] = block_shuffle(21, 14702)
res['B3c_block126'] = block_shuffle(126, 14703)

# ---------------- 逐筆每日貢獻矩陣
J = len(tr)
A = np.zeros((T, J)); A50 = np.zeros((T, J)); BUY = np.zeros((T, J)); SELL = np.zeros((T, J))
for j, x in tr.iterrows():
    a, b = int(x.ent_t) - P_T0, int(x.exit_t) - P_T0
    n = b - a + 1
    cum = x.cost * (PATHS[j, :n] - 1); cum[-1] = x.pnl           # 出場日補到實際 pnl
    if not closed[j]:
        cum[-1] = x.pnl
    d = np.diff(np.r_[0.0, cum])
    A[a:b + 1, j] = d / NAV[a - 1:b]
    c50 = x.cost * (E[a:b + 1] / E[a] - 1)
    A50[a:b + 1, j] = np.diff(np.r_[0.0, c50]) / NAV[a - 1:b]
    BUY[a, j] = x.cost / NAV[a - 1]
    if closed[j]:
        SELL[b, j] = x.proceeds / NAV[b - 1]
A, A50, BUY, SELL = A[1:], A50[1:], BUY[1:], SELL[1:]          # 對齊 r（第 1 日起）
cj = np.where(closed)[0]; NDROP = int(round(0.1 * len(cj)))

def drop_test(seed, to0050):
    rng = np.random.default_rng(seed)
    M = np.zeros((NSIM, J))
    pick = np.argsort(rng.random((NSIM, len(cj))), axis=1)[:, :NDROP]
    M[np.arange(NSIM)[:, None], cj[pick]] = 1.0
    Dm = (A - A50) if to0050 else A
    R = r[None, :] - M @ Dm.T
    cf, c19, md = stats(R)
    dropped_ret = (M[:, cj] * tr['ret'].to_numpy()[cj]).sum(1) / NDROP
    return dict(n_drop=NDROP, to='0050' if to0050 else 'cash', cagr_full=q(cf), cagr_2019=q(c19), mdd=q(md),
                d_cagr_2019_median_pp=float((np.median(c19) - base19) * 100), d_cagr_full_median_pp=float((np.median(cf) - base_full) * 100),
                d_cagr_2019_p5_pp=float((np.percentile(c19, 5) - base19) * 100), share_better_than_base_2019=float((c19 > base19).mean()),
                share_mdd_worse_than_base=float((md < base_mdd).mean()), corr_droppedret_cagr=float(np.corrcoef(dropped_ret, c19)[0, 1]))
res['B4_drop10_to0050'] = drop_test(14704, True)
res['B4c_drop10_cash'] = drop_test(14705, False)
# 驗收與合理性
z0 = stats(r[None, :] - np.zeros((1, J)) @ A.T)
allc = np.zeros((1, J)); allc[0, cj] = 1
za = stats(r[None, :] - allc @ A.T); zb = stats(r[None, :] - allc @ (A - A50).T)
e19 = float((E[-1] / E[i19]) ** (1 / yrs19) - 1)
res['sanity'] = dict(drop0_equals_base=bool(z0[1][0] == base19), drop_all_cash=dict(cagr_full=float(za[0][0]), cagr_2019=float(za[1][0]), mdd=float(za[2][0])),
                     drop_all_to0050=dict(cagr_full=float(zb[0][0]), cagr_2019=float(zb[1][0]), mdd=float(zb[2][0])), e50_cagr_2019=e19,
                     sum_trade_pnl=float(tr['pnl'].sum()), end_nav=float(NAV[-1]), mean_trade_ret=float(tr.loc[closed, 'ret'].mean()),
                     mean_cost_over_nav=float((tr['cost'].to_numpy() / NAV[tr['ent_t'].to_numpy() - P_T0 - 1]).mean()),
                     trades_per_year=float(closed.sum() / ((IDX[-1] - pd.Timestamp(tr['ent_date'].min())).days / 365.25)))

# ---------------- B5 滑價雜訊
rng = np.random.default_rng(14706)
U1 = rng.uniform(0, 0.006, (NSIM, J)); U2 = rng.uniform(0, 0.006, (NSIM, J))
R = r[None, :] - U1 @ BUY.T - U2 @ SELL.T
cf, c19, md = stats(R)
fix = stats(r[None, :] - np.full((1, J), 0.003) @ BUY.T - np.full((1, J), 0.003) @ SELL.T)
res['B5_slippage'] = dict(dist='每邊 Uniform(0, 0.6%)，買賣獨立', cagr_full=q(cf), cagr_2019=q(c19), mdd=q(md),
                          d_cagr_2019_median_pp=float((np.median(c19) - base19) * 100), d_cagr_full_median_pp=float((np.median(cf) - base_full) * 100),
                          fixed_0p3_each_side=dict(cagr_full=float(fix[0][0]), cagr_2019=float(fix[1][0]), mdd=float(fix[2][0])))
(HERE / 'out' / 'mc_results.json').write_text(json.dumps(res, ensure_ascii=False, indent=1))
print(json.dumps(res, ensure_ascii=False, indent=1))
