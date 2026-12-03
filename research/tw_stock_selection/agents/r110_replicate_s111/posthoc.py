#!/usr/bin/env python3
"""R110 事後（已看過 S111 results.json 之後寫）：找主路徑差異來源。2015 起跑正式引擎、三種拉回檢查日 × k=5,10 的 20 條路徑。→ posthoc.json"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import r110lib as L
P, U, RT = L.load()
from s19lib import s10lib, stlib, COSTS
DE = P.IDX[-1]; D19 = P.IDX[P.IDX < pd.Timestamp('2019-01-01')][-1]
SIG = {s: s10lib.make_signal_s10(P, U, RT, shift=s) for s in L.SHIFTS}
def run(S, cap):
    return s10lib.simulate_s10(P, S, U, sat_w=0.7, sizing='W10', lock=False, cost=COSTS['strict'], capital=cap)
base = {(s, c): stlib.cagr(run(SIG[s], c)[0], D19, DE) for s in L.SHIFTS for c in L.CAPS2015}
out = {}
for kb in (5, 10):
    TR = {s: L.trial_rows(P, U, RT, kb, shift=s) for s in L.SHIFTS}
    for rebal in ('both', 'trial', 'official'):
        d = {}; main = None
        for s in L.SHIFTS:
            A = L.augment(P, SIG[s], TR[s], rebal)
            for c in L.CAPS2015:
                n, lg, _ = run(A, c)
                d[f'{int(c/1e4)}萬|+{s}'] = stlib.cagr(n, D19, DE) - base[(s, c)]
                if s == 0 and c == 1e6:
                    main = dict(since2019=stlib.cagr(n, D19, DE), n_pos=int(len(lg)))
        v = np.array(list(d.values()))
        out[f'k{kb}|{rebal}'] = dict(B_median_diff_pp=float(np.median(v) * 100), n_win=int((v > 0).sum()), main=main, diffs_pp={k: x * 100 for k, x in d.items()})
        print(kb, rebal, round(np.median(v) * 100, 3), int((v > 0).sum()), main, flush=True)
(HERE / 'posthoc.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
