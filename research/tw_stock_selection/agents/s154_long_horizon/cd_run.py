#!/usr/bin/env python3
"""S154 C（資金容量）＋ D（零股成本）長期口徑（SPEC 第四、五節）。python3 -I -B cd_run.py → results_cd.json、navs_cd.csv.gz"""
import sys, json, time, resource, hashlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
import s154lib as X
HERE = X.HERE; AG = X.AG; T0 = time.time()
assert hashlib.sha256((HERE / 'SPEC.txt').read_bytes()).hexdigest() in (HERE / 'SPEC.sha256').read_text(), 'SPEC 被改過'
kH = float(json.loads((AG / 'o_cap2_impact_calib' / 'calib.json').read_text(encoding='utf-8'))['kappa_H'])
O5 = json.loads((AG / 'o_exec_capacity_tiers' / 'data' / 'model_spec.json').read_text(encoding='utf-8'))
P, U = X.load_v3(); SV = X.signals(P, U, 'B2'); IM = X.Impact(P, O5, kH)
ref = pd.read_csv(X.V3 / 'nav_2008_2026_v3.csv.gz', parse_dates=['date']).set_index('date')
E50 = pd.Series(P.E50, index=P.IDX).loc[P.IDX[P.t0]:]
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
D0, DE = P.IDX[P.t0], P.IDX[-1]; D13, D19, D21 = lastb('2013-01-01'), lastb('2019-01-01'), lastb('2021-01-01')
SEG = dict(full=(D0, DE), s0812=(D0, D13), s1318=(D13, D19), s1926=(D19, DE), s2126=(D21, DE))
EC = {k: X.cagr(E50, a, b) for k, (a, b) in SEG.items()}
ME = X.mret(E50)
YRS = lambda a, b: (b - a).days / 365.25
# ---- 驗收
a0 = X.run(P, U, SV, 0, 1e6, None, 'NONE', fix=False)[0].loc[D0:]
dev = float((a0 - ref['V_BRIDGE']).abs().max()); a1 = X.run(P, U, SV, 0, 1e6, IM, 'ZERO', fix=False)[0].loc[D0:]
RES = dict(SPEC_sha256=(HERE / 'SPEC.sha256').read_text().split()[0], kappa_H=kH, src_sha=X.SRC_SHA, e50=EC,
           period={k: [str(a.date()), str(b.date())] for k, (a, b) in SEG.items()},
           acceptance=dict(max_abs_dev_vs_v3_nav=dev, zero_mode_same=float((a1 - a0).abs().max()), cagr_full=X.cagr(a0), ok=bool(dev < 0.01)))
print('驗收', RES['acceptance'], flush=True); assert RES['acceptance']['ok'] and RES['acceptance']['zero_mode_same'] < 1e-6
NAVS = {}

def summ(nav, st, log=None, nmiss=0, z=None):
    nav = nav.loc[D0:]; r = X.mret(nav); x = (r - ME.reindex(r.index)).dropna()
    d = {('c_' + k): X.cagr(nav, a, b) for k, (a, b) in SEG.items()}
    d.update(mdd=X.maxdd(nav), end_value=float(nav.iloc[-1]), t_full=X.tst(x), t_19=X.tst(x[x.index > D19]), t_pre19=X.tst(x[x.index <= D19]),
             n_buy=int(st['n_buy']), blk_cap=int(st['blk_cap']), sell_partial_cap=int(st['sell_partial_cap']), blk_lot=int(st['blk_lot']), blk_min=int(st['blk_min']), blk_nocash=int(st['blk_nocash']), n_missing=int(nmiss))
    if log:
        a = np.array(log, float); dt = P.IDX[a[:, 0].astype(int)]
        def q(v):
            v = v[np.isfinite(v)]; return [float(np.percentile(v, p)) for p in (50, 75, 90, 95)] + [float(v.mean())] if len(v) else None
        for nm, w in (('all', np.ones(len(a), bool)), ('pre2015', np.asarray(dt < pd.Timestamp('2015-07-01'))), ('y2019on', np.asarray(dt > D19))):
            b = a[w & (a[:, 2] > 0)]; s_ = a[w & (a[:, 2] < 0)]
            d['imp_' + nm] = dict(n_buy=int(len(b)), buy_imp_p50_75_90_95_mean=q(b[:, 6]) if len(b) else None, sell_imp=q(s_[:, 6]) if len(s_) else None,
                                  buy_partV60=q(b[:, 4]) if len(b) else None, buy_partOA=q(b[:, 5]) if len(b) else None,
                                  share_buy_imp_gt_20bp=float(np.mean(b[:, 6] > 0.002)) if len(b) else None, share_buy_OA_gt100=float(np.nanmean(b[:, 5] > 1.0)) if len(b) else None)
    if z is not None:
        dz = (r - X.mret(z.loc[D0:]).reindex(r.index)).dropna(); d.update(pair_t_full=X.tst(dz), pair_mean_pp_month=float(dz.mean() * 100))
        for k in SEG: d['d_' + k] = (d['c_' + k] - X.cagr(z.loc[D0:], *SEG[k])) * 100
    return d

