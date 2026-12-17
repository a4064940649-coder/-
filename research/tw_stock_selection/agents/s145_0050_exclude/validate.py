#!/usr/bin/env python3
"""S145 驗證期（凍結後只跑一次）：凍結格 FZ 對 REP（同引擎 PIT 市值加權複製版）。判定 T0（取自 FROZEN.txt）＋V1～V4（S25 結構，對 REP）。
驗證窗：每條路徑第一個驗證換股日（營收月份 2021-12＋平移 s，＝2022-01 起）收盤全現金重新起跑 → 2026-10-22 收盤；20 條路徑（s＝0..19）。
  V1：對 REP 年化成對差 > 0 的路徑 ≥ 15/20；V2：成對差中位數 ≥ +2 個百分點；
  V3：禁掉「對 REP 貢獻最大的 5 筆剔除」（位移 0 選出，依月份＋代號套到每條路徑，被禁者改回市值權重）後成對差中位數 > 0；
  V4：2022、2024-07～2025-04 兩段最大回撤成對差（FZ−REP）中位數 ≥ −2 個百分點（兩段都要）。
描述（不作判定）：同一套對 0050 含息（S25 數字）；REP 對 0050 複製誤差；其餘 6 格驗證窗；隨機剔除對照（strict／zero）；成本加倍；逐年；
  B-VOL：benchmark/benchlib.judge（v1.5 定版）對凍結格與 REP 的全期連續主跑（位移 0，2016-02 起）日報酬；p_adj 未有 GOV-02 定版值 → 只能「暫定」。
results.json 已存在就拒絕重跑。python3 -I -B validate.py [--dry]"""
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
    for n in ('PREREG', 'FROZEN'):
        assert sha(H / f'{n}.txt') == (H / f'{n}.sha256').read_text().split()[0], f'{n}.txt 與 sha256 不符'
    for n, v in re.findall(r'CODE_SHA256 (\S+) ([0-9a-f]{64})', (H / 'PREREG.txt').read_text()):
        assert sha(H / n) == v, f'{n} 在登記後被改過'
    assert not (H / 'results.json').exists(), 'results.json 已存在：驗證期只跑一次，拒絕重跑'
    FZT = (H / 'FROZEN.txt').read_text()
    FZID = re.search(r'FROZEN_CELL (\S+)', FZT).group(1); T0 = re.search(r'T0_PASS (\S+)', FZT).group(1) == 'True'
else:
    FZID, T0 = list(L.CELLS)[0], False
    H = L.SCR / 'dry'; H.mkdir(parents=True, exist_ok=True)
assert FZID in L.CELLS
t_all = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
X = L.Ctx()
P = X.P
END = P.T - 1
med = lambda v: float(np.median(v))
E50 = pd.Series(P.E50, index=P.IDX)
CELLS = list(L.CELLS)
def _dryflag(k, js):                                          # 乾跑：剔除旗標換成與訊號無關的隨機旗標（每月 3 檔，seed＝k），只測程式路徑
    r = np.random.default_rng(k); f = np.zeros(len(js), bool); f[r.choice(np.arange(1, len(js)), 3, replace=False)] = True
    return f


plan_of = lambda c, k: X.plan(k, L.REP if c == L.REP else (('FLAG', _dryflag) if DRY else c))


def vrows(s):
    return L.rows_for(X, s, L.VALID_FIRST_MONTH)


def run_path(c, s, cost='strict', block=None):
    rows = vrows(s); st = rows[0][1]
    pl = {k: plan_of(c, k) for m, k in rows}
    bl = None
    if block:
        mk = {str(m): k for m, k in rows}
        bl = {(mk[m], j) for m, j in block if m in mk}
    return L.simulate(X, pl, st, END, cost=cost, block=bl)


def e50_cagr(nav):
    e = E50.loc[nav.index]
    return L.cagr(e)


