#!/usr/bin/env python3
"""DATA-05 part E：2007～2009 轉上市股在 data_panel（k66）2010-01-04 才開始有價格 → 2010 年初的 60 日均線、20 日報酬、流動性要暖機。
看 2010-01～2010-06 訊號列：這些股票 MK=1 但不在 o_ma（股池 & SURGE & MA60）的情形，以及它們的 SURGE 名次。
python3 -I -B warmup_check.py → warmup.json"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 's75_continuous_2008_2026'))
import s75lib as K                                           # noqa: E402

gap = pd.read_csv(HERE / 'gap_list.csv', dtype={'code': str})
codes = gap[(gap['list_date'] < '2010-01-01') & (gap['dp_first'] == '2010-01-04')]['code'].tolist()
P, U = K.load_cont()
ci = {c: j for j, c in enumerate(P.COLS)}
F, RT = K.surge(P, 'B2')
S, av = RT['S'], RT['av']
rows = []
for m in S.index:
    if not (pd.Period('2009-12', 'M') <= m <= pd.Period('2010-06', 'M')):
        continue
    k = av[m]
    s = K.cslib.ins15_mask_row(P, m, k, S.loc[m].to_numpy())
    fin = U[k] & np.isfinite(s)
    ok_ma = fin & P.F_MA60[k]
    so = s[ok_ma]
    for c in codes:
        j = ci[c]
        if not np.isfinite(s[j]):
            continue
        r = int((so > s[j]).sum())
        rows.append(dict(month=str(m), sig_date=str(P.IDX[k].date()), code=c, mk=int(P.MK[k, j]), univ=bool(U[k, j]), ma60=bool(P.F_MA60[k, j]),
                         in_o_ma=bool(ok_ma[j]), surge=round(float(s[j]), 3), rank_if_in=r, n_ma=int(ok_ma.sum())))
D = pd.DataFrame(rows)
blocked = D[(D['mk'] == 1) & ~D['in_o_ma'] & (D['rank_if_in'] < 10)]
out = dict(codes=len(codes), by_month=D.groupby('month').agg(n=('code', 'size'), univ=('univ', 'sum'), in_o_ma=('in_o_ma', 'sum')).astype(int).to_dict('index'),
           blocked_top10=blocked.to_dict('records'))
(HERE / 'warmup.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps(out, ensure_ascii=False, indent=1))
