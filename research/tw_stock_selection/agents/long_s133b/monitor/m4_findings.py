#!/usr/bin/env python3
"""MON-30 m4：FINDINGS 表格數字自動解析，對我自算（m1_out.pkl）與 results.json；散句列出對應值供人工核對。python3 -I -B m4_findings.py > m4_out.txt"""
import json, re, math, pickle
from pathlib import Path
import numpy as np, pandas as pd

D = Path('/home/user/-/research/tw_stock_selection/agents/long_s133b')
R = json.load(open(D / 'results.json'))
F = (D / 'FINDINGS.txt').read_text(encoding='utf-8').split('\n')
O = pickle.load(open(D / 'monitor/m1_out.pkl', 'rb'))
MAIN = '100萬|+0'
num = lambda s: float(s.replace('−', '-').replace('＋', '+').replace('*', ''))
W = lambda c, w: R['paths'][c]['v3_strict'][MAIN]['W'][w]
bad = []; n = 0


def chk(tag, shown, val, tol):
    global n
    n += 1
    if abs(shown - val) > tol:
        bad.append((tag, shown, val))


# 第五節主路徑表（第 74～90 行）
for line in F[73:90]:
    parts = line.split()
    name = parts[0]
    c = 'base' if name.startswith('基底') else name
    vals = [x for x in parts[1:] if re.match(r'^[−\-+＋]?\d', x)]
    v = [num(x) for x in vals]
    exp = [W(c, 'TR')['CAGR'] * 100, W(c, 'VA')['CAGR'] * 100, W(c, 'FULL')['CAGR'] * 100, W(c, 'A0815')['CAGR'] * 100, W(c, 'B1518')['CAGR'] * 100,
           W(c, 'VA1')['CAGR'] * 100, W(c, 'VA2')['CAGR'] * 100, W(c, 'TR')['maxDD'] * 100, W(c, 'VA')['maxDD'] * 100, W(c, 'VA')['sharpe'], W(c, 'VA')['dsr']]
    for i, (a, b) in enumerate(zip(v, exp)):
        chk(f'五 {c} 欄{i}', a, b, 0.006 if i < 9 else 0.0006)
b5 = R['bench_0050']['W']
for i, (a, b) in enumerate(zip([num(x) for x in F[72].split()[1:]], [b5['TR']['CAGR'] * 100, b5['VA']['CAGR'] * 100, b5['FULL']['CAGR'] * 100, b5['VA']['maxDD'] * 100, b5['VA']['sharpe']])):
    chk(f'五 0050 欄{i}', a, b, 0.006)
# 第六節選格表（第 98～113 行）
sel = {r['cell']: r for r in R['judge']['v3_strict']['select']['rows']}
for line in F[97:113]:
    p = line.split(); c = p[0]
    k = 1 if p[1] != '＝C2' else 1
    v = [x for x in p[1:] if re.match(r'^[−\-+＋]?\d', x)]
    r = sel[c]
    for i, (a, b) in enumerate(zip([num(x) for x in v[:5]], [r['sharpe'], r['d_sharpe'], r['maxDD'] * 100, r['med4'], r['trades']])):
        chk(f'六 {c} 欄{i}', a, b, 0.0006 if i in (0, 1, 3) else (0.006 if i == 2 else 0))
# 第七節配對表（第 120～135 行）
J = R['judge']['v3_strict']['paired']
for line in F[119:135]:
    p = line.split(); c = p[0]
    toks = re.findall(r'([−\-+＋]\d+\.\d+)/(\d+)(?:\(([−\-+＋]\d+\.\d+)\))?', line)
    wins = ['TR', 'VA', 'A0815', 'B1518', 'VA1', 'VA2']
    for (m, k_, dm), w in zip(toks[:6], wins):
        chk(f'七 {c} {w} med', num(m), J[c][w]['CAGR']['med'], 0.006); chk(f'七 {c} {w} npos', int(k_), J[c][w]['CAGR']['npos'], 0)
        if dm:
            chk(f'七 {c} {w} dom', num(dm), J[c][w]['CAGR']['diff_of_medians'], 0.006)
    m, k_ = toks[6][0], toks[6][1]
    chk(f'七 {c} VA MDD med', num(m), J[c]['VA']['maxDD']['med'], 0.006); chk(f'七 {c} VA MDD npos', int(k_), J[c]['VA']['maxDD']['npos'], 0)