res = dict(meta=dict(dry=DRY, frozen=FZID, T0=T0, valid_end=str(P.IDX[END].date())), cells={})
navs = {c: {} for c in [L.REP] + CELLS}
info = {c: [] for c in [L.REP] + CELLS}
for s in L.SHIFTS:
    for c in [L.REP] + CELLS:
        nav, sx = run_path(c, s)
        navs[c][s] = nav
        info[c].append(dict(cagr=L.cagr(nav), mdd=L.maxdd(nav), e50=e50_cagr(nav), e50mdd=L.maxdd(E50.loc[nav.index]), seg=L.seg_dd(nav),
                            e50seg=L.seg_dd(E50.loc[nav.index]), turnover=sx['turnover_per_reb'], cost_y=sx['cost_per_year'], frozen=sx['frozen'], delist=sx['delist']))
    print('shift', s, f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)

rep = np.array([x['cagr'] for x in info[L.REP]]); e50 = np.array([x['e50'] for x in info[L.REP]])
r0 = navs[L.REP][0].pct_change().dropna(); e0 = E50.loc[navs[L.REP][0].index].pct_change().dropna()
res['rep_vs_0050'] = dict(rep_cagr_median=med(rep), rep_mdd_median=med([x['mdd'] for x in info[L.REP]]), e50_cagr_median=med(e50),
                          e50_mdd_median=med([x['e50mdd'] for x in info[L.REP]]), diff_median_pp=med((rep - e50) * 100), n_pos=int(((rep - e50) > 0).sum()),
                          te_daily_ann_pct=float((r0 - e0).std() * np.sqrt(245) * 100), daily_corr=float(r0.corr(e0)))


def summarize(c):
    cg = np.array([x['cagr'] for x in info[c]]); d = (cg - rep) * 100; d50 = (cg - e50) * 100
    seg = {k: [(x['seg'][k] - y['seg'][k]) * 100 for x, y in zip(info[c], info[L.REP])] for k in L.SEGV}
    seg50 = {k: [(x['seg'][k] - x['e50seg'][k]) * 100 for x in info[c]] for k in L.SEGV}
    rc = navs[c][0].pct_change().dropna()
    y = pd.DataFrame({'c': navs[c][0], 'rep': navs[L.REP][0], 'e50': E50.loc[navs[c][0].index]}).resample('YE').last()
    y = pd.concat([pd.DataFrame({'c': [1.0], 'rep': [1.0], 'e50': [E50.loc[navs[c][0].index[0]]]}, index=[navs[c][0].index[0]]), y]).pct_change().dropna()
    return dict(cagr_median=med(cg), mdd_median=med([x['mdd'] for x in info[c]]), vs_rep_median_pp=med(d), vs_rep_n_pos=int((d > 0).sum()),
                vs_rep_paths=[float(v) for v in d], vs_rep_mdd_median_pp=med([(x['mdd'] - y_['mdd']) * 100 for x, y_ in zip(info[c], info[L.REP])]),
                vs_rep_seg_median_pp={k: med(v) for k, v in seg.items()}, vs_0050_median_pp=med(d50), vs_0050_n_pos=int((d50 > 0).sum()),
                vs_0050_mdd_median_pp=med([(x['mdd'] - x['e50mdd']) * 100 for x in info[c]]), vs_0050_seg_median_pp={k: med(v) for k, v in seg50.items()},
                te_vs_rep_pct=float((rc - r0).std() * np.sqrt(245) * 100), turnover_per_reb=med([x['turnover'] for x in info[c]]),
                cost_y=med([x['cost_y'] for x in info[c]]), yearly_shift0={str(i.year): dict(cell=float(r['c']), rep=float(r['rep']), e50=float(r['e50'])) for i, r in y.iterrows()})


for c in CELLS:
    res['cells'][c] = summarize(c)
    print(c, json.dumps({k: v for k, v in res['cells'][c].items() if k not in ('vs_rep_paths', 'yearly_shift0')}, ensure_ascii=False), flush=True)
F = res['cells'][FZID]

