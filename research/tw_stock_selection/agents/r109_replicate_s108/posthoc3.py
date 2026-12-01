#!/usr/bin/env python3
"""R109 事後診斷 3：照 posthoc2 找到的 S108 讀法（W2 目標股數＝目標金額÷開盤價、不套一半門檻、拉回賣出也整張）重跑 W2 全部本金與 2015 起 20 條。
用法：python3 -I -B posthoc3.py → posthoc3.json"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r109lib as L
P, U, RT = L.load()
from s19lib import s10lib, stlib
DE = P.IDX[-1]; D0 = P.IDX[P.t0]; D19 = P.IDX[980]
SIG = {s: s10lib.make_signal_s10(P, U, RT, shift=s) for s in L.SHIFTS}
KW = dict(w2_denom='open', w2_minfrac=False, trim_lot=True)


def grid(base, lot, start_t=980, a=D19, **kw):
    c, dd, w = [], [], []
    for s in L.SHIFTS:
        for m in L.MULTS:
            n, lg, st = L.simulate_lot(P, SIG[s], U, lot=lot, start_t=start_t, capital=base * m, sweep_min=base * m * 0.02, **kw)
            c.append(stlib.cagr(n, a, DE)); dd.append(stlib.maxdd(n, a, DE)); w.append(st['maxw'])
    return dict(median=float(np.median(c)), maxdd_median=float(np.median(dd)), maxdd_worst=float(min(dd)), maxw_all=float(max(w)))


out = {}
for base, nm in ((1e6, '100萬'), (2e6, '200萬'), (3e6, '300萬'), (4e6, '400萬'), (5e6, '500萬')):
    out[f'2019|W2s108|{nm}'] = grid(base, 'W2', **KW)
    out[f'2019|W1trim|{nm}'] = grid(base, 'W1', trim_lot=True)
out['full|W2s108|100萬'] = grid(1e6, 'W2', start_t=None, a=D0, **KW)
out['full|W2s108|500萬'] = grid(5e6, 'W2', start_t=None, a=D0, **KW)
out['full|Z0all|500萬'] = grid(5e6, 'Z0all', start_t=None, a=D0)
(HERE / 'posthoc3.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
for k, v in out.items():
    print(k, round(v['median'] * 100, 3), round(v['maxdd_median'], 4), round(v['maxdd_worst'], 4), round(v['maxw_all'], 4))
