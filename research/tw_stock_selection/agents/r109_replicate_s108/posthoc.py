#!/usr/bin/env python3
"""R109 事後診斷（在 my_numbers.json 寫好、打開 S108 結果之後才寫）：
(1) W2 讀法差異：目標股數的分母（含滑價手續費的成交價 vs 開盤價）× 是否套「不足目標一半不買」，100／200／300／400／500 萬；
(2) 2015-07 起跑 20 條路徑（Z0all／W1／W2，100 萬，門檻＝本金×2%）的年化中位數與最大回撤中位數／最差。
用法：python3 -I -B posthoc.py → posthoc.json"""
import sys, json, time
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r109lib as L
t0 = time.time()
P, U, RT = L.load()
from s19lib import s10lib, stlib
DE = P.IDX[-1]; D0 = P.IDX[P.t0]
D19 = P.IDX[P.IDX < pd.Timestamp('2019-01-01')][-1]; ST = 980
SIG = {s: s10lib.make_signal_s10(P, U, RT, shift=s) for s in L.SHIFTS}


def grid(base, lot, start_t=ST, a=D19, **kw):
    c, dd, w = [], [], []
    for s in L.SHIFTS:
        for m in L.MULTS:
            n, lg, st = L.simulate_lot(P, SIG[s], U, lot=lot, start_t=start_t, capital=base * m, sweep_min=base * m * 0.02, **kw)
            c.append(stlib.cagr(n, a, DE)); dd.append(stlib.maxdd(n, a, DE)); w.append(st['maxw'])
    return dict(median=float(np.median(c)), maxdd_median=float(np.median(dd)), maxdd_worst=float(min(dd)), maxw_all=float(max(w)))


out = dict(w2_variants={}, from2015_20paths={})
for base, nm in ((1e6, '100萬'), (2e6, '200萬'), (3e6, '300萬'), (4e6, '400萬'), (5e6, '500萬')):
    for den in ('px', 'open'):
        for mf in (True, False):
            out['w2_variants'][f'W2|{nm}|denom={den}|minfrac={mf}'] = grid(base, 'W2', w2_denom=den, w2_minfrac=mf)
    print(nm, f'{time.time()-t0:.0f}s', flush=True)
for lot in ('Z0all', 'Z0', 'W1', 'W2'):
    out['from2015_20paths'][f'{lot}|100萬'] = grid(1e6, lot, start_t=None, a=D0)
out['from2015_20paths']['W2open|100萬'] = grid(1e6, 'W2', start_t=None, a=D0, w2_denom='open')
(HERE / 'posthoc.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
for k, v in {**out['w2_variants'], **out['from2015_20paths']}.items():
    print(k, round(v['median'] * 100, 3), round(v['maxdd_median'], 4), round(v['maxdd_worst'], 4), round(v['maxw_all'], 4))
