#!/usr/bin/env python3
"""S-ROUND100 盲算主跑：對照組＋8 種湊法 × 2 個起跑日 × 20 條路徑（位移 0～3 × 本金 80／90／100／110／120 萬），閒錢門檻＝該路徑本金 2%。
沒有總監的執行決策列就拒跑。用法：python3 -I -B run.py --decision D-xxx --prereg-sha <登記檔完整 sha256> → my_numbers.json
登記核過後先逐條對 round_engine.RULES，再執行；只跑一次。"""
import argparse
import hashlib
import json
import re
import resource
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
TW = HERE.parents[2]


def allowed(text, decision, sha):
    """決策列要存在、寫明 S-ROUND100 與「執行」，並記有登記檔雜湊的前 12 碼。"""
    row = [x for x in text.splitlines() if re.match(rf'\| [\d-]+ \| {re.escape(decision)} \|', x)]
    return len(row) == 1 and all(k in row[0] for k in ('S-ROUND100', '執行', sha[:12]))


def summary(rows, ctl=None, ctl_rows=None):
    c, d, w = (np.array([r[k] for r in rows]) for k in ('cagr', 'maxdd', 'maxw'))
    out = dict(cagr_median=float(np.median(c)), cagr_worst=float(c.min()), maxdd_median=float(np.median(d)), maxdd_worst=float(d.min()),
               maxw_median=float(np.median(w)), maxw_worst=float(w.max()))
    if ctl:
        out['vs_control'] = {k: out[k] - ctl[k] for k in ctl if k != 'vs_control'}
        out['paired_cagr_median'] = float(np.median([a['cagr'] - b['cagr'] for a, b in zip(rows, ctl_rows)]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--decision', required=True)
    ap.add_argument('--prereg-sha', required=True)
    a = ap.parse_args()
    pre = TW / 'agents/s_round100/PREREG.txt'
    if not pre.exists() or hashlib.sha256(pre.read_bytes()).hexdigest() != a.prereg_sha:
        sys.exit('拒跑：登記檔不存在或雜湊不符')
    if not allowed((TW / 'governance/DECISIONS.md').read_text(), a.decision, a.prereg_sha):
        sys.exit('拒跑：查不到總監的執行決策列')
    if (HERE / 'my_numbers.json').exists():
        sys.exit('拒跑：結果檔已存在，只跑一次')
    sys.path[:0] = [str(HERE), str(TW / 'agents/r109_replicate_s108')]
    import pandas as pd
    import r109lib as L
    import round_engine as E
    t0 = time.time()
    P, U, RT = L.load()
    from s19lib import s10lib, stlib
    DE = P.IDX[-1]
    starts = {'2018-12-28': int(np.searchsorted(P.IDX.values, np.datetime64('2018-12-28'))), '2015-07-01': int(P.t0)}
    assert all(str(P.IDX[t].date()) == k for k, t in starts.items())
    SIG = {s: s10lib.make_signal_s10(P, U, RT, shift=s) for s in L.SHIFTS}
    out = dict(prereg_sha256=a.prereg_sha, decision=a.decision, rules={k: vars(r) for k, r in E.RULES.items()}, cells={})
    for nm, ts in starts.items():
        ctl = first = None
        for key, rule in {'CONTROL': None, **E.RULES}.items():
            rows = []
            for s in L.SHIFTS:
                for m in L.MULTS:
                    cap = 1e6 * m
                    n, lg, st = E.simulate_round(P, SIG[s], U, start_t=ts, capital=cap, sweep_min=cap * 0.02, rule=rule)
                    big = max(st['over'], key=lambda x: x[0]) if st['over'] else (None,) * 4
                    rows.append(dict(shift=s, mult=m, cagr=stlib.cagr(n, P.IDX[ts], DE), maxdd=stlib.maxdd(n, P.IDX[ts], DE), maxw=st['maxw'], maxw_date=st['maxw_date'],
                                     maxw_code=st['maxw_code'], final_nav=float(n.iloc[-1]), n_pos=int(len(lg)), **{k: st[k] for k in ('n_buy', 'n_up', 'n_down', 'n_same',
                                     'extra_val', 'buy_val', 'cut_cap', 'cut_cash', 'blk_lot', 'blk_min', 'blk_nocash')}, biggest_vs_target=big[0], biggest_price=big[3]))
            cell = summary(rows, ctl, first)
            ctl, first = ctl or cell, first or rows
            out['cells'][f'{key}|{nm}'] = dict(cell, paths=rows)
            print(key, nm, f'{time.time() - t0:.0f}s', flush=True)               # 不印成績
    out['meta'] = dict(end=str(DE.date()), runtime_s=round(time.time() - t0, 1), maxrss_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024))
    (HERE / 'my_numbers.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print('寫好 my_numbers.json')


if __name__ == '__main__':
    main()
