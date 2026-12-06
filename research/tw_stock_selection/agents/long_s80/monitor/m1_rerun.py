# MON-23 m1：LONG-S80 獨立重跑。不 import run_long_s80.py、不 import s80lib。
# 只 import 引擎工具 longtool（面板、漲跌停版本切換、SURGE、s10lib 訊號與原引擎原始碼）。
# 自己寫：寬度、弱旗標、狀態、規則（清名單、全標記出場、cashmode）、全現金引擎補丁、分段統計、配對判定、事件、安慰劑、DATA-05 區間。
# python3 -I -B m1_rerun.py  → m1_out.json、m1_log.txt
import sys, json, time, math, inspect, hashlib, gc, resource
import numpy as np, pandas as pd
AG = '/home/user/-/research/tw_stock_selection/agents/'
HERE = AG + 'long_s80/monitor/'
sys.path.insert(0, AG + 'long_tool')
import longtool as T
s10lib = T.s10lib; K = T.K
LOG = open(HERE + 'm1_log.txt', 'w'); T0 = time.time()
def log(*a):
    s = f'[{time.time()-T0:6.1f}s {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024}MB] ' + ' '.join(map(str, a)); print(s, flush=True); LOG.write(s + '\n'); LOG.flush()
P, U = T.panel(); IDX = P.IDX; TT = P.T; t0 = P.t0
RT = T.surge_rt('B2')
SH = [0, 1, 2, 3]; CAPS = [6e5, 8e5, 1e6, 1.5e6, 2e6]
SG = {s: s10lib.make_signal_s10(P, U, RT, shift=s) for s in SH}
OUT = {}
# ---------------- 1. 寬度（自己算：G 的 60 日簡單平均用累積和，含當日）
G = np.asarray(P.G, float)
cs = np.nancumsum(np.where(np.isfinite(G), G, 0.0), axis=0); cn = np.cumsum(np.isfinite(G), axis=0)
ma = np.full_like(G, np.nan)
ma[59:] = (cs[59:] - np.vstack([np.zeros((1, G.shape[1])), cs[:-60]])) / 60.0
cnt = cn[59:] - np.vstack([np.zeros((1, G.shape[1])), cn[:-60]])
ma[59:][cnt < 60] = np.nan
with np.errstate(invalid='ignore'):
    above = np.isfinite(ma) & np.isfinite(G) & (G > ma * (1 + 0)) 
del cs, cn, cnt; gc.collect()
nu = U.sum(1)
br = np.where(nu >= 50, (U & above).sum(1) / np.maximum(nu, 1), np.nan); br[:61] = np.nan
weak_raw = np.isfinite(br) & (br < 0.40)
# 浮點邊界：G 與 ma 非常接近時，用累積和算的平均可能和 rolling 有 1e-12 級差
near = np.isfinite(ma) & np.isfinite(G) & (np.abs(G / ma - 1) < 1e-10)
OUT['near_tie_cells_from_t0'] = int(near[t0:].sum())
OUT['above_vs_F_MA60_diff_from_t0'] = int((above[t0:] != P.F_MA60[t0:]).sum())
nm = pd.read_csv(AG + 'long_s80/nav_main.csv.gz', parse_dates=['date']).set_index('date')
brf = pd.Series(br, index=IDX).reindex(nm.index)
rows = 0; mx = 0.0; fd = 0; nweak = {}
for s in SH:
    ks = np.flatnonzero(SG[s]['sigrows']); ks = ks[ks >= t0]
    rows += len(ks); nweak[s] = int(weak_raw[ks].sum())
mx_file = float(np.nanmax(np.abs(brf.values - nm['br'].values)))
OUT['breadth'] = dict(signal_rows=rows, weak_rows_by_shift=nweak, max_abs_vs_nav_main_br_rounded6=mx_file)
log('breadth', OUT['breadth'], 'above vs F_MA60 diff', OUT['above_vs_F_MA60_diff_from_t0'], 'near ties', OUT['near_tie_cells_from_t0'])
# 主路徑狀態 vs nav_main weak_state
def state_of(raw, ks):
    st = np.zeros(TT, bool); cur = False; kset = set(ks.tolist())
    for t in range(TT):
        if t in kset: cur = bool(raw[t])
        st[t] = cur
    return st
