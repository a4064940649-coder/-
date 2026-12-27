#!/usr/bin/env python3
"""第 0 步：確認 R109 引擎在這台機器仍重現基準（100 萬、位移 0、2015-07 起），以及 rule=None 的盲算引擎與它逐筆相同。
只跑對照組，不跑任何湊法。用法：python3 -I -B step0.py → step0.json"""
import json
import resource
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / 'r109_replicate_s108')]
import r109lib as L
import round_engine as E

t0 = time.time()
P, U, RT = L.load()
from s19lib import COSTS, s10lib, stlib

D0, DE = P.IDX[P.t0], P.IDX[-1]
D19 = P.IDX[P.IDX < pd.Timestamp('2019-01-01')][-1]
ST = int(np.searchsorted(P.IDX.values, D19.to_datetime64()))
S = s10lib.make_signal_s10(P, U, RT, shift=0)
n1, l1, _ = s10lib.simulate_s10(P, S, U, sat_w=0.7, sizing='W10', lock=False, cost=COSTS['strict'], capital=1e6)
n2, l2, _ = E.simulate_round(P, S, U, lot='Z0', capital=1e6)
cols = ['j', 'sig_t', 'ent_t', 'exit_t', 'cost', 'proceeds', 'why', 'shares']
same = lambda a, b, x, y: bool(np.array_equal(a.to_numpy(), b.to_numpy(), equal_nan=True) and x[cols].equals(y[cols]))
ref = pd.read_csv('/home/user/-/xq_scripts/site/navs_official.csv.gz', index_col=0, parse_dates=True)['E0|W10_70']
out = dict(since2019=stlib.cagr(n1, D19, DE), full=stlib.cagr(n1, D0, DE), maxdd=stlib.maxdd(n1, D0, DE), n_closed=int((l1['why'] != 'open_end').sum()),
           nav_vs_site_max_abs=float((n1.round(2) - ref).abs().max()), copy_same_as_official=same(n1, n2, l1, l2))
a = L.simulate_lot(P, S, U, lot='Z0all', start_t=ST, capital=1e6, sweep_min=2e4)
b = E.simulate_round(P, S, U, start_t=ST, capital=1e6, sweep_min=2e4)
out['control_same_as_r109_Z0all'] = same(a[0], b[0], a[1], b[1])
r109 = json.loads((HERE.parents[1] / 'r109_replicate_s108/my_numbers.json').read_text())['sens']['Z0all|100萬']['paths']
old = [r for r in r109 if r['shift'] == 0 and r['mult'] == 1.0][0]
out['control_diff_vs_r109_file'] = [stlib.cagr(b[0], D19, DE) - old['cagr'], stlib.maxdd(b[0], D19, DE) - old['maxdd']]
out['pass'] = bool(abs(out['since2019'] - L.TARGET['since2019']) < 1e-9 and abs(out['full'] - L.TARGET['full']) < 1e-9 and round(out['maxdd'], 4) == -0.3161
                   and out['n_closed'] == 381 and out['nav_vs_site_max_abs'] == 0 and out['copy_same_as_official'] and out['control_same_as_r109_Z0all']
                   and max(map(abs, out['control_diff_vs_r109_file'])) < 1e-12)
out['meta'] = dict(start_row=ST, end=str(DE.date()), runtime_s=round(time.time() - t0, 1), maxrss_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024))
(HERE / 'step0.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps(out, ensure_ascii=False))
