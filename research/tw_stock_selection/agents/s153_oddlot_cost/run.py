#!/usr/bin/env python3
"""S153 主程式（SPEC 第二～六節）。先驗 SPEC 雜湊與驗收，再一次跑完。輸出 results.json、navs.csv.gz。用法：python3 -I -B run.py"""
import sys, json, hashlib, time, gc
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; AG = HERE.parent
sys.path.insert(0, str(HERE))
spec_sha = hashlib.sha256((HERE / 'SPEC.txt').read_bytes()).hexdigest()
assert spec_sha == (HERE / 'SPEC.sha256').read_text().split()[0], 'SPEC 被改過'
import s153lib as S
K, L = S.K, S.L
from s37lib import s17lib, s10lib, s4lib, stlib, cslib, COSTS
T0 = time.time()
CAL = json.loads((AG / 'o_cap2_impact_calib' / 'calib.json').read_text(encoding='utf-8')); kH = float(CAL['kappa_H'])
O5 = json.loads((AG / 'o_exec_capacity_tiers' / 'data' / 'model_spec.json').read_text(encoding='utf-8'))
P = L.load(); assert P.exright_fix
INNOV, _ = s4lib.innov_panel(P); U = stlib.universe(P, 'twse') & ~INNOV; del INNOV
F = s17lib.rev_family(P, defs=['STD']); RT = dict(S=F['S']['STD'], av=F['av']); del F
s17lib.e50_fix_suspension(P); L.add_avg(P); gc.collect()
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
D0, DE, D19, D21 = P.IDX[P.t0], P.IDX[-1], lastb('2019-01-01'), lastb('2021-01-01')
CELL = dict(sat_w=0.7, sizing='W10', lock=False)
SV = {s: s10lib.variant_S(s10lib.make_signal_s10(P, U, RT, shift=s), 'E0') for s in range(4)}
IM = K.Impact(P, O5, kH)
E50 = pd.Series(P.E50, index=P.IDX)[P.IDX[P.t0]:]
ODD_H = cslib.ODD_DATE; ODD_N = pd.Timestamp('2000-01-01')
YRS = lambda a, b: (b - a).days / 365.25
print('載入', round(time.time() - T0), 's ODD_DATE', ODD_H, flush=True)

def sim(shift, cap, ob, os_, regime='H', mode='ZERO', fix=True, odd_fix=True):
    S2, kw = SV[shift]
    IM.mode = mode; IM.mult = 1.0; IM.log = []; IM.n_missing = 0
    cslib.ODD_DATE = ODD_N if regime == 'N' else ODD_H
    ol = []
    try:
        nav, lg, st = S.simulate_o(P, S2, U, cost=COSTS['strict'], capital=cap, cap_pct=0.05, fill='open', imp_fn=IM, fix_cap=(cap if fix else None),
                                   odd_buy=ob, odd_sell=os_, odd_fix=odd_fix, olog=ol, **CELL, **kw)
    finally:
        cslib.ODD_DATE = ODD_H
    return nav, st, ol

def mret(nav):
    g = nav.groupby([nav.index.year, nav.index.month])
    return pd.Series(g.last().to_numpy(), index=pd.DatetimeIndex(g.apply(lambda s: s.index[-1]).to_numpy())).pct_change().dropna()
def tst(x):
    x = np.asarray(x, float); return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))) if len(x) > 2 and x.std() > 0 else float('nan')
E = dict(c19=stlib.cagr(E50, D19, DE), c21=stlib.cagr(E50, D21, DE), cfull=stlib.cagr(E50, D0, DE))

