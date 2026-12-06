#!/usr/bin/env python3
"""LONG-S42：S42「實盤可預期報酬（四項打折疊加）」2008～2026 長期版。規格＝同資料夾 PREREG.txt（寫在本程式之前）。
用法：python3 -I -B run_long_s42.py DRY   （結構檢查：只印通過與否、格數、秒數、記憶體；輸出到 scratchpad/long_s42/）
      python3 -I -B run_long_s42.py RUN   （正式，只跑一次；寫 results.json、nav_paths_v3.csv.gz）
只讀 import agents/long_tool/longtool.py（→ s75lib、s10lib、cslib、longlib）；不改任何既有檔、不用掛勾、不連網。"""
import sys, json, time, math, gc, resource, hashlib
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
AG = H.parent
TMP = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/long_s42')
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                         # noqa: E402
from longtool import K, s10lib, cslib, LB                    # noqa: E402
s17lib = K.s17lib

MODE = sys.argv[1] if len(sys.argv) > 1 else 'DRY'
assert MODE in ('DRY', 'RUN')
OUT = H if MODE == 'RUN' else TMP
TMP.mkdir(parents=True, exist_ok=True)
t00 = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
LOG = []


def say(*a):
    s = ' '.join(str(x) for x in a)
    print(s, flush=True); LOG.append(s)


FP_CSV = AG / 's39_first_print_revenue' / 'data' / 'first_print.csv.gz'
VIS_CSV = AG / 's40_revenue_deadline_pit' / 'data' / 'visibility_cells.csv'
CAL_CSV = AG / 's40_revenue_deadline_pit' / 'data' / 'deadline_calendar.csv'
BASE = AG / 'long_base_v3'
TZ = 'Asia/Taipei'
LATE_PM = ['LATE_SURE', 'UNSEEN_LATE', 'LATE_LEGAL', 'LATE_GAP']        # = s40lib.LATE_PM
FP_MONTHS = list(pd.period_range('2024-06', '2026-09', freq='M'))      # = s39lib.MONTHS
FAM_D = (10, 11, 12, 13, 15)
CAPS = (6e5, 8e5, 1e6, 1.5e6, 2e6)
SHIFTS = (0, 1, 2, 3)
EXTRAP_END = pd.Timestamp('2024-06-28')                                 # 可得窗 W 的基底日（含）以前外推
SEGS = {'全期': ('2008-01', '2026-10'), '訓練': ('2008-01', '2018-12'), '驗證': ('2019-01', '2026-10'),
        '2019～2023': ('2019-01', '2023-12'), '2024起': ('2024-01', '2026-10'), '參考窗2024-07起': ('2024-07', '2026-10'),
        'DATA05_2010～2018': ('2010-01', '2018-12')}
S46 = dict(val_med=0.4174, val_p10=0.3691, full_med=0.2049, full_p10=0.1819, cur_val=0.4728, cur_full=0.2264)
ACCV = dict(full_cagr=0.2344, full_mdd=-0.4991, cur20_val=0.4728, cur20_full=0.2264)

COST = lambda cm, xs: dict(cmult=float(cm), xslip=float(xs), oddx=0.0)
assert T.COSTS['strict'] == COST(1.0, 0.003) and T.COSTS['strict_x2'] == COST(2.0, 0.003), '成本常數與 PREREG 不符'

# ---------------------------------------------------------------- 載入
P, U = T.panel()
RT0 = T.surge_rt('B2')
F, RTb = K.surge(P, 'B2')
assert RTb['S'].equals(RT0['S']) and RTb['av'] == RT0['av']
Rv = F['Rv']; Z0 = RT0['S']; av0 = RT0['av']
del F, RTb; gc.collect()
bench = T.bench_nav()
months = list(Z0.index)
say('載入', f'{time.time()-t00:.0f}s', rss(), 'MB')


def av_family(D):
    """A_D：營收月 m 的次月第 D 日（含）起第一個交易日；訊號列＝該日列號＋1（同 s42lib.av_family）。"""
    out = {}
    for m in months:
        d = (m + 1).to_timestamp() + pd.Timedelta(days=D - 1)
        out[m] = int(np.searchsorted(P.IDX.values, np.datetime64(d), side='left')) + 1
    return out


