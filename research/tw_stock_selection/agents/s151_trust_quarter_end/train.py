#!/usr/bin/env python3
"""S151 訓練期（2016-01-30 收盤 → 2021-12-30 收盤；季底訊號 2016-03-31～2021-09-30 共 23 季）：12 格 × 20 條路徑，對同骨架 REP 成對比較；T0 選格並凍結。
描述（不作選格）：各格對 0050 含息、凍結格隨機剔除對照（同池同檔數，50 次，seed 151）、成本加倍、零成本、訓練季的機制分組。
寫 results_train.json、FROZEN.txt、FROZEN.sha256。python3 -I -B train.py [--dry]（乾跑：剔除名單換成亂數，輸出到 scratchpad）"""
import sys, json, hashlib, time, re
from pathlib import Path
import numpy as np, pandas as pd
H0 = Path(__file__).resolve().parent
sys.path.insert(0, str(H0))
import s151lib as L

sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
DRY = '--dry' in sys.argv
H = H0
if not DRY:
    assert sha(H / 'PREREG.txt') == (H / 'PREREG.sha256').read_text().split()[0], 'PREREG.txt 與 sha256 不符'
    for n, v in re.findall(r'CODE_SHA256 (\S+) ([0-9a-f]{64})', (H / 'PREREG.txt').read_text()):
        assert sha(H / n) == v, f'{n} 在登記後被改過'
    assert not (H / 'FROZEN.txt').exists(), 'FROZEN.txt 已存在：訓練只跑一次'
else:
    H = L.SCR / 'dry'; H.mkdir(parents=True, exist_ok=True)
t_all = time.time()
X = L.Ctx(); P = X.P
TA, TB = X.lastb(L.TRAIN_START), X.lastb(L.TRAIN_END_BEFORE)
QL = X.q_in(TA + 1, TB - 60)
med = lambda v: float(np.median(v))
E50 = pd.Series(P.E50, index=P.IDX)
CELLS = list(L.CELLS)
dryflag = lambda c: (lambda q: X.flags(q, c, rng=np.random.default_rng(q))) if DRY else None


def run(c, s, off, cost='strict', flagfn=None):
    ff = flagfn if flagfn is not None else (None if c.startswith('REP') else dryflag(c))
    return L.simulate(X, L.build_events(X, c, s, off, TA, TB, QL, flagfn=ff), TA, TB, cost=cost)


e50c = L.cagr(E50.iloc[TA:TB + 1]); e50dd = L.maxdd(E50.iloc[TA:TB + 1])
rep = {p: [] for p in ('M300', 'T50')}; repnav = {}
for s, off in L.PATHS:
    for p in rep:
        if s == 0:
            nv, sx = run(f'REP|{p}', 0, off); repnav[(p, off)] = (nv, sx)
        nv, sx = repnav[(p, off)]
        rep[p].append(dict(cagr=L.cagr(nv), mdd=L.maxdd(nv), turnover=sx['turnover_per_year'], cost_y=sx['cost_per_year']))
res = dict(meta=dict(dry=DRY, TA=str(P.IDX[TA].date()), TB=str(P.IDX[TB].date()), n_q=len(QL), q=[str(P.IDX[q].date()) for q in QL], paths=[list(x) for x in L.PATHS],
                     e50_cagr=e50c, e50_mdd=e50dd), rep={}, cells={})
for p in rep:
    rc = np.array([x['cagr'] for x in rep[p]])
    res['rep'][p] = dict(cagr_median=med(rc), mdd_median=med([x['mdd'] for x in rep[p]]), vs_0050_median_pp=med((rc - e50c) * 100), vs_0050_n_pos=int((rc > e50c).sum()),
                         turnover_per_year=med([x['turnover'] for x in rep[p]]), cost_per_year=med([x['cost_y'] for x in rep[p]]))
navs0 = {}
for c in CELLS:
    p = L.parse(c)[0]
    rc = np.array([x['cagr'] for x in rep[p]])
    cg, md, to, cy = [], [], [], []
    for i, (s, off) in enumerate(L.PATHS):
        nv, sx = run(c, s, off)
        cg.append(L.cagr(nv)); md.append(L.maxdd(nv)); to.append(sx['turnover_per_year']); cy.append(sx['cost_per_year'])
        if (s, off) == (0, 0):
            navs0[c] = nv; n_exc = sx['n_exc']
    cg = np.array(cg); d = (cg - rc) * 100; d50 = (cg - e50c) * 100
    yrs = (TB - TA) / 245.0
    h1 = pd.Timestamp('2019-01-01')
    n0 = navs0[c]; r0 = repnav[(p, 0)][0]
    half = lambda nv, a, b: L.cagr(nv.loc[a:b])
    res['cells'][c] = dict(cagr_median=med(cg), mdd_median=med(md), vs_rep_median_pp=med(d), vs_rep_n_ge025=int((d >= 0.25).sum()), vs_rep_n_pos=int((d > 0).sum()),
                           vs_rep_min_pp=float(d.min()), vs_rep_max_pp=float(d.max()), vs_rep_paths=[float(x) for x in d],
                           vs_0050_median_pp=med(d50), vs_0050_n_pos=int((d50 > 0).sum()), vs_rep_mdd_median_pp=med((np.array(md) - np.array([x['mdd'] for x in rep[p]])) * 100),
                           turnover_per_year=med(to), cost_per_year=med(cy), n_exclusions_main=int(n_exc),
                           vs_rep_2016_18_pp=(half(n0, n0.index[0], h1) - half(r0, r0.index[0], h1)) * 100, vs_rep_2019_21_pp=(half(n0, h1, n0.index[-1]) - half(r0, h1, r0.index[-1])) * 100,
                           T0=bool(med(d) >= 1.0 and int((d >= 0.25).sum()) >= 14))
    print(c, json.dumps({k: v for k, v in res['cells'][c].items() if k != 'vs_rep_paths'}, ensure_ascii=False), f'{time.time()-t_all:.0f}s', flush=True)