def summ(nav, st, ol, cap, znav=None):
    d = dict(c19=stlib.cagr(nav, D19, DE), c21=stlib.cagr(nav, D21, DE), cfull=stlib.cagr(nav, D0, DE), mdd=stlib.maxdd(nav, D0, DE),
             n_buy=int(st['n_buy']), blk_lot=int(st['blk_lot']), blk_min=int(st['blk_min']), blk_nocash=int(st['blk_nocash']))
    a = np.array(ol, float).reshape(-1, 8)
    dt = P.IDX[a[:, 0].astype(int)] if len(a) else pd.DatetimeIndex([])
    for nm, dd in (('19', D19), ('21', D21), ('full', D0)):
        w = np.asarray(dt > dd) if len(a) else np.zeros(0, bool); y = YRS(dd, DE); b = a[w & (a[:, 2] > 0)] if len(a) else a; s_ = a[w & (a[:, 2] < 0)] if len(a) else a
        fixv = lambda z: z[:, 6] * z[:, 4]                                       # FIX 口徑成交金額
        d['odd' + nm] = dict(buy_fix_per_yr_over_K=float(fixv(b).sum() / y / cap) if len(b) else 0.0,
                             odd_share_buy=float((fixv(b) * b[:, 5]).sum() / fixv(b).sum()) if len(b) and fixv(b).sum() > 0 else 0.0,
                             odd_buy_fix_per_yr_over_K=float((fixv(b) * b[:, 5]).sum() / y / cap) if len(b) else 0.0,
                             odd_sell_fix_per_yr_over_K=float((fixv(s_) * s_[:, 5]).sum() / y / cap) if len(s_) else 0.0,
                             n_buy_per_yr=float(len(b) / y), n_odd_buy_per_yr=float((b[:, 5] > 0).sum() / y) if len(b) else 0.0,
                             n_pure_odd_buy_per_yr=float((b[:, 5] >= 1 - 1e-12).sum() / y) if len(b) else 0.0,
                             n_whole_only_buy_per_yr=float(((b[:, 5] == 0)).sum() / y) if len(b) else 0.0,
                             odd_cost_rate_per_yr=float(((a[w][:, 7] * a[w][:, 4]).sum()) / y / cap) if len(a) else 0.0,
                             median_fix_buy_amt=float(np.median(fixv(b))) if len(b) else None, median_fix_odd_amt=float(np.median(fixv(b) * b[:, 5])) if len(b) else None)
    if znav is not None:
        r = mret(nav); dz = (r - mret(znav).reindex(r.index)).dropna()
        d.update(pair_t19=tst(dz[dz.index > D19]), pair_mean_pp_month19=float(dz[dz.index > D19].mean() * 100))
    return d

RES = dict(SPEC_sha256=spec_sha, e50=E, period=dict(start=str(D0.date()), d19=str(D19.date()), d21=str(D21.date()), end=str(DE.date())), odd_date=str(ODD_H))
# ---------------- 驗收
def simc(shift, cap, fix=True):
    S2, kw = SV[shift]; IM.mode = 'ZERO'; IM.log = []
    return K.simulate_c(P, S2, U, cost=COSTS['strict'], capital=cap, cap_pct=0.05, fill='open', imp_fn=IM, fix_cap=(cap if fix else None), **CELL, **kw)[0]
a1 = float(np.abs(sim(0, 1e6, 0, 0)[0] - simc(0, 1e6)).max()); a2 = float(np.abs(sim(2, 1e6, 0, 0)[0] - simc(2, 1e6)).max())
n3 = sim(0, 1e6, 0, 0, fix=False)[0]; c3 = stlib.cagr(n3, D19, DE)
refx = L.simulate_x(P, SV[0][0], U, cost=COSTS['strict'], capital=1e6, cap_pct=0.05, fill='open', **CELL, **SV[0][1])[0]
a3 = float(np.abs(n3 - refx).max())
refo = L.simulate_x(P, SV[0][0], U, cost=COSTS['oddlot'], capital=1e6, cap_pct=0.05, fill='open', **CELL, **SV[0][1])[0]
n4 = sim(0, 1e6, 0.003, 0.003, fix=False, odd_fix=False)[0]
c4a, c4b = stlib.cagr(n4, D19, DE), stlib.cagr(refo, D19, DE)
RES['acceptance'] = dict(dev_vs_simulate_c_shift0=a1, dev_vs_simulate_c_shift2=a2, dev_vs_simulate_x_nonfix=a3, since2019_nonfix=c3,
                         sanity_oddlot_mine=c4a, sanity_oddlot_s2cost=c4b, sanity_diff_pp=(c4a - c4b) * 100,
                         ok=bool(a1 < 1e-6 and a2 < 1e-6 and a3 < 1e-6 and round(c3 * 100, 2) == 48.99 and abs(c4a - c4b) * 100 < 0.10))
