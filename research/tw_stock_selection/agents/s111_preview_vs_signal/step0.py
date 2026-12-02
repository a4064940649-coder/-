#!/usr/bin/env python3
"""S111 第 0 步：重現正式基準（34.46%／48.86%／381 筆／20 路徑中位數 46.42%／與 navs_official 逐日差 0），
並驗收試算列函式：preview_row(m, 正式訊號列) 必須逐月等於正式名單。用法：python3 -I -B step0.py → step0.json"""
import sys, json, time, resource, gc
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import s111lib as L
from s111lib import stlib
t0 = time.time()
P, U, RT = L.load()
D0, DE = P.IDX[P.t0], P.IDX[-1]
D19 = P.IDX[P.IDX < pd.Timestamp('2019-01-01')][-1]
out = dict(panel=dict(T=int(P.T), N=int(P.N), start=str(D0.date()), end=str(DE.date())), target=L.TARGET)
paths = {}
for s in L.SHIFTS:
    S = L.signal(P, U, RT, s)
    # 試算列函式驗收：在正式訊號列、用正式月份 → 名單與前 20 名都要相同
    bad = 0
    for x in S['info']:
        tgt, o_ma, _ = L.preview_row(P, U, RT, pd.Period(x['month'], 'M'), x['k'])
        ref_t = sorted(np.flatnonzero(S['sig'][x['k']]).tolist())
        ref_x = sorted(np.flatnonzero(~S['X'][x['k']]).tolist())
        bad += int(sorted(tgt) != ref_t) + int(sorted(o_ma[:20].tolist()) != ref_x)
    out[f'preview_fn_mismatch_shift{s}'] = bad
    if s == 0:
        nav, lg, st = L.sim(P, S, U)
        ref = pd.read_csv(L.NAVREF, index_col=0, parse_dates=True)['E0|W10_70']
        mine = nav.round(2); same = bool(mine.index.equals(ref.index))
        cl = lg[lg['why'] != 'open_end']
        out['std'] = dict(since2019=stlib.cagr(nav, D19, DE), full=stlib.cagr(nav, D0, DE), maxdd=stlib.maxdd(nav, D0, DE), n_closed=int(len(cl)), n_all=int(len(lg)),
                          nav_same_index=same, nav_max_abs_diff=float((mine - ref).abs().max()) if same else None, n_signal_months=len(S['info']))
        del nav, lg, st
    for cap in L.CAPS:
        paths[f'{int(cap/1e4)}萬|+{s}'] = stlib.cagr(L.sim(P, S, U, cap=cap)[0], D19, DE)
    del S; gc.collect()
out['paths_since2019'] = paths; out['paths_median'] = float(np.median(list(paths.values())))
a = out['std']; T_ = L.TARGET
out['acceptance'] = dict(since2019=abs(a['since2019'] - T_['since2019']) < 1e-9, full=abs(a['full'] - T_['full']) < 1e-9, maxdd=abs(a['maxdd'] - T_['maxdd']) < 1e-9,
                         n_closed=a['n_closed'] == 381, nav_diff0=a['nav_max_abs_diff'] == 0, paths_median=abs(out['paths_median'] - T_['paths_median']) < 1e-9,
                         preview_fn=all(out[f'preview_fn_mismatch_shift{s}'] == 0 for s in L.SHIFTS))
out['acceptance']['pass'] = bool(all(out['acceptance'].values()))
out['meta'] = dict(runtime_s=round(time.time() - t0, 1), maxrss_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024))
(HERE / 'step0.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print(json.dumps({k: v for k, v in out.items() if k != 'paths_since2019'}, ensure_ascii=False, default=str))
assert out['acceptance']['pass'], '基準重現或驗收失敗'
