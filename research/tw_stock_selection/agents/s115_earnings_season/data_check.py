#!/usr/bin/env python3
"""S115 資料檢查（不算任何報酬）。python3 -I -B data_check.py → data_check.json"""
import json, glob, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
import s115lib as L

D = L.load_panel(); idx = D['idx']
R = L.load_revenue(); ext = L.deadline_exceptions()
out = dict(panel=dict(path=str(L.PANEL), first=str(idx[0].date()), last=str(idx[-1].date()), n_codes_ex91=len(D['cols'])))
# 營收
g = R.groupby('month')
out['revenue'] = dict(source='raw/tsd_extra/revenue_raw first/ mops/revenue_hist/*_twse.csv（首見版）', first_month=str(R['month'].min()), last_month=str(R['month'].max()),
                      n_rows=int(len(R)), n_codes_per_month_min=int(g.size().min()), n_codes_per_month_median=int(g.size().median()))
ok = R['yoy'].notna() & R['yoy_rep'].notna()
diff = (R.loc[ok, 'yoy'] * 100 - R.loc[ok, 'yoy_rep']).abs()
out['revenue']['yoy_vs_reported_pct_abs_diff_le_0.02pp_share'] = float((diff <= 0.02).mean())
# 與正式引擎營收檔（stlib.REV_CSV）比對
try:
    f = pd.read_csv('/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv', dtype={'code': str}, parse_dates=['month'])
    f = f[f['market'] == 'sii'].copy(); f['month'] = f['month'].dt.to_period('M')
    m = R.merge(f[['month', 'code', 'revenue_k_twd']], on=['month', 'code'], how='inner')
    m = m[m['month'] >= pd.Period('2015-01', 'M')]
    same = (m['rev'] - m['revenue_k_twd']).abs() <= 1
    out['revenue']['vs_official_engine_rev_csv'] = dict(n_matched=int(len(m)), share_same_revenue=float(same.mean()),
                                                         n_tsd_only_2015plus=int(len(R[R['month'] <= m['month'].max()]) - len(m)))
except Exception as ex:   # noqa: BLE001
    out['revenue']['vs_official_engine_rev_csv'] = f'失敗：{ex}'
# 財報上傳日
fd = pd.concat([pd.read_parquet(p, columns=['code', 'year', 'season', 'uploaded_at']) for p in sorted(glob.glob(str(L.TSD / 'filing_dates/*/*.parquet')))])
fd['code'] = fd['code'].astype(str)
F = fd.groupby(['code', 'year', 'season'])['uploaded_at'].min()
# 窗口
W = []
for w in L.windows(idx):
    d = w['d']
    M, y, pool = L.signal_at(D, R, ext, d)
    av = L.rev_avail_row(idx, M, ext)
    Mn = M + 1
    av_next = L.rev_avail_row(idx, Mn, ext)
    up = F.xs((w['fy'], w['q']), level=('year', 'season'), drop_level=True) if (w['fy'], w['q']) in set(zip(F.index.get_level_values(1), F.index.get_level_values(2))) else pd.Series(dtype='datetime64[ns]')
    up = up.reindex(pool)
    endD = w['D'] + pd.Timedelta(days=1)
    W.append(dict(window=w['label'], deadline=str(w['deadline'].date()), D=str(w['D'].date()), postponed=bool(w['D'] != w['deadline']),
                  entry_open=str(idx[d + 1].date()) if d + 1 < len(idx) else None,
                  rev_month_used=str(M), rev_month_avail_row_date=str(idx[av].date()) if av < len(idx) else None,
                  next_rev_month=str(Mn), next_avail=str(idx[av_next].date()) if av_next < len(idx) else None,
                  n_pool=int(len(pool)), n_with_yoy=int(len(y)),
                  filing=dict(fy=w['fy'], q=w['q'], share_pool_uploaded_by_D=float((up < endD).mean()) if len(up) else None,
                              share_pool_uploaded_last5d=float(((up < endD) & (up >= w['D'] - pd.Timedelta(days=6))).mean()) if len(up) else None,
                              share_pool_missing=float(up.isna().mean()) if len(up) else None)))
out['windows'] = W
out['timing_rules'] = [
    '財報法定截止日：年報 3/31、Q1 5/15、Q2 8/14、Q3 11/14（2013 年 IFRS 後）；落在非交易日時順延到下一個交易日（D＝第一個 ≥ 法定日的交易日）。',
    '進場：D＋1 開盤，此時法定期限已過，財報已依法公告（data_check 的 filing.share_pool_uploaded_by_D 為實際上傳比例）。訊號本身只用月營收，不用財報數字。',
    '月營收：月份 m 在「次月 10 日（遇假日順延；2019-01、2023-03 全體延長用延後日）當天或之後第一個交易日」的下一個交易日收盤才算可用，與正式引擎 DEADLINE_FIX 相同；只用 D 收盤時已可用的最新月份 M*。',
    '營收數字用首見版（revenue_raw first/），不用事後修正版。',
    '0050 基準用含息序列 D 收盤 → D＋H 收盤；本機 0050 開盤價 2025 年前沒有，故基準與策略（D＋1 開盤 → D＋1＋H 開盤）錯開一個隔夜＋一個盤中，方向不定、量級約 ±0.3%。',
]
(L.HERE / 'data_check.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
print(json.dumps({k: v for k, v in out.items() if k != 'windows'}, ensure_ascii=False, indent=1))
for x in W:
    print(x['window'], x['D'], x['postponed'], x['rev_month_used'], x['rev_month_avail_row_date'], x['n_pool'], x['n_with_yoy'], x['filing'])
