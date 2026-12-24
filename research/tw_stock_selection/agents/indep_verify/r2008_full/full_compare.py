#!/usr/bin/env python3
"""全期版：我的 recheck 輸出 與 研究員 FULL_RESULTS.json／FULL_TABLE.csv 逐欄比對。
容差：旗標、條數、名次、鄰格逐項相同；數值相對差 ≤ 1e-9（拔靴標準誤只比量級：相對差 ≤ 5%，實作不要求相同，MON 六 (5)）。
用法：python3 -I -B full_compare.py <mine.json> <FULL_RESULTS.json> <FULL_TABLE.csv> <out.json>"""
import sys, json, importlib.util, os
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('rc', os.path.join(HERE, 'recheck.py')); RC = importlib.util.module_from_spec(spec); spec.loader.exec_module(RC)
M = json.load(open(sys.argv[1])); F = json.load(open(sys.argv[2])); TB = pd.read_csv(sys.argv[3])
DEF = RC.DEF; UNDEF = RC.UNDEF
rows, bad = [], []


def cmp(tag, a, b, kind='num', tol=1e-9):
    if kind == 'eq':
        ok = a == b
    elif a is None or b is None or (isinstance(b, float) and np.isnan(b)):
        ok = (a is None or (isinstance(a, float) and np.isnan(a))) and (b is None or (isinstance(b, float) and np.isnan(b)))
    else:
        a, b = float(a), float(b); ok = a == b or abs(a - b) <= tol * max(abs(a), abs(b), 1e-300)
    rows.append([tag, a, b, bool(ok)])
    if not ok:
        bad.append([tag, a, b])


for g, t in M['cells'].items():
    cd = DEF[g]; ft = F['table'][cd]; fr = F['report_cells'][cd]; rp = M['report'][g]
    cmp(f'{g}|gid', g, ft['gid'], 'eq')
    for k in ('s', 's_tilde'):
        cmp(f'{g}|{k}', t[k], ft[k])
    cmp(f'{g}|n_pos', t['n_pos'], ft['n_pos'], 'eq')
    for q in ('Q1', 'Q2', 'Q3', 'Q4', 'Q5', 'ok'):
        cmp(f'{g}|{q}', bool(t[q]), bool(ft[q]), 'eq')
    cmp(f'{g}|neighbors', sorted(t['neighbors']), sorted(UNDEF[x] for x in ft['neighbors']), 'eq')
    cmp(f'{g}|q4_first', t['q4a'], fr['seg_s_median'][0]); cmp(f'{g}|q4_second', t['q4b'], fr['seg_s_median'][1])
    cmp(f'{g}|sigma_star', rp['sigma_star'], fr['sigma_star']); cmp(f'{g}|sigma_days', rp['sigma_days'], fr['sigma_days'], 'eq')
    cmp(f'{g}|mdd_main', rp['mdd_main'], fr['mdd_main']); cmp(f'{g}|mdd_bvol', rp['mdd_bvol'], fr['mdd_bvol'])
    cmp(f'{g}|nw_se_s', rp['nw_se_s_main'], fr['s_nw_se_main'])
    sv = fr['sharpe_vs_bvol_main']
    cmp(f'{g}|sharpe_diff', rp['sharpe_diff_main'], sv['diff']); cmp(f'{g}|se_lw_hac', rp['se_lw_hac'], sv['se_lw_hac'])
    if rp.get('se_boot') is not None:
        cmp(f'{g}|se_boot(量級)', rp['se_boot'], sv['se_boot'], tol=0.05)
    cmp(f'{g}|not_significant', bool(rp['not_significant']), bool(sv['not_significant']), 'eq')
    cmp(f'{g}|rate0_s', rp['rate0']['s_median'], fr['rate0']['s_median']); cmp(f'{g}|rate0_npos', rp['rate0']['n_pos'], fr['rate0']['n_pos'], 'eq')
    mn = fr['main']
    for a, b in (('cagr245', 'cagr'), ('cagr_cal', 'cagr_cal'), ('mdd', 'mdd'), ('sharpe', 'sharpe')):
        cmp(f'{g}|main_{b}', rp['main'][a], mn[b])
    for y, v in rp['yearly_main'].items():
        cmp(f'{g}|y{y}', v, mn['yearly'][str(y)])
    for pk, pv in rp['paths'].items():
        fp = F['report_paths'][cd][pk]
        cmp(f'{g}|{pk}|s', pv['s'], fp['s']); cmp(f'{g}|{pk}|cagr', pv['cagr245'], fp['cagr']); cmp(f'{g}|{pk}|mdd', pv['mdd'], fp['mdd']); cmp(f'{g}|{pk}|sharpe', pv['sharpe245'], fp['sharpe'])
    # FULL_TABLE（6 位小數）
    tr = TB[TB['gid'] == g].iloc[0]
    for a, b in ((rp['main']['cagr245'], 'cagr'), (rp['main']['cagr_cal'], 'cagr_cal'), (rp['main']['mdd'], 'mdd'), (rp['main']['sharpe'], 'sharpe'),
                 (rp['vs_0050']['cagr245'], 'ex_cagr_vs_0050'), (rp['vs_bvol']['cagr245'], 'ex_cagr_vs_bvol'), (rp['bvol']['cagr245'], 'bvol_cagr'), (rp['bvol']['mdd'], 'bvol_mdd'),
                 (t['s'], 's'), (t['s_tilde'], 's_tilde')):
        cmp(f'{g}|TABLE|{b}', round(a, 6), float(tr[b]), tol=0)
    for y, v in rp['yearly_main'].items():
        cmp(f'{g}|TABLE|y{y}', round(v, 6), float(tr[f'y{y}']), tol=0)
    s3 = rp['seg3_cagr245_main']
    for a, b in (('2008～2012', 'y2008_2012'), ('2013～2018', 'y2013_2018'), ('2019～2026', 'y2019_2026')):
        cmp(f'{g}|TABLE|{b}', round(s3[a], 6), float(tr[b]), tol=0)
    cmp(f'{g}|TABLE|rank', M['ranking_all36'].index(g) + 1, int(tr['rank']), 'eq')