A10 = av_family(10)
diff_m = sorted(str(m) for m in months if A10[m] != av0[m])
ACC = {}
ACC['A2_av_diff_months'] = diff_m
ACC['A2_ok'] = bool(diff_m == ['2019-01', '2023-03'] and all(av0[pd.Period(m, 'M')] > A10[pd.Period(m, 'M')] for m in diff_m))
AVD = {D: {m: max(a, av0[m]) for m, a in av_family(D).items()} for D in FAM_D}
assert AVD[10] == av0

# ---------------------------------------------------------------- (1) FPM 表
fp = pd.read_csv(FP_CSV, dtype={'code': str}); fp['m'] = pd.PeriodIndex(fp['ym'], freq='M')
fpd = fp[fp['code'].isin(set(P.COLS)) & fp['m'].isin(set(Rv.index))]
piv = fpd.pivot(index='m', columns='code', values='FP').reindex(index=Rv.index, columns=Rv.columns)
has = piv.notna() & Rv.notna()
FPv = piv.where(piv > 0)
D0 = Rv - Rv.shift(12); D0[D0.index.year == 2013] = np.nan
Zm, _ = s17lib.zscore(D0, 24, 'mean')
r16 = Zm.index >= pd.Period('2016-01', 'M')
a_, b_ = Zm.loc[r16].to_numpy(), Z0.loc[r16].to_numpy()
ACC['A3_z_nan_same'] = bool(np.array_equal(np.isnan(a_), np.isnan(b_)))
ACC['A3_z_maxdiff'] = float(np.nanmax(np.abs(a_ - b_)))
S_FPM = Z0.copy()
n_fp_cells = 0
for m in FP_MONTHS:
    if m not in Rv.index:
        continue
    i = Rv.index.get_loc(m)
    hi = has.iloc[i]
    rowR = Rv.iloc[i].where(~hi, FPv.iloc[i])
    n_fp_cells += int((hi & (FPv.iloc[i] != Rv.iloc[i])).sum())
    D1 = D0.copy(); D1.iloc[i] = rowR - Rv.iloc[i - 12]
    Z1, _ = s17lib.zscore(D1, 24, 'mean')
    S_FPM.iloc[i] = Z1.iloc[i].to_numpy()
del D1, Z1, Zm, a_, b_; gc.collect()
pre = S_FPM.index < pd.Period('2024-06', 'M')
ACC['A3_fpm_pre_identical'] = bool(np.array_equal(S_FPM.loc[pre].to_numpy(), Z0.loc[pre].to_numpy(), equal_nan=True))
ACC['A3_ok_tables'] = bool(ACC['A3_z_nan_same'] and ACC['A3_z_maxdiff'] <= 1e-12 and ACC['A3_fpm_pre_identical'])
say('FPM 表', f'改值格數 {n_fp_cells}', f'{time.time()-t00:.0f}s')

# ---------------------------------------------------------------- (2) VIS 遮罩（同 s42lib.Late.cells）
VC = pd.read_csv(VIS_CSV, dtype={'code': str})
VC = VC[VC['cat'].isin(LATE_PM)].copy()
CAL = pd.read_csv(CAL_CSV).set_index('rev_month')


def vis_cells(av, shift):
    out = []
    for r in VC.itertuples():
        m = pd.Period(r.rev_month, 'M')
        k = av[m] + shift
        if k >= P.T:
            continue
        sd = P.IDX[k]
        send = pd.Timestamp(sd.date()).tz_localize(TZ) + pd.Timedelta(hours=23, minutes=59, seconds=59)
        if isinstance(r.T, str):
            if pd.Timestamp(r.T) <= send:
                continue
        elif r.ins15 and isinstance(CAL.loc[r.rev_month].get('deadline_ins15'), str):
            if pd.Timestamp(CAL.loc[r.rev_month, 'deadline_ins15'][:10]) <= sd:
                continue
        out.append((m, r.code))
    return out


def mask_nan(S, cells):
    A = S.to_numpy(copy=True)
    ci = {c: j for j, c in enumerate(S.columns)}; ri = {m: i for i, m in enumerate(S.index)}
    n = 0
    for m, c in cells:
        if m in ri and c in ci:
            A[ri[m], ci[c]] = np.nan; n += 1
    return pd.DataFrame(A, index=S.index, columns=S.columns), n


