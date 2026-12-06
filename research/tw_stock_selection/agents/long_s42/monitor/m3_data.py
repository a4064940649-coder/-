#!/usr/bin/env python3
"""MON-20：B2／B3 資料檢查（不載面板）。python3 -I -B m3_data.py
(1) m1 自算的 187 個 FPM 改值格 vs S39 corrections.csv.gz（第二來源）逐格比對 FP 與 CUR；
(2) 抽 12 格 CUR 值 vs 原始 tw_revenue.csv；(3) 前視：187 格首次公布時間 T_fp vs 該月 A10 訊號日（用 long_base_v3 交易日）；
(4) first_print.csv.gz、visibility_cells.csv、deadline_calendar.csv sha256 vs PREREG。"""
import hashlib
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent; AG = H.parent.parent
me = pd.read_csv(H / 'm1_fpm_changed_cells.csv', dtype={'code': str})
co = pd.read_csv(AG / 's39_first_print_revenue' / 'data' / 'corrections.csv.gz', dtype={'code': str})
co = co[co['in_pool'] == True] if 'in_pool' in co else co
mg = me.merge(co, on=['m', 'code'], how='outer', indicator=True, suffixes=('_me', '_s39'))
print('(1) 合併', mg['_merge'].value_counts().to_dict(), 'S39 列數', len(co))
b = mg[mg['_merge'] == 'both']
print('    FP 相同', int((b['fp'] == b['FP']).sum()), '/', len(b), ' CUR 相同', int((b['cur'] == b['CUR']).sum()))
print('    S39 in_pool 欄位值', co['in_pool'].value_counts().to_dict() if 'in_pool' in co else 'NA')
rv = pd.read_csv('/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv', dtype={'code': str}, parse_dates=['month'])
rv['m'] = rv['month'].dt.strftime('%Y-%m')
smp = me.sample(12, random_state=20).sort_values('m')
print('(2) 抽 12 格 CUR vs tw_revenue.csv')
for r in smp.itertuples():
    x = rv[(rv['code'] == r.code) & (rv['m'] == r.m)]
    print('   ', r.m, r.code, 'cur', r.cur, 'raw', x['revenue_k_twd'].tolist(), x['market'].tolist(), 'FP', r.fp)
fp = pd.read_csv(AG / 's39_first_print_revenue' / 'data' / 'first_print.csv.gz', dtype={'code': str})
x = me.merge(fp[['code', 'ym', 'T_fp']], left_on=['code', 'm'], right_on=['code', 'ym'], how='left')
days = pd.read_csv(AG / 'long_base_v3' / 'base_daily_v3.csv.gz', index_col=0, parse_dates=True).index
def a10(m):
    d = (pd.Period(m, 'M') + 1).to_timestamp() + pd.Timedelta(days=9)
    k = int(np.searchsorted(days.values, np.datetime64(d), side='left'))
    return days[k + 1] if k + 1 < len(days) else None
x['sig'] = [a10(m) for m in x['m']]
x['Tfp_date'] = pd.to_datetime(x['T_fp'].str[:10])
late = x[x['Tfp_date'] > x['sig']]
print('(3) 187 格首次公布日 > A10 訊號日：', len(late), '格；例：', late[['m', 'code', 'T_fp', 'sig']].head(8).to_dict('records'))
print('    首次公布日 ≤ 訊號日：', int((x['Tfp_date'] <= x['sig']).sum()))
for p, s in (('s39_first_print_revenue/data/first_print.csv.gz', '0b9f96f2'), ('s40_revenue_deadline_pit/data/visibility_cells.csv', '25e0dcb9'),
             ('s40_revenue_deadline_pit/data/deadline_calendar.csv', '5a900a4e')):
    h = hashlib.sha256((AG / p).read_bytes()).hexdigest()
    print('(4)', p, h[:8] + '…' + h[-4:], 'PREREG 前綴相符' if h.startswith(s) else '不符')
