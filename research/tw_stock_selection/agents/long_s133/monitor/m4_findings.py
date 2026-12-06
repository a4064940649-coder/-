#!/usr/bin/env python3
"""MON-29 m4：FINDINGS.txt 的數字逐項對 results.json（表格自動解析＋散句逐一列出）。只讀。python3 -I -B m4_findings.py"""
import json, re
from pathlib import Path
import numpy as np
D = Path('/home/user/-/research/tw_stock_selection/agents/long_s133')
R = json.load(open(D / 'results.json'))
F = (D / 'FINDINGS.txt').read_text().split('\n')
M = '100萬|+0'
J = R['judge']['v3_strict']
NM = {'基底（W10_70）': 'base', 'excl|FH|≤−0.5': 'excl|FH|FH<=-0.5', 'excl|FH|≤−1': 'excl|FH|FH<=-1', 'excl|FH|≤−2': 'excl|FH|FH<=-2',
      'excl|DSNET|≤−0.1': 'excl|DSNET|DSNET<=-0.1', 'excl|DSNET|≤−0.5': 'excl|DSNET|DSNET<=-0.5', 'excl|DSNET|≤−1': 'excl|DSNET|DSNET<=-1'}
for c in R['cells']:
    if not c.startswith('excl'):
        NM[c] = c
num = lambda s: float(s.replace('−', '-').replace('＋', '+'))
bad = []; n = 0


def chk(tag, txt, val, dec):
    global n
    n += 1
    if abs(num(txt) - round(val, dec)) > 10 ** (-dec) * 0.51:
        bad.append((tag, txt, round(val, dec + 2)))


# 第四節主路徑表（第 66～82 行）
for ln in F[65:82]:
    name = re.split(r'\s{2,}', ln.strip())[0].replace('★凍結', '').strip()
    toks = re.findall(r'[−\-+＋]?\d+\.\d+', ln.strip()[len(name):].replace('★凍結', ''))
    c = NM[name]; W = R['paths'][c]['v3_strict'][M]['W']
    vals = [W['TR']['CAGR'] * 100, W['VA']['CAGR'] * 100, W['FULL']['CAGR'] * 100, W['A0815']['CAGR'] * 100, W['B1518']['CAGR'] * 100, W['VA1']['CAGR'] * 100,
            W['VA2']['CAGR'] * 100, W['TR']['maxDD'] * 100, W['VA']['maxDD'] * 100, W['VA']['sharpe']]
    decs = [2] * 9 + [3]
    for t, v, d in zip(toks, vals, decs):
        chk(f'sec4 {c}', t, v, d)
# 0050 行
b = R['bench_0050']['W']
for t, v in zip(re.findall(r'\d+\.\d+', F[64]), [b['TR']['CAGR'] * 100, b['VA']['CAGR'] * 100, b['FULL']['CAGR'] * 100]):
    chk('sec4 0050', t, v, 2)
# 第五節選格表（第 90～105 行）
rows = {r['cell']: r for r in J['select']['rows']}
for ln in F[89:105]:
    name = re.split(r'\s{2,}', ln.strip())[0]; c = NM[name]; r = rows[c]
    toks = re.findall(r'[−\-+＋]?\d+\.\d+|\b\d{3}\b', ln.strip()[len(name):])
    for t, v, d in zip(toks, [r['sharpe'], r['d_sharpe'], r['maxDD'] * 100, r['med4'], r['trades']], [3, 3, 2, 3, 0]):
        chk(f'sec5 {c}', t, v, d)
    q = '合格' in ln
    if q != r['qualified']:
        bad.append(('sec5 qualified', c, r['qualified']))
