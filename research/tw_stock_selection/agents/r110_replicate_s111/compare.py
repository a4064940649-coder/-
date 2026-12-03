#!/usr/bin/env python3
"""R110 比對：my_numbers.json（盲算）＋posthoc.json（事後找差異）vs S111 results.json。容忍：年化差 ≤0.3 個百分點且方向相同；重疊率差 ≤3 個百分點。→ compare.json"""
import json
from pathlib import Path
HERE = Path(__file__).resolve().parent
M = json.loads((HERE / 'my_numbers.json').read_text()); PH = json.loads((HERE / 'posthoc.json').read_text())
S = json.loads((HERE.parent / 's111_preview_vs_signal/results.json').read_text())
rows = []
def add(name, mine, theirs, tol, kind):
    ok = abs(mine - theirs) <= tol and (kind != 'ret' or (mine > 0) == (theirs > 0) or abs(theirs) < 1e-12)
    rows.append(dict(item=name, mine=round(mine, 4), s111=round(theirs, 4), diff=round(mine - theirs, 4), tol=tol, ok=bool(ok)))
for kb in (5, 10):
    o = M['overlap'][f'k{kb}|+0']; t = S['overlap_target_lists'][str(kb)]['all']
    add(f'重疊率 k={kb} 試算沒進正式（%，月平均）', o['trial_not_in_official_mean'] * 100, t['false_mean'] * 100, 3, 'pct')
    add(f'重疊率 k={kb} 正式被試算到（%，月平均）', o['official_covered_by_trial_mean'] * 100, t['recall_mean'] * 100, 3, 'pct')
    sm = S['paths_summary'][f'E{kb}']; e = M['E'][f'k{kb}|both']
    add(f'E{kb} 20 路徑 2019 起年化差中位數（pp，盲算主定義 B＋兩天拉回）', e['B']['median_diff_pp'], sm['since2019_diff_median'] * 100, 0.3, 'ret')
    add(f'E{kb} 贏的路徑數（盲算）', e['B']['n_win'], sm['since2019_n_better'], 0, 'cnt')
    add(f'E{kb} 100 萬主路徑 2019 起年化（%，盲算）', e['B_main']['since2019'] * 100, S['paths']['100萬|+0'][f'E{kb}']['since2019'] * 100, 0.3, 'lvl')
    add(f'E{kb} 100 萬主路徑對現行差（pp，盲算）', e['B_main_diff_pp'], (S['paths']['100萬|+0'][f'E{kb}']['since2019'] - S['paths']['100萬|+0']['CUR']['since2019']) * 100, 0.3, 'ret')
    p = PH[f'k{kb}|official']
    add(f'[事後] E{kb} 中位數差（pp，只在訊號日次日拉回）', p['B_median_diff_pp'], sm['since2019_diff_median'] * 100, 0.3, 'ret')
    add(f'[事後] E{kb} 100 萬主路徑（%，只在訊號日次日拉回）', p['main']['since2019'] * 100, S['paths']['100萬|+0'][f'E{kb}']['since2019'] * 100, 0.3, 'lvl')
add('基準 100 萬 2019 起（%）', M['E']['base']['B_main']['since2019'] * 100, S['paths']['100萬|+0']['CUR']['since2019'] * 100, 1e-9, 'lvl')
add('基準 20 路徑中位數（%）', M['E']['base']['B_median'] * 100, S['paths_summary']['CUR']['since2019_median'] * 100, 1e-9, 'lvl')
blind = [r for r in rows if not r['item'].startswith('[事後]')]
out = dict(rows=rows, n_blind=len(blind), n_blind_ok=sum(r['ok'] for r in blind), all_posthoc_ok=all(r['ok'] for r in rows if r['item'].startswith('[事後]')),
           direction_all_same=all((r['mine'] < 0) == (r['s111'] < 0) for r in rows if 'pp' in r['item']))
(HERE / 'compare.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
for r in rows: print(r)
print(out['n_blind_ok'], '/', out['n_blind'])
