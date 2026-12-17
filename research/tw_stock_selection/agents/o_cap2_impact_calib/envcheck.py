#!/usr/bin/env python3
"""環境檢查（SPEC 之前；只重現 S37 已發表的驗收數字 48.99%，不算任何新結果）。python3 -I -B envcheck.py"""
import sys, time
from pathlib import Path
import numpy as np, pandas as pd
AG = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AG / 's37_execution'))
import s37lib as L
from s37lib import s17lib, s10lib, s4lib, stlib, cslib, COSTS
t=time.time()
P = L.load()
print('load', round(time.time()-t), 's', 'T', P.T, P.IDX[P.t0], P.IDX[-1], flush=True)
print([a for a in dir(P) if not a.startswith('_')])
INNOV, _ = s4lib.innov_panel(P)
U = stlib.universe(P, 'twse') & ~INNOV
F = s17lib.rev_family(P, defs=['STD']); RT = dict(S=F['S']['STD'], av=F['av'])
s17lib.e50_fix_suspension(P); L.add_avg(P)
SIG = s10lib.make_signal_s10(P, U, RT, shift=0); S2, kw = s10lib.variant_S(SIG, 'E0')
nav, lg, st = L.simulate_x(P, S2, U, cost=COSTS['strict'], capital=1e6, cap_pct=0.05, fill='open', sat_w=0.7, sizing='W10', lock=False, **kw)
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
D0, DE, D19 = P.IDX[P.t0], P.IDX[-1], lastb('2019-01-01')
print('since2019', stlib.cagr(nav, D19, DE), 'full', stlib.cagr(nav, D0, DE), COSTS['strict'], type(nav), kw.keys())
print(round(time.time()-t),'s')
