#!/usr/bin/env python3
"""MON-05 近似影響的界線試算（只描述，不是判定格）：把「加碼衛星」完全拿掉（w*≤1，只減不加），
當作原引擎「加衛星只調簿記、要等新買才變大」的極端；原引擎介於本題 overlay 與這個極端之間。python3 -I -B mon05_bound.py"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mon05_recalc as M  # 監控員自己的程式

def run_cap(d, W, band):
    idx = d.index
    cut = idx[(d['e50O'] != d['e50C']).to_numpy()][0]
    i0 = int(np.where(idx >= pd.Timestamp('2008-01-03'))[0][0])
    nC, nO, sf = d['navC'].to_numpy(), d['navO'].to_numpy(), d['stockfrac'].to_numpy()
    eC, eO, ex = d['e50C'].to_numpy(), d['e50O'].to_numpy(), d['exec_day'].to_numpy()
    sr = M.proxy_sret(d); x, y = 1.0, 0.0; tot = [1.0]
    for t in range(i0, len(d)):
        ac = idx[t] < cut
        if ac: x *= nC[t]/nC[t-1]; y *= eC[t]/eC[t-1]
        else:  x *= nO[t]/nC[t-1]; y *= eO[t]/eC[t-1]
        if ex[t]:
            s = M.sigma_at(sr, t, W, i0)
            sw = 0.7 if not np.isfinite(s) else (0.9 if s == 0 else min(0.9, max(0.5, 0.7*M.TGT[W]/s)))
            ws = min(sw/0.7, 1.0)
            ref = sf[t] if ac else sf[t-1]; ref = ref if np.isfinite(ref) else 0.0
            T = x+y; wc = x/T
            if (abs(wc-ws)*0.7 > band+1e-12) if band > 0 else (abs(wc-ws) > 1e-12):
                dX = ws*T - x
                c = abs(dX)*ref*((M.C_SB+M.C_ES) if dX > 0 else (M.C_SS+M.C_EB))
                x, y = ws*T, T-ws*T; f = 1-c/T; x *= f; y *= f
        if not ac: x *= nC[t]/nO[t]; y *= eC[t]/eO[t]
        tot.append(x+y)
    return pd.Series(np.array(tot)*1e6, index=idx[i0-1:])

v3 = M.load('base_daily_v3.csv.gz'); b = v3['navC']; out = {}
for cell, (W, band) in M.CELLS.items():
    nav = run_cap(v3, W, band); r = {}
    for k, (a, z) in M.SEGS.items():
        c1, m1 = M.stats(nav, a, z); c0, m0 = M.stats(b, a, z)
        r[k] = dict(d_cagr_pp=(c1-c0)*100, d_mdd_pp=(m1-m0)*100, d_calmar=c1/abs(m1)-c0/abs(m0))
    out[cell] = r
print(json.dumps(out, ensure_ascii=False, indent=1))
json.dump(out, open(HERE/'mon05_bound.json', 'w'), ensure_ascii=False, indent=1)