ks0 = np.flatnonzero(SG[0]['sigrows'])
st0 = state_of(weak_raw, ks0)
OUT['weak_state_vs_nav_main_diff'] = int((pd.Series(st0.astype(int), index=IDX).reindex(nm.index).values != nm['weak_state'].values).sum())
log('weak_state diff', OUT['weak_state_vs_nav_main_diff'])
# ---------------- 2. 全現金引擎（自己的補丁）
src = inspect.getsource(s10lib.simulate_s10)
OUT['simulate_s10_sha'] = hashlib.sha256(src.encode()).hexdigest()
patches = [
 ("def simulate_s10(", "def sim_mon(", 1),
 ("requal=None):", "requal=None, CMODE=None):", 1),
 # 隔夜：前一天收盤已全現金（CMODE[t-1]==2）→ 0050 部位為 0，底倉簿記不動
 ("            B *= P.E50O[t] / P.E50[t - 1]\n", "            if CMODE is None or CMODE[t - 1] != 2:\n                B *= P.E50O[t] / P.E50[t - 1]\n", 1),
 # 盤中：今天全現金 → 底倉簿記不動
 ("            B *= P.E50[t] / P.E50O[t]\n", "            if CMODE is None or CMODE[t] != 2:\n                B *= P.E50[t] / P.E50O[t]\n", 1),
 # 0050：全現金日把 0050 全部賣掉（同引擎賣 0050 的成本式），不掃進 0050
 ("        elif cash >= sweep_min:\n            f = max(minfee, cash * fee)",
  "        elif CMODE is not None and CMODE[t] == 2:\n            if v50 > 0:\n                x = v50; g = x * (1 - sl50); f = max(minfee, g * fee); net = g - f - g * TAX_ETF * cm\n                v50 = 0.0; cash += net; st['e50_cost'] += x - net; st['e50_orders'] += 1\n        elif cash >= sweep_min:\n            f = max(minfee, cash * fee)", 1),
]
for a, b, n in patches:
    assert src.count(a) == n, a[:50]
    src = src.replace(a, b)
Gd = dict(s10lib.__dict__); exec(compile(src, '<mon23>', 'exec'), Gd); sim_mon = Gd['sim_mon']
COST = {'strict': T.COSTS['strict'], 'x125': dict(cmult=1.25, xslip=0.003, oddx=0.0), 'x2': T.COSTS['strict_x2']}
def make_rule(s, raw):
    sg = SG[s]; ks = np.flatnonzero(sg['sigrows'])
    st = state_of(raw, ks)
    wk = ks[st[ks]]
    sig = sg['sig'].copy(); sig[wk, :] = False
    X = sg['XV']['E0'].copy(); X[wk, :] = True
    S2 = dict(sg); S2['sig'] = sig; S2['X'] = X
    cmode = np.zeros(TT + 1, np.int8); cmode[1:TT + 1] = np.where(st, 2, 0)
    return S2, cmode, st
def run(s, cap, ver, cost, raw=None):
    T._set_version(ver)
    if raw is None:
        S2 = dict(SG[s]); S2['X'] = SG[s]['XV']['E0']; cmode = None
    else:
        S2, cmode, _ = make_rule(s, raw)
    nav, lg, st = sim_mon(P, S2, U, cost=COST[cost], capital=cap, cap_pct=0.05, sat_w=0.7, sizing='W10', lock=False, CMODE=cmode)
    return nav, lg, st
