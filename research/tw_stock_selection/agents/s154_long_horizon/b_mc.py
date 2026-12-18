#!/usr/bin/env python3
"""S154-B 蒙地卡羅（SPEC 第三節）。python3 -I -B b_mc.py → results_b.json"""
import sys, json, math, hashlib, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; AG = HERE.parent
assert hashlib.sha256((HERE / 'SPEC.txt').read_bytes()).hexdigest() in (HERE / 'SPEC.sha256').read_text(), 'SPEC 被改過'
V3 = AG / 's75_continuous_2008_2026' / 'v3_2026-11-25_limit7'; T0 = time.time()
nv = pd.read_csv(V3 / 'nav_2008_2026_v3.csv.gz', parse_dates=['date']).set_index('date')
off = pd.read_csv('/home/user/-/xq_scripts/site/navs_official.csv.gz', parse_dates=['date']).set_index('date')
NS = 10000; Q = (5, 50, 95)

def paths(r, idx, chunk=1000):
    """r：(n, T) 日報酬 → (年化, 最大回撤)。年數固定。"""
    nav = np.cumprod(1 + r, axis=1); pk = np.maximum(np.maximum.accumulate(nav, axis=1), 1.0)
    return nav[:, -1], (nav / pk - 1).min(axis=1)

def boot(S, E, b, seed):
    rs = (S.to_numpy()[1:] / S.to_numpy()[:-1] - 1); re = (E.to_numpy()[1:] / E.to_numpy()[:-1] - 1); T = len(rs)
    yrs = (S.index[-1] - S.index[0]).days / 365.25; nb = math.ceil(T / b); rng = np.random.default_rng(seed)
    off_ = np.arange(b)[None, None, :]; cs, ms, ce, me = [], [], [], []
    for c0 in range(0, NS, 1000):
        st = rng.integers(0, T, size=(1000, nb))
        ix = ((st[:, :, None] + off_) % T).reshape(1000, -1)[:, :T]
        f, m = paths(rs[ix], None); cs.append(f ** (1 / yrs) - 1); ms.append(m)
        f, m = paths(re[ix], None); ce.append(f ** (1 / yrs) - 1); me.append(m)
    cs, ms, ce, me = map(np.concatenate, (cs, ms, ce, me))
    hist = float((S / S.cummax() - 1).min()); hc = float((S.iloc[-1] / S.iloc[0]) ** (1 / yrs) - 1)
    pc = lambda x: [float(v) for v in np.percentile(x, Q)]
    return dict(block=b, seed=seed, n=NS, T=T, n_blocks=nb, years=round(yrs, 2), hist_mdd=hist, hist_cagr=hc,
                mdd_p5_shallow=float(np.percentile(ms, 95)), mdd_median=float(np.median(ms)), mdd_p95_deep=float(np.percentile(ms, 5)), mdd_p99_deep=float(np.percentile(ms, 1)),
                share_deeper_than_hist=float((ms < hist).mean()), share_deeper_40=float((ms < -0.40).mean()), share_deeper_50=float((ms < -0.50).mean()), share_deeper_60=float((ms < -0.60).mean()),
                cagr_p5_50_95=pc(cs), share_cagr_negative=float((cs < 0).mean()),
                e0050=dict(hist_mdd=float((E / E.cummax() - 1).min()), mdd_median=float(np.median(me)), mdd_p95_deep=float(np.percentile(me, 5)), cagr_p5_50_95=pc(ce)),
                share_cagr_below_0050=float((cs < ce).mean()), share_mdd_deeper_than_0050=float((ms < me).mean()), excess_cagr_pp_p5_50_95=[float(v * 100) for v in np.percentile(cs - ce, Q)])

d18 = nv.index[nv.index.year == 2018][-1]
SAMPLES = {'i_S75v3_2008起': (nv['V_BRIDGE'], nv['0050']), 'ii_S75v3_2019起': (nv['V_BRIDGE'].loc[d18:], nv['0050'].loc[d18:]),
           'iii_正式淨值_2015-07起': (off['E0|W10_70'], off['0050']), 'iv_S75v3_2008～2018': (nv['V_BRIDGE'].loc[:d18], nv['0050'].loc[:d18])}
