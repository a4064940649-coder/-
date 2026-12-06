#!/usr/bin/env python3
"""DATA-06 verification of MON-D03 points 1-3 (read-only).
Run from this folder:  python3 -I -B verify_123.py
Inputs (read-only):
  raw/pre2015/asoul_twse_2007_2015H1.csv.gz      TWSE long table (S55 derived)
  data_panel/panel/{close_raw,src,value}.parquet  center's listed panel (build_twse_panel.py)
  raw/ext_tpex_hist/tables/daily/<y>/*.parquet    official TPEx daily 2007-07-02 .. 2014-12-31
  raw/tsd_extra/daily/2015/2015-0[1-6].parquet    official daily 2015H1 (market column)
Outputs: v1_dp_vs_asoul_by_code.csv, v2_asoul_rows_on_tpex_days.csv, v3_dp_on_tpex_days.csv(.gz), verify_123.json
"""
import json, glob
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
RS = HERE.parents[1]
D0, D1 = pd.Timestamp('2007-01-01'), pd.Timestamp('2015-06-30')
is4 = lambda c: isinstance(c, str) and len(c) == 4 and c.isdigit() and c[0] != '0'

a = pd.read_csv(RS / 'raw/pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, parse_dates=['date'])
dpc = pd.read_parquet(RS / 'data_panel/panel/close_raw.parquet').loc[D0:D1]
dps = pd.read_parquet(RS / 'data_panel/panel/src.parquet').loc[D0:D1]
dpc.index = pd.DatetimeIndex(dpc.index).as_unit('ns'); dps.index = dpc.index
tp = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(RS / 'raw/ext_tpex_hist/tables/daily/*/*.parquet')))])
tp['date'] = pd.to_datetime(tp['date']); tp = tp[tp['code'].map(is4)]
ts15 = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(RS / 'raw/tsd_extra/daily/2015/2015-0[1-6].parquet')))])
ts15['date'] = pd.to_datetime(ts15['date']); ts15 = ts15[ts15['code'].map(is4)]
out = {}

# ---- point 1: data_panel non-null closes vs asoul rows per code
n_dp = dpc.notna().sum(); n_as = a.groupby('code').size().reindex(n_dp.index).fillna(0).astype(int)
v1 = pd.DataFrame({'n_dp': n_dp, 'n_asoul': n_as}); v1['diff'] = v1['n_dp'] - v1['n_asoul']
m15 = ts15[ts15['date'] == ts15['date'].min()].set_index('code')['market']
v1['mkt_2015_first_day'] = m15.reindex(v1.index)
tp_codes = set(tp['code'])
v1['ever_in_tpex_2007_2014'] = v1.index.isin(tp_codes)
v1['tpex_last_day'] = tp.groupby('code')['date'].max().reindex(v1.index)
big = v1[v1['diff'] > 20].sort_values('diff', ascending=False)
big.to_csv(HERE / 'v1_dp_vs_asoul_by_code.csv')
out['p1'] = dict(n_codes_diff_gt20=int(len(big)), of_which_ever_tpex=int(big['ever_in_tpex_2007_2014'].sum()),
                 examples={c: [int(v1.loc[c, 'n_asoul']), int(v1.loc[c, 'n_dp'])] for c in ['2059', '8996', '4426', '1582', '3090', '3209', '4104', '5388', '2114'] if c in v1.index},
                 not_ever_tpex=big.index[~big['ever_in_tpex_2007_2014']].tolist(),
                 mkt_2015_of_examples={c: v1.loc[c, 'mkt_2015_first_day'] for c in ['2059', '8996', '4426'] if c in v1.index})

# ---- point 2: asoul rows on dates the code traded on TPEx (official TPEx daily, has close)
tpk = tp[tp['close'].notna()][['date', 'code', 'close', 'volume']]
tpk_any = tp[['date', 'code']]
j2 = a.merge(tpk_any, on=['date', 'code'], how='inner')
j2 = j2.merge(tpk.rename(columns={'close': 'tp_close', 'volume': 'tp_vol'}), on=['date', 'code'], how='left')
j2['vol_ratio'] = j2['volume'] / j2['tp_vol']
j2.to_csv(HERE / 'v2_asoul_rows_on_tpex_days.csv', index=False)
out['p2'] = dict(n_rows=int(len(j2)), n_codes=int(j2['code'].nunique()), codes=sorted(j2['code'].unique()),
                 close_equal=int((j2['close'] == j2['tp_close']).sum()),
                 vol_ratio_min=float(j2['vol_ratio'].min()), vol_ratio_max=float(j2['vol_ratio'].max()),
                 date_range=[str(j2['date'].min().date()), str(j2['date'].max().date())])

# ---- point 3: data_panel non-null closes on (date, code) present in TPEx daily
st_all = dpc.stack(future_stack=True).rename('dp_close').reset_index(); st_all.columns = ['date', 'code', 'dp_close']
# NOTE: pandas 3 stack() keeps NaN cells. Joining st_all (incl. NaN) with the TPEx table reproduces MON-D03's
# 57,322 cells / 81 codes, i.e. TPEx rows of codes that merely HAVE a data_panel column. Real overlap = non-null cells only.
naive = st_all.merge(tp[['date', 'code']], on=['date', 'code'], how='inner')
out['p3_naive_incl_nan'] = dict(n_cells=int(len(naive)), n_codes=int(naive['code'].nunique()), first=str(naive['date'].min().date()),
                                n_with_dp_close=int(naive['dp_close'].notna().sum()))
st = st_all.dropna(subset=['dp_close'])
ss = dps.stack().rename('src').reset_index(); ss.columns = ['date', 'code', 'src']
st = st.merge(ss, on=['date', 'code'], how='left')
j3 = st.merge(tp[['date', 'code', 'close', 'volume']].rename(columns={'close': 'tp_close', 'volume': 'tp_vol'}), on=['date', 'code'], how='inner')
j3['same_close'] = np.isclose(j3['dp_close'], j3['tp_close'])
j3.to_csv(HERE / 'v3_dp_on_tpex_days.csv.gz', index=False)
by_code = j3.groupby('code').agg(n=('date', 'size'), first=('date', 'min'), last=('date', 'max'),
                                 same_close=('same_close', 'mean'), src=('src', lambda s: ','.join(map(str, sorted(s.dropna().unique().astype(int))))))
by_code['tpex_last_day'] = tp.groupby('code')['date'].max().reindex(by_code.index)
by_code['first_twse_in_asoul'] = a.groupby('code')['date'].min().reindex(by_code.index)
by_code.sort_values('n', ascending=False).to_csv(HERE / 'v3_dp_on_tpex_days_by_code.csv')
# does data_panel stop at the TPEx->TWSE switch, or is it continuous?
out['p3'] = dict(n_cells=int(len(j3)), n_codes=int(j3['code'].nunique()), first=str(j3['date'].min().date()), last=str(j3['date'].max().date()),
                 by_year={int(y): int(n) for y, n in j3.groupby(j3['date'].dt.year).size().items()},
                 by_src={str(int(k)): int(v) for k, v in j3['src'].value_counts().items()},
                 close_match_share=float(j3['same_close'].mean()),
                 n_cells_close_mismatch=int((~j3['same_close']).sum()))
# also: TPEx daily rows on dates WITHOUT a dp close for those codes (dp 'missing' on TPEx days) — sanity
(HERE / 'verify_123.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
