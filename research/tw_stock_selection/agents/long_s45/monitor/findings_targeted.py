#!/usr/bin/env python3
"""MON-31 D1／C3／敏感度：FINDINGS 關鍵表格逐格由 results.json 重印（四捨五入同 FINDINGS），供人工對照。python3 -I -B findings_targeted.py > findings_targeted.txt"""
import json
from pathlib import Path
import numpy as np
S45 = Path(__file__).resolve().parent.parent
R = json.loads((S45 / 'results.json').read_text()); C = R['cells']; F = R['families']
p = lambda x: f'{x*100:.2f}'
print('== 摘要表（第二節）')
for k, c in C.items():
    vs = c['vs_current']; o = R['orig_s45']['cells'][k]
    print(k, ' '.join(p(c['path_median'][s]) for s in ('train', 'valid', 'full', 'A_0801_1506', 'B_1507_1812', 'C_1001_1812', 'V1_1901_2312', 'V2_2401_2610')),
          '|', p(c['maxdd_median']['train']), p(c['maxdd_median']['valid']), '|',
          (f"{vs['train']['n_pos']}/{vs['train']['median_pp']:+.2f} {vs['valid']['n_pos']}/{vs['valid']['median_pp']:+.2f}" if k != 'A1000_P10' else '—'), '|',
          '/'.join(p(c['main_path'][s]['CAGR']) for s in ('train', 'valid', 'full')) + '/' + p(c['main_path']['full']['maxDD']), '|',
          f"{o['orig_rank']}→{o['long_valid_cal_rank']}/{o['long_train_rank']}", '|', vs['label'])
print('0050', {s: p(v['CAGR']) for s, v in R['e0050'].items()}, p(R['e0050']['full']['CAGR_cal']), p(R['e0050']['full']['maxDD']))
print('== 家族（第三節）')
for s, f in F.items():
    print(s, p(f['current_median']), f['current_rank'], f['current_rank_dd'], p(f['family_median']), p(f['family_min']), p(f['family_max']), f['best'],
          f"{f['current_minus_median_pp']:+.3f}", p(f['all_paths_median']), p(f['all_paths_p10']), f['verdict'], f['is_best'], f['boundary'], f['current_minus_second_pp'])
print('verdict', R['verdict']); print('expectation', json.dumps(R['expectation'], ensure_ascii=False)); print('label_counts', R['label_counts'])
print('marginal', json.dumps({s: {a: {kk: round(vv * 100, 2) for kk, vv in b.items()} for a, b in m.items()} for s, m in R['marginal'].items()}, ensure_ascii=False))
print('spearman', R['orig_s45']['spearman_orig_vs_long_valid_cal'], R['orig_s45']['spearman_orig_vs_long_train'])
print('== 七段空頭（第四節）')
for kk, v in R['bears_table'].items():
    print(kk, {b: (round(x * 100, 2) if isinstance(x, float) else x) for b, x in v.items()})
print('20元格 2022', {k: p(C[k]['bears_median']['2022']) for k in C if k.endswith('P20')}, '2000/3000 萬 2024-07', {k: p(C[k]['bears_median']['2024-07～2025-04']) for k in C if k.startswith(('A2000', 'A3000'))})
print('== 容量（第五節）')
for k, c in C.items():
    q = c['capacity']; a = q['1000萬|cap0.00']; b = q['1000萬|cap0.05']; d = q['3000萬|cap0.05']
    print(k, p(a['participation_day']['full']['gt5pct']), p(a['participation_day']['train']['gt5pct']), p(a['participation_day']['valid']['gt5pct']), c['capacity_grade'],
          p(a['participation_v60']['full']['gt5pct']), '|', p(b['valid']['CAGR']), p(b['full']['CAGR']), f"{b['capped_per_buy']:.3f}", '|', p(d['valid']['CAGR']), p(d['full']['CAGR']), f"{d['capped_per_buy']:.3f}", c['capacity_note'])
print('== 敏感度（第六節）')
S = R['sensitivity']; X = S['costx2_20paths']
print('x2 verdict', X['verdict'])
for s, f in X['families'].items():
    print(' x2', s, p(f['current_median']), f['current_rank'], p(f['family_median']), f"{f['current_minus_median_pp']:+.3f}", p(f['all_paths_median']), f['verdict'])
print(' x2 labels', sorted(set(X['vs_current_labels'].values())))
for key in ('v3|strict|B2（主路徑口徑，對照用）', 'v2|strict|B2（主路徑口徑）', 'v3|strict|MASK（主路徑口徑）'):
    print(key, {s: (f"{v['p3_pp']:+.3f}", v['rank'], v['verdict']) for s, v in S[key].items()})
print('current_equals_nohook', S['current_equals_nohook'])
print('== 其他（第七～九節）')
print('DSR', {k: (round(c['main']['train_valid']['訓練_2008-01～2018-12']['dsr'], 4), round(c['main']['train_valid']['驗證_2019-01～2026-10']['dsr'], 4), round(c['main']['train_valid']['驗證_2019-01～2026-10']['sharpe'], 3)) for k, c in C.items()})
print('top5', {k: round(c['main']['top5_share'], 3) for k, c in C.items()})
print('blk_lot', {k: c['main']['stats'].get('blk_lot') for k, c in C.items()})
print('universe_mean', {k: [round(v) for v in c['universe_mean'].values()] for k, c in C.items()})
print('lists', {k: {s: (round(v['list_mean'], 2), v['zero_months'], v['n_months']) for s, v in c['lists_shift0'].items()} for k, c in C.items()})
print('hook', R['hook_warning_counts_total'], R['n_runs'], R['n_trials'])
print('main_report_current', {k: (round(v['CAGR'] * 100, 2), round(v['CAGR_cal'] * 100, 2), round(v['maxDD'] * 100, 2)) for k, v in R['main_report_current']['seg'].items()})