# ---- V3：位移 0 找出對 REP 貢獻最大的 5 筆剔除（月份＋代號）
rows0 = vrows(0)
G = P.G
nr = navs[L.REP][0]
contrib = []
for (m, k), nxt in zip(rows0, rows0[1:] + [(None, END)]):
    kn = nxt[1]
    js, w, fl = plan_of(FZID, k)
    if not fl.any():
        continue
    mc = X.mcap(k, js); w0 = mc / mc.sum()
    rrep = float(nr.loc[P.IDX[kn]] / nr.loc[P.IDX[k]] - 1) if P.IDX[k] >= nr.index[0] else np.nan
    for j, ww in zip(js[fl], w0[fl]):
        rj = G[kn, j] / G[k, j] - 1
        contrib.append(dict(month=str(m), j=int(j), code=str(P.COLS[j]), w=float(ww), r=float(rj), rrep=rrep, contrib_pp=float(ww * (rrep - rj) * 100)))
cdf = pd.DataFrame(contrib)
if len(cdf):
    top5 = cdf.sort_values('contrib_pp', ascending=False).head(5)
    block = {(r.month, r.j) for r in top5.itertuples()}
    bd = []
    for s in L.SHIFTS:
        nav, _ = run_path(FZID, s, block=block)
        bd.append((L.cagr(nav) - rep[s]) * 100)
    res['v3'] = dict(top5=top5.to_dict('records'), blocked_median_pp=med(bd), blocked_paths=[float(v) for v in bd],
                     total_contrib_pp=float(cdf['contrib_pp'].sum()), n_exclusions=int(len(cdf)), top5_share=float(top5['contrib_pp'].sum() / cdf['contrib_pp'].sum()) if cdf['contrib_pp'].sum() != 0 else None)
else:
    res['v3'] = dict(blocked_median_pp=F['vs_rep_median_pp'], note='沒有剔除')
V = dict(V1=F['vs_rep_n_pos'] >= 15, V2=F['vs_rep_median_pp'] >= 2.0, V3=res['v3']['blocked_median_pp'] > 0,
         V4=all(F['vs_rep_seg_median_pp'][k] >= -2.0 for k in L.SEGV))
V = {k: bool(v) for k, v in V.items()}
passed = T0 and all(V.values())
res['verdict'] = dict(frozen=FZID, T0=T0, **V, n_pass_V=int(sum(V.values())), overall='通過' if passed else '不通過')
print('判定', json.dumps(res['verdict'], ensure_ascii=False), flush=True)
# 同一套對 0050（描述，S25 數字）
res['vs_0050_s25'] = dict(V1_n_pos=F['vs_0050_n_pos'], V2_median_pp=F['vs_0050_median_pp'], V4_seg_median_pp=F['vs_0050_seg_median_pp'],
                          V3_blocked_median_pp=med([(b / 100 + rep[s] - e50[s]) * 100 for s, b in enumerate(res['v3'].get('blocked_paths', [F['vs_rep_median_pp']] * 20))]))

# ---- 隨機剔除對照（位移 0；每月檔數同凍結格；50 次，seed 1450）
rng = np.random.default_rng(1450)
st0 = rows0[0][1]
nflag = {k: int(plan_of(FZID, k)[2].sum()) for m, k in rows0}
plR = {k: X.plan(k, L.REP) for m, k in rows0}
repz = L.cagr(L.simulate(X, plR, st0, END, cost='zero')[0])
fzz = (L.cagr(L.simulate(X, {k: plan_of(FZID, k) for m, k in rows0}, st0, END, cost='zero')[0]) - repz) * 100
rc, rz = [], []
for i in range(50):
    fixed = {}
    for m, k in rows0:
        js = X.members(k + 1); mc = X.mcap(k, js); okm = np.isfinite(mc) & (mc > 0); js, mc = js[okm], mc[okm]
        elig = np.flatnonzero(mc / mc.sum() <= L.PROTECT_W)
        f = np.zeros(len(js), bool); f[rng.choice(elig, size=min(nflag[k], len(elig)), replace=False)] = True
        fixed[k] = f
    pl = {k: X.plan(k, ('FLAG', lambda kk, js, fixed=fixed: fixed[kk])) for m, k in rows0}
    rc.append((L.cagr(L.simulate(X, pl, st0, END)[0]) - rep[0]) * 100)
    rz.append((L.cagr(L.simulate(X, pl, st0, END, cost='zero')[0]) - repz) * 100)
