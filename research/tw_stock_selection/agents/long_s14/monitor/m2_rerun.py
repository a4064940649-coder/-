# MON-27 m2：獨立重算 LONG-S14 主口徑（v3 嚴、20 條）C、Cn、CA、CAn、D、Dn、E0、C0。
# 不 import 研究員程式（run_long_s14.py）、不 import 原 S14 的 s14lib；鏈、訊號、分段統計、配對、空頭、拿掉最好一年、DSR 都自己寫。
# 只 import 引擎工具 longtool（面板、SURGE B2 訊號、simulate_lt、bench_nav）與 longlib（BEARS 段落定義、dsr 公式、load_base）。
import sys, json, math, time, gc, resource
import numpy as np, pandas as pd
AG = '/home/user/-/research/tw_stock_selection/agents/'
sys.path.insert(0, AG + 'long_tool'); sys.path.insert(0, AG + 'long_base_v3')
import longtool as T, longlib as LB
OUT = AG + 'long_s14/monitor/'
t0 = time.time()
def lg(*a):
    s = f'[{time.time()-t0:6.1f}s {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024}MB] ' + ' '.join(str(x) for x in a)
    print(s, flush=True); LOGF.write(s + '\n'); LOGF.flush()
LOGF = open(OUT + 'm2_log.txt', 'w')
P, U = T.panel(); T._set_version('v3')
IDX = P.IDX; iv = IDX.values; NT = len(IDX)
lg('panel', P.T, len(P.COLS))
# ---------------- 名單與鏈（自寫）
d = pd.read_csv(AG + 'o_disposal_list_pit_audit_pkl18/data/DISP_OFFICIAL_v2.csv', dtype={'code': str})
for c in ('announce', 'start', 'end'): d[c] = pd.to_datetime(d[c])
d = d[d.code.isin(set(P.COLS))].copy()
d['sr'] = np.searchsorted(iv, d.start.values, 'left')
d['er'] = np.searchsorted(iv, d.end.values, 'right') - 1
d = d[(d.sr >= 1) & (d.sr < NT) & (d.er >= d.sr)].sort_values(['code', 'start', 'ordr'])
def chains(entry):
    out = []
    for code, g in d.groupby('code'):
        recs = g.to_dict('records'); i = 0
        while i < len(recs):
            r = recs[i]
            if r['kind'] != 'regular' or (entry == 'first' and r['nth'] != 1):
                i += 1; continue
            e = r['er']; e0 = r['er']; ne = 0; j = i + 1; extlog = []
            while j < len(recs) and recs[j]['announce'] <= IDX[e]:
                extlog.append((recs[j]['announce'], IDX[e]))
                e = max(e, recs[j]['er']); ne += 1; j += 1
            out.append(dict(code=code, j=P.ci[code], sr=r['sr'], er=e, e0=e0, nx=ne, ann=r['announce'], start=r['start'], extlog=extlog))
            i = j
    return pd.DataFrame(out)
CH = {'first': chains('first'), 'all': chains('all')}
R11 = int(np.searchsorted(iv, np.datetime64('2011-01-01'), 'left'))
EVS = {}
for e, nm in (('first', 'D'), ('all', 'DA')):
    c = CH[e][CH[e].sr >= R11].reset_index(drop=True)
    EVS[nm] = c.assign(xr=c.er); EVS[nm + 'n'] = c.assign(xr=c.e0)
