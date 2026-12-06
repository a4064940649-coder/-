#!/usr/bin/env python3
"""MON-05 B2 抽查：本題輸入只有帳戶基底（navC、e50C、stockfrac、exec_day）；抽 12 個日期比對 V_BRIDGE 公布淨值與 0050 銜接檔。python3 -I -B mon05_b2.py"""
from pathlib import Path
import pandas as pd, numpy as np, json
AG = Path(__file__).resolve().parents[2]
b = pd.read_csv(AG/'long_base_v3/base_daily_v3.csv.gz', parse_dates=['date']).set_index('date')
nv = pd.read_csv(AG/'s75_continuous_2008_2026/v3_2026-11-25_limit7/nav_2008_2026_v3.csv.gz', parse_dates=['date']).set_index('date')
e = pd.read_csv(AG/'s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv')
print('nav cols', list(nv.columns)[:6], 'e50 cols', list(e.columns)[:6])
dc = [c for c in e.columns if 'date' in c.lower()][0]
e[dc] = pd.to_datetime(e[dc]); e = e.set_index(dc)
vc = 'V_BRIDGE' if 'V_BRIDGE' in nv.columns else nv.columns[0]
ec = [c for c in e.columns if c != dc][0]
rng = np.random.default_rng(5); days = [pd.Timestamp(x) for x in sorted(rng.choice(b.index[1:].values, 12, replace=False))]
rows = []
for d in days:
    r1 = b.loc[d, 'navC']; r2 = nv.loc[d, vc]
    # 0050 只比日報酬（不輸出價格水準）
    i = b.index.get_loc(d); pd_ = b.index[i-1]
    g1 = b.loc[d, 'e50C']/b.loc[pd_, 'e50C']-1; g2 = e.loc[d, ec]/e.loc[pd_, ec]-1
    rows.append(dict(date=str(d.date()), nav_diff_yuan=round(float(r1-r2), 4), e50_ret_diff=float(g1-g2),
                     stockfrac=round(float(b.loc[d,'stockfrac']),4), exec_day=bool(b.loc[d,'exec_day'])))
print(json.dumps(rows, ensure_ascii=False, indent=0))
json.dump(rows, open(Path(__file__).resolve().parent/'mon05_b2.json','w'), ensure_ascii=False, indent=0)
