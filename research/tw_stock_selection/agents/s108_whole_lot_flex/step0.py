#!/usr/bin/env python3
"""S108 第 0 步：用正式引擎重現基準（2015-07 起 100 萬：2019 起 48.86%、全期 34.46%、381 筆、20 條路徑中位數 46.42%、與 navs_official 逐日差 0）；
驗收引擎副本 simulate_s108 全預設＝原引擎（位移 0～3 淨值與交易逐筆相同）。用法：python3 -I -B step0.py → step0.json"""
import sys, json, time, resource, gc
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import s108lib as L
from s108lib import stlib, s10lib
t0 = time.time(); rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
P, U, RT = L.load()
print('載入', round(time.time() - t0), 's', rss(), 'MB', flush=True)
D0, DE = P.IDX[P.t0], P.IDX[-1]
D19 = P.IDX[P.IDX < pd.Timestamp('2019-01-01')][-1]
out = dict(panel=dict(T=int(P.T), N=int(P.N), start=str(D0.date()), end=str(DE.date())), target=L.TARGET, src_sha=L.SRC_SHA)
paths = {}; a1 = {}
cols = ['j', 'sig_t', 'ent_t', 'exit_t', 'cost', 'proceeds', 'why', 'shares']
for s in L.SHIFTS:
    S = L.signal(P, U, RT, s)
    nav, lg, st = L.sim_official(P, S, U)
    n2, l2, _ = L.simulate_s108(P, S, U, capital=1e6, **L.KW)
    n3, l3, _ = L.simulate_s108(P, S, U, capital=1e6, start_t=None, odd_from='hist', lot_mode=None, inject=None, track=True, **L.KW)
    a1[s] = bool(np.array_equal(nav.to_numpy(), n2.to_numpy(), equal_nan=True) and lg[cols].equals(l2[cols])
                 and np.array_equal(nav.to_numpy(), n3.to_numpy(), equal_nan=True) and lg[cols].equals(l3[cols]))
    if s == 0:
        ref = pd.read_csv('/home/user/-/xq_scripts/site/navs_official.csv.gz', index_col=0, parse_dates=True)['E0|W10_70']
        mine = nav.round(2); same = bool(mine.index.equals(ref.index))
        out['std'] = dict(since2019=stlib.cagr(nav, D19, DE), full=stlib.cagr(nav, D0, DE), maxdd=stlib.maxdd(nav, D0, DE),
                          n_closed=int((lg['why'] != 'open_end').sum()), nav_same_index=same, nav_max_abs_diff=float((mine - ref).abs().max()) if same else None,
                          avg_npos=float(st['avg_npos']), blk_lot=int(st['blk_lot']), blk_min=int(st['blk_min']))
    for cap in L.OFF_CAPS:
        nv = nav if cap == 1e6 else L.sim_official(P, S, U, cap)[0]
        paths[f'{int(cap/1e4)}萬|+{s}'] = stlib.cagr(nv, D19, DE)
    del S; gc.collect()
out['paths_since2019'] = paths; out['paths_median'] = float(np.median(list(paths.values())))
a = out['std']
out['acceptance'] = dict(since2019=abs(a['since2019'] - L.TARGET['since2019']) < 1e-9, full=abs(a['full'] - L.TARGET['full']) < 1e-9,
                         maxdd=abs(a['maxdd'] - L.TARGET['maxdd']) < 1e-9, n_closed=a['n_closed'] == 381, nav_diff0=a['nav_max_abs_diff'] == 0,
                         paths_median=abs(out['paths_median'] - L.TARGET['paths_median']) < 1e-9, A1_copy_identical_shift0_3=all(a1.values()))
out['acceptance']['pass'] = bool(all(out['acceptance'].values()))
out['meta'] = dict(runtime_s=round(time.time() - t0, 1), maxrss_mb=rss())
(HERE / 'step0.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps({k: out[k] for k in ('panel', 'std', 'paths_median', 'acceptance', 'meta')}, ensure_ascii=False))
assert out['acceptance']['pass'], '基準重現或驗收失敗'