NCELL = {}


def make_RT(var, D, shift):
    if var == 'NOFIX':
        return dict(S=Z0, av=A10)
    S = S_FPM if var in ('FPM', 'COMB') else Z0
    av = AVD[D]
    if var in ('VIS', 'COMB'):
        S, n = mask_nan(S, vis_cells(av, shift))
        NCELL[f'{var}|A{D}|+{shift}'] = n
    return dict(S=S, av=av)


# ---------------------------------------------------------------- 引擎包裝（逐行同 T.run 的核心，不用掛勾）
def sim(S2, cap, cost, version):
    T._set_version(version)
    nav, lg, st = T.simulate_lt(P, S2, U, cost=cost, capital=cap, cap_pct=0.05, sat_w=0.7, sizing='W10', lock=False, band=0.10, slots=10,
                                ndiv=None, idle='e50', H=None)
    return nav, int((lg['why'] != 'open_end').sum())


def signal(RT, shift, nofix=False):
    old = cslib.INS15_MASK
    try:
        if nofix:
            cslib.INS15_MASK = False
        sg = s10lib.make_signal_s10(P, U, RT, shift=shift)
    finally:
        cslib.INS15_MASK = old
    S2, ekw = s10lib.variant_S(sg, 'E0'); assert not ekw
    del sg
    return S2


def run_one(var, D, shift, cap, cost, version='v3'):
    S2 = signal(make_RT(var, D, shift), shift, nofix=(var == 'NOFIX'))
    return sim(S2, cap, cost, version)


# ---------------------------------------------------------------- 驗收 A0／A0b／A0c／A3（COMB 前段）
b3 = LB.load_base('v3'); b3x2 = LB.load_base('v3', 'x2'); b2 = LB.load_base('v2')
nav_std, ncl_std = run_one('CUR', 10, 0, 1e6, COST(1, 0.003))
assert nav_std.index.equals(b3.index) and bench.index.equals(nav_std.index)
w = LB.window(nav_std, '2008-01', '2026-10')
ACC['A0_cents_equal'] = bool((nav_std.round(2) == b3['navC'].round(2)).all())
ACC['A0_full'] = dict(CAGR=w['CAGR'], maxDD=w['maxDD'], CAGR_cal=w['CAGR_cal'], n_closed=ncl_std) if MODE == 'RUN' else None
ACC['A0_ok'] = bool(ACC['A0_cents_equal'] and abs(w['CAGR'] - ACCV['full_cagr']) < 0.00005 and abs(w['maxDD'] - ACCV['full_mdd']) < 0.00005)
r_ = T.run(); r2_ = T.run(shift=2, capital=1.5e6)
n2_, _ = run_one('CUR', 10, 2, 1.5e6, COST(1, 0.003))
ACC['A0b_ok'] = bool(np.array_equal(r_.nav.to_numpy(), nav_std.to_numpy()) and np.array_equal(r2_.nav.to_numpy(), n2_.to_numpy()))
del r_, r2_, n2_
nx2, _ = run_one('CUR', 10, 0, 1e6, COST(2, 0.003))
nv2, _ = run_one('CUR', 10, 0, 1e6, COST(1, 0.003), 'v2')
ACC['A0c_ok'] = bool((nx2.round(2) == b3x2['navC'].round(2)).all() and (nv2.round(2) == b2['navC'].round(2)).all())
del nx2, nv2
nav_comb_std, _ = run_one('COMB', 10, 0, 1e6, COST(1, 0.003))
dd = np.flatnonzero(nav_comb_std.to_numpy() != nav_std.to_numpy())
ACC['A3_comb_first_diff'] = str(nav_comb_std.index[dd[0]].date()) if len(dd) else None
ACC['A3_comb_ok'] = bool(len(dd) == 0 or nav_comb_std.index[dd[0]] >= pd.Timestamp('2024-07-01'))
del nav_comb_std
say('驗收（A0、A0b、A0c、A2、A3）', json.dumps({k: v for k, v in ACC.items() if k.endswith('ok')}, ensure_ascii=False), f'{time.time()-t00:.0f}s', rss(), 'MB')
assert ACC['A0_ok'] and ACC['A0b_ok'] and ACC['A0c_ok'] and ACC['A2_ok'] and ACC['A3_ok_tables'] and ACC['A3_comb_ok'], '驗收失敗'

