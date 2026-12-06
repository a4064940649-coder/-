#!/usr/bin/env python3
"""MON-20 監控員獨立重跑 LONG-S42（不 import run_long_s42.py）。python3 -I -B m1_rerun.py
只用引擎 longtool（panel、surge_rt、K.surge 取 Rv、_signal、simulate_lt、bench_nav、_set_version）；
自寫：z 值、FPM 表、VIS 遮罩、A_D 訊號列、δ、外推、HALF、分段年化（245 日／日曆天）、MDD、七段、完整水下期。
淨值暫存 scratchpad/mon20_s42/navs.npz；摘要寫 monitor/m1_out.json。"""
import sys, json, time, math, gc, resource
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
S42 = H.parent
AG = S42.parent
TMP = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon20_s42'); TMP.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                    # noqa: E402
cslib = T.cslib
t00 = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
OUT = {}

P, U = T.panel()
RT0 = T.surge_rt('B2'); Z0 = RT0['S']; av0 = RT0['av']
F, _ = T.K.surge(P, 'B2'); Rv = F['Rv']; del F; gc.collect()
bench = T.bench_nav()
IDXP = P.IDX
months = list(Z0.index)
print('load', round(time.time() - t00), rss(), flush=True)

# ---------------- 自寫 z（前 24 個月、不含當月、全要有值、ddof=1、σ 門檻同引擎文件）
def zrow(D, i, w=24):
    V = D[i - w:i]
    full = np.isfinite(V).all(axis=0)
    with np.errstate(invalid='ignore'):
        mu = V.mean(axis=0); sd = np.sqrt(((V - mu) ** 2).sum(axis=0) / (w - 1)); sc = np.abs(V).mean(axis=0)
        pos = full & np.isfinite(sd) & (sd > 1e-9 * (sc + 1e-12))
        return np.where(pos & np.isfinite(D[i]), (D[i] - mu) / np.where(pos, sd, 1.0), np.nan)

RvA = Rv.to_numpy(float)
D0 = RvA - np.vstack([np.full((12, RvA.shape[1]), np.nan), RvA[:-12]])
yr = np.array([m.year for m in Rv.index]); D0[yr == 2013] = np.nan
assert list(Rv.index) == months and list(Rv.columns) == list(Z0.columns)
i16 = months.index(pd.Period('2016-01', 'M'))
Zme = np.vstack([zrow(D0, i) for i in range(i16, len(months))])
Zb = Z0.to_numpy()[i16:]
OUT['z_own_vs_B2_2016on'] = dict(nan_same=bool(np.array_equal(np.isnan(Zme), np.isnan(Zb))), maxdiff=float(np.nanmax(np.abs(Zme - Zb))))
print('z', OUT['z_own_vs_B2_2016on'], flush=True)

# ---------------- FPM（S39：FP 與 CUR 都有值的格子換首次值，FP≤0 → NaN；只換 D 第 m 列）
fp = pd.read_csv(AG / 's39_first_print_revenue' / 'data' / 'first_print.csv.gz', dtype={'code': str})
fp = fp[fp['code'].isin(set(map(str, P.COLS)))]
fp['m'] = pd.PeriodIndex(fp['ym'], freq='M')
FPMON = pd.period_range('2024-06', '2026-09', freq='M')
cols = list(Z0.columns); ci = {c: j for j, c in enumerate(cols)}; ri = {m: i for i, m in enumerate(months)}
S_FPM = Z0.to_numpy(copy=True)
cnt = dict(changed_value=0, fp_le0_to_nan=0, equal=0, has=0)
chg_rows = []
for m in FPMON:
    if m not in ri:
        continue
    i = ri[m]
    sub = fp[fp['m'] == m]
    row = RvA[i].copy()
    for c, v in zip(sub['code'], sub['FP']):
        j = ci.get(c)
        if j is None or not np.isfinite(RvA[i, j]) or not np.isfinite(v):
            continue
        cnt['has'] += 1
        if v <= 0:
            row[j] = np.nan; cnt['fp_le0_to_nan'] += 1; chg_rows.append((str(m), c, float(RvA[i, j]), float(v)))
        elif v != RvA[i, j]:
            row[j] = v; cnt['changed_value'] += 1; chg_rows.append((str(m), c, float(RvA[i, j]), float(v)))
        else:
            cnt['equal'] += 1
    Dm = D0.copy(); Dm[i] = row - RvA[i - 12]
    S_FPM[i] = zrow(Dm, i)
