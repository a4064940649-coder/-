#!/usr/bin/env python3
"""R109 主跑：2018-12-28（列 980）全現金新起跑 → 2026-10-22；20 條路徑＝位移 0～3 × 本金 ×{0.8,0.9,1.0,1.1,1.2}；
閒錢門檻＝該路徑本金 × 2%。主格：Z0／W1／W2 × 100 萬／500 萬。另：W2 100 萬單檔最大權重（全路徑最大）、2015-07 起跑最大回撤；
敏感度：Z0all（全期可零股）、W2 不套一半門檻、拉回賣出也整張、門檻用基準本金、200／300 萬。
用法：python3 -I -B run.py → my_numbers.json"""
import sys, json, time, resource
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r109lib as L
t0 = time.time(); rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
P, U, RT = L.load()
from s19lib import s10lib, stlib
DE = P.IDX[-1]
D19 = P.IDX[P.IDX < pd.Timestamp('2019-01-01')][-1]
ST = int(np.searchsorted(P.IDX.values, D19.to_datetime64())); assert ST == 980 and str(D19.date()) == '2018-12-28'
SIG = {s: s10lib.make_signal_s10(P, U, RT, shift=s) for s in L.SHIFTS}
E50 = pd.Series(P.E50, index=P.IDX)
b50 = stlib.cagr(E50, D19, DE)


def grid(base, lot, sweep_base=False, **kw):
    rows = []
    for s in L.SHIFTS:
        for m in L.MULTS:
            cap = base * m
            n, lg, st = L.simulate_lot(P, SIG[s], U, lot=lot, start_t=ST, capital=cap, sweep_min=(base if sweep_base else cap) * 0.02, **kw)
            rows.append(dict(shift=s, mult=m, cagr=stlib.cagr(n, D19, DE), maxdd=stlib.maxdd(n, D19, DE), n_pos=int(len(lg)),
                             n_buy=st['n_buy'], blk_lot=st['blk_lot'], blk_min=st['blk_min'], blk_nocash=st['blk_nocash'], odd_buys=st['odd_buys'],
                             w2_up=st['w2_up'], w2_down=st['w2_down'], maxw=st['maxw'], maxw_date=st['maxw_date'], maxw_code=st['maxw_code']))
    c = np.array([r['cagr'] for r in rows])
    main = [r for r in rows if r['shift'] == 0 and r['mult'] == 1.0][0]
    im = int(np.argmax([r['maxw'] for r in rows]))
    return dict(median=float(np.median(c)), min=float(c.min()), max=float(c.max()), main_path=main['cagr'], main_maxdd=main['maxdd'],
                median_maxdd=float(np.median([r['maxdd'] for r in rows])), n_beat_0050=int((c > b50).sum()),
                maxw_all=rows[im]['maxw'], maxw_where=dict(shift=rows[im]['shift'], mult=rows[im]['mult'], date=rows[im]['maxw_date'], code=rows[im]['maxw_code']),
                median_maxw=float(np.median([r['maxw'] for r in rows])), main_n_buy=main['n_buy'], main_blk_lot=main['blk_lot'],
                sum_blk_lot=int(sum(r['blk_lot'] for r in rows)), sum_n_buy=int(sum(r['n_buy'] for r in rows)), paths=rows)


out = dict(e50_since2019=b50, cells={}, sens={})
for base, nm in ((1e6, '100萬'), (5e6, '500萬')):
    for lot in ('Z0', 'W1', 'W2'):
        out['cells'][f'{lot}|{nm}'] = grid(base, lot)
        print(lot, nm, round(out['cells'][f'{lot}|{nm}']['median'] * 100, 3), f'{time.time()-t0:.0f}s', rss(), 'MB', flush=True)
for base, nm in ((1e6, '100萬'), (5e6, '500萬')):
    z = out['cells'][f'Z0|{nm}']['median']
    for lot in ('W1', 'W2'):
        out['cells'][f'{lot}|{nm}']['diff_vs_Z0_pp'] = (out['cells'][f'{lot}|{nm}']['median'] - z) * 100
# 敏感度
for base, nm in ((1e6, '100萬'), (5e6, '500萬')):
    out['sens'][f'Z0all|{nm}'] = grid(base, 'Z0all')
    out['sens'][f'W2_no_minfrac|{nm}'] = grid(base, 'W2', w2_minfrac=False)
    out['sens'][f'W1_trimlot|{nm}'] = grid(base, 'W1', trim_lot=True)
    out['sens'][f'W2_trimlot|{nm}'] = grid(base, 'W2', trim_lot=True)
    print('sens', nm, f'{time.time()-t0:.0f}s', flush=True)
for base, nm in ((2e6, '200萬'), (3e6, '300萬'), (4e6, '400萬')):
    for lot in ('Z0', 'W1', 'W2'):
        out['sens'][f'{lot}|{nm}'] = grid(base, lot)
out['sens']['W2_sweep_base|100萬'] = grid(1e6, 'W2', sweep_base=True)
out['sens']['W1_sweep_base|100萬'] = grid(1e6, 'W1', sweep_base=True)
out['sens']['Z0_sweep_base|100萬'] = grid(1e6, 'Z0', sweep_base=True)
for k, v in out['sens'].items():
    for lot in ('Z0', 'W1', 'W2'):
        pass
# 2015-07 起跑（位移 0、100 萬、門檻 2 萬）最大回撤
D0 = P.IDX[P.t0]
out['from2015'] = {}
for lot in ('Z0', 'W1', 'W2'):
    n, lg, st = L.simulate_lot(P, SIG[0], U, lot=lot, capital=1e6, sweep_min=20000.0)
    out['from2015'][lot] = dict(maxdd=stlib.maxdd(n, D0, DE), full=stlib.cagr(n, D0, DE), since2019=stlib.cagr(n, D19, DE), maxw=st['maxw'],
                                maxw_date=st['maxw_date'], maxw_code=st['maxw_code'], n_closed=int((lg['why'] != 'open_end').sum()))
out['meta'] = dict(start=str(D19.date()), start_row=ST, end=str(DE.date()), runtime_s=round(time.time() - t0, 1), maxrss_mb=rss())
(HERE / 'my_numbers.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
summ = {k: (round(v['median'] * 100, 3), round(v['maxw_all'], 4)) for k, v in {**out['cells'], **out['sens']}.items()}
print(json.dumps(summ, ensure_ascii=False)); print(json.dumps(out['from2015'], ensure_ascii=False))