rc, rz = np.array(rc), np.array(rz)
res['random_exclusion_control'] = dict(strict=dict(mean_pp=float(rc.mean()), p05=float(np.quantile(rc, 0.05)), p95=float(np.quantile(rc, 0.95)),
                                                   frozen_shift0_pp=float(F['vs_rep_paths'][0]), frozen_rank_pct=float((rc < F['vs_rep_paths'][0]).mean())),
                                       zero=dict(mean_pp=float(rz.mean()), p05=float(np.quantile(rz, 0.05)), p95=float(np.quantile(rz, 0.95)),
                                                 frozen_shift0_pp=float(fzz), frozen_rank_pct=float((rz < fzz).mean())))
# 成本加倍（位移 0）
nF2, _ = run_path(FZID, 0, cost='strict_x2'); nR2, _ = run_path(L.REP, 0, cost='strict_x2')
res['cost_x2_shift0'] = dict(frozen=L.cagr(nF2), rep=L.cagr(nR2), diff_pp=(L.cagr(nF2) - L.cagr(nR2)) * 100)
print('V3', res['v3'].get('blocked_median_pp'), '隨機', res['random_exclusion_control'], '成本加倍', res['cost_x2_shift0'], flush=True)

# ---- B-VOL（benchlib v1.5 judge；暫定）：全期連續主跑（位移 0，2016-02 起）
sys.path.insert(0, str(L.AG.parent / 'benchmark'))
import benchlib as BL                                          # noqa: E402
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
TA, TB, DE = lastb('2016-02-01'), lastb('2022-01-01'), P.IDX[-1]
rowsC = L.rows_for(X, 0, L.FIRST_MONTH)
stC = rowsC[0][1]
cont = {}
for c in (FZID, L.REP):
    nav, _ = L.simulate(X, {k: plan_of(c, k) for m, k in rowsC}, stC, END)
    cont[c] = nav
res['bvol'] = {}
for c, nav in cont.items():
    sr = nav.pct_change().dropna()
    try:
        j = BL.judge(sr, TA, TB, P.IDX[P.IDX > TB][0], DE, strategy_start=sr.index[0], strategy_sha256=BL.series_sha256(sr), p_adj=None)
        jj = json.loads(BL.judge_json(j))
        (H / f'bvol_judge_{"FROZEN" if c == FZID else "REP"}.json').write_text(json.dumps(jj, ensure_ascii=False, indent=1))
        vs = {}
        for lab, ev in jj['variants'].items():
            vs[lab] = {k: ev.get(k) for k in ('branch', 'beat', 'failed', 'p_raw')}
            for b in ('BVOL', 'B0050'):
                d = ev.get('detail', {}).get(b)
                if d:
                    pk = lambda z: {k: z.get(k) for k in ('cagr', 'vol', 'sharpe', 'mdd_daily')}
                    vs[lab][b] = dict(strategy=pk(d['strategy']), benchmark=pk(d['benchmark']), excess_ann_mean=d.get('excess_ann_mean'), excess_t_hac=d.get('excess_t_hac'))
        res['bvol']['FROZEN' if c == FZID else 'REP'] = dict(verdict=jj['verdict'], beat_provisional=jj['beat_provisional'], final=jj['final'], variants=vs)
    except Exception as e:
        res['bvol']['FROZEN' if c == FZID else 'REP'] = dict(error=f'{type(e).__name__}: {e}')
print('B-VOL', json.dumps(res['bvol'], ensure_ascii=False, default=str)[:1500], flush=True)
res['meta'].update(runtime_s=round(time.time() - t_all, 1), maxrss_mb=rss())
(H / 'results.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
pd.DataFrame({**{f'{c}|s0': navs[c][0] for c in [L.REP] + CELLS}, **{f'{c}|cont': cont[c] for c in cont}}).to_csv(H / 'main_navs.csv.gz')
print(json.dumps(dict(rep_vs_0050=res['rep_vs_0050'], frozen={k: v for k, v in F.items() if k not in ('vs_rep_paths', 'yearly_shift0')}), ensure_ascii=False, default=str))
print(res['meta'])
