# MON-28 m5：FINDINGS 引用但 m2／m4 沒有重算的數字，從 results.json 逐項印出（D1）：敏感度表、完整水下期、DSR、驗收、XB 訓練段、成本×2 QR
import json
from pathlib import Path
R = json.load(open(Path(__file__).resolve().parent.parent / 'results.json'))
f = lambda x: round(x * 100, 2)
for k, J in R['judge'].items():
    b = J['beat']; d = J['div']['C']
    print(k, 'Qmed', f(b['Q']['VA_median']), b['Q']['n_above'], b['Q']['verdict'], '| QR', b['QR']['verdict'], b['QR']['n_above'], '| corr', round(J['corr']['Q']['main_FULL'], 3),
          '| C', d['verdict'], 'C-E0 VA', round(d['VA_vs_E0']['med'], 2), 'C-C0', d['VA_vs_C0']['npos'], round(d['VA_vs_C0']['med'], 2),
          '| sel', J['select_combo']['selected'], J['select_single']['selected'], '|', J['overall'])
J = R['judge']['XB_v3_strict']; print('XB TR combo', J['select_combo']['TR'], 'single', J['select_single']['TR'])
for c in ('Q', 'C', 'E0'):
    print(c, 'uw', {k: (v['peak'], v['trough'], v['recovered'], f(v['depth'])) for k, v in R['paths']['PX_v3_strict'][c]['100萬|+0']['uw'].items()})
print('0050 uw 2022', R['bench_0050']['uw']['2022'])
for c in ('Q', 'C', 'E0'):
    print(c, 'DSR', {w: (round(v['sharpe'], 2), round(v['dsr'], 3)) for w, v in R['main'][c]['dsr_sharpe'].items()})
print('0050 DSR', {w: (round(v['sharpe'], 2), round(v['dsr'], 3)) for w, v in R['main_bench']['dsr_sharpe'].items()})
print('A0', {k: v for k, v in R['acceptance']['A0'].items()}); print('A0b', R['acceptance']['A0b'], 'A0c', R['acceptance']['A0c'], 'A1b', R['acceptance']['A1b'])
print('meta', R['meta'], 'n_trials', R['n_trials'])
print('corr QF QR', {x: round(R['judge']['PX_v3_strict']['corr'][x]['main_FULL'], 3) for x in ('QF', 'QR')}, 'Q VA', round(R['judge']['PX_v3_strict']['corr']['Q']['main_VA'], 3),
      'paths med', round(R['judge']['PX_v3_strict']['corr']['Q']['paths_median_FULL'], 3), 'raw', round(R['judge']['PX_v3_strict']['corr']['Q']['raw_main_FULL'], 3))
print('eight checks', R['verdict']['eight_checks'], R['verdict']['winners_C'])
print('top10 overlap', [x['code'] for x in R['concentration']['top10']['Q'] if x['in_E0_overlap']], [x['code'] for x in R['concentration']['top10']['E0'] if x['in_Q_overlap']])
print('CF div', R['judge']['PX_v3_strict']['div']['CF']['FULL_mdd_vs_E0'], R['judge']['PX_v3_strict']['div']['CF']['VA_vs_E0']['med'])
