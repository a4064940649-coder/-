"""MON-17 D1：FINDINGS 其餘數字對 results.json；DSR 用正確試驗數 4,299 重算（用 long_base_v3/longlib.dsr 的公式，淨值取自 nav_main）；工具 sha。"""
import sys, json, hashlib
from pathlib import Path
import numpy as np, pandas as pd
MON = Path(__file__).resolve().parent; D = MON.parent; AG = D.parent
sys.path.insert(0, str(AG / 'long_base_v3'))
import longlib as LB  # noqa: E402
R = json.load(open(D / 'results.json'))
C = ['CUR', 'C1_double', 'C2_skip', 'C3_fill3']
o = {}
print('n_trials in results', R['n_trials'])
print('tool sha', {k: hashlib.sha256((AG / p).read_bytes()).hexdigest() for k, p in (('longtool', 'long_tool/longtool.py'), ('longlib', 'long_base_v3/longlib.py'))}, R['tool_sha'])
NM = pd.read_csv(D / 'nav_main.csv.gz', parse_dates=['date']).set_index('date')
base = LB.load_base('v3', 'strict')['navC'].round(2)
print('CUR main vs long_base_v3 navC days diff', int((NM['CUR|v3_strict'].to_numpy() != base.to_numpy()).sum()))
dsr = {}
for c in C:
    nav = NM[f'{c}|v3_strict']
    dsr[c] = {n: {seg: round(LB.window(nav, a, b, n_trials=n)['dsr'], 4) for seg, (a, b) in (('train', ('2008-01', '2018-12')), ('valid', ('2019-01', '2026-10')), ('full', ('2008-01', '2026-10')))} for n in (4344, 4299)}
    th = R['reports'][f'{c}|v3_strict']
    print('DSR', c, dsr[c], 'results:', round(th['train_valid']['驗證_2019-01～2026-10']['dsr'], 4))
o['dsr'] = dsr
for c in C:
    ms = R['main_stats'][f'{c}|v3_strict']
    print('main', c, 'weight', {k: round(v, 4) for k, v in ms['weight'].items()}, 'blk_lot', ms['stats']['blk_lot'], 'hw', ms['hook_warning_counts'], ms.get('hook_warning_split'))
    print('   npos main', {y: round(v, 2) for y, v in R['npos_year_main'][c].items()})
    print('   npos med ', {y: round(v, 2) for y, v in R['path_medians']['v3_strict'][c]['npos_year_median'].items()})
    print('   stats20', R['path_medians']['v3_strict'][c]['stats_total'])
print('capacity', {c: round(x['mean_rate_approx'], 4) for c, x in R['capacity_1e7'].items()})
print('fresh', json.dumps(R['fresh_restart_summary'], ensure_ascii=False)[:800])
print('K2', json.dumps({k: {kk: (round(vv, 4) if isinstance(vv, float) else vv) for kk, vv in v.items()} for k, v in R['acceptance']['K2'].items()}, ensure_ascii=False)[:2500])
print('K3', R['acceptance']['K3'])
print('V3', R['validation']['C1_double'].get('V3_paired_valid'), R['validation']['C1_double'].get('V3_cur_valid_median'), R['validation']['C1_double'].get('V3_frz_valid_median'))
for vn in ('v3_x125', 'v3_x2', 'v2_strict'):
    for c in C[1:]:
        vb = R['reports'][f'{c}|{vn}']['vs_bench']['train_valid']
        print('sens main', vn, c, {k: (round(x['CAGR_pp'], 2), round(x['maxDD_pp'], 2)) for k, x in vb.items()})
json.dump(o, open(MON / 'd1_check.json', 'w'), ensure_ascii=False, indent=1)
