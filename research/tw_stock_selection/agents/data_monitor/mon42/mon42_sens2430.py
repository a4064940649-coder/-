#!/usr/bin/env python3
"""MON-42 敏感度：MON-39 規則(b) 擴大清單中未被 NEW-04 修正涵蓋、但被 ALL_H250／BIG_H250 持有跨越的 2430 2009-11-23。
以 MON-39 的重建參考價修正該格後重算兩格（非選中格；只描述）。python3 -I -B mon42_sens2430.py"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
OUT = Path(__file__).resolve().parent; sys.path.insert(0, str(OUT))
import mon42_recompute as M  # noqa: E402
D = M.panel(); G = M.gifts()
rb = pd.read_csv(M.AG / 'data_monitor/mon39/panel_rule_b_all_reduce.csv', dtype={'code': str}, parse_dates=['date'])
r = rb[(rb['code'] == '2430') & (rb['date'] == '2009-11-23')].iloc[0]
t = D['IDX'].get_loc(r['date']); j = D['ci']['2430']
base = {}
for name, cond, H in (('ALL_H250', 'ALL', 250), ('BIG_H250', 'BIG', 250), ('MULTI_H120', 'MULTI', 120)):
    sig, rk, _ = M.signal(D, G, cond); nv, _, _ = M.sim(D, sig, rk, H); base[name] = (sig, rk, H, nv)
old = D['R'][t, j]
D['R'][t, j] = r['ret_correct'] if r['ref_ok'] else 0.0
with open(OUT / 'sens_2430.txt', 'w') as f:
    f.write(f"2430 2009-11-23 記入報酬 {old:+.4f} → 修正 {D['R'][t, j]:+.4f}（ref_rebuilt {r['ref_rebuilt']}, ok {r['ref_ok']}）\n")
    for name, (sig, rk, H, nv0) in base.items():
        nv, _, _ = M.sim(D, sig, rk, H)
        a = {k: (M.win(nv0, *s)['CAGR'], M.win(nv, *s)['CAGR'], M.win(nv0, *s)['sharpe'], M.win(nv, *s)['sharpe']) for k, s in (('train', M.TRAIN), ('full', M.FULL))}
        f.write(f"{name}: 訓練年化 {a['train'][0]:.4%}→{a['train'][1]:.4%}，訓練 Sharpe {a['train'][2]:.4f}→{a['train'][3]:.4f}；全期 {a['full'][0]:.4%}→{a['full'][1]:.4%}\n")
print(open(OUT / 'sens_2430.txt').read())
