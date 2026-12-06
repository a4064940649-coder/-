#!/usr/bin/env python3
"""MON-13 LONG-S30 B2：面板（籃子報酬的來源）收盤、開盤、R 與原始日 K／TWT49U 逐筆比對。python3 -I -B m_b2.py"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent.parent; AG = H.parent; RAW = AG.parent / 'raw'
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                         # noqa: E402
P, _ = T.panel()
IDX = pd.DatetimeIndex(P.IDX); ci = {str(c): j for j, c in enumerate(P.COLS)}
S = [('2008-01-02', '2884'), ('2008-10-27', '2412'), ('2009-03-20', '2412'), ('2010-06-30', '9921'), ('2011-08-09', '2912'), ('2012-06-29', '1216'),
     ('2013-09-18', '2327'), ('2014-07-01', '9940'), ('2015-09-21', '2542'), ('2018-04-17', '2325'), ('2019-12-31', '2412'), ('2021-07-05', '8454'),
     ('2022-06-30', '4938'), ('2025-09-17', '2809')]
a = pd.read_csv(RAW / 'pre2015' / 'asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, parse_dates=['date'], usecols=['date', 'code', 'open', 'close', 'change'])
a = a.set_index(['date', 'code'])
rows = []
for d, c in S:
    t = IDX.get_loc(pd.Timestamp(d)); j = ci[c]
    if pd.Timestamp(d) < pd.Timestamp('2015-01-05'):
        r = a.loc[(pd.Timestamp(d), c)]
    else:
        x = pd.read_parquet(RAW / f'tsd_extra/daily/{d[:4]}/{d[:7]}.parquet', columns=['date', 'code', 'open', 'close', 'change'])
        r = x[(x['date'].astype(str).str[:10] == d) & (x['code'] == c)].iloc[0]
    tw = None
    f = RAW / f'twt49u/twse-exright/{d[:4]}/{d[:7]}.csv.gz'
    if f.exists():
        z = pd.read_csv(f, dtype={'code': str}); z = z[(z['date'] == d) & (z['code'] == c)]
        tw = float(z['ref_price'].iloc[0]) if len(z) else None
    rows.append(dict(date=d, code=c, raw_open=float(r['open']), raw_close=float(r['close']), raw_change=float(r['change']), panel_O=float(P.O[t, j]), panel_C=float(P.C[t, j]),
                     panel_REF=float(P.REF[t, j]), panel_R=round(float(P.R[t, j]), 6), twt49u_ref=tw,
                     ok=bool(abs(float(r['close']) - P.C[t, j]) < 1e-6 and abs(float(r['open']) - P.O[t, j]) < 1e-6)))
print(json.dumps(rows, ensure_ascii=False, indent=1))
(H / 'monitor' / 'm_b2_out.json').write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding='utf-8')
