#!/usr/bin/env python3
"""MON-10 C2：只讀 nav 檔與 results.json，自己算（不 import 研究員或 longlib 程式）。python3 -I -B c2_recalc.py"""
import json, gzip, math
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent.parent
R = json.loads((H / 'results.json').read_text())
M = pd.read_csv(H / 'nav_main.csv.gz', parse_dates=['date']).set_index('date')
PN = pd.read_csv(H / 'nav_paths_v3.csv.gz', parse_dates=['date']).set_index('date')

def seg(nav, a, b):
    idx = nav.index
    lo = pd.Period(a, 'M').start_time; hi = pd.Period(b, 'M').end_time
    w = idx[(idx >= lo) & (idx <= hi)]
    pre = idx[idx < w[0]]
    d0 = pre[-1] if len(pre) else w[0]
    s = nav.loc[d0:w[-1]].to_numpy(float)
    n = len(s) - 1
    cagr = (s[-1] / s[0]) ** (245 / n) - 1
    mdd = (s / np.maximum.accumulate(s) - 1).min()
    return cagr, mdd

def bear(nav, a, b):
    s = nav.loc[a:b].to_numpy(float)
    return (s / np.maximum.accumulate(s) - 1).min()

SEGS = {'2008-01～2015-06': ('2008-01', '2015-06'), '2015-07～2018-12': ('2015-07', '2018-12'), '2019-01～2026-10': ('2019-01', '2026-10'),
        '全期': ('2008-01', '2026-10'), 'train': ('2008-01', '2018-12'), 'valid': ('2019-01', '2026-10')}
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
         '2018': ('2018-01-01', '2018-12-31'), '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-07～2025-04': ('2024-07-01', '2025-04-30')}
out = {'main': {}, 'paths': {}}
maxdiff = 0.0
print('== 主路徑（100 萬、位移 0）：自算 vs results.main_brief（pp）')
for col in M.columns:
    nav = M[col].dropna()
    key = col if col != '0050' else '0050'
    mb = R['main_brief'].get(key)
    row = {}
    for k, (a, b) in SEGS.items():
        c, d = seg(nav, a, b); row[k] = (c * 100, d * 100)
        if mb:
            ref = mb['seg'].get(k) or mb['train_valid'].get({'train': '訓練_2008-01～2018-12', 'valid': '驗證_2019-01～2026-10'}.get(k, ''), None)
            if ref:
                maxdiff = max(maxdiff, abs(ref['CAGR'] - c * 100), abs(ref['maxDD'] - d * 100))
    for k, (a, b) in BEARS.items():
        v = bear(nav, a, b) * 100; row['bear_' + k] = v
        if mb:
            maxdiff = max(maxdiff, abs(mb['bears'][k] - v))
    yr = nav.groupby(nav.index.year).last(); prev = nav.iloc[0]; yy = {}
    for y, v in yr.items():
        yy[int(y)] = (v / prev - 1) * 100; prev = v
        if mb:
            maxdiff = max(maxdiff, abs(mb['yearly'][str(y)] - yy[int(y)]))
    row['yearly'] = yy
    yrs = (nav.index[-1] - nav.index[0]).days / 365.25
    row['CAGR_cal'] = ((nav.iloc[-1] / nav.iloc[0]) ** (1 / yrs) - 1) * 100
    out['main'][col] = row
    if col in ('BRD_STOP_Q20|v3|strict|B2', 'BASE|v3|strict|B2', '0050'):
        print(col, {k: (round(v[0], 2), round(v[1], 2)) for k, v in row.items() if isinstance(v, tuple)})
        print('   bears', {k[5:]: round(v, 2) for k, v in row.items() if k.startswith('bear_')}, 'CAGR_cal', round(row['CAGR_cal'], 2))
print('主路徑所有欄位 × 分段/空頭/逐年 與 main_brief 最大差（pp，brief 為 2 位小數）:', round(maxdiff, 4))
# B2raw 與主口徑
print('B2raw 欄 − 主口徑欄 最大絕對差（元）:', float((M['BRD_STOP_Q20|v3|strict|B2raw'] - M['BRD_STOP_Q20|v3|strict|B2']).abs().max()))
# 主路徑 nav 與 paths 檔 100萬|+0
print('paths FZ|100萬|+0 − nav_main 凍結格 最大差:', float((PN['FZ|100萬|+0'] - M['BRD_STOP_Q20|v3|strict|B2']).abs().max()),
      ' BASE:', float((PN['BASE|100萬|+0'] - M['BASE|v3|strict|B2']).abs().max()))
