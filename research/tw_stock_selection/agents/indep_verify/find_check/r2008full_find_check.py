#!/usr/bin/env python3
"""R2008-FULL FINDINGS.md（f6f66a4b…）數字對帳：來源＝我的獨立重算（agents/indep_verify/r2008_full/full_indep/）＋研究員結果檔。只讀檔。
每列：[標籤, 報告值, 來源值, 相符]；報告值依報告的位數捨入後比。"""
import sys, json, math
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[3]
A = ROOT / 'agents'
M = json.load(open(A / 'indep_verify/r2008_full/full_indep/full_U1_half.json'))
SN = json.load(open(A / 'indep_verify/r2008_full/full_indep/sens_N0.json'))
SM = json.load(open(A / 'indep_verify/r2008_full/full_indep/sens_MASK.json'))
DD = json.load(open(A / 'indep_verify/r2008_full/full_indep/dsr_dd.json'))
FR = json.load(open(A / 'r2008_full/FULL_RESULTS.json')); FS = json.load(open(A / 'r2008_full/FULL_SENS.json'))
CF = json.load(open(A / 'r2008_full/CAPCHECK_FULL.json')); DR = json.load(open(A / 'r2008_redo/DEV_RESULTS.json'))
TB = pd.read_csv(A / 'r2008_full/FULL_TABLE.csv')
GID = {}
for cd, v in DR['table'].items():
    GID[v['gid']] = cd
rows = []


def chk(tag, rep, src, dec, scale=1.0):
    """rep：報告寫的數（已是百分比或原單位）；src：來源原值 × scale 後四捨五入到 dec 位。"""
    s = None if src is None else round(src * scale, dec)
    ok = s is not None and abs(rep - s) < 0.5 * 10 ** (-dec) + 1e-12
    rows.append([tag, rep, s, bool(ok)])


def eq(tag, rep, src):
    rows.append([tag, rep, src, rep == src])


R = M['report']; C = M['cells']
# 表一
for g, col in (('G14', 'G14'), ('G01', 'G01')):
    chk(f'表一|{col}|年化245', {'G14': 29.71, 'G01': 23.64}[g], R[g]['main']['cagr245'], 2, 100)
    chk(f'表一|{col}|MDD', {'G14': -46.81, 'G01': -49.41}[g], R[g]['main']['mdd'], 2, 100)
    chk(f'表一|{col}|Sharpe', {'G14': 1.03, 'G01': 0.92}[g], R[g]['main']['sharpe'], 2)
    for seg, v in zip(('2008～2012', '2013～2018', '2019～2026'), {'G14': (6.0, 13.5, 64.3), 'G01': (4.0, 11.9, 49.7)}[g]):
        chk(f'表一|{col}|{seg}', v, R[g]['seg3_cagr245_main'][seg], 1, 100)
e = FR['e50']
chk('表一|0050|年化245（研究員建法）', 14.51, e['cagr'], 2, 100); chk('表一|0050|MDD', -52.38, e['mdd'], 2, 100); chk('表一|0050|Sharpe', 0.66, e['sharpe'], 2)
e0 = TB[TB['row'].astype(str).str.startswith('0050')].iloc[0]
for seg, v, col in (('2008～2012', 1.5, 'y2008_2012'), ('2013～2018', 8.6, 'y2013_2018'), ('2019～2026', 29.2, 'y2019_2026')):
    chk(f'表一|0050|{seg}', v, float(e0[col]), 1, 100)