cand = [c for c in CELLS if res['cells'][c]['T0']]
FZ = max(cand if cand else CELLS, key=lambda c: (res['cells'][c]['vs_rep_median_pp'], res['cells'][c]['vs_rep_n_ge025'], -CELLS.index(c)))
T0 = res['cells'][FZ]['T0']
res['frozen'] = dict(cell=FZ, T0=T0, n_T0_pass=len(cand), primary=L.PRIMARY, primary_T0=res['cells'][L.PRIMARY]['T0'])

# ---- 描述：凍結格（及主候選）隨機剔除對照、零成本、成本加倍（主跑 s=0, off=0）
desc = {}
for c in dict.fromkeys([FZ, L.PRIMARY]):
    p = L.parse(c)[0]
    r_s = L.cagr(repnav[(p, 0)][0]); r_z = L.cagr(run(f'REP|{p}', 0, 0, cost='zero')[0]); r_2 = L.cagr(run(f'REP|{p}', 0, 0, cost='strict_x2')[0])
    f_s = (L.cagr(navs0[c]) - r_s) * 100; f_z = (L.cagr(run(c, 0, 0, cost='zero')[0]) - r_z) * 100; f_2 = (L.cagr(run(c, 0, 0, cost='strict_x2')[0]) - r_2) * 100
    rng = np.random.default_rng(151); rs, rz = [], []
    for i in range(50):
        fx = {q: X.flags(q, c, rng=rng) for q in QL}
        rs.append((L.cagr(run(c, 0, 0, flagfn=lambda q, fx=fx: fx[q])[0]) - r_s) * 100)
        rz.append((L.cagr(run(c, 0, 0, cost='zero', flagfn=lambda q, fx=fx: fx[q])[0]) - r_z) * 100)
    rs, rz = np.array(rs), np.array(rz)
    desc[c] = dict(main_vs_rep_pp=dict(strict=f_s, zero=f_z, strict_x2=f_2),
                   random=dict(strict=dict(mean=float(rs.mean()), p05=float(np.quantile(rs, .05)), p95=float(np.quantile(rs, .95)), rank_pct=float((rs < f_s).mean())),
                               zero=dict(mean=float(rz.mean()), p05=float(np.quantile(rz, .05)), p95=float(np.quantile(rz, .95)), rank_pct=float((rz < f_z).mean()))))
res['desc'] = desc
res['mech_train'] = L.mech(X, QL, rng=np.random.default_rng(1) if DRY else None)
res['meta']['runtime_s'] = round(time.time() - t_all, 1)
(H / 'results_train.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
print('REP', json.dumps(res['rep'], ensure_ascii=False)); print('凍結', res['frozen']); print(json.dumps(desc, ensure_ascii=False))
print(json.dumps({k: {c: v[c] for c in ('pre10', 'gap', 'h5', 'h10', 'h20', 'trust_next10_flag_pct', 'trust_next10_rest_pct')} for k, v in res['mech_train'].items()}, ensure_ascii=False, indent=0))
if not DRY:
    txt = (f"S151 凍結（訓練 2016-02～2021-12；寫於 train.py 執行時）\nFROZEN_CELL {FZ}\nT0_PASS {T0}\n"
           f"TRAIN_VS_REP_MEDIAN_PP {res['cells'][FZ]['vs_rep_median_pp']:.4f}\nTRAIN_VS_REP_N_GE025 {res['cells'][FZ]['vs_rep_n_ge025']}\n"
           f"N_T0_PASS {len(cand)}\nPRIMARY {L.PRIMARY}\nPRIMARY_T0 {res['cells'][L.PRIMARY]['T0']}\nPREREG_SHA256 {sha(H / 'PREREG.txt')}\nRESULTS_TRAIN_SHA256 {sha(H / 'results_train.json')}\n")
    (H / 'FROZEN.txt').write_text(txt)
    (H / 'FROZEN.sha256').write_text(sha(H / 'FROZEN.txt') + '  FROZEN.txt\n')
    print(txt)