# long_base_v3 基底對帳（C1）
B = pd.read_csv(H.parent / 'long_base_v3' / 'base_daily_v3.csv.gz', parse_dates=['date']).set_index('date')
print('C1：nav_main BASE|v3|strict|B2 − long_base_v3 base_daily_v3.navC（四捨五入到分）最大差:', float((B['navC'].round(2) - M['BASE|v3|strict|B2']).abs().max()), len(B), len(M))
B2 = pd.read_csv(H.parent / 'long_base_v3' / 'base_daily_v3_x2.csv.gz', parse_dates=['date']).set_index('date')
print('C1：BASE|v3|x2 − base_daily_v3_x2:', float((B2['navC'].round(2) - M['BASE|v3|x2|B2']).abs().max()))
B3 = pd.read_csv(H.parent / 'long_base_v3' / 'base_daily_v2.csv.gz', parse_dates=['date']).set_index('date')
print('C1：BASE|v2|strict − base_daily_v2:', float((B3['navC'].round(2) - M['BASE|v2|strict|B2']).abs().max()))

# ---------------- 20 條路徑
keys = [c.split('|', 1)[1] for c in PN.columns if c.startswith('BASE|')]
st = {}
for c in PN.columns:
    nav = PN[c]
    d = {}
    for k in ('train', 'valid', '2008-01～2015-06', '全期'):
        cg, md = seg(nav, *SEGS[k]); d[k] = dict(CAGR=cg, maxDD=md, calmar=cg / abs(md))
    d['bears'] = {k: bear(nav, a, b) for k, (a, b) in BEARS.items()}
    st[c] = d
# 與 results.paths_v3 對帳
pmax = 0.0
mapk = {'train': 'train', 'valid': 'valid', '2008-01～2015-06': 'A_0801_1506', '全期': 'full'}
bmap = {'2008': '2008', '2011': '2011', '2015': '2015', '2018': '2018', '2020上半': '2020上半', '2022': '2022', '2024-07～2025-04': '2024-07～2025-04'}
for c, d in st.items():
    grp, key = c.split('|', 1)
    ref = R['paths_v3']['BASE' if grp == 'BASE' else 'BRD_STOP_Q20'][key]
    for k, kk in mapk.items():
        pmax = max(pmax, abs(ref[kk]['CAGR'] - d[k]['CAGR']) * 100, abs(ref[kk]['maxDD'] - d[k]['maxDD']) * 100)
    for k in BEARS:
        pmax = max(pmax, abs(ref['bears'][k] - d['bears'][k]) * 100)
print('20 條路徑 × 2 組：自算 vs results.paths_v3 最大差（pp）:', pmax)
def dif(f, sub):
    return np.array([(st['FZ|' + k][sub][f] - st['BASE|' + k][sub][f]) for k in keys])
tr_c, tr_d, tr_cal = dif('CAGR', 'train') * 100, dif('maxDD', 'train') * 100, dif('calmar', 'train')
impr = int((((tr_d > 0) | (tr_cal > 0)) & (tr_c >= -1)).sum())
print(f'T0：改善 {impr}/20，訓練年化差中位數 {np.median(tr_c):.2f}pp，MDD 差中位數 {np.median(tr_d):.3f}pp，Calmar 差中位數 {np.median(tr_cal):.4f}（{int((tr_cal>0).sum())}/20 較高）')
vd = dif('maxDD', 'valid') * 100; vc = dif('CAGR', 'valid') * 100
print(f'V1：驗證 MDD 較淺 {int((vd>0).sum())}/20（中位數 {np.median(vd):.2f}，{vd.min():.2f}～{vd.max():.2f}）')
print(f'V2：驗證年化差中位數 {np.median(vc):.2f}pp（{int((vc>0).sum())}/20 較好，{vc.min():.2f}～{vc.max():.2f}）')
for b in BEARS:
    x = np.array([(st['FZ|' + k]['bears'][b] - st['BASE|' + k]['bears'][b]) for k in keys]) * 100
    print(f'  空頭 {b}: 中位數 {np.median(x):.2f}pp（較淺 {int((x>0).sum())}/20）')
ac = dif('CAGR', '2008-01～2015-06') * 100; ad = dif('maxDD', '2008-01～2015-06') * 100; acl = dif('calmar', '2008-01～2015-06')
ai = int((((ad > 0) | (acl > 0)) & (ac >= -1)).sum())
print(f'2008-01～2015-06：年化差中位數 {np.median(ac):.2f}pp（{int((ac>0).sum())}/20），MDD 較淺 {int((ad>0).sum())}/20（中位數 {np.median(ad):.2f}），Calmar 差中位數 {np.median(acl):.3f}，改善 {ai}/20')
for g in ('BASE', 'FZ'):
    for k in ('train', 'valid', '全期'):
        print(f'  中位數 {g} {k}: {np.median([st[g + "|" + q][k]["CAGR"] for q in keys])*100:.2f}% / {np.median([st[g + "|" + q][k]["maxDD"] for q in keys])*100:.2f}%')