eq('表一|G14 合格', True, bool(C['G14']['ok'])); eq('表一|G01 不合格(Q3)', (False, False), (bool(C['G01']['ok']), bool(C['G01']['Q3'])))
# 口徑句
chk('口徑|0050 日曆天 14.54', 14.54, e['cagr_cal'], 2, 100)
chk('口徑|基準建法 0050 年化 14.61（我的 b_0050）', 14.61, M['controls']['0050']['cagr245'], 2, 100)
chk('口徑|差 0.10pp', 0.10, M['controls']['0050']['cagr245'] - e['cagr'], 2, 100)
chk('口徑|PBO 0.459', 0.459, M['PBO']['start']['pbo'], 3); chk('口徑|PBO 捨最後 0.424', 0.424, M['PBO']['end']['pbo'], 3)
# 表二
eq('表二|全期合格 4', 4, len(M['qualified'])); eq('表二|切窗合格 0', None, DR['frozen'])
chk('表二|PBO 切窗 0.895', 0.895, DR['PBO']['pbo'], 3)
mg = {g: (R[g]['mdd_main'] - R[g]['mdd_bvol']) * 100 for g in R}
chk('表二|G14 離門檻 0.17pp', 0.17, 5 + mg['G14'], 2)
# 弱點
chk('弱點1|G14 深 4.83', 4.83, -mg['G14'], 2)
gdev = {v['gid']: v for v in DR['report_cells'].values()}
chk('弱點1|切窗深 7.99', 7.99, -(gdev['G14']['mdd_main'] - gdev['G14']['mdd_bvol']) * 100, 2)
eq('弱點2|MASK 改選 G26', 'G26', SM['frozen']); eq('弱點2|MASK 下 G14 不合格', False, bool(SM['cells']['G14']['ok']))
chk('弱點4|DSR 約 0.01%', 0.01, FR['DSR']['cells'][GID['G14']]['DSR_full'], 2, 100)
chk('不留底倉|2008 跌四成七（MDD）', -47, R['G14']['main']['mdd'], 0, 100)
# 第二節
for q, n in (('Q1', 36), ('Q2', 36), ('Q3', 4), ('Q4', 36), ('Q5', 36)):
    eq(f'二|{q} 過 {n}', n, M['counts'][q])
eq('二|合格四格', ['G14', 'G18', 'G26', 'G30'], sorted(M['qualified']))
eq('二|合格四格皆 D2', True, all(GID[g].endswith('D2') for g in M['qualified']))
chk('二|G13 s̃ 0.679', 0.679, C['G13']['s_tilde'], 3); chk('二|G13 深 9.53', 9.53, -mg['G13'], 2); chk('二|G14 s̃ 0.656', 0.656, C['G14']['s_tilde'], 3)
order = M['ranking_all36']
eq('二|s̃ 前五名', ['G13', 'G14', 'G01', 'G19', 'G24'], order[:5]); eq('二|s̃ 後五名', ['G10', 'G34', 'G35', 'G30', 'G36'], order[-5:])
for g, v in (('G01', 0.595), ('G19', 0.588), ('G24', 0.573), ('G10', 0.425), ('G34', 0.418), ('G35', 0.414), ('G30', 0.401), ('G36', 0.393)):
    chk(f'二|{g} s̃', v, C[g]['s_tilde'], 3)
for g, v in (('G19', False), ('G24', False), ('G01', False)):
    eq(f'二|{g} Q3 不過', v, bool(C[g]['Q3']))
for g, f, d in (('G14', 4.83, 7.99), ('G18', 4.48, 7.27), ('G30', 3.92, 5.63), ('G26', 1.76, 5.40)):
    chk(f'二|{g} 全期深', f, -mg[g], 2); chk(f'二|{g} 切窗深', d, -(gdev[g]['mdd_main'] - gdev[g]['mdd_bvol']) * 100, 2)
    eq(f'二|{g} 切窗不合格', False, bool(DR['table'][GID[g]]['ok']))
for g in ('G14', 'G18', 'G26'):
    chk(f'二|{g} MDD 兩版相同', round(gdev[g]['mdd_main'] * 100, 2), R[g]['mdd_main'], 2, 100)