print('驗收', RES['acceptance'], flush=True)
assert RES['acceptance']['ok']

TIERS = {'30萬': 3e5, '100萬': 1e6, '300萬': 3e6}
SCEN = dict(Z0=(0, 0), LOW=(0.001, 0), MID=(0.003, 0), HIGH=(0.006, 0.003), STRESS=(0.015, 0.0075), SYM03=(0.003, 0.003), SYM06=(0.006, 0.006))
MAIN = {}; NAVS = {}; n_sims = 0
for tn, cap in TIERS.items():
    MAIN[tn] = {}
    for rg in ('H', 'N'):
        M = MAIN[tn][rg] = {}
        z = {}
        for sc, (ob, os_) in SCEN.items():
            M[sc] = {}
            for s in range(4):
                nav, st, ol = sim(s, cap, ob, os_, regime=rg); n_sims += 1
                if sc == 'Z0': z[s] = nav
                d = summ(nav, st, ol, cap, znav=(z[s] if sc != 'Z0' else None))
                for w in ('c19', 'c21', 'cfull'):
                    d['ex_' + w] = d[w] - E[w]
                M[sc][s] = d
                if s == 0: NAVS[f'{tn}|{rg}|{sc}'] = nav
            for s in range(4):
                for w in ('c19', 'c21', 'cfull'):
                    M[sc][s]['d_' + w] = M[sc][s][w] - M['Z0'][s][w]
            M[sc]['agg'] = dict(c19_med4=float(np.median([M[sc][s]['c19'] for s in range(4)])), c19_min4=float(min(M[sc][s]['c19'] for s in range(4))),
                                d19_med4=float(np.median([M[sc][s]['d_c19'] for s in range(4)])), d19_min4=float(min(M[sc][s]['d_c19'] for s in range(4))),
                                d21_med4=float(np.median([M[sc][s]['d_c21'] for s in range(4)])), all_beat_0050_19=bool(all(M[sc][s]['c19'] > E['c19'] for s in range(4))),
                                all_beat_0050_21=bool(all(M[sc][s]['c21'] > E['c21'] for s in range(4))))
    print(tn, round(time.time() - T0), 's', flush=True)
# 補充欄：MID 零股 × HIGH 衝擊（位移 0，H 口徑）
SUP = {}
for tn, cap in TIERS.items():
    zh = sim(0, cap, 0, 0, mode='HIGH')[0]; mh, st, ol = sim(0, cap, 0.003, 0, mode='HIGH'); n_sims += 2
    SUP[tn] = dict(HIGHimp_Z0_c19=stlib.cagr(zh, D19, DE), HIGHimp_MID_c19=stlib.cagr(mh, D19, DE), d19=stlib.cagr(mh, D19, DE) - stlib.cagr(zh, D19, DE))
RES['MAIN'] = MAIN; RES['SUP_high_impact'] = SUP; RES['SCEN'] = SCEN; RES['n_sims'] = n_sims
m = MAIN['100萬']['H']
RES['verdict'] = dict(small=bool(abs(m['MID'][0]['d_c19']) < 0.01 and m['MID']['agg']['all_beat_0050_19']),
                      need_measure=bool(abs(m['HIGH'][0]['d_c19']) >= 0.02 or not m['STRESS']['agg']['all_beat_0050_19']),
                      mid_d19_pp=m['MID'][0]['d_c19'] * 100, high_d19_pp=m['HIGH'][0]['d_c19'] * 100, stress_all_beat=m['STRESS']['agg']['all_beat_0050_19'])
RES['runtime_s'] = round(time.time() - T0)
(HERE / 'results.json').write_text(json.dumps(RES, ensure_ascii=False, indent=1, default=float), encoding='utf-8')
pd.DataFrame(NAVS).round(2).to_csv(HERE / 'navs.csv.gz', compression='gzip')
print('done', RES['runtime_s'], 's sims', n_sims, RES['verdict'])
