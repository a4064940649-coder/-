#!/usr/bin/env python3
"""R109 第 0 步：重現正式 100 萬基準（2015-07 起），並驗收自寫引擎 simulate_lot(lot='Z0') 與 s10lib.simulate_s10 在 20 條路徑逐日逐筆相同。
用法：python3 -I -B step0.py → step0.json"""
import sys, json, time, resource
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r109lib as L
t0 = time.time(); rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
P, U, RT = L.load()
from s19lib import s10lib, stlib, COSTS
D0, DE = P.IDX[P.t0], P.IDX[-1]
D19 = P.IDX[P.IDX < pd.Timestamp('2019-01-01')][-1]
CAPS = (6e5, 8e5, 1e6, 1.5e6, 2e6)
out = {}; paths = {}; ident = []
for s in L.SHIFTS:
    S = s10lib.make_signal_s10(P, U, RT, shift=s)
    for cap in CAPS:
        n1, l1, _ = s10lib.simulate_s10(P, S, U, sat_w=0.7, sizing='W10', lock=False, cost=COSTS['strict'], capital=cap)
        n2, l2, _ = L.simulate_lot(P, S, U, lot='Z0', capital=cap, sweep_min=20000.0)
        cols = ['j', 'sig_t', 'ent_t', 'exit_t', 'cost', 'proceeds', 'why', 'shares']
        ident.append(bool(np.array_equal(n1.to_numpy(), n2.to_numpy(), equal_nan=True) and l1[cols].equals(l2[cols])))
        paths[f'{int(cap/1e4)}萬|+{s}'] = stlib.cagr(n1, D19, DE)
        if s == 0 and cap == 1e6:
            ref = pd.read_csv('/home/user/-/xq_scripts/site/navs_official.csv.gz', index_col=0, parse_dates=True)['E0|W10_70']
            mine = n1.round(2); cl = l1[l1['why'] != 'open_end']
            out['std'] = dict(since2019=stlib.cagr(n1, D19, DE), full=stlib.cagr(n1, D0, DE), maxdd=stlib.maxdd(n1, D0, DE),
                              n_closed=int(len(cl)), n_all=int(len(l1)), nav_same_index=bool(mine.index.equals(ref.index)),
                              nav_max_abs_diff=float((mine - ref).abs().max()))
    print('shift', s, f'{time.time()-t0:.0f}s', rss(), 'MB', flush=True)
out['paths_since2019'] = paths; out['paths_median'] = float(np.median(list(paths.values())))
out['engine_copy_identical_20paths'] = bool(all(ident))
a = out['std']
out['acceptance'] = dict(since2019=abs(a['since2019'] - L.TARGET['since2019']) < 1e-9, full=abs(a['full'] - L.TARGET['full']) < 1e-9,
                         n_closed=a['n_closed'] == 381, nav_diff0=a['nav_same_index'] and a['nav_max_abs_diff'] == 0,
                         paths_median=abs(out['paths_median'] - L.TARGET['paths_median']) < 1e-9, copy=out['engine_copy_identical_20paths'])
out['acceptance']['pass'] = bool(all(out['acceptance'].values()))
out['meta'] = dict(D19=str(D19.date()), D19_row=int(np.searchsorted(P.IDX.values, D19.to_datetime64())), runtime_s=round(time.time() - t0, 1), maxrss_mb=rss())
(HERE / 'step0.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print(json.dumps({k: v for k, v in out.items() if k != 'paths_since2019'}, ensure_ascii=False, default=str))