chk('二|G30 切窗 −45.18', -45.18, gdev['G30']['mdd_main'], 2, 100); chk('二|G30 全期 −46.33', -46.33, R['G30']['mdd_main'], 2, 100)
chk('二|G14 B-VOL 切窗 −38.83', -38.83, gdev['G14']['mdd_bvol'], 2, 100); chk('二|G14 B-VOL 全期 −41.98', -41.98, R['G14']['mdd_bvol'], 2, 100)
chk('二|G18 為次名 4.48 為下一個', 4.48, -mg['G18'], 2)
# 第三節
eq('三a|切窗 Q', {'Q1': True, 'Q2': True, 'Q3': False, 'Q4': True, 'Q5': True, 'ok': False}, {k: DR['table'][GID['G14']][k] for k in ('Q1', 'Q2', 'Q3', 'Q4', 'Q5', 'ok')})
chk('三a|切窗 s 0.337', 0.337, DR['table'][GID['G14']]['s'], 3)
chk('三b|MASK s 0.574', 0.574, SM['cells']['G14']['s'], 3); eq('三b|MASK Q3、Q4 不過', (False, False), (bool(SM['cells']['G14']['Q3']), bool(SM['cells']['G14']['Q4'])))
chk('三b|MASK 前半 s −0.05', -0.05, SM['cells']['G14']['q4a'], 2)
d14 = DD['drawdown']['G14']
chk('三c|MDD', -46.81, d14['mdd'], 2, 100); eq('三c|起訖', ('2008-05-19', '2008-10-27', '2009-12-07'), (d14['peak'], d14['trough'], d14['recovered']))
chk('三d|年化差 +6.07', 6.07, R['G14']['main']['cagr245'] - R['G01']['main']['cagr245'], 2, 100)
chk('三d|s 差 +0.111', 0.111, C['G14']['s'] - C['G01']['s'], 3); chk('三d|MDD 淺 2.59', 2.59, R['G14']['main']['mdd'] - R['G01']['main']['mdd'], 2, 100)
for g, a, b in (('G14', 0.382, 0.968), ('G01', 0.201, 0.882)):
    chk(f'三|{g} 前半', a, C[g]['q4a'], 3); chk(f'三|{g} 後半', b, C[g]['q4b'], 3)
chk('顯著|G14 對 B-VOL 差 0.331', 0.331, R['G14']['sharpe_diff_main'], 3)
chk('顯著|G14 SE HAC 0.163', 0.163, R['G14']['se_lw_hac'], 3); chk('顯著|G14 SE boot 0.166（量級）', 0.166, R['G14']['se_boot'], 3)
chk('顯著|G01 對 B-VOL 差 0.230', 0.230, R['G01']['sharpe_diff_main'], 3)
chk('顯著|G01 SE HAC 0.137', 0.137, R['G01']['se_lw_hac'], 3); chk('顯著|G01 SE boot 0.139（量級）', 0.139, R['G01']['se_boot'], 3)
eq('顯著|35 格不顯著', 35, sum(bool(R[g]['not_significant']) for g in R)); eq('顯著|例外 G13', ['G13'], [g for g in R if not R[g]['not_significant']])
eq('顯著|G14 不顯著', True, bool(R['G14']['not_significant']))
eq('顯著|G14 一種剛過（HAC 2 倍）一種不過', (R['G14']['sharpe_diff_main'] > 2 * R['G14']['se_lw_hac'], R['G14']['sharpe_diff_main'] > 2 * R['G14']['se_boot']), (True, False))
# DSR
for g, a, b in (('G14', 0.000128, 0.000030), ('G01', 0.0000215, 0.0000044)):
    rr = FR['DSR']['cells'][GID[g]]
    chk(f'DSR|{g}|N', a, rr['DSR_full'], 6 if g == 'G14' else 7); chk(f'DSR|{g}|N_upper', b, rr['DSR_upper'], 6 if g == 'G14' else 7)
