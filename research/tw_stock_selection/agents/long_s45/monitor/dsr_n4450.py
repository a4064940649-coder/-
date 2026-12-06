#!/usr/bin/env python3
"""MON-31：用 navs_family.csv.gz 主路徑（到分）重算 DSR，N＝4434（核對 results）與 N＝4450（總監 ledger）。python3 -I -B dsr_n4450.py"""
import sys, json
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent; S45 = HERE.parent; AG = S45.parent
sys.path.insert(0, str(AG / 'long_base_v3'))
import longlib as LB
R = json.loads((S45 / 'results.json').read_text())
fam = pd.read_csv(S45 / 'navs_family.csv.gz', index_col=0, parse_dates=True)
TV = {'train': ('2008-01', '2018-12'), 'valid': ('2019-01', '2026-10'), 'full': ('2008-01', '2026-10')}
out = {}
for k in R['cells']:
    nav = fam[f'{k}|100萬|+0']; o = {}
    for s, (a, b) in TV.items():
        w34 = LB.window(nav, a, b, 4434); w50 = LB.window(nav, a, b, 4450)
        o[s] = dict(sharpe=w34['sharpe'], dsr_4434=w34['dsr'], dsr_4450=w50['dsr'])
    tvk = {'train': '訓練_2008-01～2018-12', 'valid': '驗證_2019-01～2026-10'}
    for s in ('train', 'valid'):
        o[s]['dsr_results'] = R['cells'][k]['main']['train_valid'][tvk[s]]['dsr']
    out[k] = o
mx = max(abs(out[k][s]['dsr_4434'] - out[k][s]['dsr_results']) for k in out for s in ('train', 'valid'))
summ = dict(max_abs_diff_vs_results_N4434=mx,
            valid_dsr_4450={k: round(out[k]['valid']['dsr_4450'], 4) for k in out}, train_dsr_4450_max=max(out[k]['train']['dsr_4450'] for k in out),
            full_dsr_4450={k: round(out[k]['full']['dsr_4450'], 4) for k in out},
            valid_range_4450=(min(out[k]['valid']['dsr_4450'] for k in out), max(out[k]['valid']['dsr_4450'] for k in out)),
            current_valid=out['A1000_P10']['valid'])
(HERE / 'dsr_n4450.json').write_text(json.dumps(dict(cells=out, summary=summ), ensure_ascii=False, indent=1))
print(json.dumps(summ, ensure_ascii=False))