OUT = dict(SPEC_sha256=(HERE / 'SPEC.sha256').read_text().split()[0], B1={})
for k, (S, E) in SAMPLES.items():
    OUT['B1'][k] = {str(b): boot(S, E, b, 154000 + b) for b in (21, 63, 126)}
    for b, v in OUT['B1'][k].items(): print(k, b, 'MDD 5/50/95', round(v['mdd_p5_shallow'] * 100, 2), round(v['mdd_median'] * 100, 2), round(v['mdd_p95_deep'] * 100, 2), 'deeper hist/40/50/60', round(v['share_deeper_than_hist'], 3), round(v['share_deeper_40'], 3), round(v['share_deeper_50'], 3), round(v['share_deeper_60'], 3),
                                           'CAGR', [round(x * 100, 2) for x in v['cagr_p5_50_95']], '<0050', round(v['share_cagr_below_0050'], 3), '0050 mdd', round(v['e0050']['mdd_median'] * 100, 2), round(v['e0050']['mdd_p95_deep'] * 100, 2), flush=True)
rep = {'21': -0.455, '63': -0.463, '126': -0.448}
OUT['B2_check_vs_REP_S147'] = {b: dict(rep=rep[b], mine=OUT['B1']['iii_正式淨值_2015-07起'][b]['mdd_p95_deep'], diff_pp=(OUT['B1']['iii_正式淨值_2015-07起'][b]['mdd_p95_deep'] - rep[b]) * 100) for b in rep}
OUT['B2_check_vs_REP_S147']['ok'] = bool(all(abs(v['diff_pp']) <= 1.0 for v in OUT['B2_check_vs_REP_S147'].values())); print(OUT['B2_check_vs_REP_S147'])

# ---------------- B3 抽掉 10% 交易
tr = pd.read_csv(V3 / 'trades_v3.csv.gz', dtype={'code': str}); tr = tr[tr['version'] == 'V_BRIDGE']
cl = tr[tr['why'] != 'open_end'].reset_index(drop=True); n = len(cl); k = int(round(0.1 * n))
N = nv['V_BRIDGE'].to_numpy(); E = nv['0050'].to_numpy(); r = N[1:] / N[:-1] - 1; T = len(N); di = {str(d.date()): i for i, d in enumerate(nv.index)}
i18 = di[str(d18.date())]; yrs = (nv.index[-1] - nv.index[0]).days / 365.25; y19 = (nv.index[-1] - d18).days / 365.25
A_lin = np.zeros((n, T - 1)); A_c50 = np.zeros((n, T - 1)); A_path = None
try:
    import s154lib as X
    P, U = X.load_v3(); ci = {c: j for j, c in enumerate(P.COLS)}; off0 = P.t0; assert P.IDX[P.t0] == nv.index[0]
    A_path = np.zeros((n, T - 1))
except Exception as ex:
    OUT['B3_path_error'] = repr(ex); print('面板不可得，只做線性攤提', ex)
for j, t in cl.iterrows():
    a, b = di[t['ent_date']], di[t['exit_date']]; cost = float(t['cost']); pnl = float(t['pnl'])
    if b <= a: continue
    A_lin[j, a:b] = (pnl / (b - a)) / N[a:b]
    A_c50[j, a:b] = np.diff(cost * (E[a:b + 1] / E[a] - 1)) / N[a:b]
    if A_path is not None:
        G = np.cumprod(np.r_[1.0, 1 + P.R[off0 + a + 1:off0 + b + 1, ci[t['code']]]]); cum = cost * (G - 1); cum[-1] = pnl
        A_path[j, a:b] = np.diff(cum) / N[a:b]
