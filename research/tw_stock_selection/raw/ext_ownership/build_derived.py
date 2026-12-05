#!/usr/bin/env python3
"""由原始存檔建精簡表（derived/）。可重跑。python3 -I -B build_derived.py
1. derived/tpex_qfii_daily.parquet：上櫃外資持股逐日（由 tpex_qfii_daily/ 的官方 JSON 解析）。
2. derived/news_buyback.csv.gz、derived/news_seo.csv.gz：重大訊息主旨含「買回」／「現金增資」的列（全市場 1998～2026，含上櫃與 2020-10 之後）。
3. derived/finmind_shareholding_sample.parquet：FinMind 逐日外資持股（只抓到少數幾檔，當第二來源核對用）。"""
import glob, gzip, json
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent
UP = HERE / 'upstream_tsd' / 'data'
OUT = HERE / 'derived'; OUT.mkdir(exist_ok=True)


def num(s):
    return pd.to_numeric(s.astype(str).str.replace(',', '', regex=False).str.replace('%', '', regex=False).str.strip(), errors='coerce')


rows = []
for f in sorted(glob.glob(str(HERE / 'tpex_qfii_daily/*/*.json.gz'))):
    j = json.loads(gzip.decompress(Path(f).read_bytes()))
    t = j['tables'][0]; n = len(t['fields'])
    assert t['fields'][1] == '代號' and '持有股數' in t['fields'][5] and '持股比率' in t['fields'][7], (f, t['fields'])
    d = pd.DataFrame(t['data']).iloc[:, :n]
    d.columns = ['rank', 'code', 'name', 'issued_shares', 'foreign_avail_shares', 'foreign_shares', 'foreign_avail_pct', 'foreign_pct', 'limit_pct', 'note'][:n]
    d.insert(0, 'date', pd.Timestamp(str(j['date'])))
    rows.append(d)
if rows:
    q = pd.concat(rows, ignore_index=True)
    for c in ('issued_shares', 'foreign_avail_shares', 'foreign_shares', 'foreign_avail_pct', 'foreign_pct', 'limit_pct'):
        q[c] = num(q[c])
    q['code'] = q['code'].astype(str).str.strip(); q['name'] = q['name'].astype(str).str.strip(); q['note'] = q['note'].astype(str).str.strip()
    q = q.drop(columns=['rank']).sort_values(['date', 'code']).reset_index(drop=True)
    q.to_parquet(OUT / 'tpex_qfii_daily.parquet', index=False)
    print('tpex_qfii_daily', len(q), q.date.min().date(), q.date.max().date(), q.date.nunique())

nb, ns = [], []
for f in sorted(glob.glob(str(UP / 'mops/news/[12]*.csv.gz'))):
    x = pd.read_csv(f, dtype=str, keep_default_na=False)
    s = x['subject']
    nb.append(x[s.str.contains('買回', regex=False)]); ns.append(x[s.str.contains('現金增資', regex=False) | s.str.contains('現增', regex=False)])
nb = pd.concat(nb); ns = pd.concat(ns)
nb.to_csv(OUT / 'news_buyback.csv.gz', index=False); ns.to_csv(OUT / 'news_seo.csv.gz', index=False)
print('news_buyback', len(nb), nb.date.min(), nb.date.max(), nb.market.value_counts().to_dict())
print('news_seo', len(ns), ns.date.min(), ns.date.max(), ns.market.value_counts().to_dict())

fm = [pd.read_csv(f, dtype={'stock_id': str}) for f in sorted(glob.glob(str(HERE / 'finmind_shareholding/*.csv.gz')))]
if fm:
    fm = pd.concat(fm, ignore_index=True); fm.to_parquet(OUT / 'finmind_shareholding_sample.parquet', index=False)
    print('finmind', len(fm), fm.stock_id.unique().tolist(), fm.date.min(), fm.date.max())
