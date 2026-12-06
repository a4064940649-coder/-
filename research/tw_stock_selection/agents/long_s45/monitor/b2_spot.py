#!/usr/bin/env python3
"""MON-31 B2：股池兩個輸入（官方原始收盤 P.C、成交金額 P.AMT）抽 16 筆日期×代號與原始日 K 逐筆比對，並重算該日 V60 與 A300_P5／A3000_P20 股池判斷。
2015-06 以前：raw/pre2015/asoul_twse_2007_2015H1.csv.gz；之後：raw/tsd_extra/daily/YYYY/YYYY-MM.parquet。python3 -I -B b2_spot.py → b2_spot.json"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; AG = HERE.parent.parent; RAW = AG.parent / 'raw'
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T
P, U0 = T.panel()
rng = np.random.default_rng(4531)
years = list(range(2008, 2027)); picks = []
for y in rng.choice(years, 16, replace=False):
    ts = np.flatnonzero(P.IDX.year == y); t = int(rng.choice(ts))
    js = np.flatnonzero(U0[t] | ((P.V60[t] >= 3e6) & (P.V60[t] < 1e7))); j = int(rng.choice(js))
    picks.append((t, j))
pre = None; out = []
for t, j in sorted(picks):
    d = P.IDX[t]; code = str(P.COLS[j])
    if d < pd.Timestamp('2015-07-01'):
        if pre is None:
            pre = pd.read_csv(RAW / 'pre2015' / 'asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, parse_dates=['date'])
        r = pre[(pre.date == d) & (pre.code == code)]; src = 'asoul'
    else:
        f = RAW / 'tsd_extra' / 'daily' / str(d.year) / f'{d:%Y-%m}.parquet'
        x = pd.read_parquet(f, columns=['date', 'code', 'close', 'amount', 'market']); x['date'] = pd.to_datetime(x['date'])
        r = x[(x.date == d) & (x.code == code)]; src = f.name
    rc = float(r['close'].iloc[0]) if len(r) else None; ra = float(r['amount'].iloc[0]) if len(r) else None
    out.append(dict(date=str(d.date()), code=code, src=src, C_panel=float(P.C[t, j]), C_raw=rc, AMT_panel=float(P.AMT[t, j]), AMT_raw=ra,
                    match=bool(rc is not None and abs(rc - P.C[t, j]) < 1e-9 and abs(ra - P.AMT[t, j]) < 0.5),
                    V60=float(P.V60[t, j]), in_A300_P5=bool((P.V60[t, j] >= 3e6) and P.C[t, j] >= 5), in_A3000_P20=bool((P.V60[t, j] >= 3e7) and P.C[t, j] >= 20)))
(HERE / 'b2_spot.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(sum(o['match'] for o in out), '/', len(out))
for o in out: print(o['date'], o['code'], o['C_panel'], o['C_raw'], round(o['AMT_panel']), o['AMT_raw'], o['match'])
