#!/usr/bin/env python3
"""O-CAP-2 主程式（SPEC 第五～七節）。先驗 SPEC 雜湊，再跑。輸出 results.json、navs.csv.gz。
用法：python3 -I -B run.py"""
import sys, json, hashlib, time, gc
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; AG = HERE.parent
sys.path.insert(0, str(HERE))
spec_sha = hashlib.sha256((HERE / 'SPEC.txt').read_bytes()).hexdigest()
assert spec_sha == (HERE / 'SPEC.sha256').read_text().split()[0], 'SPEC 被改過'
import cap2lib as K
L = K.L
from s37lib import s17lib, s10lib, s4lib, stlib, COSTS
T0 = time.time()
CAL = json.loads((HERE / 'calib.json').read_text(encoding='utf-8')); kH = float(CAL['kappa_H'])
O5 = json.loads((AG / 'o_exec_capacity_tiers' / 'data' / 'model_spec.json').read_text(encoding='utf-8'))
P = L.load(); assert P.exright_fix
INNOV, _ = s4lib.innov_panel(P); U = stlib.universe(P, 'twse') & ~INNOV; del INNOV
F = s17lib.rev_family(P, defs=['STD']); RT = dict(S=F['S']['STD'], av=F['av']); del F
s17lib.e50_fix_suspension(P); L.add_avg(P); gc.collect()
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
D0, DE, D19 = P.IDX[P.t0], P.IDX[-1], lastb('2019-01-01')
CELL = dict(sat_w=0.7, sizing='W10', lock=False)
SV = {s: s10lib.variant_S(s10lib.make_signal_s10(P, U, RT, shift=s), 'E0') for s in range(4)}
IM = K.Impact(P, O5, kH)
E50 = pd.Series(P.E50, index=P.IDX)
print('載入', round(time.time() - T0), 's kH', kH, flush=True)

def sim(shift, cap, mode, fix=True, add=False, mult=1.0):
    S2, kw = SV[shift]
    IM.mode = mode; IM.mult = mult; IM.log = []; IM.n_missing = 0
    nav, lg, st = K.simulate_c(P, S2, U, cost=COSTS['strict'], capital=cap, cap_pct=0.05, fill='open', imp_fn=(IM if mode != 'NONE' else None),
                               fix_cap=(cap if fix else None), add_mode=add, **CELL, **kw)
    return nav, lg, st, list(IM.log), IM.n_missing

def mret(nav):
    m = nav.groupby([nav.index.year, nav.index.month]).last(); idx = nav.groupby([nav.index.year, nav.index.month]).apply(lambda s: s.index[-1])
    r = pd.Series(m.to_numpy(), index=pd.DatetimeIndex(idx.to_numpy())).pct_change().dropna()
    return r
def tst(x):
    x = np.asarray(x, float); return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))) if len(x) > 2 and x.std() > 0 else float('nan')
ME = mret(E50[P.IDX[P.t0]:])
E50_19 = stlib.cagr(E50[P.IDX[P.t0]:], D19, DE); E50_full = stlib.cagr(E50[P.IDX[P.t0]:], D0, DE)

def summ(nav, st, log, nmiss, zero_nav=None):
    r = mret(nav); x = (r - ME.reindex(r.index)).dropna(); x19 = x[x.index > D19]
    d = dict(c19=stlib.cagr(nav, D19, DE), cfull=stlib.cagr(nav, D0, DE), mdd=stlib.maxdd(nav, D0, DE), t19=tst(x19), tfull=tst(x), n_m19=int(len(x19)), n_mfull=int(len(x)),
             n_buy=int(st['n_buy']), blk_cap=int(st['blk_cap']), sell_partial_cap=int(st['sell_partial_cap']), blk_limup=int(st['blk_limup']), blk_min=int(st['blk_min']),
             slip=float(st['slip']), buy_val=float(st['buy_val']), sell_val=float(st['sell_val']), n_missing=int(nmiss))
    if log:
        a = np.array(log, float); b = a[a[:, 2] > 0]; s_ = a[a[:, 2] < 0]
        def q(v): 
            v = v[np.isfinite(v)]
            return [float(np.percentile(v, p)) for p in (50, 75, 90, 95)] + [float(v.mean())] if len(v) else None
        d.update(buy_imp=q(b[:, 6]), sell_imp=q(s_[:, 6]), buy_partV60=q(b[:, 4]), buy_partOA=q(b[:, 5]), buy_Q=q(b[:, 3]),
                 share_buy_OA_gt10=float(np.nanmean(b[:, 5] > 0.10)), share_buy_OA_gt20=float(np.nanmean(b[:, 5] > 0.20)), share_buy_OA_gt100=float(np.nanmean(b[:, 5] > 1.0)),
                 share_buy_imp_gt_20bp=float(np.mean(b[:, 6] > 0.002)))
    if zero_nav is not None:
        dz = (r - mret(zero_nav).reindex(r.index)).dropna(); d.update(pair_t_full=tst(dz), pair_mean_pp_month=float(dz.mean() * 100), pair_t19=tst(dz[dz.index > D19]))
    return d

