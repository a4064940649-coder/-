"""MON-15 獨立重算（不 import 研究員程式、不 import longlib/longtool）。只讀 nav_paths_v3.csv.gz、nav_main.csv.gz、results.json。"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent.parent
NP = pd.read_csv(H / 'nav_paths_v3.csv.gz', index_col=0, parse_dates=True)
NM = pd.read_csv(H / 'nav_main.csv.gz', index_col=0, parse_dates=True)
R = json.loads((H / 'results.json').read_text())
CUR, CELLS = 'S70_D10', ['S70_D8', 'S80_D10', 'S100_D12']
KEYS = [f'{c}萬|+{s}' for s in range(4) for c in (60, 80, 100, 150, 200)]

def seg(nav, a, b, prior=True):
    """a,b='YYYY-MM'；回傳 (CAGR245, CAGRcal, MDD)；prior=True：基底＝窗前最後一天（若無則窗第一天）。"""
    idx = nav.index
    lo = pd.Timestamp(a + '-01'); hi = pd.Timestamp(b + '-01') + pd.offsets.MonthEnd(0)
    w = nav[(idx >= lo) & (idx <= hi)]
    pre = nav[idx < lo]
    s = pd.concat([pre.iloc[-1:], w]) if (prior and len(pre)) else w
    n = len(s) - 1
    g = s.iloc[-1] / s.iloc[0]
    yrs = (s.index[-1] - s.index[0]).days / 365.25
    mdd = (s / s.cummax() - 1).min()
    return g ** (245 / n) - 1, g ** (1 / yrs) - 1, mdd

BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
         '2018': ('2018-01-01', '2018-12-31'), '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-07～2025-04': ('2024-07-01', '2025-04-30')}
def bear(nav, a, b, prior=False):
    s = nav[(nav.index >= a) & (nav.index <= b)]
    if prior:
        s = pd.concat([nav[nav.index < a].iloc[-1:], s])
    return (s / s.cummax() - 1).min()

SEGS = dict(train=('2008-01', '2018-12'), valid=('2019-01', '2026-10'), p1=('2008-01', '2015-06'), p2=('2015-07', '2018-12'),
            full=('2008-01', '2026-10'), v1921=('2019-01', '2021-12'), v2226=('2022-01', '2026-10'))
M = {}
for c in [CUR] + CELLS:
    M[c] = {}
    for k in KEYS:
        nav = NP[f'{c}|{k}'].astype(float)
        d = {sg: seg(nav, *ab) for sg, ab in SEGS.items()}
        d['bears'] = {b: bear(nav, *ab) for b, ab in BEARS.items()}
        d['bears_prior'] = {b: bear(nav, *ab, prior=True) for b, ab in BEARS.items()}
        # 驗證段去掉 2020
        w = nav[nav.index >= pd.Timestamp('2018-12-01')]
        base = nav[nav.index < pd.Timestamp('2019-01-01')].index[-1]
        s = nav.loc[base:]; r = s.pct_change().iloc[1:]; r = r[r.index.year != 2020]
        d['ex2020'] = float((1 + r).prod() ** (245 / len(r)) - 1)
        M[c][k] = d

def arr(c, f):
    return np.array([f(M[c][k]) for k in KEYS])
def summ(x):
    return dict(median=round(float(np.median(x)), 4), min=round(float(x.min()), 4), max=round(float(x.max()), 4),
                n_pos=int((x > 1e-12).sum()), n_ge025=int((x >= 0.25).sum()))
out = {}
# 訓練段選擇
cur_tr = np.median(arr(CUR, lambda d: d['train'][0])) * 100
cur_trdd = np.median(arr(CUR, lambda d: d['train'][2])) * 100
out['cur_train_median'] = cur_tr; out['cur_train_dd_median'] = cur_trdd
for c in CELLS:
    m = np.median(arr(c, lambda d: d['train'][0])) * 100
    mdd = np.median(arr(c, lambda d: d['train'][2])) * 100
    pd_ = (arr(c, lambda d: d['train'][0]) - arr(CUR, lambda d: d['train'][0])) * 100
    pcal = (arr(c, lambda d: d['train'][1]) - arr(CUR, lambda d: d['train'][1])) * 100
    mcal = (np.median(arr(c, lambda d: d['train'][1])) - np.median(arr(CUR, lambda d: d['train'][1]))) * 100
    out[c] = dict(train_median=m, median_minus_cur=m - cur_tr, train_dd_median=mdd, dd_minus_cur=mdd - cur_trdd,
                  T0_paired=summ(pd_), alt_cal_median_minus=mcal, alt_cal_paired=summ(pcal),
                  alt_mean_paired=float(pd_.mean()))
    for sg in ('valid', 'p1', 'p2', 'full', 'v1921', 'v2226'):
        out[c]['paired_' + sg] = summ((arr(c, lambda d: d[sg][0]) - arr(CUR, lambda d: d[sg][0])) * 100)
    out[c]['paired_valid_cal'] = summ((arr(c, lambda d: d['valid'][1]) - arr(CUR, lambda d: d['valid'][1])) * 100)
    out[c]['paired_valid_dd'] = summ((arr(c, lambda d: d['valid'][2]) - arr(CUR, lambda d: d['valid'][2])) * 100)
    out[c]['paired_full_dd'] = summ((arr(c, lambda d: d['full'][2]) - arr(CUR, lambda d: d['full'][2])) * 100)
    out[c]['paired_ex2020'] = summ((arr(c, lambda d: d['ex2020']) - arr(CUR, lambda d: d['ex2020'])) * 100)
    out[c]['bears'] = {b: summ((arr(c, lambda d: d['bears'][b]) - arr(CUR, lambda d: d['bears'][b])) * 100) for b in BEARS}
    out[c]['bears_prior'] = {b: summ((arr(c, lambda d: d['bears_prior'][b]) - arr(CUR, lambda d: d['bears_prior'][b])) * 100) for b in BEARS}
    out[c]['bears_median_of_cell_minus_median_cur'] = {b: float(np.median(arr(c, lambda d: d['bears'][b])) - np.median(arr(CUR, lambda d: d['bears'][b]))) * 100 for b in BEARS}
    out[c]['valid_median'] = float(np.median(arr(c, lambda d: d['valid'][0]))) * 100
    out[c]['full_median'] = float(np.median(arr(c, lambda d: d['full'][0]))) * 100
    out[c]['full_dd_median'] = float(np.median(arr(c, lambda d: d['full'][2]))) * 100
    out[c]['valid_dd_median'] = float(np.median(arr(c, lambda d: d['valid'][2]))) * 100
out['cur_valid_median'] = float(np.median(arr(CUR, lambda d: d['valid'][0]))) * 100
out['cur_valid_dd_median'] = float(np.median(arr(CUR, lambda d: d['valid'][2]))) * 100
out['cur_full_median'] = float(np.median(arr(CUR, lambda d: d['full'][0]))) * 100
# 每條 T0 配對差列表（C1）
out['C1_T0_per_path'] = dict(zip(KEYS, [round(x, 4) for x in ((arr('S70_D8', lambda d: d['train'][0]) - arr(CUR, lambda d: d['train'][0])) * 100)]))
out['C1_V4_2425_per_path'] = dict(zip(KEYS, [round(x, 4) for x in ((arr('S70_D8', lambda d: d['bears']['2024-07～2025-04']) - arr(CUR, lambda d: d['bears']['2024-07～2025-04'])) * 100)]))

# 主跑（nav_main）
main = {}
for col in NM.columns:
    nav = NM[col].astype(float)
    main[col] = {sg: [round(v * 100, 4) for v in seg(nav, *ab)] for sg, ab in SEGS.items()}
    main[col]['bears'] = {b: round(bear(nav, *ab) * 100, 4) for b, ab in BEARS.items()}
out['main'] = main

# 與 results.json 比對
cmp = []
def chk(name, mine, theirs, tol=0.05):
    cmp.append((name, round(mine, 4), round(theirs, 4), round(mine - theirs, 6), abs(mine - theirs) <= tol))
sel = R['selection']
chk('cur_train_median', cur_tr, sel['cur_train_median'] * 100)
for cid, c in R['cands'].items():
    sc = sel['cands'][cid]
    chk(f'{c} train_median', out[c]['train_median'], sc['train_median'] * 100)
    chk(f'{c} median_minus_cur', out[c]['median_minus_cur'], sc['median_minus_cur_pp'])
    chk(f'{c} dd_minus_cur', out[c]['dd_minus_cur'], sc['dd_median_minus_cur_pp'])
    chk(f'{c} T0 paired median', out[c]['T0_paired']['median'], sc['paired_train']['median'])
    chk(f'{c} T0 n_ge025', out[c]['T0_paired']['n_ge025'], sc['paired_train']['n_ge025'], 0)
    chk(f'{c} p1 paired', out[c]['paired_p1']['median'], sc['paired_p1']['median'])
    chk(f'{c} p2 paired', out[c]['paired_p2']['median'], sc['paired_p2']['median'])
    v = R['validation'][c]
    chk(f'{c} V2 valid paired median', out[c]['paired_valid']['median'], v['paired_valid']['median'])
    chk(f'{c} V1 n_pos', out[c]['paired_valid']['n_pos'], v['paired_valid']['n_pos'], 0)
    chk(f'{c} valid dd paired', out[c]['paired_valid_dd']['median'], v['paired_valid_dd']['median'])
    chk(f'{c} valid dd n_pos', out[c]['paired_valid_dd']['n_pos'], v['paired_valid_dd']['n_pos'], 0)
    chk(f'{c} v1921', out[c]['paired_v1921']['median'], v['paired_v1921']['median'])
    chk(f'{c} v2226', out[c]['paired_v2226']['median'], v['paired_v2226']['median'])
    chk(f'{c} ex2020', out[c]['paired_ex2020']['median'], v['paired_valid_ex2020']['median'])
    chk(f'{c} full', out[c]['paired_full']['median'], v['paired_full']['median'])
    for b in BEARS:
        chk(f'{c} bear {b}', out[c]['bears'][b]['median'], v['paired_bears'][b]['median'])
out['compare'] = cmp
bad = [x for x in cmp if not x[4]]
out['n_compare'] = len(cmp); out['n_bad'] = len(bad)
json.dump(out, open(H / 'monitor' / 'recalc_out.json', 'w'), ensure_ascii=False, indent=1, default=float)
for x in cmp:
    print(x)
print('n', len(cmp), 'bad', len(bad), 'maxabs', max(abs(x[3]) for x in cmp))