lg('chains first', len(CH['first']), 'ext', int((CH['first'].nx > 0).sum()), 'merges', int(CH['first'].nx.sum()), '| all', len(CH['all']), int(CH['all'].nx.sum()))
lg('main D chains', len(EVS['D']), 'eligible', int(sum(U[r.sr - 1, r.j] for r in EVS['D'].itertuples())), 'ext', int((EVS['D'].nx > 0).sum()))
lg('main DA chains', len(EVS['DA']), 'eligible', int(sum(U[r.sr - 1, r.j] for r in EVS['DA'].itertuples())))
# PIT 檢查
pit_bad = int((EVS['DA'].ann >= IDX[EVS['DA'].sr.values]).sum())
ext_bad = sum(1 for r in CH['all'].itertuples() for a, b in r.extlog if not a <= b)
lg('PIT announce>=entry', pit_bad, 'ext announce>planned last day', ext_bad)
# ---------------- 訊號（自寫）
amt = np.nan_to_num(P.AMT); cs = np.cumsum(amt, axis=0); adv = np.full_like(amt, np.nan)
adv[19:] = cs[19:] - np.vstack([np.zeros((1, amt.shape[1])), cs[:-20]]); adv[19:] /= 20
del cs
def mksig(ev, s):
    sig = np.zeros((NT, P.N), bool); X = np.zeros((NT, P.N), bool); rank = np.full((NT, P.N), np.nan); rows = {}
    for r in ev.itertuples():
        k = r.sr - 1 + s; x = r.xr + s
        if k < 1 or k >= NT - 1: continue
        if x < NT: X[x, r.j] = True
        if U[k, r.j]:
            sig[k, r.j] = True; rank[k, r.j] = adv[k, r.j] if np.isfinite(adv[k, r.j]) else 0.0
            rows[k] = rows.get(k, 0) + 1
    info = [dict(k=k, n_tgt=n) for k, n in sorted(rows.items())]
    return dict(sig=sig, rank=rank, X=X, SD=None, max_hold=None, info=info, sigrows=X.any(axis=1), RQ={})
COST = T.COSTS['strict']
def sim(S, cap):
    return T.simulate_lt(P, S, U, cost=COST, capital=cap, cap_pct=0.05, sat_w=0.7, sizing='W10', lock=False, band=0.10, slots=10, ndiv=None, idle='e50')
bench = T.bench_nav()
# ---------------- 統計（自寫）
def bnd(a, b):
    pa, pb = pd.Period(a, 'M'), pd.Period(b, 'M')
    w = IDX[(IDX >= pa.start_time) & (IDX <= pb.end_time)]
    pre = IDX[IDX < w[0]]
    return pre[-1], w[-1]
W = {'TR': bnd('2011-01', '2018-12'), 'VA': bnd('2019-01', '2026-10'), 'FULL': bnd('2011-01', '2026-10'), 'VA1': bnd('2019-01', '2023-12'), 'VA2': bnd('2024-01', '2026-10')}
def cagr(nav, w):
    s = nav.loc[W[w][0]:W[w][1]].to_numpy(); n = len(s) - 1
    return (s[-1] / s[0]) ** (245 / n) - 1
def segdd(nav, a, b):
    s = nav.loc[a:b].to_numpy(); return float((s / np.maximum.accumulate(s) - 1).min())
B22 = LB.BEARS['2022']
# ---------------- 跑 20 條
CAPS = [6e5, 8e5, 1e6, 1.5e6, 2e6]
navs = {}
ref = pd.read_csv(AG + 'long_s14/nav_paths_v3.csv.gz', index_col=0, parse_dates=True)
cmp = {}
for s in range(4):
    SG = T._signal(P, U, T.surge_rt('B2'), s, None)[0]
    SX = {x: mksig(EVS[x], s) for x in ('D', 'DA', 'Dn', 'DAn')}
    for cap in CAPS:
        key = f'{int(cap/1e4)}萬|+{s}'
        ef = sim(SG, cap)[0]; eh = sim(SG, cap / 2)[0]
        nv = {'E0': ef, 'C0': eh + cap / 2 * bench / bench.iloc[0]}
        for x, cc in (('D', 'C'), ('DA', 'CA'), ('Dn', 'Cn'), ('DAn', 'CAn')):
            h = sim(SX[x], cap / 2)[0]; nv[cc] = eh + h
            if x in ('D', 'Dn'): nv[x] = sim(SX[x], cap)[0]
        for c, v in nv.items():
            navs[f'{c}|{key}'] = v
            if f'{c}|{key}' in ref:
                cmp[f'{c}|{key}'] = float(np.nanmax(np.abs(v.round(2).to_numpy() - ref[f'{c}|{key}'].to_numpy())))
    lg('shift', s, 'done; max |diff| vs nav_paths so far', max(cmp.values()))
    del SG, SX; gc.collect()