print(f'第五、六、七節表格 {n} 個數字自動比對：不符 {len(bad)}')
for b in bad:
    print('  不符', b)

# 散句對應值
js = R['judge']['v3_strict']
print('\n散句對應值（人工核對）')
print(' 第十節空頭表：0050', {k: round(v * 100, 2) for k, v in R['bench_0050']['bears'].items()})
for c in ('base', 'rerank|PLEDGE|1', 'excl|PDSELL|PD30>=1', 'rerank|PDSELL|1'):
    print('   ', c, {k: round(v * 100, 2) for k, v in R['paths'][c]['v3_strict'][MAIN]['bears'].items()})
for c in ('base', 'rerank|PLEDGE|1'):
    print(' 水下期', c, R['paths'][c]['v3_strict'][MAIN]['uw'])
print(' 水下期 0050', R['bench_0050']['uw'])
print(' 第十一節原切法 OTR Sharpe：', {r['cell']: round(r['sharpe'], 3) for r in js['orig_split']['select']['rows']}, '基底', round(js['orig_split']['select']['base']['sharpe'], 3),
      round(js['orig_split']['select']['base']['CAGR'] * 100, 2), round(js['orig_split']['select']['base']['maxDD'] * 100, 2))
print('   OVA 基底', round(W('base', 'OVA')['CAGR'] * 100, 2), round(W('base', 'OVA')['sharpe'], 3), round(W('base', 'OVA')['maxDD'] * 100, 2))
d = R['desc']
print(' 第十二節名單描述：')
for c, x in d.items():
    print('   ', c, {k: (round(v, 3) if isinstance(v, float) else v) for k, v in x.items() if k in ('avg_targets', 'overlap_vs_base', 'months_identical', 'nflag_top20_avg', 'nflag_top20_avg_TR', 'nflag_top20_avg_VA', 'tilt_m')})
for c in ('excl|PLEDGE|PLV>=40', 'excl|PDSELL|PD30>=1', 'rerank|PDSELL|0.25', 'rerank|PLEDGE|1', 'tilt|PLEDGE|0.25', 'tilt|PLEDGE|0.5', 'tilt|PDSELL|0.25', 'tilt|PDSELL|0.5', 'excl|PLEDGE|PCH>=10'):
    x = R['concentration_main'][c]
    print('   集中度', c, round(x['pnl_diff_total'] / 1e4), round(x['final_nav_diff'] / 1e4), x['top3_share'], x['top5'][:3], x['years_won'], x['years_lost'],
          {y: round(v, 1) for y, v in x['yearly_diff_pp'].items() if abs(v) > 7})
print(' 平均持股（main stats avg_npos）', {c: round(R['paths'][c]['v3_strict'][MAIN]['stats']['avg_npos'], 2) for c in R['paths']})
print(' DSR 0.04 範圍（VA）', round(min(W(c, 'VA')['dsr04'] for c in R['cells']), 3), round(max(W(c, 'VA')['dsr04'] for c in R['cells']), 3), '基底', round(W('base', 'VA')['dsr04'], 3))
print(' 全期日曆天年化', {c: round(W(c, 'FULL')['CAGR_cal'] * 100, 2) for c in ('base', 'rerank|PLEDGE|1', 'excl|PDSELL|PD30>=1')})
print(' 訓練段最高格 VA', js['best_sharpe_cell_valid']['cell'], round(js['best_sharpe_cell_valid']['CAGR'] * 100, 2), round(js['best_sharpe_cell_valid']['dsr'], 3), js['best_sharpe_cell_valid']['paired20']['med'], js['best_sharpe_cell_valid']['paired20']['npos'])
print(' 覆蓋率', R['chip_coverage_in_universe_shift0'])
print(' C2 drop best year', R['drop_best_year'])