S_FPM = pd.DataFrame(S_FPM, index=Z0.index, columns=Z0.columns)
OUT['fpm_counts'] = cnt
OUT['fpm_changed_cells_total'] = cnt['changed_value'] + cnt['fp_le0_to_nan']
OUT['fpm_pre2024_06_identical'] = bool(np.array_equal(S_FPM.to_numpy()[:ri[pd.Period('2024-06', 'M')]], Z0.to_numpy()[:ri[pd.Period('2024-06', 'M')]], equal_nan=True))
OUT['fpm_rows_changed_z_cells'] = int((~np.isclose(S_FPM.to_numpy(), Z0.to_numpy(), equal_nan=True, rtol=0, atol=0)).sum())
cr = pd.DataFrame(chg_rows, columns=['m', 'code', 'cur', 'fp'])
cr['ratio'] = cr['fp'] / cr['cur']
OUT['fpm_ratio_quantiles'] = cr['ratio'].quantile([0, .05, .25, .5, .75, .95, 1]).round(4).to_dict()
cr.to_csv(H / 'm1_fpm_changed_cells.csv', index=False)
print('FPM', cnt, OUT['fpm_changed_cells_total'], flush=True)

# ---------------- A_D 與 VIS
def avD(D):
    return {m: int(np.searchsorted(IDXP.values, np.datetime64((m + 1).to_timestamp() + pd.Timedelta(days=D - 1)), side='left')) + 1 for m in months}

A = {D: avD(D) for D in (10, 11, 12, 13, 15)}
OUT['A10_vs_base_av_diff'] = sorted(str(m) for m in months if A[10][m] != av0[m])
AVD = {D: {m: max(A[D][m], av0[m]) for m in months} for D in A}
VC = pd.read_csv(AG / 's40_revenue_deadline_pit' / 'data' / 'visibility_cells.csv', dtype={'code': str})
VC = VC[VC['cat'].isin(['LATE_SURE', 'UNSEEN_LATE', 'LATE_LEGAL', 'LATE_GAP'])]
CAL = pd.read_csv(AG / 's40_revenue_deadline_pit' / 'data' / 'deadline_calendar.csv').set_index('rev_month')['deadline_ins15']

def hidden(av, shift):
    out = []
    for _, r in VC.iterrows():
        m = pd.Period(r['rev_month'], 'M'); k = av[m] + shift
        if k >= P.T:
            continue
        sd = IDXP[k]
        if pd.notna(r['T']):
            if pd.Timestamp(r['T']).tz_convert('Asia/Taipei').date() <= sd.date():
                continue
        elif bool(r['ins15']) and pd.notna(CAL.get(r['rev_month'])) and pd.Timestamp(str(CAL[r['rev_month']])[:10]) <= sd:
            continue
        out.append((m, r['code']))
    return out

def masked(S, cells):
    a = S.to_numpy(copy=True); n = 0
    for m, c in cells:
        if m in ri and c in ci:
            a[ri[m], ci[c]] = np.nan; n += 1
    return pd.DataFrame(a, index=S.index, columns=S.columns), n

NC = {}
def RT(var, D, s):
    if var == 'NOFIX':
        return dict(S=Z0, av=A[10])
    S = S_FPM if var in ('FPM', 'COMB') else Z0
    if var in ('VIS', 'COMB'):
        cells = hidden(AVD[D], s)
        S, n = masked(S, cells); NC[f'{var}|A{D}|+{s}'] = n
        NC[f'cells|{var}|A{D}|+{s}'] = [(str(m), c) for m, c in cells]
    return dict(S=S, av=AVD[D])

def signal(var, D, s):
    old = cslib.INS15_MASK
    try:
        if var == 'NOFIX':
            cslib.INS15_MASK = False
        S2, _, sg = T._signal(P, U, RT(var, D, s), s, None)
    finally:
        cslib.INS15_MASK = old
    lists = {int(x['k']): list(x['targets']) for x in S2['info']}
    del sg
    return S2, lists

