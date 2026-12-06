"""MON-17 獨立重算（不 import 研究員程式，也不 import longlib／longtool）。
從 nav_paths_v3.csv.gz、nav_main.csv.gz 重算：分段年化（245 日口徑：基底＝窗前最後一個交易日，(Π(1+r))^(245/n)−1）、日曆天年化、
MDD（含段前一天）、七段空頭段內跌幅（段內第一天起算；另算含段前一天版）、訓練段選擇、T0、V1／V2／V4、驗證段 MDD、分段、主跑表、逐年差。
輸出 recalc_out.json，並與 results.json 逐項比對（差的絕對值，pp）。"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; D = HERE.parent
NP = pd.read_csv(D / 'nav_paths_v3.csv.gz', parse_dates=['date']).set_index('date')
NM = pd.read_csv(D / 'nav_main.csv.gz', parse_dates=['date']).set_index('date')
R = json.load(open(D / 'results.json'))
IDX = NP.index
SEG = dict(train=('2008-01-01', '2018-12-31'), valid=('2019-01-01', '2026-10-31'), p1=('2008-01-01', '2015-06-30'),
           p2=('2015-07-01', '2018-12-31'), full=('2008-01-01', '2026-10-31'), v1921=('2019-01-01', '2021-12-31'), v2226=('2022-01-01', '2026-10-31'))
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
         '2018': ('2018-01-01', '2018-12-31'), '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-07～2025-04': ('2024-07-01', '2025-04-30')}
CELLS = ['CUR', 'C1_double', 'C2_skip', 'C3_fill3']
CAPS = ['60萬', '80萬', '100萬', '150萬', '200萬']; KEYS = [f'{c}|+{s}' for s in range(4) for c in CAPS]


def win(nav, a, b):
    m = (nav.index >= a) & (nav.index <= b)
    i0 = np.flatnonzero(m)[0]; i1 = np.flatnonzero(m)[-1]
    base = max(i0 - 1, 0)
    s = nav.iloc[base:i1 + 1].to_numpy(float)
    n = len(s) - 1
    cagr = (s[-1] / s[0]) ** (245 / n) - 1
    days = (nav.index[i1] - nav.index[base]).days
    cal = (s[-1] / s[0]) ** (365.25 / days) - 1
    mdd = float((s / np.maximum.accumulate(s) - 1).min())
    return dict(CAGR=cagr, CAGR_cal=cal, maxDD=mdd)


def bear(nav, a, b, pre=False):
    m = (nav.index >= a) & (nav.index <= b)
    i0 = np.flatnonzero(m)[0]; i1 = np.flatnonzero(m)[-1]
    s = nav.iloc[(max(i0 - 1, 0) if pre else i0):i1 + 1].to_numpy(float)
    return float((s / np.maximum.accumulate(s) - 1).min())


def metrics(nav):
    o = {k: win(nav, a, b) for k, (a, b) in SEG.items()}
    o['bears'] = {k: bear(nav, a, b) for k, (a, b) in BEARS.items()}
    o['bears_pre'] = {k: bear(nav, a, b, True) for k, (a, b) in BEARS.items()}
    return o


M = {c: {p: metrics(NP[f'{c}|{p}']) for p in KEYS} for c in CELLS}
out = {}
cmp = []   # (name, mine, theirs)


def arr(c, seg, met='CAGR'):
    return np.array([M[c][p][seg][met] for p in KEYS])


def barr(c, b, key='bears'):
    return np.array([M[c][p][key][b] for p in KEYS])


def summ(x):
    return dict(median=float(np.median(x)), min=float(x.min()), max=float(x.max()), n_pos=int((x > 1e-12).sum()), n_ge025=int((x >= 0.25).sum()))


sel = R['selection']
cur_tm = float(np.median(arr('CUR', 'train'))); cur_dd = float(np.median(arr('CUR', 'train', 'maxDD')))
out['cur_train_median'] = cur_tm * 100; out['cur_train_dd_median'] = cur_dd * 100
cmp += [('cur_train_median', cur_tm * 100, sel['cur_train_median'] * 100), ('cur_train_dd_median', cur_dd * 100, sel['cur_train_dd_median'] * 100)]
for cid, c in (('C1', 'C1_double'), ('C2', 'C2_skip'), ('C3', 'C3_fill3')):
    tm = float(np.median(arr(c, 'train'))); dd = float(np.median(arr(c, 'train', 'maxDD')))
    pt = (arr(c, 'train') - arr('CUR', 'train')) * 100
    p1 = (arr(c, 'p1') - arr('CUR', 'p1')) * 100; p2 = (arr(c, 'p2') - arr('CUR', 'p2')) * 100
    o = dict(train_median=tm * 100, mm=(tm - cur_tm) * 100, dd_median=dd * 100, ddm=(dd - cur_dd) * 100, paired_train=summ(pt), p1=summ(p1), p2=summ(p2))
    o['train_bears'] = {b: summ((barr(c, b) - barr('CUR', b)) * 100) for b in ('2008', '2011', '2015', '2018')}
    x = sel['cands'][cid]
    cmp += [(f'{cid}.train_median', tm * 100, x['train_median'] * 100), (f'{cid}.median_minus_cur', o['mm'], x['median_minus_cur_pp']),
            (f'{cid}.dd_median_minus_cur', o['ddm'], x['dd_median_minus_cur_pp']), (f'{cid}.T0_median', o['paired_train']['median'], x['paired_train']['median']),
            (f'{cid}.T0_n_ge025', o['paired_train']['n_ge025'], x['paired_train']['n_ge025']), (f'{cid}.T0_npos', o['paired_train']['n_pos'], x['paired_train']['n_pos']),
            (f'{cid}.T0_min', o['paired_train']['min'], x['paired_train']['min']), (f'{cid}.T0_max', o['paired_train']['max'], x['paired_train']['max']),
            (f'{cid}.p1', o['p1']['median'], x['paired_p1']['median']), (f'{cid}.p1_npos', o['p1']['n_pos'], x['paired_p1']['n_pos']),
            (f'{cid}.p2', o['p2']['median'], x['paired_p2']['median']), (f'{cid}.p2_npos', o['p2']['n_pos'], x['paired_p2']['n_pos'])]
    for b in ('2008', '2011', '2015', '2018'):
        cmp.append((f'{cid}.train_bear_{b}', o['train_bears'][b]['median'], x['paired_train_bears'][b]['median']))
    # 驗證
    v = R['validation'][c]
    dv = (arr(c, 'valid') - arr('CUR', 'valid')) * 100
    ddv = (arr(c, 'valid', 'maxDD') - arr('CUR', 'valid', 'maxDD')) * 100
    o['valid'] = summ(dv); o['valid_dd'] = summ(ddv)
    o['V1'] = bool(o['valid']['n_pos'] >= 15); o['V2'] = bool(o['valid']['median'] >= 2)
    o['vbears'] = {b: summ((barr(c, b) - barr('CUR', b)) * 100) for b in BEARS}
    o['vbears_pre'] = {b: summ((barr(c, b, 'bears_pre') - barr('CUR', b, 'bears_pre')) * 100) for b in BEARS}
    o['V4'] = bool(all(o['vbears'][b]['median'] >= -2 for b in ('2020上半', '2022', '2024-07～2025-04')))
    o['v1921'] = summ((arr(c, 'v1921') - arr('CUR', 'v1921')) * 100); o['v2226'] = summ((arr(c, 'v2226') - arr('CUR', 'v2226')) * 100)
    o['full'] = summ((arr(c, 'full') - arr('CUR', 'full')) * 100)
    o['full_dd'] = summ((arr(c, 'full', 'maxDD') - arr('CUR', 'full', 'maxDD')) * 100)
    cmp += [(f'{cid}.V_median', o['valid']['median'], v['paired_valid']['median']), (f'{cid}.V_npos', o['valid']['n_pos'], v['paired_valid']['n_pos']),
            (f'{cid}.V_min', o['valid']['min'], v['paired_valid']['min']), (f'{cid}.V_max', o['valid']['max'], v['paired_valid']['max']),
            (f'{cid}.Vdd_median', o['valid_dd']['median'], v['paired_valid_dd']['median']), (f'{cid}.Vdd_npos', o['valid_dd']['n_pos'], v['paired_valid_dd']['n_pos']),
            (f'{cid}.v1921', o['v1921']['median'], v['paired_v1921']['median']), (f'{cid}.v2226', o['v2226']['median'], v['paired_v2226']['median']),
            (f'{cid}.full', o['full']['median'], v['paired_full']['median']), (f'{cid}.full_npos', o['full']['n_pos'], v['paired_full']['n_pos']),
            (f'{cid}.full_dd', o['full_dd']['median'], v['paired_full_dd']['median'])]
    for b in BEARS:
        cmp.append((f'{cid}.bear_{b}', o['vbears'][b]['median'], v['paired_bears'][b]['median']))
        cmp.append((f'{cid}.bear_{b}_npos', o['vbears'][b]['n_pos'], v['paired_bears'][b]['n_pos']))
    out[cid] = o
# 選擇
order = sorted(['C1', 'C2', 'C3'], key=lambda k: (-out[k]['train_median'], -out[k]['paired_train']['n_ge025'], ['C1', 'C2', 'C3'].index(k)))
top = order[0]
selected = top if (out[top]['mm'] >= 1 and out[top]['ddm'] >= -2) else '不改'
T0 = bool(out[top]['paired_train']['median'] >= 1 and out[top]['paired_train']['n_ge025'] >= 14)
out['selection'] = dict(order=order, selected=selected, T0=T0, V1=out[top]['V1'], V2=out[top]['V2'], V4=out[top]['V4'])
# 20 條中位數表
PMs = {}
for c in CELLS:
    PMs[c] = dict(full=float(np.median(arr(c, 'full'))) * 100, full_min=float(arr(c, 'full').min()) * 100, full_max=float(arr(c, 'full').max()) * 100,
                  full_cal=float(np.median(arr(c, 'full', 'CAGR_cal'))) * 100, full_dd=float(np.median(arr(c, 'full', 'maxDD'))) * 100,
                  full_dd_worst=float(arr(c, 'full', 'maxDD').min()) * 100, train=float(np.median(arr(c, 'train'))) * 100,
                  train_dd=float(np.median(arr(c, 'train', 'maxDD'))) * 100, valid=float(np.median(arr(c, 'valid'))) * 100,
                  valid_dd=float(np.median(arr(c, 'valid', 'maxDD'))) * 100, valid_dd_worst=float(arr(c, 'valid', 'maxDD').min()) * 100,
                  p1=float(np.median(arr(c, 'p1'))) * 100, p2=float(np.median(arr(c, 'p2'))) * 100,
                  bears={b: float(np.median(barr(c, b))) * 100 for b in BEARS})
    pm = R['path_medians']['v3_strict'][c]
    cmp += [(f'PM.{c}.full', PMs[c]['full'], pm['full']['CAGR_median'] * 100), (f'PM.{c}.full_cal', PMs[c]['full_cal'], pm['full']['CAGR_cal_median'] * 100),
            (f'PM.{c}.full_dd', PMs[c]['full_dd'], pm['full']['maxDD_median'] * 100), (f'PM.{c}.valid', PMs[c]['valid'], pm['valid']['CAGR_median'] * 100),
            (f'PM.{c}.valid_dd', PMs[c]['valid_dd'], pm['valid']['maxDD_median'] * 100), (f'PM.{c}.valid_dd_worst', PMs[c]['valid_dd_worst'], pm['valid']['maxDD_worst'] * 100),
            (f'PM.{c}.p1', PMs[c]['p1'], pm['p1']['CAGR_median'] * 100), (f'PM.{c}.p2', PMs[c]['p2'], pm['p2']['CAGR_median'] * 100)]
    for b in BEARS:
        cmp.append((f'PM.{c}.bear_{b}', PMs[c]['bears'][b], pm['bears_median'][b] * 100))
out['path_medians'] = PMs
# 主跑表（4 口徑）
MAIN = {}
SEGM = {'2008-01～2015-06': 'p1', '2015-07～2018-12': 'p2', '2019-01～2026-10': 'valid', '全期': 'full'}
for col in NM.columns:
    m = metrics(NM[col]); MAIN[col] = m
    rp = R['reports'][col]
    for sk, k in SEGM.items():
        cmp.append((f'main.{col}.{k}.CAGR', m[k]['CAGR'] * 100, rp['seg'][sk]['CAGR'] * 100))
        cmp.append((f'main.{col}.{k}.maxDD', m[k]['maxDD'] * 100, rp['seg'][sk]['maxDD'] * 100))
    cmp.append((f'main.{col}.train.CAGR', m['train']['CAGR'] * 100, rp['train_valid']['訓練_2008-01～2018-12']['CAGR'] * 100))
    cmp.append((f'main.{col}.full.CAGR_cal', m['full']['CAGR_cal'] * 100, rp['seg']['全期']['CAGR_cal'] * 100))
    for b in BEARS:
        cmp.append((f'main.{col}.bear_{b}', m['bears'][b] * 100, rp['bears'][b]['mdd'] * 100))
# 主跑 = 路徑 100萬|+0
for c in CELLS:
    cmp.append((f'main_eq_path.{c}', float((NM[f'{c}|v3_strict'] - NP[f'{c}|100萬|+0']).abs().max()), 0.0))
# 逐年差（主跑）
def yearly(nav):
    ye = nav.groupby(nav.index.year).last(); prev = nav.iloc[0]; o = {}
    for y, v in ye.items():
        o[int(y)] = v / prev - 1; prev = v
    return o
yc = yearly(NM['CUR|v3_strict'])
for c in CELLS[1:]:
    yy = yearly(NM[f'{c}|v3_strict'])
    for y in yc:
        cmp.append((f'yearly.{c}.{y}', (yy[y] - yc[y]) * 100, R['reports'][f'{c}|v3_strict']['vs_bench']['yearly_pp'][str(y)]))
out['main'] = {k: {kk: (vv if not isinstance(vv, dict) else vv) for kk, vv in v.items()} for k, v in MAIN.items()}
# 比對
rows = []
mx = 0.0
for n, a, b in cmp:
    d = abs(float(a) - float(b)); rows.append(dict(name=n, mine=float(a), theirs=float(b), absdiff=d))
    if not n.endswith(('npos', 'n_ge025')):
        mx = max(mx, d)
cnt_bad = [r for r in rows if r['name'].endswith(('npos', 'n_ge025')) and r['absdiff'] > 0]
out['compare'] = rows; out['n_compare'] = len(rows); out['max_absdiff_pp'] = mx; out['count_mismatch'] = cnt_bad
json.dump(out, open(HERE / 'recalc_out.json', 'w'), ensure_ascii=False, indent=1, default=float)
print('items', len(rows), 'max abs diff (pp, non-count)', mx, 'count mismatches', cnt_bad)
big = sorted(rows, key=lambda r: -r['absdiff'])[:8]
for r in big: print(r)
print('selection', out['selection'])
for cid in ('C1', 'C2', 'C3'):
    o = out[cid]
    print(cid, 'tm %.4f mm %.4f ddm %.4f T0 %.4f (%d/%d) min %.4f | V %.4f npos %d | Vdd %.4f npos %d | bears3 %s | p1 %.4f(%d) p2 %.4f(%d)' % (
        o['train_median'], o['mm'], o['ddm'], o['paired_train']['median'], o['paired_train']['n_pos'], o['paired_train']['n_ge025'], o['paired_train']['min'],
        o['valid']['median'], o['valid']['n_pos'], o['valid_dd']['median'], o['valid_dd']['n_pos'],
        {b: (round(o['vbears'][b]['median'], 4), o['vbears'][b]['n_pos']) for b in ('2020上半', '2022', '2024-07～2025-04')},
        o['p1']['median'], o['p1']['n_pos'], o['p2']['median'], o['p2']['n_pos']))
    print('   bears incl. day-before:', {b: round(o['vbears_pre'][b]['median'], 4) for b in ('2020上半', '2022', '2024-07～2025-04')})
print('cur train median', out['cur_train_median'])
# ---- 追加：去掉 2020、Calmar 配對、20 條最小／最大／最深
def ex2020(nav):
    m = (nav.index >= '2018-12-01')
    s = nav[m]; s = s[s.index >= s.index[s.index < '2019-01-01'][-1]]
    r = s.pct_change().iloc[1:]; r = r[r.index.year != 2020]
    return float((1 + r).prod() ** (245 / len(r)) - 1)
ext = {}
for c in ('C1_double', 'C2_skip', 'C3_fill3'):
    d = np.array([(ex2020(NP[f'{c}|{p}']) - ex2020(NP[f'CUR|{p}'])) * 100 for p in KEYS])
    cal = np.array([M[c][p]['valid']['CAGR'] / abs(M[c][p]['valid']['maxDD']) - M['CUR'][p]['valid']['CAGR'] / abs(M['CUR'][p]['valid']['maxDD']) for p in KEYS])
    ext[c] = dict(ex2020=summ(d), calmar=summ(cal))
    print(c, 'ex2020 %.4f (%d)  theirs %.4f' % (ext[c]['ex2020']['median'], ext[c]['ex2020']['n_pos'], R['validation'][c]['paired_valid_ex2020']['median']),
          'calmar %.4f (%d) theirs %.4f' % (ext[c]['calmar']['median'], ext[c]['calmar']['n_pos'], R['validation'][c]['paired_valid_calmar']['median']))
for c in CELLS:
    p = PMs[c]; print(c, 'full %.2f (%.2f~%.2f) dd worst %.2f valid worst %.2f' % (p['full'], p['full_min'], p['full_max'], p['full_dd_worst'], p['valid_dd_worst']))
out['extra'] = ext
json.dump(out, open(HERE / 'recalc_out.json', 'w'), ensure_ascii=False, indent=1, default=float)
