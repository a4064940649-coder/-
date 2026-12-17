#!/usr/bin/env python3
"""S145 訓練期（2016-02～2021-12）：7 格 × 20 條路徑，對 REP（同引擎 PIT 市值加權複製版）成對比較；T0（S25）選格並凍結。
訓練窗：每條路徑第一個訓練換股日（營收月份 2016-01＋平移 s）收盤全現金起跑 → 2021-12-30 收盤；只用營收月份 ≤ 2021-11 的換股日。
選格：T0 通過者取「對 REP 成對差中位數」最高；都不過 → 仍凍結中位數最高者（T0＝False，驗證只為記錄）。
描述（不作選格）：REP 對 0050 含息的複製誤差；各格對 0050 成對差；凍結候選的隨機剔除對照（同月同檔數，seed 145，50 次，位移 0）；成本加倍。
寫 results_train.json、FROZEN.txt、FROZEN.sha256。python3 -I -B train.py [--dry]（乾跑：所有格換成 REP，輸出到 scratchpad）"""
import sys, json, hashlib, time, resource, re
from pathlib import Path
import numpy as np, pandas as pd
H0 = Path(__file__).resolve().parent
sys.path.insert(0, str(H0))
import s145lib as L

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
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
X = L.Ctx()
P = X.P
lastb = lambda d: int(np.flatnonzero(P.IDX < pd.Timestamp(d))[-1])
TBr = lastb('2022-01-01')
LAST_M = pd.Period('2021-11', 'M')
med = lambda v: float(np.median(v))
E50 = P.E50
CELLS = list(L.CELLS)


def plan_of(c, k):
    return X.plan(k, L.REP if (DRY or c == L.REP) else c)


paths = {c: [] for c in [L.REP] + CELLS}
navs0 = {}
stats = {c: [] for c in [L.REP] + CELLS}
for s in L.SHIFTS:
    rows = [(m, k) for m, k in L.rows_for(X, s, L.FIRST_MONTH, LAST_M) if k < TBr]
    st = rows[0][1]
    b = float(E50[TBr] / E50[st])
    yrs = (P.IDX[TBr] - P.IDX[st]).days / 365.25
    e50c = b ** (1 / yrs) - 1
    for c in [L.REP] + CELLS:
        pl = {k: plan_of(c, k) for m, k in rows}
        nav, sx = L.simulate(X, pl, st, TBr)
        paths[c].append(dict(shift=s, start=str(P.IDX[st].date()), cagr=L.cagr(nav), mdd=L.maxdd(nav), e50=e50c,
                             turnover=sx['turnover_per_reb'], cost_y=sx['cost_per_year'], frozen=sx['frozen'], delist=sx['delist']))
        if s == 0:
            navs0[c] = nav
    print('shift', s, f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)

res = dict(meta=dict(dry=DRY, train_end=str(P.IDX[TBr].date()), shifts=list(L.SHIFTS), protect_w=L.PROTECT_W), cells={})
rep = np.array([p['cagr'] for p in paths[L.REP]])
e50 = np.array([p['e50'] for p in paths[L.REP]])
d0 = navs0[L.REP].pct_change().dropna(); de = pd.Series(E50, index=P.IDX).loc[d0.index].pct_change().dropna()
res['rep_vs_0050'] = dict(rep_cagr_median=med(rep), e50_cagr_median=med(e50), diff_median_pp=med((rep - e50) * 100),
                          diff_paths=[float(x) for x in (rep - e50) * 100], te_daily_ann_pct=float((d0 - de).dropna().std() * np.sqrt(245) * 100),
                          rep_turnover_per_reb=med([p['turnover'] for p in paths[L.REP]]), rep_cost_y=med([p['cost_y'] for p in paths[L.REP]]))
for c in CELLS:
    cg = np.array([p['cagr'] for p in paths[c]])
    d = (cg - rep) * 100
    d50 = (cg - e50) * 100
    r0 = navs0[c].pct_change().dropna(); te = float((r0 - d0).dropna().std() * np.sqrt(245) * 100)
    t0 = bool(med(d) >= 1.0 and int((d >= 0.25).sum()) >= 14)
    res['cells'][c] = dict(cagr_median=med(cg), mdd_median=med([p['mdd'] for p in paths[c]]), vs_rep_median_pp=med(d), vs_rep_n_ge025=int((d >= 0.25).sum()),
                           vs_rep_n_pos=int((d > 0).sum()), vs_rep_paths=[float(x) for x in d], vs_0050_median_pp=med(d50), vs_0050_n_pos=int((d50 > 0).sum()),
                           te_vs_rep_pct=te, turnover_per_reb=med([p['turnover'] for p in paths[c]]), cost_y=med([p['cost_y'] for p in paths[c]]), T0=t0)
    print(c, json.dumps({k: v for k, v in res['cells'][c].items() if k != 'vs_rep_paths'}, ensure_ascii=False), flush=True)