# 對照列
e = F['e50']; c = M['controls']['0050']
for a, b in (('cagr245', 'cagr'), ('cagr_cal', 'cagr_cal'), ('mdd', 'mdd'), ('sharpe', 'sharpe')):
    cmp(f'0050|{b}', c[a], e[b])
for y, v in c['yearly'].items():
    cmp(f'0050|y{y}', v, e['yearly'][str(y)])
for name, lab in (('0050', '0050'), ('B-VOL(G01)', 'B-VOL')):
    tr = TB[TB['row'].astype(str).str.startswith(lab)].iloc[0]; c = M['controls'][name]
    for a, b in (('cagr245', 'cagr'), ('cagr_cal', 'cagr_cal'), ('mdd', 'mdd'), ('sharpe', 'sharpe')):
        cmp(f'{name}|TABLE|{b}', round(c[a], 6), float(tr[b]), tol=0)
    for y, v in c['yearly'].items():
        cmp(f'{name}|TABLE|y{y}', round(v, 6), float(tr[f'y{y}']), tol=0)
    for a, b in (('2008～2012', 'y2008_2012'), ('2013～2018', 'y2013_2018'), ('2019～2026', 'y2019_2026')):
        cmp(f'{name}|TABLE|{b}', round(c['seg3'][a], 6), float(tr[b]), tol=0)
# 選格與排名
cmp('top', M['frozen'], F['top_gid'], 'eq')
cmp('qualified', M['qualified'], [UNDEF[x] for x in F['ranking']], 'eq')
cmp('rank_by_s_tilde', M['ranking_all36'], [UNDEF[x] for x in F['rank_by_s_tilde']], 'eq')
for d in ('start', 'end'):
    cmp(f'PBO_{d}', M['PBO'][d]['pbo'], F['PBO']['pbo'])
    cmp(f'PBO_{d}_Tused', M['PBO'][d]['T_used'], F['PBO']['T_used'], 'eq')
json.dump({'n_compared': len(rows), 'n_mismatch': len(bad), 'mismatches': bad}, open(sys.argv[4], 'w'), ensure_ascii=False, indent=0, default=str)
print('compared', len(rows), 'mismatch', len(bad))
for b in bad[:40]:
    print(' ', b)