# ================= C 資金容量
TIERS = {'100萬': 1e6, '300萬': 3e6, '500萬': 5e6, '1000萬': 1e7}
C = {}
for tn, cap in TIERS.items():
    C[tn] = {}; Z = {}
    for mode in ('ZERO', 'LOW', 'MID', 'HIGH'):
        C[tn][mode] = {}
        for s in range(4):
            nav, lg, st = X.run(P, U, SV, s, cap, IM, mode, fix=True)
            if mode == 'ZERO': Z[s] = nav
            C[tn][mode][s] = summ(nav, st, list(IM.log), IM.n_missing, z=(Z[s] if mode != 'ZERO' else None))
            if s == 0: NAVS[f'C|{tn}|{mode}'] = nav.loc[D0:]
    for mode in ('LOW', 'MID', 'HIGH'):
        for s in range(4):
            d, z = C[tn][mode][s], C[tn]['ZERO'][s]
            for k in ('full', 's1926', 's0812', 's1318'):
                den = z['c_' + k] - EC[k]; d['retention_' + k] = float((d['c_' + k] - EC[k]) / den) if abs(den) > 1e-9 else None
            d['dt_full'] = d['t_full'] - z['t_full']; d['dt_19'] = d['t_19'] - z['t_19']
        c = C[tn][mode]
        C[tn][mode + '_verdict_full'] = dict(a_retention80=bool(c[0]['retention_full'] >= 0.80), b_dt_le_030=bool(c[0]['dt_full'] >= -0.30), c_all_paths_beat_0050=bool(all(c[s]['c_full'] > EC['full'] for s in range(4))),
                                             c_full_median4=float(np.median([c[s]['c_full'] for s in range(4)])), c_full_min4=float(min(c[s]['c_full'] for s in range(4))),
                                             retention_full_median4=float(np.median([c[s]['retention_full'] for s in range(4)])))
        v = C[tn][mode + '_verdict_full']; v['passed'] = bool(v['a_retention80'] and v['b_dt_le_030'] and v['c_all_paths_beat_0050'])
    # 補充：GROW（非 FIX，本金複利成長）只跑位移 0
    for mode in ('ZERO', 'HIGH'):
        nav, lg, st = X.run(P, U, SV, 0, cap, IM, mode, fix=False); C[tn]['GROW_' + mode] = summ(nav, st, list(IM.log), IM.n_missing)
    print(tn, round(time.time() - T0), 's', flush=True)
RES['C'] = C
# ================= D 零股成本（100 萬 FIX、零衝擊）
SCEN = dict(Z0=(0.0, 0.0), LOW=(0.001, 0.0), MID=(0.003, 0.0), HIGH=(0.006, 0.003), STRESS=(0.015, 0.0075))
Dd = {}
for reg in ('H', 'N'):
    Dd[reg] = {}; Z = {}
    for sc, (ob, os_) in SCEN.items():
        Dd[reg][sc] = {}
        for s in range(4):
            ol = []; nav, lg, st = X.run(P, U, SV, s, 1e6, IM, 'ZERO', fix=True, ob=ob, os_=os_, regime=reg, olog=ol)
            if sc == 'Z0': Z[s] = nav
            d = summ(nav, st, z=(Z[s] if sc != 'Z0' else None))
            a = np.array(ol, float).reshape(-1, 8); dt = P.IDX[a[:, 0].astype(int)]
            for nm, (da, db) in SEG.items():
                w = np.asarray((dt > da) & (dt <= db)); b = a[w & (a[:, 2] > 0)]; fv = b[:, 6] * b[:, 4]; y = YRS(da, db)
                d['odd_' + nm] = dict(n_buy_per_yr=float(len(b) / y), odd_share_buy=float((fv * b[:, 5]).sum() / fv.sum()) if fv.sum() > 0 else 0.0,
                                      buy_fix_per_yr_over_K=float(fv.sum() / y / 1e6), odd_cost_rate_per_yr=float((a[w][:, 7] * a[w][:, 4]).sum() / y / 1e6))
            Dd[reg][sc][s] = d
            if s == 0: NAVS[f'D|{reg}|{sc}'] = nav.loc[D0:]
    print('D', reg, round(time.time() - T0), 's', flush=True)
RES['D'] = Dd
RES['runtime_s'] = round(time.time() - T0, 1); RES['maxrss_mb'] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
json.dump(RES, open(HERE / 'results_cd.json', 'w'), ensure_ascii=False, indent=1)
pd.DataFrame(NAVS).round(2).to_csv(HERE / 'navs_cd.csv.gz')
p = lambda x: f'{x * 100:.2f}'
print('0050', {k: p(v) for k, v in EC.items()})
for tn in TIERS:
    for m in ('ZERO', 'LOW', 'MID', 'HIGH'):
        d = C[tn][m][0]; print(tn, m, 'full', p(d['c_full']), '0812', p(d['c_s0812']), '1318', p(d['c_s1318']), '1926', p(d['c_s1926']), 'mdd', p(d['mdd']), 't', round(d['t_full'], 2),
                               'ret', None if m == 'ZERO' else (round(d['retention_full'], 3), round(d['retention_s1926'], 3)), 'blk_cap', d['blk_cap'], '' if m == 'ZERO' else C[tn][m + '_verdict_full'])
for reg in Dd:
    for sc in SCEN:
        d = Dd[reg][sc][0]; print(reg, sc, 'full', p(d['c_full']), {k: round(d[k], 2) for k in d if k.startswith('d_')}, 'oddshare', round(d['odd_full']['odd_share_buy'], 3), round(d['odd_s1926']['odd_share_buy'], 3),
                                   'med4 d_full', None if sc == 'Z0' else round(float(np.median([Dd[reg][sc][s]['d_full'] for s in range(4)])), 2))