lg('nav 到分比對（我的 vs nav_paths_v3）: n', len(cmp), 'max', max(cmp.values()))
keys = [f'{int(c/1e4)}萬|+{s}' for s in range(4) for c in CAPS]
def pair(a, b, w):
    A = np.array([cagr(navs[f'{a}|{k}'], w) for k in keys])
    Bv = np.array([cagr(bench, w)] * 20) if b == '0050' else np.array([cagr(navs[f'{b}|{k}'], w) for k in keys])
    dd_ = (A - Bv) * 100
    return dict(npos=int((dd_ > 1e-9).sum()), med=float(np.median(dd_)), medmed=float((np.median(A) - np.median(Bv)) * 100), medA=float(np.median(A) * 100))
RES = {'nav_cmp_max_abs': max(cmp.values()), 'pairs': {}}
for a, b in (('C', 'C0'), ('Cn', 'C0'), ('CA', 'C0'), ('CAn', 'C0'), ('C', 'E0'), ('Cn', 'E0'), ('D', '0050'), ('Dn', '0050'), ('C', 'Cn'), ('Dn', 'D')):
    RES['pairs'][f'{a}-{b}'] = {w: pair(a, b, w) for w in W}
for c in ('D', 'Dn', 'C', 'Cn', 'CA', 'E0', 'C0'):
    A = np.array([cagr(navs[f'{c}|{k}'], 'VA') for k in keys]); RES.setdefault('VA_med', {})[c] = float(np.median(A) * 100)
    A = np.array([cagr(navs[f'{c}|{k}'], 'TR') for k in keys]); RES.setdefault('TR_med', {})[c] = float(np.median(A) * 100)
RES['0050'] = {w: cagr(bench, w) * 100 for w in W}
# 2022 空頭
def bearpair(a, b):
    A = np.array([segdd(navs[f'{a}|{k}'], *B22) for k in keys])
    Bv = np.array([segdd(bench, *B22)] * 20) if b == '0050' else np.array([segdd(navs[f'{b}|{k}'], *B22) for k in keys])
    dd_ = (A - Bv) * 100
    return dict(n_shallower=int((dd_ > 1e-9).sum()), med=float(np.median(dd_)))
RES['bear2022'] = {f'{a}-{b}': bearpair(a, b) for a, b in (('C', 'C0'), ('Cn', 'C0'), ('D', '0050'), ('C', 'E0'))}
RES['bear2022_main'] = {c: segdd(navs[f'{c}|100萬|+0'], *B22) * 100 for c in ('C', 'C0', 'D', 'E0')}
# 判定（照 PREREG 第六節自寫）
def q2(c):
    p = RES['pairs'][f'{c}-C0']
    n = p['VA']['npos']
    if n >= 15: return '有補充價值' if (p['VA1']['med'] > 1e-9 and p['VA2']['med'] > 1e-9) else '有補充價值，但只靠一段'
    return '沒有補充價值' if n <= 5 else '不確定'
RES['Q2'] = {c: q2(c) for c in ('C', 'CA', 'Cn', 'CAn')}
elig = [c for c in ('C', 'CA', 'Cn', 'CAn') if RES['pairs'][f'{c}-C0']['TR']['npos'] >= 15 and RES['pairs'][f'{c}-C0']['TR']['med'] > 1e-9]
RES['train_eligible'] = elig
RES['train_selected'] = max(elig, key=lambda c: RES['pairs'][f'{c}-C0']['TR']['med']) if elig else None
bva = cagr(bench, 'VA')
for x in ('D', 'Dn'):
    A = np.array([cagr(navs[f'{x}|{k}'], 'VA') for k in keys])
    RES.setdefault('Q1', {})[x] = dict(med=float(np.median(A) * 100), n_above=int((A > bva).sum()), main_full_diff=(cagr(navs[f'{x}|100萬|+0'], 'FULL') - cagr(bench, 'FULL')) * 100)
