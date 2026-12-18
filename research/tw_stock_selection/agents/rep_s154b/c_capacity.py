#!/usr/bin/env python3
"""REP-S154B C 節（資金容量）與 D 節（零股成本）。python3 -I -B c_capacity.py → out_cd.json"""
import json, time, resource
from pathlib import Path
import numpy as np, pandas as pd
import sys; sys.path.insert(0, str(Path(__file__).resolve().parent))
import englib as E
L = E.L; HERE = E.HERE; AG = HERE.parent
T0 = time.time()
P, SG = E.load()
V3 = AG / 's75_continuous_2008_2026/v3_2026-11-25_limit7'
ref = pd.read_csv(V3 / 'nav_2008_2026_v3.csv.gz', index_col=0, parse_dates=True)
kH = float(json.loads((AG / 'o_cap2_impact_calib/calib.json').read_text())['kappa_H'])
O5 = json.loads((AG / 'o_exec_capacity_tiers/data/model_spec.json').read_text())
IM = E.Impact(P, O5, kH)
out = dict(kappa_H=kH)
# ---- 驗收
n0, tr0, _ = E.simulate2(P, SG[0]); d0 = float((n0.round(2) - ref['V_BRIDGE']).abs().max())
IM.mode = 'ZERO'; n1, _, _ = E.simulate2(P, SG[0], imp_fn=IM); d1 = float((n1 - n0).abs().max())
out['accept'] = dict(max_abs_diff_vs_s75v3=d0, zero_hook_diff=d1, n_trades=int(len(tr0)), cagr=E.cagr(n0))
print('驗收', out['accept'], round(time.time() - T0), 's', flush=True)
assert d0 < 0.011 and d1 == 0.0
e50 = ref['0050']; ME = E.mret(e50)
ld = lambda y: ref.index[ref.index.year == y][-1]
SEG = {'full': (ref.index[0], ref.index[-1]), 's1': (ref.index[0], ld(2012)), 's2': (ld(2012), ld(2018)), 's3': (ld(2018), ref.index[-1]), 's2021': (ld(2020), ref.index[-1])}
E50C = {k: E.cagr(e50, a, b) for k, (a, b) in SEG.items()}; out['e50'] = E50C

def stats(nav):
    r = E.mret(nav); x = (r - ME.reindex(r.index)).dropna()
    d = {k: E.cagr(nav, a, b) for k, (a, b) in SEG.items()}
    d.update(mdd=float((nav / nav.cummax() - 1).min()), t_full=E.tstat(x), t19=E.tstat(x[x.index > ld(2018)]))
    return d

def implog(log):
    if not log: return None
    a = np.array(log, float); b = a[a[:, 2] > 0]; yr = P.IDX[b[:, 0].astype(int)]
    def q(m):
        v = b[m, 6]; po = b[m, 5]
        return dict(n=int(m.sum()), imp_med_bp=float(np.median(v) * 1e4), imp_p95_bp=float(np.percentile(v, 95) * 1e4), share_Q_gt_OA=float(np.nanmean(po[np.isfinite(po)] > 1.0)),
                    Q_med=float(np.median(b[m, 3]))) if m.sum() else None
    return dict(all=q(np.ones(len(b), bool)), pre2015H1=q(np.asarray(yr < '2015-07-01')), since2019=q(np.asarray(yr >= '2019-01-01')))

TIERS = {'100': 1e6, '300': 3e6, '500': 5e6, '1000': 1e7}
C = {}
for tn, K in TIERS.items():
    for mode in ('ZERO', 'LOW', 'MID', 'HIGH'):
        for s in range(4):
            IM.mode = mode; IM.log = []; IM.n_missing = 0
            nav, tr, st = E.simulate2(P, SG[s], capital=K, imp_fn=IM, fix_cap=K)
            d = stats(nav); d.update(n_buy=st['n_buy'], blk_cap=st['blk_cap'], n_missing=IM.n_missing)
            if s == 0: d['imp'] = implog(IM.log)
            C[f'{tn}|{mode}|{s}'] = d
    print(tn, {m: round(C[f'{tn}|{m}|0']['full'] * 100, 2) for m in ('ZERO', 'LOW', 'MID', 'HIGH')}, round(time.time() - T0), 's', flush=True)
for tn in TIERS:
    for mode in ('LOW', 'MID', 'HIGH'):
        for s in range(4):
            d = C[f'{tn}|{mode}|{s}']; z = C[f'{tn}|ZERO|{s}']
            d['ret_full'] = (d['full'] - E50C['full']) / (z['full'] - E50C['full']); d['ret19'] = (d['s3'] - E50C['s3']) / (z['s3'] - E50C['s3'])
            d['dt_full'] = d['t_full'] - z['t_full']; d['dt19'] = d['t19'] - z['t19']
out['C'] = C
# GROW 口徑（不乘 s_t）100 萬 HIGH：看 FIX 與否的差
IM.mode = 'HIGH'; IM.log = []; navg, _, _ = E.simulate2(P, SG[0], capital=1e6, imp_fn=IM); out['grow_100_HIGH'] = stats(navg); out['grow_100_HIGH']['imp'] = implog(IM.log)
# ---- D 零股
SC = {'Z0': (0, 0), 'LOW': (0.001, 0), 'MID': (0.003, 0), 'HIGH': (0.006, 0.003), 'STRESS': (0.015, 0.0075)}
D = {}
for reg, oa in (('H', False), ('N', True)):
    for sn, (ob, os_) in SC.items():
        for s in range(4):
            nav, tr, st = E.simulate2(P, SG[s], capital=1e6, fix_cap=1e6, odd_buy=ob, odd_sell=os_, odd_all=oa)
            d = stats(nav)
            y19 = [y for y in st['buy_val_y'] if y >= 2019]
            d.update(odd_share=st['odd_buy_val'] / st['buy_val_fix'], odd_share19=sum(st['odd_val_y'].get(y, 0) for y in y19) / sum(st['buy_val_y'][y] for y in y19), odd_cost=st['odd_cost'])
            D[f'{reg}|{sn}|{s}'] = d
    print(reg, {sn: [round((D[f'{reg}|{sn}|0'][k] - D[f'{reg}|Z0|0'][k]) * 100, 2) for k in ('full', 's1', 's2', 's3', 's2021')] for sn in SC}, round(D[f'{reg}|Z0|0']['full'] * 100, 2), flush=True)
out['D'] = D
out['runtime_s'] = round(time.time() - T0); out['maxrss_mb'] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
(HERE / 'out_cd.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(out['runtime_s'], 's', out['maxrss_mb'], 'MB')
