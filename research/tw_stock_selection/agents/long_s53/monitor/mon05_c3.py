#!/usr/bin/env python3
"""MON-05 C3：B120 成本×2（v3_x2 基底＋overlay 成本×2）、成本 0、v2 嚴成本，用監控員程式重算並比對 nav 檔。python3 -I -B mon05_c3.py"""
import sys, json
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import mon05_recalc as M
f = pd.read_csv(M.TOP/'nav_long_s53.csv.gz', parse_dates=['date']).set_index('date')
out = {}
for name, fn, cm in [('v3_x2', 'base_daily_v3_x2.csv.gz', 2.0), ('v3_cost0', 'base_daily_v3.csv.gz', 0.0), ('v2_strict', 'base_daily_v2.csv.gz', 1.0)]:
    d = M.load(fn); nav, _ = M.run(d, 120, 0.10, cm=cm)
    th = f[f'B120|{name}'].dropna(); com = nav.index.intersection(th.index)
    r = dict(max_rel=float((nav.loc[com]/th.loc[com]-1).abs().max()))
    for k in ('訓練2008-01～2018-12', '驗證2019-01～2026-10'):
        a, z = M.SEGS[k]; c1, m1 = M.stats(nav, a, z); c0, m0 = M.stats(d['navC'], a, z)
        r[k] = dict(d_cagr_pp=round((c1-c0)*100, 3), d_mdd_pp=round((m1-m0)*100, 3), d_calmar=round(c1/abs(m1)-c0/abs(m0), 4),
                    base_cagr=round(c0*100, 2), base_mdd=round(m0*100, 2))
    out[name] = r
print(json.dumps(out, ensure_ascii=False, indent=1)); json.dump(out, open(HERE/'mon05_c3.json', 'w'), ensure_ascii=False, indent=1)