def sim(S2, cap, cm, xs, ver):
    T._set_version(ver)
    nav, lg, st = T.simulate_lt(P, S2, U, cost=dict(cmult=float(cm), xslip=float(xs), oddx=0.0), capital=cap, cap_pct=0.05, sat_w=0.7, sizing='W10',
                                lock=False, band=0.10, slots=10, ndiv=None, idle='e50', H=None)
    return nav

CAPS = (6e5, 8e5, 1e6, 1.5e6, 2e6); SH = (0, 1, 2, 3)
JOBS = [('v3', 'CUR', (10,), [(1, .003), (1.25, .003), (2, .003)]),
        ('v3', 'CUR', (11, 12, 13, 15), [(1, .003)]),
        ('v3', 'FPM', (10, 11, 12, 13, 15), [(1, .003), (1, .004)]),
        ('v3', 'VIS', (10,), [(1, .003)]),
        ('v3', 'COMB', (10, 11, 12, 13, 15), [(1, .003), (1, .004), (1, .005), (1.25, .004), (2, .004)]),
        ('v3', 'NOFIX', (10,), [(1, .003)]),
        ('v2', 'CUR', (10,), [(1, .003)]),
        ('v2', 'COMB', (10, 11, 12, 13, 15), [(1, .003), (1, .004)])]
NAV = {}; LISTS = {}
for ver, var, Ds, costs in JOBS:
    for D in Ds:
        for s in SH:
            S2, lists = signal(var, D, s)
            if ver == 'v3':
                LISTS[f'{var}|A{D}|+{s}'] = lists
            for cm, xs in costs:
                if ver == 'v2' and var == 'COMB' and D != 10 and xs == .003:
                    continue
                for cap in CAPS:
                    NAV[f'{ver}|{var}|{cm}|{xs}|A{D}|{int(cap/1e4)}|+{s}'] = sim(S2, cap, cm, xs, ver).to_numpy()
            del S2
        gc.collect()
    print('done', ver, var, len(NAV), round(time.time() - t00), rss(), flush=True)
IDX = bench.index
np.savez_compressed(TMP / 'navs.npz', **{k.replace('|', '#'): v for k, v in NAV.items()})

# 標準路徑 vs base
b3 = pd.read_csv(AG / 'long_base_v3' / 'base_daily_v3.csv.gz', index_col=0, parse_dates=True)['navC']
std = NAV['v3|CUR|1|0.003|A10|100|+0']
OUT['std_vs_base_cents_equal'] = bool(len(std) == len(b3) and (np.round(std, 2) == np.round(b3.to_numpy(), 2)).all())

# ---------------- 名單比較：VIS／COMB 遮罩格有沒有進名單；VIS 與 CUR 名單、淨值是否相同
vis_eq = {}
for s in SH:
    vis_eq[s] = LISTS[f'VIS|A10|+{s}'] == LISTS[f'CUR|A10|+{s}']
OUT['VIS_lists_equal_CUR_ON'] = vis_eq
OUT['VIS_nav_equal_CUR_ON_20'] = all(np.array_equal(NAV[f'v3|VIS|1|0.003|A10|{c}|+{s}'], NAV[f'v3|CUR|1|0.003|A10|{c}|+{s}']) for c in (60, 80, 100, 150, 200) for s in SH)
le = {}
for D in (10, 11, 12, 13, 15):
    for s in SH:
        le[f'A{D}+{s}'] = LISTS[f'COMB|A{D}|+{s}'] == LISTS[f'FPM|A{D}|+{s}']
OUT['COMB_lists_equal_FPM_all_D'] = le
OUT['COMB_nav_equal_FPM_LATE_0.4_100'] = sum(np.array_equal(NAV[f'v3|COMB|1|0.004|A{D}|{c}|+{s}'], NAV[f'v3|FPM|1|0.004|A{D}|{c}|+{s}'])
                                             for D in (10, 11, 12, 13, 15) for c in (60, 80, 100, 150, 200) for s in SH)
OUT['n_masked'] = {k: v for k, v in NC.items() if not k.startswith('cells')}
# 遮罩格在 CUR 下的 L_MA 名次（是否本來就排不上）
sc = []
for s in SH:
    for m, c in NC[f'cells|COMB|A10|+{s}']:
        z = S_FPM.loc[pd.Period(m, 'M'), c] if c in ci else np.nan
        sc.append(z)