# 第七節配對表（第 125～140 行）
for ln in F[124:140]:
    name = re.split(r'\s{2,}', ln.strip())[0]; c = NM[name]; P = J['paired'][c]
    toks = re.findall(r'[−\-+＋]?\d+\.\d+/\d+(?:\([−\-+＋]?\d+\.\d+\))?', ln)
    keys = ['TR', 'VA', 'A0815', 'B1518', 'VA1', 'VA2']
    for t, w in zip(toks, keys):
        m = re.match(r'([−\-+＋]?\d+\.\d+)/(\d+)(?:\(([−\-+＋]?\d+\.\d+)\))?', t)
        chk(f'sec7 {c} {w} med', m.group(1), P[w]['CAGR']['med'], 2)
        if int(m.group(2)) != P[w]['CAGR']['npos']:
            bad.append((f'sec7 {c} {w} npos', m.group(2), P[w]['CAGR']['npos']))
        if m.group(3):
            chk(f'sec7 {c} {w} dom', m.group(3), P[w]['CAGR']['diff_of_medians'], 2)
    m = re.findall(r'([−\-+＋]?\d+\.\d+)/(\d+)\s*$', ln)[0]
    chk(f'sec7 {c} VAmdd', m[0], P['VA']['maxDD']['med'], 2)
    if int(m[1]) != P['VA']['maxDD']['npos']:
        bad.append((f'sec7 {c} VAmdd npos', m[1], P['VA']['maxDD']['npos']))
print('table numbers checked', n, 'mismatch', len(bad))
for x in bad:
    print('  ', x)

# 散句：印出 results 對應值，人工核對
pr = lambda *a: print(*a)
V = {v['cell']: v for v in J['valid']}
pr('\n[sec1/6] VA', {c: (round(v['CAGR'] * 100, 2), round(v['sharpe'], 3), round(v['maxDD'] * 100, 2), round(v['dsr'], 3), round(v['dsr04'], 3),
                     round(v['paired20']['med'], 2), v['paired20']['npos'], round(v['paired20']['min'], 2), round(v['paired20']['max'], 2),
                     round(v['paired20']['med_cell'], 2), round(v['paired20']['med_base'], 2)) for c, v in V.items()},
   'base dsr', round(J['valid'][0]['base']['dsr'], 3), round(J['valid'][0]['base']['dsr04'], 3))
pr('[sec1] DSNET rerank A0815 paired', {c: (round(J['paired'][c]['A0815']['CAGR']['med'], 2), J['paired'][c]['A0815']['CAGR']['npos'],
                                          round(J['paired'][c]['VA']['CAGR']['med'], 2), J['paired'][c]['VA']['CAGR']['npos'],
                                          round(J['paired'][c]['VA2']['CAGR']['med'], 2), J['paired'][c]['VA2']['CAGR']['npos']) for c in R['cells'] if c.startswith('rerank|DSNET')})
pr('[sec1] FH excl/rerank VA paired med range', sorted(round(J['paired'][c]['VA']['CAGR']['med'], 2) for c in R['cells'] if c.split('|')[1] == 'FH' and not c.startswith('tilt')))
pr('[sec8] P3', {w: (round(J['P3'][w]['base_med'], 2), round(J['P3'][w]['family_med'], 2), round(J['P3'][w]['P3'], 2), J['P3'][w]['base_rank'],
                     round(J['P3'][w]['all340_med'], 2), round(J['P3'][w]['all340_p10'], 2)) for w in J['P3']})
for k in ('v3_x125', 'v3_x2', 'v2_strict'):
    JJ = R['judge'][k]
    pr(f'[sec12] {k}', 'nq', JJ['select']['n_qualified'], 'picked', JJ['select']['picked'], 'P3 VA', round(JJ['P3']['VA']['P3'], 2), JJ['P3_label'],
       [(v['cell'], round(v['CAGR'] * 100, 2), round(v['base']['CAGR'] * 100, 2), round(v['maxDD'] * 100, 2), round(v['base']['maxDD'] * 100, 2), round(v['dsr'], 3),
         v['paired20']['npos'], round(v['paired20']['med'], 2)) for v in JJ['valid']],
       'orig', JJ['orig_split']['select']['picked'], [(round(v['dsr'], 2)) for v in JJ['orig_split']['valid']])
D5 = J['data05_select']; pr('[sec12] DATA05', D5['select']['n_qualified'], D5['select']['picked'], round(D5['select']['base']['CAGR'] * 100, 2), round(D5['select']['base']['sharpe'], 3))
MK = R['mask_main']; pr('[sec12] MASK base', round(MK['base']['TR']['CAGR'] * 100, 2), round(MK['base']['VA']['CAGR'] * 100, 2),
                       'VA diffs', sorted(round(MK[c]['d_VA_CAGR_pp'], 2) for c in R['cells']), 'TR pos', sum(MK[c]['d_TR_CAGR_pp'] > 0 for c in R['cells']),
                       'DSNET rerank TR diff', [round(MK[c]['d_TR_CAGR_pp'], 2) for c in R['cells'] if c.startswith('rerank|DSNET')])