if MODE == 'DRY':
    t1 = time.time()
    n_, c_ = run_one('COMB', 12, 1, 1e6, COST(1, 0.004))
    say('DRY：COMB A12 位移1 100萬 0.4% 跑完', f'{time.time()-t1:.1f}s', '長度', len(n_), '有限', bool(np.isfinite(n_.to_numpy()).all()),
        '遮罩格數', NCELL)
    say('DRY 結束', f'{time.time()-t00:.0f}s', rss(), 'MB')
    (TMP / 'dry_out.txt').write_text('\n'.join(LOG) + '\n')
    sys.exit(0)

# ---------------------------------------------------------------- 正式：全部路徑
JOBS = [  # (version, var, D 集合, 成本清單)
    ('v3', 'CUR', FAM_D, [(1, 0.003)]),
    ('v3', 'CUR', (10,), [(1.25, 0.003), (2, 0.003)]),
    ('v3', 'FPM', (10,), [(1, 0.003)]),
    ('v3', 'VIS', (10,), [(1, 0.003)]),
    ('v3', 'COMB', FAM_D, [(1, 0.003), (1, 0.004), (1, 0.005), (1.25, 0.004), (2, 0.004)]),
    ('v3', 'NOFIX', (10,), [(1, 0.003)]),
    ('v2', 'CUR', (10,), [(1, 0.003)]),
    ('v2', 'COMB', (10,), [(1, 0.003)]),
    ('v2', 'COMB', FAM_D, [(1, 0.004)]),
]
NAV = {}
key = lambda ver, var, cm, xs, D, cap, s: f'{ver}|{var}|{cm}|{xs}|A{D}|{int(cap/1e4)}|+{s}'
nrun = 0
for ver, var, Ds, costs in JOBS:
    for D in Ds:
        for s in SHIFTS:
            S2 = signal(make_RT(var, D, s), s, nofix=(var == 'NOFIX'))
            for cm, xs in costs:
                for cap in CAPS:
                    kk = key(ver, var, cm, xs, D, cap, s)
                    if kk in NAV:
                        continue
                    nav, _ = sim(S2, cap, COST(cm, xs), ver)
                    NAV[kk] = nav.to_numpy(); nrun += 1
            del S2
        gc.collect()
    say('完成', ver, var, Ds, costs, f'累計 {nrun} 次', f'{time.time()-t00:.0f}s', rss(), 'MB')
IDX = nav_std.index
assert np.array_equal(NAV[key('v3', 'CUR', 1, 0.003, 10, 1e6, 0)], nav_std.to_numpy())

# ---------------------------------------------------------------- 淨值轉換
EX_MASK = (IDX <= EXTRAP_END)
EX_MASK[0] = False


def extrap(a, delta, k=1.0):
    """2024-06-28（含）以前每一天日報酬改成 (1+r)·exp(k·min(δ,0)/245)−1。"""
    if k == 0 or delta >= 0:
        return a
    g = np.ones(len(a)); g[1:] = a[1:] / a[:-1]
    g[EX_MASK] *= math.exp(k * delta / 245)
    return a[0] * np.cumprod(g)


def haircut(a, h, m0='2008-02', m1='2026-10'):
    """同 s42lib.haircut：d̄＝月底口徑 mean(r策略 − r0050)（m0～m1）；每日報酬減 h×d̄×(月數÷交易日數)。回傳 (新淨值 ndarray, d̄)。"""
    nav = pd.Series(a, index=IDX)
    me = nav.resample('ME').last(); be = bench.resample('ME').last()
    rs, rb = me.pct_change(), be.pct_change()
    sel = (rs.index >= pd.Period(m0, 'M').to_timestamp()) & (rs.index <= pd.Period(m1, 'M').to_timestamp(how='end'))
    dbar = float((rs[sel] - rb[sel]).mean())
    i0 = np.flatnonzero(sel)[0]; i1 = np.flatnonzero(sel)[-1]
    nd = int(((nav.index > me.index[i0 - 1]) & (nav.index <= me.index[i1])).sum())
    c = h * dbar * int(sel.sum()) / nd
    r = nav.pct_change().fillna(0.0).to_numpy() - c
    r[0] = 0.0
    return a[0] * np.cumprod(1 + r), dbar