# ---------------- 3. 統計（自己寫）
def win(nav, a, b):
    idx = nav.index; pa = pd.Period(a, 'M').start_time; pb = pd.Period(b, 'M').end_time
    w = idx[(idx >= pa) & (idx <= pb)]; pre = idx[idx < w[0]]; d0 = pre[-1] if len(pre) else w[0]
    s = nav.loc[d0:w[-1]]; r = s.pct_change().dropna(); n = len(r)
    cagr = float(np.prod(1 + r.values) ** (245 / n) - 1)
    cal = float((s.iloc[-1] / s.iloc[0]) ** (365.25 / (s.index[-1] - s.index[0]).days) - 1)
    mdd = float((s / s.cummax() - 1).min())
    return dict(CAGR=cagr, CAGR_cal=cal, maxDD=mdd, calmar=cagr / abs(mdd) if mdd < 0 else float('nan'))
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'), '2018': ('2018-01-01', '2018-12-31'),
         '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'), '2024-07～2025-04': ('2024-07-01', '2025-04-30')}
def bear(nav):
    return {k: float((nav.loc[a:b] / nav.loc[a:b].cummax() - 1).min()) for k, (a, b) in BEARS.items()}
WINS = {'TR': ('2008-01', '2018-12'), 'VA': ('2019-01', '2026-10'), 'FULL': ('2008-01', '2026-10'), 'A_0815H1': ('2008-01', '2015-06'),
        'B_15H2_18': ('2015-07', '2018-12'), 'X08_09_18': ('2009-01', '2018-12'), 'D05_1003_18': ('2010-03', '2018-12')}
def stats(nav):
    o = {w: win(nav, a, b) for w, (a, b) in WINS.items()}; o['bears'] = bear(nav); return o
def paired(B, Rr):
    keys = list(B); J = {}
    for w in WINS:
        dc = np.array([(Rr[k][w]['CAGR'] - B[k][w]['CAGR']) * 100 for k in keys]); dd = np.array([(Rr[k][w]['maxDD'] - B[k][w]['maxDD']) * 100 for k in keys])
        dk = np.array([Rr[k][w]['calmar'] - B[k][w]['calmar'] for k in keys])
        J[w] = dict(dCAGR_med=float(np.median(dc)), nCAGR_pos=int((dc > 1e-9).sum()), dMDD_med=float(np.median(dd)), nMDD_shallower=int((dd > 1e-9).sum()),
                    nCalmar_pos=int((dk > 1e-12).sum()), dCAGR_min=float(dc.min()), dCAGR_max=float(dc.max()),
                    base_CAGR_med=float(np.median([B[k][w]['CAGR'] for k in keys])), rule_CAGR_med=float(np.median([Rr[k][w]['CAGR'] for k in keys])),
                    base_MDD_med=float(np.median([B[k][w]['maxDD'] for k in keys])), rule_MDD_med=float(np.median([Rr[k][w]['maxDD'] for k in keys])))
    J['bears'] = {}
    for bk in BEARS:
        d = np.array([(Rr[k]['bears'][bk] - B[k]['bears'][bk]) * 100 for k in keys]); J['bears'][bk] = dict(d_med=float(np.median(d)), n_shallower=int((d > 1e-9).sum()))
    return J
def gates(J):
    tr, va, fu, be = J['TR'], J['VA'], J['FULL'], J['bears']
    nb = sum(be[k]['d_med'] > 1e-9 for k in BEARS); nb6 = sum(be[k]['d_med'] > 1e-9 for k in BEARS if k != '2008')
    g = dict(T=bool(tr['dCAGR_med'] >= -1 and tr['dMDD_med'] >= 3 and tr['nCalmar_pos'] >= 15), V1=bool(va['dCAGR_med'] >= -2),
             V2=bool(va['nMDD_shallower'] >= 15 and va['dMDD_med'] >= 3), V3=bool(va['nCalmar_pos'] >= 15), V4=bool(fu['dCAGR_med'] >= -1 and fu['dMDD_med'] >= 5),
             B=bool(nb >= 5 and nb6 >= 4), nb=int(nb), nb6=int(nb6))
    g['all'] = all(g[x] for x in ('T', 'V1', 'V2', 'V3', 'V4', 'B')); return g