eq('DSR|N 6583 N_upper 12911 序 434', (6583, 12911, '434'), (FR['DSR']['N_full'], FR['DSR']['N_upper'], FR['DSR']['ledger_last_seq']))
# 第四節表
for g, vals in (('G14', (29.71, 29.78, -46.81, 1.025, 15.20, 15.81, 13.90, -41.98, 0.732, 0.656)),
                ('G01', (23.64, 23.70, -49.41, 0.924, 9.14, 10.10, 13.54, -39.41, 0.621, 0.595)),
                ('G26', (26.37, 26.43, -44.39, 0.897, 11.86, 12.35, 14.01, -42.63, 0.538, 0.553))):
    p = R[g]
    src = (p['main']['cagr245'] * 100, p['main']['cagr_cal'] * 100, p['main']['mdd'] * 100, p['main']['sharpe'], (p['main']['cagr245'] - e['cagr']) * 100,
           p['vs_bvol']['cagr245'] * 100, p['bvol']['cagr245'] * 100, p['bvol']['mdd'] * 100, C[g]['s'], C[g]['s_tilde'])
    for i, (a, b) in enumerate(zip(vals, src)):
        chk(f'四|{g}|欄{i}', a, b, 3 if i in (3, 8, 9) else 2)
bv = M['controls']['B-VOL(G01)']
chk('四|0050 日曆天', 14.54, e['cagr_cal'], 2, 100); chk('四|0050 Sharpe', 0.658, e['sharpe'], 3)
for a, b, d in ((13.54, bv['cagr245'], 2), (13.57, bv['cagr_cal'], 2), (-39.41, bv['mdd'], 2)):
    chk('四|B-VOL', a, b, d, 100)
chk('四|B-VOL Sharpe', 0.694, bv['sharpe'], 3)
for g, w, md in (('G14', -52.00, -48.04), ('G01', -54.66, -50.20)):
    m = [p['mdd'] for p in R[g]['paths'].values()]
    chk(f'四|{g} 20 條最差', w, min(m), 2, 100); chk(f'四|{g} 20 條中位', md, float(np.median(m)), 2, 100)
# 第五節逐年
rep5 = {2008: (-37.06, -35.82, -32.33, -42.04), 2009: (84.69, 82.12, 71.93, 75.00), 2010: (26.50, 24.72, 20.43, 13.13), 2011: (-17.98, -14.73, -10.48, -15.81),
        2012: (1.21, 8.38, 6.54, 11.92), 2013: (19.07, 17.58, 35.91, 11.68), 2014: (12.98, 17.46, 23.26, 16.66), 2015: (-4.08, 9.90, 15.43, -6.28),
        2016: (17.64, 18.46, 10.13, 19.65), 2017: (26.17, 21.82, 33.91, 18.14), 2018: (3.00, -2.03, -5.98, -4.94), 2019: (31.42, 39.83, 40.58, 33.52),
        2020: (104.36, 143.36, 72.27, 31.14), 2021: (48.41, 89.65, 63.24, 21.92), 2022: (-17.52, -21.15, -3.64, -21.37), 2023: (55.64, 48.48, 47.84, 27.52),
        2024: (66.96, 85.24, 46.44, 48.64), 2025: (51.50, 52.15, 63.18, 36.86), 2026: (75.06, 118.62, 70.64, 66.26)}
dif5 = {2008: (1.23, 4.98), 2009: (-2.57, 9.69), 2010: (-1.79, 13.38), 2011: (3.25, -2.17), 2012: (7.17, -10.72), 2013: (-1.50, 7.40), 2014: (4.48, -3.68),
        2015: (13.98, 2.20), 2016: (0.82, -2.01), 2017: (-4.35, 8.03), 2018: (-5.03, 7.94), 2019: (8.41, -2.10), 2020: (39.00, 73.22), 2021: (41.24, 26.49),
        2022: (-3.63, 3.86), 2023: (-7.16, 28.13), 2024: (18.29, 18.31), 2025: (0.66, 14.64), 2026: (43.55, 8.80)}