def wcagr(a, seg):
    return LB.window(pd.Series(a, index=IDX), *SEGS[seg])['CAGR']


def underwater(nav, a, b):
    s = nav.loc[a:b]
    dd = s / s.cummax() - 1
    tr = dd.idxmin(); pk = s.loc[:tr].idxmax()
    after = nav.loc[pk:]
    rec = after.iloc[1:][after.iloc[1:] >= nav.loc[pk]]
    end = rec.index[0] if len(rec) else nav.index[-1]
    seg = nav.loc[pk:end]
    return float(seg.min() / nav.loc[pk] - 1), str(pk.date()), str(seg.idxmin().date()), (str(end.date()) if len(rec) else None)


def metrics(a):
    nav = pd.Series(a, index=IDX)
    o = {}
    for sg_, (x, y) in SEGS.items():
        wv = LB.window(nav, x, y)
        o[f'CAGR|{sg_}'] = wv['CAGR']
        if sg_ in ('全期', '驗證'):
            o[f'CAGRcal|{sg_}'] = wv['CAGR_cal']
        if sg_ == '全期':
            o['maxDD'] = wv['maxDD']
    for bk, bv in LB.bears(nav).items():
        o[f'bear|{bk}'] = bv['mdd']
        o[f'uw|{bk}'] = underwater(nav, *bv['window'])[0]
    return o


def paths(ver, var, cm, xs, timing):
    Ds = (10,) if timing == 'ON' else FAM_D
    return [key(ver, var, cm, xs, D, cap, s) for D in Ds for s in SHIFTS for cap in CAPS]


# δ（可得窗 W＝2024-07～2026-10，20 條準時 0.3%，配對對數差中位數）
def delta(ver, var):
    d = [math.log1p(wcagr(NAV[k], '參考窗2024-07起')) - math.log1p(wcagr(NAV[k.replace(f'|{var}|', '|CUR|', 1)], '參考窗2024-07起'))
         for k in paths(ver, var, 1, 0.003, 'ON')]
    return float(np.median(d)), [float(np.min(d)), float(np.max(d))], int(sum(x < 0 for x in d))


DELTA = {}
for ver, var in (('v3', 'FPM'), ('v3', 'VIS'), ('v3', 'COMB'), ('v2', 'COMB')):
    m_, rg_, nneg = delta(ver, var)
    DELTA[f'{ver}|{var}'] = dict(median=m_, min=rg_[0], max=rg_[1], n_negative_of_20=nneg, annual_pp_equiv=(math.exp(m_) - 1) * 100)
say('δ', json.dumps(DELTA, ensure_ascii=False))
dC = {'v3': DELTA['v3|COMB']['median'], 'v2': DELTA['v2|COMB']['median']}

# 情境：名稱 → (路徑 key 清單, 轉換)
SCEN = {}


def add(name, ver, var, cm, xs, timing, k=None, h=None, m0='2008-02'):
    SCEN[name] = dict(ver=ver, var=var, cm=cm, xs=xs, timing=timing, extrap_k=k, h=h, dbar_from=m0 if h else None)


