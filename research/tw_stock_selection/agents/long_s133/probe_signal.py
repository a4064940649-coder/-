#!/usr/bin/env python3
"""LONG-S133 結構探查（寫 PREREG 之前）：只看籌碼資料與訊號列的覆蓋、日期落差；不跑任何帳戶模擬、不算任何報酬。
python3 -I -B probe_signal.py > probe_log.txt"""
import sys, time
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent / 'long_tool'))
import s133long as S
import longtool as T

print('probe start', time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
P, U = T.panel(); RT = T.surge_rt('B2')
print('panel', P.T, 'x', P.N, 'first bt row', str(P.IDX[P.t0].date()), 'last', str(P.IDX[-1].date()))
ks = {}
for sh in range(4):
    sg = T.s10lib.make_signal_s10(P, U, RT, shift=sh)
    ks[sh] = [x['k'] for x in sg['info']]
    print('shift', sh, 'signal rows', len(ks[sh]), 'first', str(P.IDX[ks[sh][0]].date()), 'last', str(P.IDX[ks[sh][-1]].date()))
    del sg
raw = S.load_raw_long()
fh, i110 = raw['fh'], raw['i110']
print('files', {k: (v[0], v[-1], len(v)) for k, v in raw['files'].items()})
print('foreign_holding twse rows', len(fh), 'dates', fh['date'].min().date(), '->', fh['date'].max().date(), 'n month-ends', fh['date'].nunique())
print('  twse rows per year (2004-2012):', fh.groupby(fh['date'].dt.year).size().loc[2004:2012].to_dict())
d = pd.Series(sorted(fh['date'].unique()))
gaps = (d.dt.to_period('M').astype('int64').diff()).value_counts().to_dict()
print('  consecutive month-end gaps (months):', gaps)
print('irb110 sii rows', len(i110), 'data_ym', str(i110['ym'].min()), '->', str(i110['ym'].max()))
lag = (i110.groupby('ym')['published'].max() - i110.groupby('ym')['ym'].first().dt.to_timestamp(how='end').dt.normalize()).dt.days
print('  published - data month end (days), by year: min/median/max')
for y, g in lag.groupby(lag.index.year):
    print('   ', y, int(g.min()), float(g.median()), int(g.max()))
print('  sii companies per month (2006-2012 sample):', i110.groupby('ym').size().loc[pd.Period('2006-01', 'M'):pd.Period('2012-12', 'M')].iloc[::12].to_dict())
allk = sorted(set(k for v in ks.values() for k in v))
chips, meta = S.build_chips_long(P, allk, raw)
print('chips rows', len(chips))
print('coverage among universe U[k] at shift-0 signal rows, by year (FH, DSNET):')
rows = []
for k in ks[0]:
    u = U[k]
    rows.append(dict(y=P.IDX[k].year, fh=float(np.isfinite(chips[k]['FH'][u]).mean()), ds=float(np.isfinite(chips[k]['DSNET'][u]).mean()),
                     fh_gap=(P.IDX[k] - pd.Timestamp(meta[k]['fh_e1'])).days if meta[k]['fh_e1'] else None,
                     ds_gap=(P.IDX[k] - pd.Timestamp(meta[k]['dsnet_pub'])).days if meta[k]['dsnet_pub'] else None,
                     ds_age=(pd.Period(P.IDX[k], 'M') - pd.Period(meta[k]['dsnet_ym'], 'M')).n if meta[k]['dsnet_ym'] else None))
R = pd.DataFrame(rows)
print(R.groupby('y').agg(n=('fh', 'size'), fh=('fh', 'mean'), ds=('ds', 'mean'), fh_gap_max=('fh_gap', 'max'), ds_gap_max=('ds_gap', 'max'),
                         ds_age_min=('ds_age', 'min'), ds_age_max=('ds_age', 'max')).round(4).to_string())
print('first shift-0 rows meta:', [meta[k] for k in ks[0][:3]])
print('rows with FH all-NaN:', [meta[k]['date'] for k in allk if not np.isfinite(chips[k]['FH']).any()])
print('rows with DSNET all-NaN:', [meta[k]['date'] for k in allk if not np.isfinite(chips[k]['DSNET']).any()])
print('probe end', time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