# ---------------- 4. 原版＝基底（C1）
import importlib
sys.path.insert(0, AG + 'long_base_v3'); import longlib as LB
c1 = {}
for ver, cost, bk in (('v3', 'strict', 'strict'), ('v3', 'x2', 'x2'), ('v2', 'strict', 'strict')):
    n, _, _ = run(0, 1e6, ver, cost)
    b = LB.load_base(ver, bk)['navC']
    c1[f'{ver}_{cost}'] = dict(same_idx=bool(n.index.equals(b.index)), max_cents=float(np.abs(np.round(n.values, 2) - np.round(b.values, 2)).max()), final=round(float(n.iloc[-1]), 2))
OUT['C1_base'] = c1; log('C1', c1)
# ---------------- 5. 20 條路徑 × 4 口徑
NP = pd.read_csv(AG + 'long_s80/nav_paths_v3.csv.gz', parse_dates=['date']).set_index('date')
RJ = json.load(open(AG + 'long_s80/results.json'))
JUD = {}; navmax = {}
for ver, cost in (('v3', 'strict'), ('v3', 'x125'), ('v3', 'x2'), ('v2', 'strict')):
    key = f'{ver}_{cost}'; Bs = {}; Rs = {}
    for s in SH:
        for cap in CAPS:
            pk = f'{int(cap/1e4)}萬|+{s}'
            nb, _, _ = run(s, cap, ver, cost); nr, _, _ = run(s, cap, ver, cost, weak_raw)
            Bs[pk] = stats(nb); Rs[pk] = stats(nr)
            if key == 'v3_strict':
                navmax[pk] = (float(np.abs(np.round(nb.values, 2) - NP[f'base|{pk}'].values).max()), float(np.abs(np.round(nr.values, 2) - NP[f'rule|{pk}'].values).max()))
    J = paired(Bs, Rs); g = gates(J); JUD[key] = dict(paired=J, gates=g)
    rj = RJ['judge'][key]['paired']
    dmax = max(abs(J[w][f] - rj[w][f]) for w in WINS for f in ('dCAGR_med', 'dMDD_med'))
    cnt = all(J[w][f] == rj[w][f] for w in WINS for f in ('nCAGR_pos', 'nMDD_shallower', 'nCalmar_pos'))
    bmax = max(abs(J['bears'][b]['d_med'] - rj['bears'][b]['d_med']) for b in BEARS); bcnt = all(J['bears'][b]['n_shallower'] == rj['bears'][b]['n_shallower'] for b in BEARS)
    JUD[key]['vs_results'] = dict(max_abs_pp=dmax, counts_equal=cnt, bears_max_abs_pp=bmax, bears_counts_equal=bcnt,
                                  gates_equal=all(g[x] == RJ['judge'][key]['gates'][x] for x in ('T', 'V1', 'V2', 'V3', 'V4', 'B')))
    log(key, 'gates', g, 'vs results', JUD[key]['vs_results'])
    log('  TR', round(J['TR']['dCAGR_med'], 3), round(J['TR']['dMDD_med'], 3), J['TR']['nCalmar_pos'], 'VA', round(J['VA']['dCAGR_med'], 3), round(J['VA']['dMDD_med'], 3), J['VA']['nMDD_shallower'], J['VA']['nCalmar_pos'],
        'FULL', round(J['FULL']['dCAGR_med'], 3), round(J['FULL']['dMDD_med'], 3), 'bears', {b: (round(v['d_med'], 2), v['n_shallower']) for b, v in J['bears'].items()})
