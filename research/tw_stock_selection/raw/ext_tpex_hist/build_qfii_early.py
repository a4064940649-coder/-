#!/usr/bin/env python3
"""上櫃外資持股逐日・早年段精簡表：python3 -I -B build_qfii_early.py
讀 ../ext_ownership/tpex_qfii_daily/<年>/<YYYYMMDD>.json.gz 中 2017-12-26 以前（本次 DATA-03 續補的部分），
解析方式與 ../ext_ownership/build_derived.py 完全相同，輸出 tables/tpex_qfii_daily_early.parquet（欄位同 derived/tpex_qfii_daily.parquet，可直接 concat）。
不改 ext_ownership/derived；總監要合併時直接重跑 ../ext_ownership/build_derived.py 即可。"""
import glob, gzip, json
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent
SRC = HERE.parent / 'ext_ownership' / 'tpex_qfii_daily'


def num(s):
    return pd.to_numeric(s.astype(str).str.replace(',', '', regex=False).str.replace('%', '', regex=False).str.strip(), errors='coerce')


rows = []; fieldsets = {}
for f in sorted(glob.glob(str(SRC / '*/*.json.gz'))):
    if Path(f).name[:8] >= '20171226':
        continue
    j = json.loads(gzip.decompress(Path(f).read_bytes()))
    t = j['tables'][0]; n = len(t['fields'])
    fieldsets.setdefault(tuple(t['fields']), []).append(Path(f).name[:8])
    assert t['fields'][1] == '代號' and '持有股數' in t['fields'][5] and '持股比率' in t['fields'][7], (f, t['fields'])
    d = pd.DataFrame(t['data']).iloc[:, :n]
    d.columns = ['rank', 'code', 'name', 'issued_shares', 'foreign_avail_shares', 'foreign_shares', 'foreign_avail_pct', 'foreign_pct', 'limit_pct', 'note'][:n]
    d.insert(0, 'date', pd.Timestamp(str(j['date'])))
    rows.append(d)
q = pd.concat(rows, ignore_index=True)
for c in ('issued_shares', 'foreign_avail_shares', 'foreign_shares', 'foreign_avail_pct', 'foreign_pct', 'limit_pct'):
    q[c] = num(q[c])
for c in ('code', 'name', 'note'):
    if c in q:
        q[c] = q[c].astype(str).str.strip()
q = q.drop(columns=['rank']).sort_values(['date', 'code']).reset_index(drop=True)
q.to_parquet(HERE / 'tables/tpex_qfii_daily_early.parquet', index=False)
print('rows', len(q), 'days', q.date.nunique(), q.date.min().date(), q.date.max().date())
for k, v in fieldsets.items():
    print(len(v), v[0], v[-1], k)
