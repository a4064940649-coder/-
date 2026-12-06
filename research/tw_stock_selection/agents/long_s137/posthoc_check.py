#!/usr/bin/env python3
"""LONG-S137 事後核對（run 之後做；只描述、不影響判定、不改 results.json）。python3 -I -B posthoc_check.py → posthoc_check.json
1. 讀回 nav_long_s137.csv.gz 重算凍結格與原版的訓練／驗證段與七段空頭，和 results.json 比（存檔四捨五入 6 位小數）。
2. 2008 年美債代理偏高的疑慮：B2030 代理 2008 美元報酬 38.4%（30 年期平價債 46.6% 拉高）。事後改用只用 20 年期的 B20 代理
   （2008 美元 30.6%，偏低一側）重跑凍結格，看訓練段門檻與 2008 段內跌幅會不會變。
"""
import json, sys
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent / 'long_base_v3'))
import longs137lib as M  # noqa
import longlib as LB     # noqa

R0 = json.load(open(HERE / 'results.json'))
out = {}
nv = pd.read_csv(HERE / 'nav_long_s137.csv.gz', parse_dates=['date']).set_index('date')
d = {}
for col, ref in [('G3_BG30', R0['cells']['G3_BG30']['brief']), ('SURGE_base', R0['base']['brief'])]:
    b = LB.brief(LB.report(nv[col], M.N_TRIALS))
    d[col] = dict(max_abs_diff_tv=max(abs(b['train_valid'][s][k] - ref['train_valid'][s][k]) for s in b['train_valid'] for k in ['CAGR', 'maxDD', 'calmar']),
                  max_abs_diff_bears=max(abs(b['bears'][k] - ref['bears'][k]) for k in b['bears']))
out['reload_nav_vs_results'] = d

P = M.load_proxy(); b = LB.load_base('v3'); base = LB.base_nav('v3'); rb = LB.report(base, M.N_TRIALS)
R = M.build_R(b.index, P, bond='B20')
s = M.simulate(b, R, M.GRID['G3_BG30'], '2008-01-02', '2026-10-22', init='close')
rp = LB.report(s['nav'] * 1e6, M.N_TRIALS)
tv, tvb = rp['train_valid'], rb['train_valid']; kt = '訓練_2008-01～2018-12'
out['G3_bond_B20_only'] = dict(brief=LB.brief(rp),
                               train_gates=dict(mdd_5pp=bool(tv[kt]['maxDD'] - tvb[kt]['maxDD'] >= 0.05), cagr_m3=bool(tv[kt]['CAGR'] >= tvb[kt]['CAGR'] - 0.03),
                                                calmar_up=bool(tv[kt]['calmar'] > tvb[kt]['calmar'])))
json.dump(out, open(HERE / 'posthoc_check.json', 'w'), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1)[:3000])