OUT['judge'] = JUD; OUT['paths_nav_max_cents'] = navmax
log('paths nav max cents (base, rule)', max(v[0] for v in navmax.values()), max(v[1] for v in navmax.values()))
# ---------------- 6. 主路徑各口徑 vs nav_main
nbm, lbm, _ = run(0, 1e6, 'v3', 'strict'); nrm, lrm, srm = run(0, 1e6, 'v3', 'strict', weak_raw)
mm = {}
for ver, cost, tag in (('v3', 'strict', 'v3s'), ('v3', 'x125', 'v3x125'), ('v3', 'x2', 'v3x2'), ('v2', 'strict', 'v2strict')):
    b, _, _ = run(0, 1e6, ver, cost); r, _, _ = run(0, 1e6, ver, cost, weak_raw)
    mm[tag] = dict(base=float(np.abs(np.round(b.values, 2) - nm[f'base_{tag}'].values).max()), rule=float(np.abs(np.round(r.values, 2) - nm[f'rule_{tag}'].values).max()),
                   rule_FULL=win(r, '2008-01', '2026-10'), base_FULL=win(b, '2008-01', '2026-10'), rule_VA=win(r, '2019-01', '2026-10'))
OUT['main_nav_max_cents'] = mm; log('main nav cents', {k: (v['base'], v['rule']) for k, v in mm.items()})
T._set_version('v3')
ms = {w: (win(nbm, a, b), win(nrm, a, b)) for w, (a, b) in WINS.items()}
OUT['main_stats'] = {w: dict(base=v[0], rule=v[1]) for w, v in ms.items()}; OUT['main_bears'] = dict(base=bear(nbm), rule=bear(nrm))
log('main', {w: (round(v[0]['CAGR']*100, 2), round(v[1]['CAGR']*100, 2), round(v[0]['maxDD']*100, 2), round(v[1]['maxDD']*100, 2)) for w, v in ms.items()})
log('main bears', {k: (round(OUT['main_bears']['base'][k]*100, 2), round(OUT['main_bears']['rule'][k]*100, 2)) for k in BEARS})
# 全現金日：日報酬
cm0 = make_rule(0, weak_raw)[1]
npos = K.npos_series(P, lrm).reindex(nrm.index).fillna(0).to_numpy()
rr = nrm.pct_change().to_numpy(); ci = cm0[t0:TT]; cp = np.r_[0, cm0[t0:TT - 1]]
m_allcash = (ci == 2) & (cp == 2) & (npos == 0) & (np.r_[1, npos[:-1]] == 0)
OUT['allcash'] = dict(days=int(m_allcash.sum()), max_abs_ret=float(np.nanmax(np.abs(rr[m_allcash]))), cash_day_frac=float((cm0[t0 + 1:TT] == 2).mean()),
                      weak_days_with_pos=[str(nrm.index[i].date()) for i in np.flatnonzero((ci == 2) & (cp == 2) & (npos > 0))])
log('allcash', OUT['allcash'])
# ---------------- 7. 事件與集中度、逐年
wk0 = st0[ks0]; evs = []; i = 0
while i < len(ks0):
    if wk0[i]:
        j = i
        while j + 1 < len(ks0) and wk0[j + 1]: j += 1
        evs.append((int(ks0[i]), int(ks0[j + 1]) if j + 1 < len(ks0) else None)); i = j + 1
    else: i += 1
ld = (np.log(nrm) - np.log(nbm)).diff().fillna(0.0)
attr = []
for n_, (ke, kb) in enumerate(evs):
    a = IDX[ke + 1]; b = IDX[evs[n_ + 1][0] + 1] if n_ + 1 < len(evs) else None
    seg = ld.loc[a:] if b is None else ld.loc[a:b - pd.Timedelta(days=1)]
    attr.append((str(IDX[ke].date()), float(seg.sum() * 100)))
tot = float(ld.sum() * 100); s08 = sum(v for d, v in attr if d.startswith('2008'))
yr = (ld.groupby(ld.index.year).sum() * 100).round(3).to_dict()
yd = {}
for y in range(2008, 2027):
    a = nbm[nbm.index.year <= y]; b_ = nrm[nrm.index.year <= y]
    pa = nbm[nbm.index.year < y]; pr = nrm[nrm.index.year < y]
    yb = a.iloc[-1] / (pa.iloc[-1] if len(pa) else nbm.iloc[0]) - 1; yr_ = b_.iloc[-1] / (pr.iloc[-1] if len(pr) else nrm.iloc[0]) - 1
    yd[y] = round((yr_ - yb) * 100, 2)
