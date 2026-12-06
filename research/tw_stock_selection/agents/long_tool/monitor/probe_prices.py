# MON-07：面板開盤／收盤價與原始檔逐筆比對（12 筆：2015 前 6、2015 後 6；固定亂數種子）
import sys, json; from pathlib import Path
OUTD = Path(__file__).resolve().parent
sys.path.insert(0, str(OUTD.parent))
import numpy as np, pandas as pd, longtool as T
RAW = OUTD.parent.parent.parent / 'raw'
P, U = T.panel()
rng = np.random.default_rng(707)
pre = pd.read_csv(RAW / 'pre2015' / 'asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, usecols=['date', 'code', 'open', 'close'])
cut = int(np.searchsorted(P.IDX.values, np.datetime64('2015-06-01')))
out = []
for seg, lo, hi in (('pre', P.t0, cut), ('post', cut, P.T)):
    n = 0
    while n < 6:
        t = int(rng.integers(lo, hi)); j = int(rng.integers(0, P.N))
        if not (U[t, j] and np.isfinite(P.O[t, j]) and P.O[t, j] > 0):
            continue
        d = P.IDX[t]; code = str(P.COLS[j])
        if seg == 'pre':
            rr = pre[(pre['date'] == str(d.date())) & (pre['code'] == code)]; src = 'raw/pre2015'
        else:
            q = pd.read_parquet(RAW / 'tsd_extra' / 'daily' / str(d.year) / f'{d.year}-{d.month:02d}.parquet', columns=['date', 'code', 'open', 'close'])
            rr = q[(q['date'].astype(str) == str(d.date())) & (q['code'].astype(str) == code)]; src = 'raw/tsd_extra/daily'
        if not len(rr):
            out.append(dict(date=str(d.date()), code=code, src=src, found=False)); n += 1; continue
        ro, rc = float(rr['open'].iloc[0]), float(rr['close'].iloc[0])
        out.append(dict(date=str(d.date()), code=code, src=src, found=True, panel_O=float(P.O[t, j]), raw_open=ro, panel_C=float(P.C[t, j]), raw_close=rc,
                        ok=bool(abs(ro - P.O[t, j]) < 1e-9 and abs(rc - P.C[t, j]) < 1e-9)))
        n += 1
for x in out: print(x)
print('all_ok', all(x.get('ok') for x in out))
(OUTD / 'probe_prices.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
