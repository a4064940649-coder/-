#!/usr/bin/env python3
"""MON-14 獨立重算（不 import 研究員程式、不 import longlib/longtool）。python3 -I -B mon14_recalc.py
從 nav_paths_v3.csv.gz（320 條）與 nav_main.csv.gz 重算：20 條中位數年化（245 日）、MDD、最差路徑、Sharpe、分段、七段空頭、
Q1 rho、Q2 斜率、Q3 效率、Q4 選擇表、Q5 Sharpe 範圍；並和 results.json、FINDINGS.txt 表格比對。輸出 monitor/mon14_recalc.json。"""
import json, re, math, gzip
from pathlib import Path
import numpy as np, pandas as pd

D = Path(__file__).resolve().parent.parent
AG = D.parent
R = json.loads((D / 'results.json').read_text(encoding='utf-8'))
ORIG = json.loads((AG / 's38_risk_menu' / 'results.json').read_text(encoding='utf-8'))['median']
ANN = 245
SEGS = {'訓練': ('2008-01', '2018-12'), '驗證': ('2019-01', '2026-10'), 'H1': ('2008-01', '2015-06'), 'H2': ('2015-07', '2018-12'),
        '全期': ('2008-01', '2026-10'), '窗': ('2015-07', '2026-10')}
RK = {'訓練': '訓練_2008-01～2018-12', '驗證': '驗證_2019-01～2026-10', 'H1': '2008-01～2015-06', 'H2': '2015-07～2018-12', '全期': '全期',
      '窗': '對帳窗_2015-07～2026-10'}
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
         '2018': ('2018-01-01', '2018-12-31'), '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-07～2025-04': ('2024-07-01', '2025-04-30')}


def win(s, a, b):
    """段前一天為基底（若有），年化 245 日＝總報酬^(245/報酬日數)−1；MDD 含基底；Sharpe＝日報酬 mean/sd(ddof1)×√245。"""
    a0 = pd.Period(a, 'M').start_time; b1 = pd.Period(b, 'M').end_time
    iw = np.flatnonzero((s.index >= a0) & (s.index <= b1))
    i0 = max(iw[0] - 1, 0)
    x = s.to_numpy()[i0:iw[-1] + 1]
    r = x[1:] / x[:-1] - 1
    cagr = (x[-1] / x[0]) ** (ANN / len(r)) - 1
    mdd = float(np.min(x / np.maximum.accumulate(x) - 1))
    sh = float(r.mean() / r.std(ddof=1) * math.sqrt(ANN))
    return cagr, mdd, sh


def bear(s, a, b):
    x = s.loc[a:b].to_numpy()
    return float(np.min(x / np.maximum.accumulate(x) - 1))


navp = pd.read_csv(D / 'nav_paths_v3.csv.gz', index_col=0, parse_dates=True)
cells = R['cells']; keys = R['path_keys']; CUR = R['current']
assert navp.shape == (4618, 320), navp.shape
M = {}
for c in cells:
    P = {}
    for k in keys:
        s = navp[f'{c}|{k}']
        P[k] = dict(w={g: win(s, *SEGS[g]) for g in SEGS}, b={g: bear(s, *BEARS[g]) for g in BEARS})
    M[c] = P
del navp

out = dict(cells={}, maxabs_diff_vs_results_pp={})
dmax = 0.0
for c in cells:
    P = M[c]
    o = {}
    for g in SEGS:
        o[f'{g}_cagr_med'] = float(np.median([P[k]['w'][g][0] for k in keys]))
        o[f'{g}_mdd_med'] = float(np.median([P[k]['w'][g][1] for k in keys]))
        o[f'{g}_sh_med'] = float(np.median([P[k]['w'][g][2] for k in keys]))
    o['全期_mdd_worst'] = float(min(P[k]['w']['全期'][1] for k in keys))
    o['全期_cagr_min'] = float(min(P[k]['w']['全期'][0] for k in keys)); o['全期_cagr_max'] = float(max(P[k]['w']['全期'][0] for k in keys))
    for g in BEARS:
        o[f'bear_{g}_med'] = float(np.median([P[k]['b'][g] for k in keys])); o[f'bear_{g}_worst'] = float(min(P[k]['b'][g] for k in keys))
    out['cells'][c] = o
    # vs results.json
    m = R['median20'][c]; w = R['worst20'][c]
    pairs = [(o[f'{g}_cagr_med'], m['win'][RK[g]]['CAGR']) for g in SEGS] + [(o[f'{g}_mdd_med'], m['win'][RK[g]]['maxDD']) for g in SEGS] + \
            [(o['全期_mdd_worst'], w['maxDD_full_worst']), (o['全期_cagr_min'], w['cagr_full_min']), (o['全期_cagr_max'], w['cagr_full_max'])] + \
            [(o[f'bear_{g}_med'], m['bears'][g]) for g in BEARS] + [(o[f'bear_{g}_worst'], w['bears_worst'][g]) for g in BEARS]
    dd = max(abs(a - b) * 100 for a, b in pairs)
    dsh = abs(o['全期_sh_med'] - m['win']['全期']['sharpe'])
    out['maxabs_diff_vs_results_pp'][c] = dict(pp=dd, sharpe=dsh)
    dmax = max(dmax, dd)
