#!/usr/bin/env python3
"""MON-D03 檢查 5：存活者／名單。
 (a) 上游 delisted.csv（tpex）在 2009～2015 下市者：2008 年有沒有資料、最後一日是否接近下市日
 (b) 月營收（early/revenue <月>_tpex，上游 jb7k）2007-07～2014-12 的上櫃公司 vs 日 K 該月有無列
 (c) 上市日 K（raw/pre2015 asoul）vs 本表：同一 日期×代號 同時出現在兩市場的列數；轉上市公司前後銜接
python3 -I -B monitor/m05_universe.py → monitor/out_m05.json"""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent.parent
RAW = H.parent
OUT = Path(__file__).resolve().parent
res = {}
P = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'name', 'close', 'volume']) for f in sorted(glob.glob(str(H / 'tables/daily/*/*.parquet')))], ignore_index=True)
P['date'] = pd.to_datetime(P.date)
span = P.groupby('code').date.agg(['min', 'max'])
days = pd.DatetimeIndex(sorted(P.date.unique()))

# (a)
dl = pd.read_csv(RAW / 'ext_ownership/upstream_tsd/data/meta/delisted.csv.gz', dtype={'stock_id': str}, parse_dates=['delist_date'])
dl = dl[(dl.market == 'tpex') & (dl.delist_date >= '2009-01-01') & (dl.delist_date <= '2015-12-31')].rename(columns={'stock_id': 'code'})
dl['in_table'] = dl.code.isin(span.index)
dl['first'] = dl.code.map(span['min']); dl['last'] = dl.code.map(span['max'])
y08 = set(P[P.date.dt.year == 2008].code)
dl['has_2008'] = dl.code.isin(y08)
d14 = dl[dl.delist_date <= '2014-12-31'].copy()
# 最後一列日期 vs 下市日（應在下市日前、相差不大）
d14['last_gap_tdays'] = [int(((days > l) & (days < d)).sum()) if pd.notna(l) else None for l, d in zip(d14['last'], d14.delist_date)]
res['a_delisted'] = {'tpex_delisted_2009_2014': len(d14), 'in_table': int(d14.in_table.sum()), 'has_2008_rows': int(d14.has_2008.sum()),
                     'not_in_table': d14[~d14.in_table][['delist_date', 'code', 'name']].astype(str).values.tolist(),
                     'in_table_but_no_2008': d14[d14.in_table & ~d14.has_2008][['delist_date', 'code', 'name', 'first']].astype(str).values.tolist()[:30],
                     'last_row_after_delist': d14[d14['last'] >= d14.delist_date][['delist_date', 'code', 'last']].astype(str).values.tolist(),
                     'last_gap_tdays_dist': d14.last_gap_tdays.describe().round(2).to_dict(),
                     'last_gap_gt20': d14[d14.last_gap_tdays > 20][['delist_date', 'code', 'name', 'last', 'last_gap_tdays']].astype(str).values.tolist()[:30]}
known = ['1107', '5383', '3122', '6151', '8077', '3205', '5355', '6169']
res['a_known5'] = []
for c in known:
    g = P[P.code == c]
    r = dl[dl.code == c]
    res['a_known5'].append({'code': c, 'name': g.name.iloc[-1] if len(g) else None, 'delist_date': str(r.delist_date.iloc[0].date()) if len(r) else None,
                            'rows_2008': int((g.date.dt.year == 2008).sum()), 'first': str(g.date.min().date()) if len(g) else None,
                            'last': str(g.date.max().date()) if len(g) else None})

# (b)
rv = []
for f in sorted(glob.glob(str(RAW / 'tsd_extra/revenue_raw/first/early/revenue/*_tpex.csv.gz'))):
    ym = Path(f).name[:7]
    if '2007-07' <= ym <= '2014-12':
        d = pd.read_csv(f, dtype={'stock_id': str}, usecols=['stock_id', 'period'])
        d['ym'] = ym; rv.append(d)
rv = pd.concat(rv, ignore_index=True)
P['ym'] = P.date.dt.strftime('%Y-%m')
pk = set(zip(P.ym, P.code)); rk = set(zip(rv.ym, rv.stock_id))
miss = sorted(rk - pk)
res['b_revenue'] = {'revenue_rows': len(rk), 'revenue_company_month_without_daily_rows': len(miss),
                    'by_year': pd.Series([m[0][:4] for m in miss]).value_counts().sort_index().to_dict() if miss else {},
                    'sample': [' '.join(m) for m in miss[:30]]}
# 日 K 四碼普通股月份但沒有月營收（可能是新上櫃、或營收表缺）
p4 = {(a, b) for a, b in pk if len(b) == 4 and b[0] != '0'}
res['b_daily4_without_revenue'] = len(p4 - rk)

# (c)
tw = pd.read_csv(RAW / 'pre2015/asoul_twse_2007_2015H1.csv.gz', usecols=['date', 'code', 'close'], dtype={'code': str})
tw['date'] = pd.to_datetime(tw.date)
tw = tw[(tw.date >= '2007-07-02') & (tw.date <= '2014-12-31')]
both = P.merge(tw, on=['date', 'code'], suffixes=('_tp', '_tw'))
res['c_same_day_both_markets'] = {'rows': len(both), 'codes': sorted(both.code.unique().tolist())[:50],
                                  'sample': both[['date', 'code', 'name', 'close_tp', 'close_tw']].head(20).astype(str).values.tolist()}
tws = tw.groupby('code').date.agg(['min', 'max'])
common = sorted(set(span.index) & set(tws.index))
tr = []
for c in common:
    a, b = span.loc[c], tws.loc[c]
    overlap = not (a['max'] < b['min'] or b['max'] < a['min'])
    gap = int(((days > a['max']) & (days < b['min'])).sum()) if a['max'] < b['min'] else None
    tr.append({'code': c, 'tpex': f"{a['min'].date()}~{a['max'].date()}", 'twse': f"{b['min'].date()}~{b['max'].date()}", 'overlap_span': overlap,
               'gap_tdays_tpex_to_twse': gap})
T = pd.DataFrame(tr)
res['c_transfer'] = {'codes_in_both_markets_2007H2_2014': len(T), 'span_overlap': int(T.overlap_span.sum()),
                     'tpex_then_twse': int(T.gap_tdays_tpex_to_twse.notna().sum()),
                     'gap_dist': T.gap_tdays_tpex_to_twse.describe().round(2).to_dict(),
                     'overlap_rows': T[T.overlap_span].values.tolist()[:20], 'sample': T.head(10).values.tolist()}
(OUT / 'out_m05.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
print(json.dumps(res, ensure_ascii=False, default=str)[:8000])