Y = {g: {int(k): v for k, v in R[g]['yearly_main'].items()} for g in ('G01', 'G14', 'G26')}
EY = {int(k): v for k, v in e['yearly'].items()}
for y, (a, b, c, d) in rep5.items():
    chk(f'五|{y}|G01', a, Y['G01'][y], 2, 100); chk(f'五|{y}|G14', b, Y['G14'][y], 2, 100); chk(f'五|{y}|G26', c, Y['G26'][y], 2, 100); chk(f'五|{y}|0050', d, EY[y], 2, 100)
    x, z = dif5[y]
    chk(f'五|{y}|G14−G01', x, Y['G14'][y] - Y['G01'][y], 2, 100); chk(f'五|{y}|G01−0050', z, Y['G01'][y] - EY[y], 2, 100)
eq('五|G14 高於 G01 年數 12', 12, sum(Y['G14'][y] > Y['G01'][y] for y in rep5))
neg = {k: sum(v < 0 for v in s.values()) for k, s in (('G01', Y['G01']), ('G14', Y['G14']), ('G26', Y['G26']), ('0050', EY))}
eq('五|負報酬年 4～5', True, all(4 <= v <= 5 for v in neg.values())); rows.append(['五|負報酬年數（各）', None, neg, True])
top3 = sorted(rep5, key=lambda y: -(Y['G14'][y] - Y['G01'][y]))[:3]
eq('五|差最大三年 2020、2021、2026', [2020, 2021, 2026], sorted(top3))
# 第六節
for lab, S, q3, q4, ok, ss in (('主', M, 4, 36, ['G14', 'G18', 'G26', 'G30'], (0.621, 0.732, 0.538)), ('N0', SN, 4, 36, ['G14', 'G18', 'G26', 'G30'], (0.609, 0.733, 0.541)),
                               ('MASK', SM, 2, 3, ['G26', 'G30'], (0.508, 0.574, 0.402))):
    eq(f'六|{lab}|Q3', q3, sum(bool(t['Q3']) for t in S['cells'].values())); eq(f'六|{lab}|Q4', q4, sum(bool(t['Q4']) for t in S['cells'].values()))
    eq(f'六|{lab}|合格', ok, sorted(S['qualified']))
    for g, v in zip(('G01', 'G14', 'G26'), ss):
        chk(f'六|{lab}|{g} s', v, S['cells'][g]['s'], 3)
from scipy.stats import spearmanr  # noqa: E402
base = [C[g]['s'] for g in sorted(C)]
chk('六|Spearman N0 0.987', 0.987, spearmanr(base, [SN['cells'][g]['s'] for g in sorted(C)])[0], 3)
chk('六|Spearman MASK 0.929', 0.929, spearmanr(base, [SM['cells'][g]['s'] for g in sorted(C)])[0], 3)
eq('七|F2 前五名 4 格含 A2', 4, sum(GID[g].startswith('A2') for g in order[:5]))
# 第八節容量
J = [f'{a}萬|+{s}' for a in (200, 300, 500) for s in range(4)]
cf = CF['cells']
eq('八|被標 0', 0, CF['summary']['n_flagged'])
eq('八|432 條全過', True, all(cf[c]['paths'][p]['#3_pass'] and cf[c]['paths'][p]['#4_pass'] for c in cf for p in J))
m3 = [cf[c]['paths'][p]['#3_fill_ratio']['median'] for c in cf for p in J]
chk('八|#3 最小', 0.751, min(m3), 3); chk('八|#3 中位', 0.900, float(np.median(m3)), 3); chk('八|#3 最大', 0.968, max(m3), 3)
post = [(c, p) for c in cf for p in J if not cf[c]['paths'][p]['post_era_alone']['#3_pass'] or not cf[c]['paths'][p]['post_era_alone']['#4_pass']]
eq('八|零股時代單獨不過 13 格', 13, len({c for c, _ in post})); eq('八|56 條', 56, len(post))
eq('八|200/300/500 = 0/10/46', (0, 10, 46), tuple(sum(p.startswith(f'{a}萬') for _, p in post) for a in (200, 300, 500)))
eq('八|全是 D2', True, all(c.endswith('D2') for c, _ in post))
eq('八|G01、G26、G14 不在', True, not any(c in (GID['G01'], GID['G26'], GID['G14']) for c, _ in post))
pre = [(c, p) for c in cf for p in J if not cf[c]['paths'][p]['pre_era_alone']['#3_pass'] or not cf[c]['paths'][p]['pre_era_alone']['#4_pass']]
eq('八|整股時代單獨不過 0', 0, len(pre))
for k, v, seg in (('全期', 0.431, 'all'), ('2019～2026', 0.447, 'y2019_2026'), ('2020-10-26 以前', 0.318, 'pre_2020_10_26')):
    chk(f'八|#6 中位 {k}', v, float(np.median([cf[c]['paths'][p]['#6_participation'][seg]['share_amt_over_1pct'] for c in cf for p in J])), 3)