RES = dict(SPEC_sha256=spec_sha, kappa_H=kH, e50=dict(c19=E50_19, cfull=E50_full), period=dict(start=str(D0.date()), since2019_from=str(D19.date()), end=str(DE.date())))
# ---- 驗收：補丁關閉時與 simulate_x 逐日相同
S2, kw = SV[0]
ref = L.simulate_x(P, S2, U, cost=COSTS['strict'], capital=1e6, cap_pct=0.05, fill='open', **CELL, **kw)[0]
n0 = sim(0, 1e6, 'NONE', fix=False)[0]
dev = float(np.abs(n0 - ref).max()); c19 = stlib.cagr(ref, D19, DE)
ref2 = L.simulate_x(P, SV[2][0], U, cost=COSTS['strict'], capital=1e7, cap_pct=0.05, fill='open', **CELL, **SV[2][1])[0]
dev2 = float(np.abs(sim(2, 1e7, 'NONE', fix=False)[0] - ref2).max())
# imp＝0 的 ZERO 模式（掛鉤開、FIX 關）也必須相同
dev3 = float(np.abs(sim(0, 1e6, 'ZERO', fix=False)[0] - ref).max())
RES['acceptance'] = dict(max_abs_dev_std=dev, max_abs_dev_shift2_1000w=dev2, max_abs_dev_zero_mode=dev3, since2019=c19, ok=bool(dev < 1e-6 and dev2 < 1e-6 and dev3 < 1e-6 and round(c19 * 100, 2) == 48.99))
print('驗收', RES['acceptance'], flush=True)
assert RES['acceptance']['ok']

TIERS = {'100萬': 1e6, '300萬': 3e6, '500萬': 5e6, '1000萬': 1e7}
XT = {'2000萬': 2e7, '3000萬': 3e7, '5000萬': 5e7, '1億': 1e8}
NAVS = {}
def cell(name, cap, mode, shifts=(0, 1, 2, 3), fix=True, add=False, mult=1.0, zero=None):
    out = {}
    for s in shifts:
        nav, lg, st, log, nm = sim(s, cap, mode, fix=fix, add=add, mult=mult)
        out[s] = summ(nav, st, log, nm, zero_nav=(zero[s] if zero else None))
        NAVS[(name, s)] = nav
    return out
MAIN = {}
for tn, cap in {**TIERS, **XT}.items():
    z = {}
    MAIN[tn] = {}
    MAIN[tn]['ZERO'] = cell(f'{tn}|ZERO', cap, 'ZERO')
    z = {s: NAVS[(f'{tn}|ZERO', s)] for s in range(4)}
    for mode in ('LOW', 'MID', 'HIGH'):
        MAIN[tn][mode] = cell(f'{tn}|{mode}', cap, mode, zero=z)
    MAIN[tn]['HIGH_ADD'] = cell(f'{tn}|HIGH_ADD', cap, 'HIGH', add=True, zero=z)
    if tn in TIERS:
        for mode in ('ZERO', 'LOW', 'MID', 'HIGH'):
            MAIN[tn]['GROW_' + mode] = cell(f'{tn}|GROW_{mode}', cap, mode, shifts=(0,), fix=False)
        for m in (2, 3, 5, 8, 12, 20):
            MAIN[tn][f'HIGHx{m}'] = cell(f'{tn}|HIGHx{m}', cap, 'HIGH', shifts=(0,), mult=float(m), zero=z)
    print(tn, round(time.time() - T0), 's', flush=True)
# ---- 留存率與判定
for tn in MAIN:
    zc = {s: MAIN[tn]['ZERO'][s]['c19'] for s in MAIN[tn]['ZERO']}
    for k, c in MAIN[tn].items():
        for s, d in c.items():
            if k.startswith('GROW'):
                zz = MAIN[tn]['GROW_ZERO'][0]['c19']
            else:
                zz = zc[s]
            d['retention'] = (d['c19'] - E50_19) / (zz - E50_19)
            d['dt19_vs_zero'] = d['t19'] - (MAIN[tn]['GROW_ZERO'][0]['t19'] if k.startswith('GROW') else MAIN[tn]['ZERO'][s]['t19'])
    for mode in ('LOW', 'MID', 'HIGH', 'HIGH_ADD'):
        c = MAIN[tn][mode]
        a = c[0]['retention'] >= 0.80; b = c[0]['dt19_vs_zero'] >= -0.30; cc = all(c[s]['c19'] > E50_19 for s in c)
        MAIN[tn][mode + '_verdict'] = dict(a_retention80=bool(a), b_dt_le_030=bool(b), c_all_paths_beat_0050=bool(cc), passed=bool(a and b and cc),
                                           c19_median4=float(np.median([c[s]['c19'] for s in c])), c19_min4=float(min(c[s]['c19'] for s in c)),
                                           t19_median4=float(np.median([c[s]['t19'] for s in c])), retention_median4=float(np.median([c[s]['retention'] for s in c])))
    if tn in TIERS:
        be = None
        for m in (2, 3, 5, 8, 12, 20):
            if MAIN[tn][f'HIGHx{m}'][0]['retention'] < 0.5: be = m; break
        MAIN[tn]['breakeven_m'] = be
RES['MAIN'] = MAIN
RES['n_sims'] = len(NAVS) + 4
RES['runtime_s'] = round(time.time() - T0)
(HERE / 'results.json').write_text(json.dumps(RES, ensure_ascii=False, indent=1, default=float), encoding='utf-8')
pd.DataFrame({f'{k[0]}|s{k[1]}': v for k, v in NAVS.items() if k[1] == 0 and ('x' not in k[0].split('|')[1])}).round(2).to_csv(HERE / 'navs.csv.gz', compression='gzip')
print('done', RES['runtime_s'], 's sims', RES['n_sims'])