add('S1_CUR_ON_0.3', 'v3', 'CUR', 1, 0.003, 'ON')
add('CUR_LATE_0.3', 'v3', 'CUR', 1, 0.003, 'LATE')
add('S2_FPM_ON_0.3', 'v3', 'FPM', 1, 0.003, 'ON')
add('VIS_ON_0.3', 'v3', 'VIS', 1, 0.003, 'ON')
add('S3_COMB_ON_0.3', 'v3', 'COMB', 1, 0.003, 'ON')
add('S4_COMBX_ON_0.3（樂觀）', 'v3', 'COMB', 1, 0.003, 'ON', k=1)
add('S5_COMBX_ON_0.4', 'v3', 'COMB', 1, 0.004, 'ON', k=1)
add('COMBX_ON_0.5', 'v3', 'COMB', 1, 0.005, 'ON', k=1)
add('COMBX_LATE_0.3', 'v3', 'COMB', 1, 0.003, 'LATE', k=1)
add('S6_中性', 'v3', 'COMB', 1, 0.004, 'LATE', k=1)
add('COMBX_LATE_0.5', 'v3', 'COMB', 1, 0.005, 'LATE', k=1)
add('S7_中性打一半', 'v3', 'COMB', 1, 0.004, 'LATE', k=1, h=0.5)
add('保守（0.5%＋晚＋HALF）', 'v3', 'COMB', 1, 0.005, 'LATE', k=1, h=0.5)
add('下限ZERO', 'v3', 'COMB', 1, 0.004, 'LATE', k=1, h=1.0)
add('NOFIX_ON_0.3（參考）', 'v3', 'NOFIX', 1, 0.003, 'ON')
add('敏感_外推k0_中性', 'v3', 'COMB', 1, 0.004, 'LATE', k=0)
add('敏感_外推k0_中性打一半', 'v3', 'COMB', 1, 0.004, 'LATE', k=0, h=0.5)
add('敏感_外推k2_中性', 'v3', 'COMB', 1, 0.004, 'LATE', k=2)
add('敏感_外推k2_中性打一半', 'v3', 'COMB', 1, 0.004, 'LATE', k=2, h=0.5)
add('敏感_dbar2016_中性打一半', 'v3', 'COMB', 1, 0.004, 'LATE', k=1, h=0.5, m0='2016-02')
add('敏感_dbar2019_中性打一半', 'v3', 'COMB', 1, 0.004, 'LATE', k=1, h=0.5, m0='2019-01')
add('成本x1.25_中性', 'v3', 'COMB', 1.25, 0.004, 'LATE', k=1)
add('成本x1.25_中性打一半', 'v3', 'COMB', 1.25, 0.004, 'LATE', k=1, h=0.5)
add('成本x2_中性', 'v3', 'COMB', 2, 0.004, 'LATE', k=1)
add('成本x2_中性打一半', 'v3', 'COMB', 2, 0.004, 'LATE', k=1, h=0.5)
add('成本x1.25_CUR_ON', 'v3', 'CUR', 1.25, 0.003, 'ON')
add('成本x2_CUR_ON', 'v3', 'CUR', 2, 0.003, 'ON')
add('v2_CUR_ON_0.3', 'v2', 'CUR', 1, 0.003, 'ON')
add('v2_中性', 'v2', 'COMB', 1, 0.004, 'LATE', k=1)
add('v2_中性打一半', 'v2', 'COMB', 1, 0.004, 'LATE', k=1, h=0.5)

SUM = {}; PM = {}; NAVOUT = {}
for name, sp in SCEN.items():
    ks = paths(sp['ver'], sp['var'], sp['cm'], sp['xs'], sp['timing'])
    rows = []; dbars = []
    for kk in ks:
        a = NAV[kk]
        if sp['extrap_k']:
            a = extrap(a, dC[sp['ver']], sp['extrap_k'])
        if sp['h']:
            a, db = haircut(a, sp['h'], sp['dbar_from']); dbars.append(db)
        rows.append(metrics(a))
        if name in ('S6_中性', 'S1_CUR_ON_0.3'):
            NAVOUT[f'{name}|{kk}'] = a
    df = pd.DataFrame(rows, index=ks)
    PM[name] = df
    SUM[name] = dict(spec=sp, n_paths=len(ks), **{c: dict(median=float(df[c].median()), p10=float(np.percentile(df[c], 10)), p90=float(np.percentile(df[c], 90)),
                                                          min=float(df[c].min()), max=float(df[c].max())) for c in df.columns})
    if dbars:
        SUM[name]['dbar_monthly'] = dict(median=float(np.median(dbars)), min=float(min(dbars)), max=float(max(dbars)))
say('情境彙總完成', f'{time.time()-t00:.0f}s', rss(), 'MB')

med = lambda n, c: SUM[n][c]['median']
p10 = lambda n, c: SUM[n][c]['p10']
ACC['A1'] = dict(val=med('S1_CUR_ON_0.3', 'CAGR|驗證'), full=med('S1_CUR_ON_0.3', 'CAGR|全期'))
ACC['A1_ok'] = bool(abs(ACC['A1']['val'] - ACCV['cur20_val']) < 0.0001 and abs(ACC['A1']['full'] - ACCV['cur20_full']) < 0.0001)
say('A1', json.dumps(ACC['A1'], ensure_ascii=False), ACC['A1_ok'])
assert ACC['A1_ok'], 'A1 驗收失敗'