# 拿掉最好一年（每條路徑；該年 C 對 C0 的日對數報酬差設 0）
def dropbest(c):
    rows = []
    for k in keys:
        a = navs[f'{c}|{k}'].loc[W['FULL'][0]:]; b = navs[f'C0|{k}'].loc[W['FULL'][0]:]
        x = np.log(a).diff().iloc[1:] - np.log(b).diff().iloc[1:]
        y = x.groupby(x.index.year).sum(); best = int(y.idxmax())
        x2 = x.where(x.index.year != best, 0.0)
        alt = pd.Series(b.to_numpy() * np.exp(np.r_[0, x2.cumsum().to_numpy()]), index=b.index)
        rows.append(((cagr(alt, 'VA') - cagr(b, 'VA')) * 100, best, (cagr(alt, 'FULL') - cagr(b, 'FULL')) * 100))
    v = np.array([r[0] for r in rows])
    return dict(VA_med=float(np.median(v)), VA_npos=int((v > 1e-9).sum()), best_years=pd.Series([r[1] for r in rows]).value_counts().to_dict())
RES['drop_best'] = {c: dropbest(c) for c in ('C', 'Cn')}
# 主路徑逐年 C−C0
a = navs['C|100萬|+0'].loc[W['FULL'][0]:]; b = navs['C0|100萬|+0'].loc[W['FULL'][0]:]
x = np.log(a).diff().iloc[1:] - np.log(b).diff().iloc[1:]; y = (x.groupby(x.index.year).sum() * 100)
RES['C_C0_main_by_year'] = {int(k): round(float(v), 2) for k, v in y.items()}; RES['C_C0_main_total'] = float(y.sum())
# DSR（自算 Sharpe／偏態／峰度，套 longlib.dsr 公式；N＝4,390 與 4,398）
def dsrw(nav, w, N):
    s = nav.loc[W[w][0]:W[w][1]]; r = s.pct_change().iloc[1:]
    sr = r.mean() / r.std(ddof=1) * math.sqrt(245)
    sk = float(((r - r.mean()) ** 3).mean() / r.std(ddof=0) ** 3); ku = float(((r - r.mean()) ** 4).mean() / r.std(ddof=0) ** 4)
    return dict(sharpe=float(sr), dsr=float(LB.dsr(sr, len(r), N, sk, ku, 0.25)))
RES['dsr'] = {c: {w: {N: dsrw(navs[f'{c}|100萬|+0'], w, N) for N in (4390, 4398)} for w in ('VA', 'FULL')} for c in ('E0', 'D', 'Dn', 'C', 'Cn')}
# 主路徑分段表
RES['main_table'] = {c: {w: round(cagr(navs[f'{c}|100萬|+0'], w) * 100, 2) for w in W} for c in ('E0', 'D', 'Dn', 'C', 'Cn', 'CA', 'CAn', 'C0')}
# A0：E0 主路徑 vs long_base_v3
base = LB.load_base('v3', 'strict')
bc = base['navC'] if hasattr(base, 'columns') else base
e = navs['E0|100萬|+0']; com = e.index.intersection(bc.index)
RES['A0_E0_vs_base_max_abs_cent'] = float(np.abs(e.loc[com].round(2) - bc.loc[com].round(2)).max()); RES['A0_ndays'] = int(len(com)); RES['A0_final'] = float(e.iloc[-1])
json.dump(RES, open(OUT + 'm2_out.json', 'w'), ensure_ascii=False, indent=1, default=str)
lg('done', json.dumps({k: RES[k] for k in ('Q2', 'train_eligible', 'train_selected', 'A0_E0_vs_base_max_abs_cent', 'A0_ndays', 'A0_final')}, ensure_ascii=False))