out['maxabs_diff_vs_results_pp_all'] = dmax

C = out['cells']
sp = lambda a, b: float(pd.Series(a).rank().corr(pd.Series(b).rank()))
q = {}
q['rho_cagr'] = sp([C[c]['全期_cagr_med'] for c in cells], [ORIG[c]['cagr_full'] for c in cells])
q['rho_mdd'] = sp([C[c]['全期_mdd_med'] for c in cells], [ORIG[c]['maxdd'] for c in cells])
q['rho_sharpe'] = sp([C[c]['全期_sh_med'] for c in cells], [ORIG[c]['sharpe'] for c in cells])
cell = lambda s, w: f'衛星{s}｜0050占{w}'
x = np.array([5., 6., 7., 8.])
slope = lambda ys: float(np.polyfit(x, np.array(ys) * 100, 1)[0])
q['slope_full'] = {w: slope([C[cell(s, w)]['全期_mdd_med'] for s in (50, 60, 70, 80)]) for w in (100, 75, 50, 25)}
q['slope_valid_w100'] = slope([C[cell(s, 100)]['驗證_mdd_med'] for s in (50, 60, 70, 80)])
q['slope_orig_w100'] = slope([ORIG[cell(s, 100)]['maxdd'] for s in (50, 60, 70, 80)])
cc, cd = C[CUR]['全期_cagr_med'], C[CUR]['全期_mdd_med']
q['eff'] = {}
for c in cells:
    g, d = C[c]['全期_cagr_med'], C[c]['全期_mdd_med']
    if c != CUR and d > cd:
        q['eff'][c] = (cc - g) / (d - cd)
q['eff_b_mean'] = float(np.mean([q['eff'][cell(70, w)] for w in (75, 50, 25)]))
q['eff_a'] = {c: q['eff'].get(c) for c in (cell(50, 100), cell(60, 100))}
q['dd_60_100_minus_cur_pp'] = (C[cell(60, 100)]['全期_mdd_med'] - cd) * 100
def menu(dd, th):
    ok = [c for c in cells if dd(c) >= th - 1e-12]
    if not ok:
        return '無'
    b = max(ok, key=lambda c: (C[c]['全期_cagr_med'], C[c]['全期_sh_med']))
    return [b, round(C[b]['全期_cagr_med'] * 100, 2), round(dd(b) * 100, 2)]
q['menu_med'] = {th: menu(lambda c: C[c]['全期_mdd_med'], th) for th in (-.20, -.25, -.30, -.35, -.40, -.45, -.50)}
q['menu_worst'] = {th: menu(lambda c: C[c]['全期_mdd_worst'], th) for th in (-.20, -.25, -.30, -.35, -.40, -.45, -.50)}
shs = {c: C[c]['全期_sh_med'] for c in cells}
q['sharpe_min_max'] = [min(shs.values()), max(shs.values()), min(shs, key=shs.get), max(shs, key=shs.get)]
q['w100_long_minus_orig_mdd_pp'] = {s: (ORIG[cell(s, 100)]['maxdd'] - C[cell(s, 100)]['全期_mdd_med']) * 100 for s in (50, 60, 70, 80)}
out['questions'] = q

# FINDINGS 第三節表格逐格比對（印出的兩位小數 vs 重算）
F = (D / 'FINDINGS.txt').read_text(encoding='utf-8')
sec3 = F.split('三、16 格分段表')[1].split('各段 MDD 中位數')[0]
tab = {}
num = lambda t: float(t.replace('−', '-'))
for line in sec3.splitlines():
    mm = re.match(r'^(\d\d)｜(\d+)', line.strip())
    if mm and '|' in line:
        v = [num(t) for t in line.split('|')[1:]]
        tab[cell(int(mm.group(1)), int(mm.group(2)))] = v
f3 = {}
cols = ['訓練_cagr_med', '驗證_cagr_med', 'H1_cagr_med', 'H2_cagr_med', '全期_cagr_med', None, '全期_mdd_med', '全期_mdd_worst', '全期_sh_med']
for c, v in tab.items():
    f3[c] = max(abs(v[i] - (C[c][k] * 100 if 'sh' not in k else C[c][k])) for i, k in enumerate(cols) if k)