# 0050
e = bench.to_numpy()
B50 = metrics(e)

# 瀑布
STEPS = [('S0 基底標準路徑（A10、100 萬、位移 0、0.3%）', None), ('S1 現行 20 條中位數', 'S1_CUR_ON_0.3'), ('S2 ＋首次公布營收（只 2024-07 起）', 'S2_FPM_ON_0.3'),
         ('S3 ＋看不到就缺值＝COMB（只 2024-07 起）', 'S3_COMB_ON_0.3'), ('S4 ＋外推到 2024-06 前（樂觀）', 'S4_COMBX_ON_0.3（樂觀）'),
         ('S5 ＋每邊滑價 0.4%', 'S5_COMBX_ON_0.4'), ('S6 ＋有時晚 0～4 天＝中性', 'S6_中性'), ('S7 ＋超額打一半＝中性打一半', 'S7_中性打一半')]
std_m = metrics(nav_std.to_numpy())
WF = {}
for sg_ in SEGS:
    c = f'CAGR|{sg_}'; rows = []; prev = None
    for nm, sc in STEPS:
        v = std_m[c] if sc is None else med(sc, c)
        rows.append(dict(step=nm, value=v, d_pp=None if prev is None or sc is None or nm.startswith('S1') else (v - prev) * 100,
                         p10=None if sc is None else p10(sc, c)))
        prev = v
    WF[sg_] = dict(rows=rows, total_S1_to_S6_pp=(med('S6_中性', c) - med('S1_CUR_ON_0.3', c)) * 100,
                   total_S1_to_S7_pp=(med('S7_中性打一半', c) - med('S1_CUR_ON_0.3', c)) * 100, e0050=B50[c])

# 配對效果（COMB 原始淨值，路徑配對）
PE = {}
for sg_ in ('全期', '訓練', '驗證', '2019～2023', '2024起'):
    c = f'CAGR|{sg_}'
    def pdiff(ka, kb):
        return float(np.median([(wcagr(NAV[a], sg_) - wcagr(NAV[b], sg_)) * 100 for a, b in zip(ka, kb)]))
    on3 = paths('v3', 'COMB', 1, 0.003, 'LATE')
    PE[sg_] = {'滑價0.4−0.3': pdiff(paths('v3', 'COMB', 1, 0.004, 'LATE'), on3), '滑價0.5−0.4': pdiff(paths('v3', 'COMB', 1, 0.005, 'LATE'), paths('v3', 'COMB', 1, 0.004, 'LATE'))}
    a10 = [k for k in on3 if '|A10|' in k]
    for D in (11, 12, 13, 15):
        PE[sg_][f'A{D}−A10'] = pdiff([k.replace('|A10|', f'|A{D}|') for k in a10], a10)
    PE[sg_]['LATE中位數−ON中位數（COMB 0.3%）'] = (float(np.median([wcagr(NAV[k], sg_) for k in on3])) - float(np.median([wcagr(NAV[k], sg_) for k in a10]))) * 100
    PE[sg_]['NOFIX−CUR（已含在基底的期限修正，負＝修正後較好）'] = pdiff(paths('v3', 'NOFIX', 1, 0.003, 'ON'), paths('v3', 'CUR', 1, 0.003, 'ON'))
    PE[sg_]['FPM−CUR'] = pdiff(paths('v3', 'FPM', 1, 0.003, 'ON'), paths('v3', 'CUR', 1, 0.003, 'ON'))
    PE[sg_]['VIS−CUR'] = pdiff(paths('v3', 'VIS', 1, 0.003, 'ON'), paths('v3', 'CUR', 1, 0.003, 'ON'))
    PE[sg_]['COMB−CUR'] = pdiff(paths('v3', 'COMB', 1, 0.003, 'ON'), paths('v3', 'CUR', 1, 0.003, 'ON'))