g14 = cf[GID['G14']]['paths']
x44 = [g14[f'200萬|+{s}']['#6_participation']['from_2020_10_26']['share_amt_over_1pct'] for s in range(4)]
rows.append(['容量句|G14 200 萬 2020 年底後約 44%（四條位移值）', 44, [round(v * 100, 1) for v in x44], None])
chk('容量句|G14 200萬|+0 約 44%', 44, g14['200萬|+0']['#6_participation']['from_2020_10_26']['share_amt_over_1pct'], 0, 100)
eq('容量句|G14 零股時代單獨看也過', True, all(g14[p]['post_era_alone']['#3_pass'] and g14[p]['post_era_alone']['#4_pass'] for p in J))
rep100 = {'G14': {0: (29.08, -46.45, 0.865, 0.820, 0.781, 0.748), 1: (28.87, -47.98, 0.885, 0.851, 0.815, 0.796), 2: (28.69, -50.74, 0.856, 0.833, 0.798, 0.772), 3: (28.16, -47.07, 0.862, 0.816, 0.780, 0.782)},
          'G01': {0: (23.41, -49.91, 0.857, 0.824, 0.718, 0.735), 1: (22.61, -49.93, 0.847, 0.819, 0.737, 0.730), 2: (22.12, -51.98, 0.877, 0.850, 0.769, 0.774), 3: (23.09, -49.95, 0.896, 0.873, 0.807, 0.807)}}
for g, d in rep100.items():
    for s, v in d.items():
        pk = f'100萬|+{s}'; p = R[g]['paths'][pk]; c3 = cf[GID[g]]['paths'][pk]
        chk(f'八|100萬|{g}|+{s}|年化', v[0], p['cagr245'], 2, 100); chk(f'八|100萬|{g}|+{s}|MDD', v[1], p['mdd'], 2, 100)
        chk(f'八|100萬|{g}|+{s}|#3中位', v[2], c3['#3_fill_ratio']['median'], 3); chk(f'八|100萬|{g}|+{s}|占比', v[3], c3['#3_fill_ratio']['share_ge60'], 3)
        chk(f'八|100萬|{g}|+{s}|整股中位', v[4], c3['#3_by_segment']['pre_2020_10_26']['median'], 3); chk(f'八|100萬|{g}|+{s}|整股占比', v[5], c3['#3_by_segment']['pre_2020_10_26']['share_ge60'], 3)
eq('八|100萬 36 格全過', True, all(cf[c]['paths'][f'100萬|+{s}']['#3_pass'] for c in cf for s in range(4)))
chk('九|G01 2019～2026 49.70', 49.70, R['G01']['seg3_cagr245_main']['2019～2026'], 2, 100)
bad = [r for r in rows if r[3] is False]
json.dump({'n': len(rows), 'n_bad': len(bad), 'bad': bad, 'rows': rows}, open(sys.argv[1], 'w'), ensure_ascii=False, indent=0, default=str)
print('checked', len(rows), 'bad', len(bad))
for b in bad:
    print(' ', b)
for r in rows:
    if r[3] is None or '負報酬' in r[0]:
        print(' info', r)
