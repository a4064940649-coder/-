#!/usr/bin/env python3
"""MON-D03 檢查 3：把 m02 的超過 7% 異常逐筆分類（新上櫃前 5 個交易日、長期停牌後復牌、官方參考價可解釋、其他）。
python3 -I -B monitor/m03_anomaly_classify.py → monitor/out_m03.json、monitor/anomalies_classified_m03.csv"""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent.parent
RAW = H.parent
OUT = Path(__file__).resolve().parent
a = pd.read_csv(OUT / 'anomalies_m02.csv', dtype={'code': str}, parse_dates=['date'])
P = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'close', 'volume', 'change']) for f in sorted(glob.glob(str(H / 'tables/daily/*/*.parquet')))], ignore_index=True)
P['date'] = pd.to_datetime(P.date)
P = P.sort_values(['code', 'date']).reset_index(drop=True)
P['k'] = P.groupby('code').cumcount()
P['gap_days'] = P.groupby('code').date.diff().dt.days
days = pd.DatetimeIndex(sorted(P.date.unique()))
di = {d: i for i, d in enumerate(days)}
P['di'] = P.date.map(di)
P['gap_tdays'] = P.groupby('code').di.diff()
# 前一列是否無成交、連續無成交天數
P['prev_vol0'] = P.groupby('code').volume.shift().eq(0)
first = P.groupby('code').date.min()
a = a.merge(P[['date', 'code', 'k', 'gap_days', 'gap_tdays', 'prev_vol0']], on=['date', 'code'], how='left')
a['code_first'] = a.code.map(first)
red = pd.concat([pd.read_parquet(f) for f in glob.glob(str(RAW / 'tsd_extra/otc_reduce/*/*.parquet'))])
red['date'] = pd.to_datetime(red.date); RS = set(zip(red.code, red.date))
ex = pd.concat([pd.read_parquet(f) for f in glob.glob(str(RAW / 'tsd_extra/otc_exright/*/*.parquet'))])
ex['date'] = pd.to_datetime(ex.date); XS = set(zip(ex.code, ex.date))
# 上市名單（判斷轉上市／從上市轉來）
tw = pd.read_csv(RAW / 'pre2015/asoul_twse_2007_2015H1.csv.gz', usecols=['date', 'code'], dtype={'code': str})
twcodes = set(tw.code)


def cls(r):
    newl = r.code_first > pd.Timestamp('2007-07-02') and r.k < 5
    if newl:
        return 'A new listing first 5 days (no limit)'
    if (r.code, r.date) in RS:
        return 'B otc_reduce resumption'
    if r.gap_tdays > 1:
        return 'C resumption after halt (gap>1 trading day)'
    if (r.code, r.date) in XS:
        return 'D otc_exright date'
    ref = r.close - r.change if pd.notna(r.change) else np.nan
    if r.kind.startswith('close') and pd.notna(ref) and abs(r.change / ref) <= 0.0705 + 0.05 / ref:
        return 'E official ref price explains (prev day no trade / ref reset)' if r.prev_vol0 else 'F official ref explains but prev day traded'
    return 'G unexplained'


a['cls'] = a.apply(cls, axis=1)
a.to_csv(OUT / 'anomalies_classified_m03.csv', index=False)
res = {'by_kind_cls': a.groupby(['kind', 'cls']).size().astype(int).reset_index().values.tolist()}
G = a[a.cls.str.startswith(('F', 'G'))]
res['F_G_rows'] = G[['kind', 'cls', 'date', 'code', 'name', 'open', 'high', 'low', 'close', 'prev_close', 'change', 'change_raw', 'volume', 'gap_tdays']].astype(str).values.tolist()
(OUT / 'out_m03.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
print(json.dumps(res['by_kind_cls'], ensure_ascii=False))
print(G[['kind', 'cls', 'date', 'code', 'name', 'open', 'high', 'low', 'close', 'prev_close', 'change', 'change_raw', 'volume', 'gap_tdays']].to_string()[:12000])