# S46 交叉核對
X46 = {}
for sg_, km, kp, kc in (('驗證', 'val_med', 'val_p10', 'cur_val'), ('全期', 'full_med', 'full_p10', 'cur_full')):
    c = f'CAGR|{sg_}'
    disc = med('S6_中性', c) - med('S1_CUR_ON_0.3', c)
    X46[sg_] = dict(S46_family_median=S46[km], S46_family_p10=S46[kp], this_discount_pp=disc * 100,
                    alt_median=S46[km] + disc, alt_p10=S46[kp] + disc, neutral_half_median=med('S7_中性打一半', c), neutral_half_p10=p10('S7_中性打一半', c))

# 輸出
res = dict(PREREG_sha256=hashlib.sha256((H / 'PREREG.txt').read_bytes()).hexdigest(), CODE_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
           mode=MODE, ann='CAGR＝245 日口徑（longlib.window）；CAGRcal＝日曆天', segments=SEGS, acceptance=ACC, delta_W=DELTA,
           fpm_changed_cells=n_fp_cells, n_cells_masked={k: v for k, v in NCELL.items()}, n_sim_main=nrun, n_sim_acceptance=7,
           standard_path=std_m, e0050=B50, waterfall=WF, summary=SUM, paired_effects_pp=PE, cross_S46=X46,
           trials=dict(this=0, cumulative=4355, basis='描述性、不選格不判定；驗收格逐位等於基底不計（PLAN 試驗數通則）；起算 trial_ledger 末列 LONG-S17 4,355'),
           engine_sha=T.SRC_SHA, runtime_s=round(time.time() - t00, 1), maxrss_mb=rss())
res['paths_main'] = {n: PM[n][[c for c in PM[n].columns if c.startswith('CAGR|') or c == 'maxDD']].round(6).to_dict(orient='index')
                     for n in ('S1_CUR_ON_0.3', 'S6_中性', 'S7_中性打一半', '保守（0.5%＋晚＋HALF）')}
(OUT / 'results.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
pd.DataFrame(NAVOUT, index=IDX).round(2).to_csv(OUT / 'nav_paths_v3.csv.gz', compression='gzip')

# 摘要印出
f = lambda x: f'{x*100:.2f}'
for sg_ in SEGS:
    say(f'== 瀑布 {sg_}（245 日，中位數；0050 {f(B50["CAGR|"+sg_])}）')
    for r in WF[sg_]['rows']:
        say('  ', r['step'], f(r['value']), '' if r['d_pp'] is None else f'{r["d_pp"]:+.2f}', '' if r['p10'] is None else f'P10 {f(r["p10"])}')
for n in ('S4_COMBX_ON_0.3（樂觀）', 'S6_中性', 'S7_中性打一半', '保守（0.5%＋晚＋HALF）', '下限ZERO', '成本x1.25_中性', '成本x1.25_中性打一半', '成本x2_中性', '成本x2_中性打一半',
          '敏感_外推k0_中性', '敏感_外推k2_中性', '敏感_dbar2016_中性打一半', '敏感_dbar2019_中性打一半', 'v2_CUR_ON_0.3', 'v2_中性', 'v2_中性打一半', 'NOFIX_ON_0.3（參考）'):
    say(n, ' '.join(f'{s}:{f(med(n, "CAGR|"+s))}/{f(p10(n, "CAGR|"+s))}' for s in ('全期', '訓練', '驗證', '2019～2023', '2024起')),
        f'MDD {f(med(n, "maxDD"))}/{f(p10(n, "maxDD"))}')
for n in ('S6_中性', 'S7_中性打一半', '保守（0.5%＋晚＋HALF）'):
    say('空頭', n, ' '.join(f'{b}:{f(med(n, "bear|"+b))}/{f(p10(n, "bear|"+b))}(水下{f(med(n, "uw|"+b))})' for b in LB.BEARS))
say('空頭 0050', ' '.join(f'{b}:{f(B50["bear|"+b])}(水下{f(B50["uw|"+b])})' for b in LB.BEARS))
say('配對', json.dumps(PE, ensure_ascii=False))
say('S46 交叉', json.dumps(X46, ensure_ascii=False))
say('done', res['runtime_s'], 's', res['maxrss_mb'], 'MB', 'sim', nrun, '+ 驗收 7')
