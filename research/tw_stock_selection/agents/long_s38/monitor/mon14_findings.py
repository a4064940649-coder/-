#!/usr/bin/env python3
"""MON-14：FINDINGS 其他數字核對（主跑、敏感度從 nav_main 自算；成對差、DSR、滾動落後、持股數從 results.json 讀）。python3 -I -B mon14_findings.py"""
import json, math
from pathlib import Path
import numpy as np, pandas as pd
D = Path(__file__).resolve().parent.parent
R = json.loads((D / 'results.json').read_text(encoding='utf-8'))
X = json.loads((D / 'monitor' / 'mon14_recalc.json').read_text(encoding='utf-8'))
C = X['cells']; cells = R['cells']; CUR = R['current']
cell = lambda s, w: f'衛星{s}｜0050占{w}'
nm = pd.read_csv(D / 'nav_main.csv.gz', index_col=0, parse_dates=True)
def full(v):
    v = np.asarray(v, float); return (v[-1] / v[0]) ** (245 / (len(v) - 1)) - 1, float(np.min(v / np.maximum.accumulate(v) - 1))
def seg(s, a, b):
    i = np.flatnonzero((s.index >= pd.Period(a, 'M').start_time) & (s.index <= pd.Period(b, 'M').end_time)); x = s.to_numpy()[max(i[0] - 1, 0):i[-1] + 1]
    return (x[-1] / x[0]) ** (245 / (len(x) - 1)) - 1
o = {}
o['main'] = {c: [round(100 * z, 2) for z in full(nm[f'{c}|v3_strict'])] for c in cells}
o['x2'] = {c: [round(100 * z, 2) for z in full(nm[f'{c}|v3_x2'])] for c in cells}
o['v2'] = {c: [round(100 * z, 2) for z in full(nm[f'{c}|v2_strict'])] for c in cells}
o['x2_cost_range_by_sat'] = {s: [round(min(o['main'][cell(s, w)][0] - o['x2'][cell(s, w)][0] for w in (100, 75, 50, 25)), 2),
                                 round(max(o['main'][cell(s, w)][0] - o['x2'][cell(s, w)][0] for w in (100, 75, 50, 25)), 2)] for s in (50, 60, 70, 80)}
o['v2_maxdiff_full_cagr'] = round(max(abs(o['main'][c][0] - o['v2'][c][0]) for c in cells), 2)
o['v2_maxdiff_mdd'] = round(max(abs(o['main'][c][1] - o['v2'][c][1]) for c in cells), 2)
o['v2_valid_maxdiff'] = max(((round(100 * abs(seg(nm[f'{c}|v3_strict'], '2019-01', '2026-10') - seg(nm[f'{c}|v2_strict'], '2019-01', '2026-10')), 2), c) for c in cells))
o['worst_minus_med_pp'] = {c: round(100 * (C[c]['全期_mdd_med'] - C[c]['全期_mdd_worst']), 2) for c in cells}
o['cagr_range_pp'] = {c: round(100 * (C[c]['全期_cagr_max'] - C[c]['全期_cagr_min']), 2) for c in cells}
o['cagr_minmax'] = {c: [round(100 * C[c]['全期_cagr_min'], 2), round(100 * C[c]['全期_cagr_max'], 2)] for c in (CUR, cell(80, 100), cell(50, 25))}
o['cur_seg_mdd'] = [round(100 * C[CUR][f'{g}_mdd_med'], 2) for g in ('訓練', '驗證', 'H1', 'H2')]
d = R['diff_vs_CUR']
o['diff'] = {c: [round(d[c]['全期|CAGR']['median_pp'], 2), round(d[c]['全期|CAGR']['p10_pp'], 2), d[c]['全期|CAGR']['n_pos'], round(d[c]['全期|maxDD']['median_pp'], 2),
                 round(d[c]['驗證_2019-01～2026-10|CAGR']['median_pp'], 2), d[c]['驗證_2019-01～2026-10|CAGR']['n_pos']] for c in cells if c != CUR}
o['dsr'] = {k: [round(min(R['main'][c]['win'][k]['dsr'] for c in cells), 4), round(max(R['main'][c]['win'][k]['dsr'] for c in cells), 4)] for k in ('全期', '訓練_2008-01～2018-12', '驗證_2019-01～2026-10')}
o['roll12'] = {c: round(100 * R['main'][c]['roll12_worst_vs_0050'], 1) for c in cells}
o['npos_cur'] = R['main_npos'][CUR]
o['valid_cagr_med_diff_80_75'] = round(100 * (C[cell(80, 75)]['驗證_cagr_med'] - C[CUR]['驗證_cagr_med']), 2)
o['win_cagr_med_diff_80_75'] = round(100 * (C[cell(80, 75)]['窗_cagr_med'] - C[CUR]['窗_cagr_med']), 2)
o['win_vs_orig'] = {c: [round(100 * (C[c]['窗_cagr_med'] - R['orig_s38']['median'][c]['cagr_full']), 2), round(100 * (C[c]['窗_mdd_med'] - R['orig_s38']['median'][c]['maxdd']), 2)] for c in cells}
o['win_vs_orig_range'] = [min(v[0] for v in o['win_vs_orig'].values()), max(v[0] for v in o['win_vs_orig'].values()), max(abs(v[1]) for v in o['win_vs_orig'].values())]
o['bear2008_w25'] = [round(100 * C[cell(s, 25)]['bear_2008_med'], 2) for s in (50, 60, 70, 80)]
o['K'] = {k: v.get('ok') for k, v in R['acceptance'].items()}
o['hook'] = {k: v for k, v in R['hook_warning_counts'].items() if k != 'all'}
(D / 'monitor' / 'mon14_findings.json').write_text(json.dumps(o, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
print(json.dumps(o, ensure_ascii=False, default=str))