def stat(rr):
    nav = np.concatenate([np.ones((rr.shape[0], 1)), np.cumprod(1 + rr, axis=1)], axis=1)
    return nav[:, -1] ** (1 / yrs) - 1, (nav[:, -1] / nav[:, i18]) ** (1 / y19) - 1, (nav / np.maximum.accumulate(nav, axis=1) - 1).min(axis=1)
base = [float(x[0]) for x in stat(r[None, :])]
def drop10(A, sub50, seed):
    rng = np.random.default_rng(seed); o = [[], [], []]; mr = []
    Ad = A - (A_c50 if sub50 else 0)
    for c0 in range(0, NS, 500):
        M = np.zeros((500, n))
        for i in range(500): M[i, rng.choice(n, k, replace=False)] = 1
        res = stat(r[None, :] - M @ Ad)
        for q, x in zip(o, res): q.append(x)
        mr.append(M @ cl['ret'].to_numpy(float) / k)
    f, s19, md = map(np.concatenate, o); mr = np.concatenate(mr); pc = lambda x: [float(v) for v in np.percentile(x, Q)]
    da = stat((r - Ad.sum(0))[None, :])
    return dict(n_closed=n, n_drop=k, seed=seed, base_full=base[0], base_2019=base[1], base_mdd=base[2], full_p5_50_95=pc(f), d_full_median_pp=float((np.median(f) - base[0]) * 100), d_full_p5_pp=float((np.percentile(f, 5) - base[0]) * 100),
                since2019_p5_50_95=pc(s19), d_2019_median_pp=float((np.median(s19) - base[1]) * 100), mdd_median=float(np.median(md)), mdd_p95_deep=float(np.percentile(md, 5)), mdd_p5_shallow=float(np.percentile(md, 95)),
                share_better_full=float((f > base[0]).mean()), corr_dropped_mean_ret_vs_cagr=float(np.corrcoef(mr, f)[0, 1]),
                drop_all=dict(full=float(da[0][0]), since2019=float(da[1][0]), mdd=float(da[2][0])))
B3 = dict(zero_drop_reproduces=bool(abs(stat(r[None, :])[0][0] - ((N[-1] / N[0]) ** (1 / yrs) - 1)) < 1e-12))
if A_path is not None:
    B3['path_to_0050'] = drop10(A_path, True, 154010); B3['path_to_cash'] = drop10(A_path, False, 154010)
    B3['path_sum_check'] = dict(note='還原收盤路徑逐日增量之和＝實際 pnl（出場日補齊）', max_abs=float(np.abs((A_path * N[None, :-1]).sum(1) - cl['pnl'].to_numpy(float)).max()))
B3['linear_to_0050'] = drop10(A_lin, True, 154010); B3['linear_to_cash'] = drop10(A_lin, False, 154010)
# 依進場年份分段的交易筆數（說明抽掉的 62 筆平均落在哪）
B3['n_closed_by_segment'] = {s: int(((pd.to_datetime(cl['ent_date']).dt.year >= a) & (pd.to_datetime(cl['ent_date']).dt.year <= b)).sum()) for s, (a, b) in {'2008～2012': (2008, 2012), '2013～2018': (2013, 2018), '2019～2026': (2019, 2026)}.items()}
OUT['B3'] = B3
for kk, v in B3.items():
    if isinstance(v, dict) and 'full_p5_50_95' in v: print(kk, 'full', [round(x * 100, 2) for x in v['full_p5_50_95']], 'd', round(v['d_full_median_pp'], 2), '2019', [round(x * 100, 2) for x in v['since2019_p5_50_95']], round(v['d_2019_median_pp'], 2), 'mdd', round(v['mdd_median'] * 100, 2), round(v['mdd_p95_deep'] * 100, 2), 'better', round(v['share_better_full'], 3), 'all', v['drop_all'])
print(B3.get('path_sum_check'), B3['n_closed_by_segment'], base)
OUT['runtime_s'] = round(time.time() - T0, 1)
json.dump(OUT, open(HERE / 'results_b.json', 'w'), ensure_ascii=False, indent=1)