sc = np.array(sc, float)
OUT['masked_cells_z_A10'] = dict(n=int(len(sc)), n_finite=int(np.isfinite(sc).sum()), max=float(np.nanmax(sc)) if np.isfinite(sc).any() else None)
# FPM 名單在哪些月份與 CUR 不同（A10 位移 0）
fl = LISTS['FPM|A10|+0']; cl = LISTS['CUR|A10|+0']
OUT['FPM_vs_CUR_list_diff_dates_A10s0'] = [str(IDXP[k].date()) for k in sorted(fl) if set(fl[k]) != set(cl.get(k, []))]

# ---------------- 指標
def bounds(a, b):
    a0 = pd.Period(a, 'M').to_timestamp(); b1 = pd.Period(b, 'M').to_timestamp(how='end')
    inw = (IDX >= a0) & (IDX <= b1)
    i0 = np.flatnonzero(inw)[0]; i1 = np.flatnonzero(inw)[-1]
    base = i0 - 1 if i0 > 0 else 0
    return base, i1

def cagr(a, seg, cal=False):
    b0, b1 = bounds(*seg)
    n = b1 - b0
    g = a[b1] / a[b0]
    if cal:
        return g ** (365.25 / (IDX[b1] - IDX[b0]).days) - 1
    return g ** (245 / n) - 1

def mdd(x):
    return float((x / np.maximum.accumulate(x) - 1).min())

BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'), '2018': ('2018-01-01', '2018-12-31'),
         '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'), '2024-07～2025-04': ('2024-07-01', '2025-04-30')}

def uw(a, w):
    s = pd.Series(a, index=IDX)
    x = s.loc[w[0]:w[1]].to_numpy(); xi = s.loc[w[0]:w[1]].index
    dd = x / np.maximum.accumulate(x) - 1; tr = int(np.argmin(dd)); pk = int(np.argmax(x[:tr + 1]))
    gpk = IDX.get_loc(xi[pk]); pv = a[gpk]
    after = np.flatnonzero(a[gpk + 1:] >= pv)
    end = gpk + 1 + after[0] if len(after) else len(a) - 1
    return float(a[gpk:end + 1].min() / pv - 1)

SEG = {'全期': ('2008-01', '2026-10'), '訓練': ('2008-01', '2018-12'), '驗證': ('2019-01', '2026-10'), '2019～2023': ('2019-01', '2023-12'),
       '2024起': ('2024-01', '2026-10'), '參考窗2024-07起': ('2024-07', '2026-10'), 'DATA05_2010～2018': ('2010-01', '2018-12')}

def met(a):
    o = {f'CAGR|{k}': cagr(a, v) for k, v in SEG.items()}
    o['CAGRcal|全期'] = cagr(a, SEG['全期'], True); o['CAGRcal|驗證'] = cagr(a, SEG['驗證'], True)
    o['maxDD'] = mdd(a)
    s = pd.Series(a, index=IDX)
    for k, w in BEARS.items():
        o[f'bear|{k}'] = mdd(s.loc[w[0]:w[1]].to_numpy()); o[f'uw|{k}'] = uw(a, w)
    return o

def keys(ver, var, cm, xs, tm):
    Ds = (10,) if tm == 'ON' else (10, 11, 12, 13, 15)
    return [f'{ver}|{var}|{cm}|{xs}|A{D}|{c}|+{s}' for D in Ds for s in SH for c in (60, 80, 100, 150, 200)]

def delta(ver):
    d = [math.log1p(cagr(NAV[k], SEG['參考窗2024-07起'])) - math.log1p(cagr(NAV[k.replace('|COMB|', '|CUR|')], SEG['參考窗2024-07起'])) for k in keys(ver, 'COMB', 1, .003, 'ON')]
    return float(np.median(d)), float(min(d)), float(max(d)), int(sum(x < 0 for x in d))

DL = {v: delta(v) for v in ('v3', 'v2')}
dF = [math.log1p(cagr(NAV[k], SEG['參考窗2024-07起'])) - math.log1p(cagr(NAV[k.replace('|FPM|', '|CUR|')], SEG['參考窗2024-07起'])) for k in keys('v3', 'FPM', 1, .003, 'ON')]
OUT['delta'] = dict(v3=DL['v3'], v2=DL['v2'], v3_FPM_only=float(np.median(dF)))
print('delta', OUT['delta'], flush=True)
EXEND = np.flatnonzero(IDX <= pd.Timestamp('2024-06-28'))[-1]