OS = J['orig_split']; pr('[sec10] orig base', round(OS['select']['base']['CAGR'] * 100, 2), round(OS['select']['base']['sharpe'], 3), round(OS['select']['base']['maxDD'] * 100, 2),
                         'OVA base', round(R['paths']['base']['v3_strict'][M]['W']['OVA']['CAGR'] * 100, 2))
r5 = [r for r in OS['select']['rows'] if r['cell'] == 'rerank|DSNET|0.5'][0]
pr('   rerank|DSNET|0.5', round(r5['sharpe'], 3), round(r5['d_sharpe'], 3), round(r5['maxDD'] * 100, 2), round(r5['med4'], 3), 'base med4', round(OS['select']['base']['med4'], 3),
   'OVA', round(R['paths']['rerank|DSNET|0.5']['v3_strict'][M]['W']['OVA']['CAGR'] * 100, 2), round(R['paths']['rerank|DSNET|0.5']['v3_strict'][M]['W']['OVA']['maxDD'] * 100, 2))
pr('[sec4] cal CAGR full', {c: round(R['paths'][c]['v3_strict'][M]['W']['FULL']['CAGR_cal'] * 100, 2) for c in ('base', 'rerank|DSNET|0.5', 'rerank|DSNET|1', 'tilt|FH|0.5')})
C = R['concentration_main']
for c in ('rerank|DSNET|1', 'tilt|FH|0.5', 'rerank|DSNET|0.5', 'excl|FH|FH<=-0.5'):
    pr('[sec11]', c, round(C[c]['pnl_diff_total'] / 1e4), round(C[c]['final_nav_diff'] / 1e4), round(C[c]['top1_share'], 3), round(C[c]['top3_share'], 3), C[c]['top5'][:3],
       C[c]['years_won'], C[c]['years_lost'], {y: round(v, 1) for y, v in C[c]['yearly_diff_pp'].items() if abs(v) > 4})
DS = R['desc']
pr('[sec11] overlap', {c: round(DS[c]['overlap_vs_base'], 2) for c in R['cells']})
pr('[sec11] nflag', {c: (round(DS[c]['nflag_top20_avg'], 2), round(DS[c].get('nflag_top20_avg_TR', 0), 2), round(DS[c].get('nflag_top20_avg_VA', 0), 2)) for c in R['cells'] if c.startswith('excl')})
pr('[sec11] avg_targets', sorted(round(DS[c]['avg_targets'], 2) for c in R['cells']), 'tilt m', {c: DS[c].get('tilt_m') for c in R['cells'] if c.startswith('tilt')})
pr('[sec9] uw', {c: {k: (round(v['depth'] * 100, 2), v['peak'], v['trough'], v['recovered']) for k, v in R['paths'][c]['v3_strict'][M]['uw'].items()} for c in ('base', 'rerank|DSNET|1', 'tilt|FH|0.5')})
pr('[sec9] 0050 bears', {k: round(v * 100, 2) for k, v in R['bench_0050']['bears'].items()})
HW = R['hook_warnings']
tots = {c: {k: sum(x.get('size_min_frac_skip', 0) for x in HW[c][k].values()) for k in HW[c]} for c in R['cells'] if c.startswith('tilt')}
pr('[sec3] size warn 20-path totals', tots, 'any size_over_avail', any('size_over_avail' in x for c in HW for k in HW[c] for x in HW[c][k].values()))
pr('[sec3] main warn', R['hook_warnings_main_v3_strict'])
pr('[cov]', R['chip_coverage_in_universe_shift0'])
pr('[top] trials', R['n_trials'], 'identical', R['cells_identical_to_base'])
pr('[sec5] best sharpe cell VA', J['best_sharpe_cell_valid']['cell'], round(J['best_sharpe_cell_valid']['CAGR'] * 100, 2))
pr('[sec6] VA1/VA2 sub', {c: (round(J['paired'][c]['VA1']['CAGR']['med'], 2), J['paired'][c]['VA1']['CAGR']['npos'], round(J['paired'][c]['VA2']['CAGR']['med'], 2), J['paired'][c]['VA2']['CAGR']['npos']) for c in V})
pr('[sec6] drop', R['drop_best_year'])
