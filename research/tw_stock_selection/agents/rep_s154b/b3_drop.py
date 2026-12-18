#!/usr/bin/env python3
"""REP-S154B B3：隨機抽掉 10% 交易（S154 SPEC 第三節 B3 的定義，自己寫）。python3 -I -B b3_drop.py → out_b3.json
r'_t＝r_t − Σ_{被抽 j}[c_j(t) − alt_j(t)]；c_j：cost×(G(t)÷G(ent)−1) 的逐日增量÷前一日淨值，出場日補到實際損益；alt＝同一筆錢放 0050（主）或現金（對照）。
另做線性攤提對照法。10,000 次、不放回抽 round(0.1×n)，種子 2154010（與 S154 不同）。"""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
import englib as E
L = E.L; HERE = E.HERE
V3 = HERE.parent / 's75_continuous_2008_2026/v3_2026-11-25_limit7'
raw = L.assemble('2007-01-02'); P = L.derive(raw, '2008-01-02'); del raw
nav = pd.read_csv(V3 / 'nav_2008_2026_v3.csv.gz', index_col=0, parse_dates=True)['V_BRIDGE']
assert nav.index.equals(P.IDX[P.t0:])
tr = pd.read_csv(V3 / 'trades_v3.csv.gz', dtype={'code': str}); tr = tr[(tr['version'] == 'V_BRIDGE') & (tr['why'] != 'open_end')].reset_index(drop=True)
n = len(tr); v = nav.to_numpy(); T = len(v) - 1; r = v[1:] / v[:-1] - 1; t0 = P.t0
D = np.zeros((n, T)); D50 = np.zeros((n, T)); DL = np.zeros((n, T)); DL50 = np.zeros((n, T)); maxgap = 0.0
for i, x in tr.iterrows():
    j = P.cj[x['code']]; a, b = int(x['ent_t']), int(x['exit_t'])
    path = x['cost'] * (P.G[a:b + 1, j] / P.G[a, j] - 1); path[-1] = x['pnl'] if b > a else x['pnl']
    inc = np.diff(np.concatenate([[0.0], path])) if b > a else np.array([x['pnl']])
    maxgap = max(maxgap, abs(inc.sum() - x['pnl']))
    p50 = x['cost'] * (P.E50[a:b + 1] / P.E50[a] - 1); inc50 = np.diff(np.concatenate([[0.0], p50]))
    rows = np.arange(a, b + 1) - t0 - 1                           # 報酬列 k 對應淨值日 k＋1
    D[i, rows] = inc / v[rows]; D50[i, rows] = inc50 / v[rows]
    DL[i, rows] = x['pnl'] / len(rows) / v[rows]                  # 線性攤提
    lin50 = x['cost'] * (P.E50[b] / P.E50[a] - 1); DL50[i, rows] = inc50 / v[rows]
days = (nav.index[-1] - nav.index[0]).days; k19 = int(np.searchsorted(nav.index, nav.index[nav.index.year == 2018][-1]))
d19 = (nav.index[-1] - nav.index[k19]).days
def run(A, seed, m=None):
    rng = np.random.default_rng(seed); m = m or int(round(0.1 * n)); NS = 10000
    cg = np.empty(NS); c19 = np.empty(NS); dd = np.empty(NS)
    for s0 in range(0, NS, 1000):
        M = np.zeros((1000, n))
        for q in range(1000):
            M[q, rng.choice(n, m, replace=False)] = 1.0
        g = np.cumprod(1 + (r[None, :] - M @ A), axis=1); g1 = np.concatenate([np.ones((1000, 1)), g], axis=1)
        cg[s0:s0 + 1000] = g[:, -1] ** (365.25 / days) - 1; c19[s0:s0 + 1000] = (g[:, -1] / g1[:, k19]) ** (365.25 / d19) - 1
        dd[s0:s0 + 1000] = (g1 / np.maximum.accumulate(g1, axis=1) - 1).min(axis=1)
    base = v[-1] ** (365.25 / days) / v[0] ** (365.25 / days) - 1; b19 = (v[-1] / v[k19]) ** (365.25 / d19) - 1
    q = lambda x: [float(np.percentile(x, p)) for p in (5, 50, 95)]
    return dict(m=m, cagr=q(cg), cagr19=q(c19), mdd=q(dd), d_median=float(np.median(cg) - base), d19_median=float(np.median(c19) - b19), share_better=float((cg > base).mean()), base=float(base), base19=float(b19))
def allout(A):
    g = np.cumprod(1 + r - A.sum(0)); return float(g[-1] ** (365.25 / days) - 1)
out = dict(n_closed=n, max_inc_gap=maxgap, zero_check=float(np.abs(np.cumprod(1 + r) * v[0] - v[1:]).max()),
           main_0050=run(D - D50, 2154010), cash=run(D, 2154011), linear_0050=run(DL - DL50, 2154012), all_out_0050=allout(D - D50), all_out_cash=allout(D))
(HERE / 'out_b3.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
for k, x in out.items():
    print(k, x if not isinstance(x, dict) else {a: ([round(z * 100, 2) for z in b] if isinstance(b, list) else (round(b * 100, 2) if isinstance(b, float) else b)) for a, b in x.items()})