def extrap(a, d, k):
    if k == 0 or d >= 0:
        return a
    r = a[1:] / a[:-1]
    r[:EXEND] *= math.exp(k * d / 245)        # r[i] 是第 i+1 天的毛報酬；第 1～EXEND 天
    return np.concatenate([[a[0]], a[0] * np.cumprod(r)])

ym = np.array([d.year * 12 + d.month for d in IDX])
def half(a, h, m0='2008-02', m1='2026-10'):
    p0 = pd.Period(m0, 'M'); p1 = pd.Period(m1, 'M')
    last = np.r_[np.flatnonzero(np.diff(ym) != 0), len(ym) - 1]                 # 各月最後一天
    mym = ym[last]
    e = bench.to_numpy()
    rs = a[last][1:] / a[last][:-1] - 1; rb = e[last][1:] / e[last][:-1] - 1; my = mym[1:]
    sel = (my >= p0.year * 12 + p0.month) & (my <= p1.year * 12 + p1.month)
    db = float((rs[sel] - rb[sel]).mean())
    nd = int(((ym >= p0.year * 12 + p0.month) & (ym <= p1.year * 12 + p1.month)).sum())
    c = h * db * int(sel.sum()) / nd
    r = a[1:] / a[:-1] - 1 - c
    return np.concatenate([[a[0]], a[0] * np.cumprod(1 + r)]), db

def summ(ver, var, cm, xs, tm, k=None, h=None, m0='2008-02'):
    rows = []; dbs = []; navs = {}
    for kk in keys(ver, var, cm, xs, tm):
        a = NAV[kk]
        if k:
            a = extrap(a, DL[ver][0], k)
        if h:
            a, db = half(a, h, m0); dbs.append(db)
        rows.append(met(a)); navs[kk] = a
    df = pd.DataFrame(rows)
    o = {c: dict(median=float(df[c].median()), p10=float(np.percentile(df[c], 10))) for c in df.columns}
    if dbs:
        o['dbar'] = dict(median=float(np.median(dbs)), min=float(min(dbs)))
    return o, navs

SC = {'S1_CUR_ON_0.3': ('v3', 'CUR', 1, .003, 'ON'), 'S2_FPM_ON_0.3': ('v3', 'FPM', 1, .003, 'ON'), 'VIS_ON_0.3': ('v3', 'VIS', 1, .003, 'ON'),
      'S3_COMB_ON_0.3': ('v3', 'COMB', 1, .003, 'ON'), 'S4_COMBX_ON_0.3（樂觀）': ('v3', 'COMB', 1, .003, 'ON', 1), 'S5_COMBX_ON_0.4': ('v3', 'COMB', 1, .004, 'ON', 1),
      'S6_中性': ('v3', 'COMB', 1, .004, 'LATE', 1), 'S7_中性打一半': ('v3', 'COMB', 1, .004, 'LATE', 1, .5),
      '保守（0.5%＋晚＋HALF）': ('v3', 'COMB', 1, .005, 'LATE', 1, .5), '下限ZERO': ('v3', 'COMB', 1, .004, 'LATE', 1, 1.0),
      'COMBX_ON_0.5': ('v3', 'COMB', 1, .005, 'ON', 1), 'COMBX_LATE_0.5': ('v3', 'COMB', 1, .005, 'LATE', 1),
      'NOFIX_ON_0.3（參考）': ('v3', 'NOFIX', 1, .003, 'ON'),
      '敏感_外推k0_中性': ('v3', 'COMB', 1, .004, 'LATE', 0), '敏感_外推k0_中性打一半': ('v3', 'COMB', 1, .004, 'LATE', 0, .5),
      '敏感_外推k2_中性': ('v3', 'COMB', 1, .004, 'LATE', 2), '敏感_外推k2_中性打一半': ('v3', 'COMB', 1, .004, 'LATE', 2, .5),
      '敏感_dbar2016_中性打一半': ('v3', 'COMB', 1, .004, 'LATE', 1, .5, '2016-02'), '敏感_dbar2019_中性打一半': ('v3', 'COMB', 1, .004, 'LATE', 1, .5, '2019-01'),
      '成本x1.25_中性': ('v3', 'COMB', 1.25, .004, 'LATE', 1), '成本x1.25_中性打一半': ('v3', 'COMB', 1.25, .004, 'LATE', 1, .5),
      '成本x2_中性': ('v3', 'COMB', 2, .004, 'LATE', 1), '成本x2_中性打一半': ('v3', 'COMB', 2, .004, 'LATE', 1, .5),
      '成本x1.25_CUR_ON': ('v3', 'CUR', 1.25, .003, 'ON'), '成本x2_CUR_ON': ('v3', 'CUR', 2, .003, 'ON'),
      'v2_CUR_ON_0.3': ('v2', 'CUR', 1, .003, 'ON'), 'v2_中性': ('v2', 'COMB', 1, .004, 'LATE', 1), 'v2_中性打一半': ('v2', 'COMB', 1, .004, 'LATE', 1, .5)}