out['findings_sec3_maxabs'] = f3
sec5 = F.split('五、七段空頭段內跌幅')[1].split('參照')[0]
f5 = {}
for line in sec5.splitlines():
    mm = re.match(r'^(\d\d)｜(\d+)', line.strip())
    if mm and '|' in line:
        c = cell(int(mm.group(1)), int(mm.group(2)))
        parts = line.split('|')[1:]
        e = 0.0
        for g, p in zip(BEARS, parts):
            a, b = [num(t) for t in p.strip().split('／')]
            e = max(e, abs(a - C[c][f'bear_{g}_med'] * 100), abs(b - C[c][f'bear_{g}_worst'] * 100))
        f5[c] = e
out['findings_sec5_maxabs'] = f5

# nav_main：主跑一致、混合指數結構、基底一致（污染檢查）
nm = pd.read_csv(D / 'nav_main.csv.gz', index_col=0, parse_dates=True)
out['nav_main_cols'] = list(nm.columns)
p0 = pd.read_csv(D / 'nav_paths_v3.csv.gz', index_col=0, parse_dates=True, usecols=['date'] + [f'{c}|100萬|+0' for c in cells])
out['main_eq_paths_maxabs'] = float(max(np.max(np.abs(nm[f'{c}|v3_strict'].to_numpy() - p0[f'{c}|100萬|+0'].to_numpy())) for c in cells))
del p0
LBD = AG / 'long_base_v3'
chk = {}
for col, f in ((f'{CUR}|v3_strict', 'base_daily_v3.csv.gz'), (f'{CUR}|v3_x2', 'base_daily_v3_x2.csv.gz'), (f'{CUR}|v2_strict', 'base_daily_v2.csv.gz')):
    b = pd.read_csv(LBD / f, index_col=0, parse_dates=True)
    bb = b['navC'].reindex(nm.index)
    chk[col] = dict(maxabs=float(np.max(np.abs(nm[col].to_numpy() - bb.to_numpy()))), e50_maxrel=float(np.max(np.abs(nm['0050含息'].to_numpy() / (b['e50C'] / b['e50C'].iloc[0] * 1e6).reindex(nm.index).to_numpy() - 1))))
out['base_check'] = chk
# 混合指數：用 0050含息 自己重建（月底拉回，不計拉回成本）並測「每日再平衡」假設
e = nm['0050含息'].to_numpy(); idx = nm.index
me = set(pd.Series(np.arange(len(idx)), index=idx).groupby(idx.to_period('M')).max().tolist())
mix = {}
for w in (75, 50, 25):
    ww = w / 100
    a, b = ww * 1e6, (1 - ww) * 1e6
    m1 = [1e6]; dly = [1e6]
    for t in range(1, len(idx)):
        rf = 0.01 * (idx[t] - idx[t - 1]).days / 365.0
        a *= e[t] / e[t - 1]; b *= 1 + rf
        if t in me:
            W = a + b; a, b = ww * W, (1 - ww) * W
        m1.append(a + b)
        dly.append(dly[-1] * (1 + ww * (e[t] / e[t - 1] - 1) + (1 - ww) * rf))
    m1 = np.array(m1); dly = np.array(dly); act = nm[f'混合指數{w}'].to_numpy()
    def stats(v):
        s = pd.Series(v, index=idx)
        return dict(cagr245=(v[-1] / v[0]) ** (245 / (len(v) - 1)) - 1, mdd=float(np.min(v / np.maximum.accumulate(v) - 1)), b2008=bear(s, '2008-01-01', '2008-12-31'))
    mix[w] = dict(monthly_nocost_end_ratio=float(act[-1] / m1[-1]), monthly_nocost_max_dailyret_diff=float(np.max(np.abs(np.diff(act) / act[:-1] - np.diff(m1) / m1[:-1]))),
                  daily_rebal_end_ratio=float(act[-1] / dly[-1]), actual=stats(act), monthly_nocost=stats(m1), daily_rebal=stats(dly))
out['mix'] = mix
out['ref_0050'] = dict(cagr245=float((e[-1] / e[0]) ** (245 / (len(e) - 1)) - 1), mdd=float(np.min(e / np.maximum.accumulate(e) - 1)),
                       bears={g: bear(nm['0050含息'], *BEARS[g]) for g in BEARS})
(D / 'monitor' / 'mon14_recalc.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
print(json.dumps(dict(maxdiff=dmax, f3=max(f3.values()), f5=max(f5.values()), q={k: v for k, v in q.items() if k not in ('eff',)}, eff=q['eff'],
                      base=chk, main_eq=out['main_eq_paths_maxabs'], mix=mix, ref0050=out['ref_0050'],
                      sh_diff=max(v['sharpe'] for v in out['maxabs_diff_vs_results_pp'].values())), ensure_ascii=False, default=str, indent=0))