OUT['events'] = dict(n=len(evs), attr=attr, total=tot, sum2008=s08, ex2008=tot - s08, n_pos=sum(1 for _, v in attr if v > 0), logdiff_by_year=yr, yearly_diff_pp=yd,
                     n_weak_sig=int(wk0.sum()), n_weak_TR=int(sum(1 for k in ks0[wk0] if IDX[k] <= pd.Timestamp('2018-12-31'))))
log('events', len(evs), 'total', round(tot, 2), '2008', round(s08, 2), 'ex2008', round(tot - s08, 2), 'npos', OUT['events']['n_pos'], 'weak sig', int(wk0.sum()))
log('yearly diff pp', yd)
# ---------------- 8. 安慰劑
rng = np.random.default_rng(80); PL = []
bw = {w: win(nbm, *WINS[w]) for w in ('TR', 'VA', 'FULL')}
for off in rng.integers(250, TT - 250, size=30):
    n2, _, _ = run(0, 1e6, 'v3', 'strict', np.roll(weak_raw, int(off)))
    PL.append({f'{w}_{f}': (win(n2, *WINS[w])['CAGR' if f == 'dCAGR' else 'maxDD'] - bw[w]['CAGR' if f == 'dCAGR' else 'maxDD']) * 100 for w in bw for f in ('dCAGR', 'dMDD')})
pl = pd.DataFrame(PL); real = {f'{w}_{f}': (ms[w][1]['CAGR' if f == 'dCAGR' else 'maxDD'] - ms[w][0]['CAGR' if f == 'dCAGR' else 'maxDD']) * 100 for w in bw for f in ('dCAGR', 'dMDD')}
OUT['placebo'] = {k: dict(real=v, p50=float(pl[k].median()), p10=float(pl[k].quantile(.1)), p90=float(pl[k].quantile(.9)), pct=float((pl[k] < v).mean() * 100)) for k, v in real.items()}
pmax = max(abs(OUT['placebo'][k][f] - RJ['placebo'][k][g]) for k in real for f, g in (('real', 'real'), ('p50', 'p50'), ('p10', 'p10'), ('p90', 'p90'), ('pct', 'pct_below_real')))
OUT['placebo_vs_results_max_abs'] = pmax; log('placebo', {k: (round(v['real'], 2), round(v['p50'], 2), v['pct']) for k, v in OUT['placebo'].items()}, 'vs results max', pmax)
# ---------------- 9. DATA-05 區間（自己算）
gl = pd.read_csv(AG + 'data05_pre2015_gap/gap_list.csv', dtype={'code': str}, encoding='utf-8-sig')
A = gl[gl['verdict'].astype(str).str.startswith('轉上市：上市後部分 asoul 與 data_panel 都沒有') | (gl['code'] == '6176')]
OUT['data05_nA'] = int(len(A)); fl = []; d05 = []
for k in ks0:
    d = IDX[k]
    if k < t0 or d > pd.Timestamp('2010-03-31'): continue
    n = int(U[k].sum()); a = int((U[k] & above[k]).sum())
    m = 0
    for _, g_ in A.iterrows():
        if pd.Timestamp(g_['list_date']) <= d <= pd.Timestamp(g_['end_date']):
            j = P.ci.get(g_['code'])
            if j is None or not U[k, j]: m += 1
    lo, hi = a / (n + m), (a + m) / (n + m)
    d05.append((str(d.date()), round(a / n, 4), m, round(lo, 4), round(hi, 4)))
    if (lo < 0.4) != (hi < 0.4): fl.append((str(d.date()), round(a / n, 4), round(lo, 4), round(hi, 4)))
OUT['data05_rows'] = d05; OUT['data05_flip'] = fl; log('DATA-05 nA', len(A), 'flip', fl, 'm range', min(x[2] for x in d05), max(x[2] for x in d05))
json.dump(OUT, open(HERE + 'm1_out.json', 'w'), ensure_ascii=False, indent=1, default=str)
log('done')
