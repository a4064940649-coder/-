#!/usr/bin/env python3
"""R109 事後診斷 2：W2 100 萬主路徑（位移 0、本金×1.0）在各種讀法下的 2019 起年化與 2015 起年化，對照 S108 主路徑。用法：python3 -I -B posthoc2.py → posthoc2.json"""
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
out = {}
for den in ('px', 'open'):
    for mf in (True, False):
        for tl in (False, True):
            k = f'denom={den}|minfrac={mf}|trimlot={tl}'
            n, lg, st = L.simulate_lot(P, SIG[0], U, lot='W2', start_t=980, capital=1e6, sweep_min=2e4, w2_denom=den, w2_minfrac=mf, trim_lot=tl)
            m, lg2, st2 = L.simulate_lot(P, SIG[0], U, lot='W2', capital=1e6, sweep_min=2e4, w2_denom=den, w2_minfrac=mf, trim_lot=tl)
            c = []
            for s in L.SHIFTS:
                for mu in L.MULTS:
                    x, _, _ = L.simulate_lot(P, SIG[s], U, lot='W2', start_t=980, capital=1e6 * mu, sweep_min=2e4 * mu, w2_denom=den, w2_minfrac=mf, trim_lot=tl)
                    c.append(stlib.cagr(x, D19, DE))
            out[k] = dict(main2019=stlib.cagr(n, D19, DE), n_buy=st['n_buy'], up=st['w2_up'], down=st['w2_down'], main_full=stlib.cagr(m, D0, DE),
                          main_full_dd=stlib.maxdd(m, D0, DE), median2019=float(np.median(c)))
            print(k, {a: round(b, 5) if isinstance(b, float) else b for a, b in out[k].items()}, flush=True)
(HERE / 'posthoc2.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