cand = [c for c in CELLS if res['cells'][c]['T0']]
pool = cand if cand else CELLS
FZ = max(pool, key=lambda c: (res['cells'][c]['vs_rep_median_pp'], -CELLS.index(c)))
T0 = res['cells'][FZ]['T0']
res['frozen'] = dict(cell=FZ, T0=T0, n_T0_pass=len(cand))

# ---- 描述：凍結格的隨機剔除對照（位移 0；每月剔除檔數同凍結格，從非保護成分中隨機抽）
rng = np.random.default_rng(145)
rows0 = [(m, k) for m, k in L.rows_for(X, 0, L.FIRST_MONTH, LAST_M) if k < TBr]
st0 = rows0[0][1]
nflag = {k: int(X.plan(k, FZ)[2].sum()) for m, k in rows0} if not DRY else {k: 3 for m, k in rows0}
plR = {k: X.plan(k, L.REP) for m, k in rows0}
plF = {k: plan_of(FZ, k) for m, k in rows0}
repz = L.cagr(L.simulate(X, plR, st0, TBr, cost='zero')[0])
fzz = (L.cagr(L.simulate(X, plF, st0, TBr, cost='zero')[0]) - repz) * 100
rc, rz = [], []
for i in range(50):
    fixed = {}
    for m, k in rows0:
        js = X.members(k + 1); mc = X.mcap(k, js); okm = np.isfinite(mc) & (mc > 0); js, mc = js[okm], mc[okm]
        elig = np.flatnonzero(mc / mc.sum() <= L.PROTECT_W)
        f = np.zeros(len(js), bool); f[rng.choice(elig, size=min(nflag[k], len(elig)), replace=False)] = True
        fixed[k] = f
    pl = {k: X.plan(k, ('FLAG', lambda kk, js, fixed=fixed: fixed[kk])) for m, k in rows0}
    rc.append((L.cagr(L.simulate(X, pl, st0, TBr)[0]) - paths[L.REP][0]['cagr']) * 100)
    rz.append((L.cagr(L.simulate(X, pl, st0, TBr, cost='zero')[0]) - repz) * 100)
rc, rz = np.array(rc), np.array(rz)
res['random_exclusion_control'] = dict(note='位移 0；每月剔除檔數同凍結格、從權重 ≤ 20% 的成分隨機抽（每月重抽，換手比真訊號高），50 次（seed 145）；對 REP 年化差（pp）；zero＝兩邊都不扣成本（看規模／集中度拖累）',
                                       strict=dict(mean_pp=float(rc.mean()), median_pp=med(rc), p05=float(np.quantile(rc, 0.05)), p95=float(np.quantile(rc, 0.95)),
                                                   frozen_shift0_pp=float(res['cells'][FZ]['vs_rep_paths'][0]), frozen_rank_pct=float((rc < res['cells'][FZ]['vs_rep_paths'][0]).mean())),
                                       zero=dict(mean_pp=float(rz.mean()), median_pp=med(rz), p05=float(np.quantile(rz, 0.05)), p95=float(np.quantile(rz, 0.95)),
                                                 frozen_shift0_pp=float(fzz), frozen_rank_pct=float((rz < fzz).mean())))
# 成本加倍（凍結格與 REP，位移 0）
nF, _ = L.simulate(X, plF, st0, TBr, cost='strict_x2'); nR, _ = L.simulate(X, plR, st0, TBr, cost='strict_x2')
res['cost_x2_shift0'] = dict(frozen=L.cagr(nF), rep=L.cagr(nR), diff_pp=(L.cagr(nF) - L.cagr(nR)) * 100)
res['meta'].update(runtime_s=round(time.time() - t_all, 1), maxrss_mb=rss())
(H / 'results_train.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
print('REP vs 0050', json.dumps(res['rep_vs_0050'], ensure_ascii=False)[:400])
print('凍結', res['frozen'], res['random_exclusion_control'], res['cost_x2_shift0'])
if not DRY:
    txt = (f"S145 凍結（訓練 2016-02～2021-12；寫於 train.py 執行時）\nFROZEN_CELL {FZ}\nT0_PASS {T0}\n"
           f"TRAIN_VS_REP_MEDIAN_PP {res['cells'][FZ]['vs_rep_median_pp']:.4f}\nTRAIN_VS_REP_N_GE025 {res['cells'][FZ]['vs_rep_n_ge025']}\n"
           f"N_T0_PASS {len(cand)}\nPREREG_SHA256 {sha(H / 'PREREG.txt')}\nRESULTS_TRAIN_SHA256 {sha(H / 'results_train.json')}\n")
    (H / 'FROZEN.txt').write_text(txt)
    (H / 'FROZEN.sha256').write_text(sha(H / 'FROZEN.txt') + '  FROZEN.txt\n')
    print(txt)