RES = {}; N6 = None
for n, sp in SC.items():
    ver, var, cm, xs, tm = sp[:5]; k = sp[5] if len(sp) > 5 else None; h = sp[6] if len(sp) > 6 else None; m0 = sp[7] if len(sp) > 7 else '2008-02'
    RES[n], navs = summ(ver, var, cm, xs, tm, k, h, m0)
    if n == 'S6_中性':
        N6 = navs
    if n == 'S1_CUR_ON_0.3':
        N1 = navs
OUT['summary'] = RES
OUT['std_metrics'] = met(std)
OUT['e0050'] = met(bench.to_numpy())

# nav_paths_v3.csv.gz 對照（研究員中性 100 條＋現行 20 條）
NP = pd.read_csv(S42 / 'nav_paths_v3.csv.gz', index_col=0, parse_dates=True)
mx = 0.0; nmiss = 0
for col in NP.columns:
    nm, kk = col.split('|', 1)
    src = N6 if nm == 'S6_中性' else N1
    if kk not in src:
        nmiss += 1; continue
    mx = max(mx, float(np.abs(np.round(src[kk], 2) - NP[col].to_numpy()).max()))
OUT['navfile_check'] = dict(n_cols=int(NP.shape[1]), n_missing=nmiss, max_abs_diff_yuan=mx)

# 配對效果（COMB 0.3% 原始淨值）
PE = {}
for sg in ('全期', '訓練', '驗證'):
    on3 = keys('v3', 'COMB', 1, .003, 'LATE')
    pd_ = lambda ka, kb: float(np.median([(cagr(NAV[a], SEG[sg]) - cagr(NAV[b], SEG[sg])) * 100 for a, b in zip(ka, kb)]))
    PE[sg] = {'滑價0.4−0.3': pd_(keys('v3', 'COMB', 1, .004, 'LATE'), on3), '滑價0.5−0.4': pd_(keys('v3', 'COMB', 1, .005, 'LATE'), keys('v3', 'COMB', 1, .004, 'LATE'))}
    a10 = [x for x in on3 if '|A10|' in x]
    for D in (11, 12, 13, 15):
        PE[sg][f'A{D}−A10'] = pd_([x.replace('|A10|', f'|A{D}|') for x in a10], a10)
    PE[sg]['NOFIX−CUR'] = pd_(keys('v3', 'NOFIX', 1, .003, 'ON'), keys('v3', 'CUR', 1, .003, 'ON'))
    PE[sg]['2024起FPM−CUR配對'] = None
PE['2024起_FPM−CUR配對'] = float(np.median([(cagr(NAV[a], SEG['2024起']) - cagr(NAV[a.replace('|FPM|', '|CUR|')], SEG['2024起'])) * 100 for a in keys('v3', 'FPM', 1, .003, 'ON')]))
OUT['paired'] = PE
OUT['runtime_s'] = round(time.time() - t00); OUT['maxrss_mb'] = rss(); OUT['n_sim'] = len(NAV)
(H / 'm1_out.json').write_text(json.dumps(OUT, ensure_ascii=False, indent=1, default=str))
print('END', OUT['runtime_s'], OUT['maxrss_mb'], len(NAV), flush=True)
