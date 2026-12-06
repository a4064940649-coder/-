#!/usr/bin/env python3
"""MON-10：2015-01-05 前 0050「開盤＝收盤」量級的獨立重算（只讀檔，不載面板）。python3 -I -B pre2015_proxy.py"""
import json
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent.parent; AG = H.parent
R = json.loads((H / 'results.json').read_text())
M = pd.read_csv(H / 'nav_main.csv.gz', parse_dates=['date']).set_index('date')
T = pd.read_csv(AG / 's75_continuous_2008_2026/v3_2026-11-25_limit7/trades_v3.csv.gz', parse_dates=['ent_date', 'exit_date'])
T = T[T['version'] == 'V_BRIDGE']
print('base 交易筆數', len(T))
X = pd.read_csv(AG / 'integrate_o6/data/taiex_twii.csv', parse_dates=['date']).set_index('date')
idx = M.index; e50 = M['0050']; nav = M['BASE|v3|strict|B2']
det = R['pre2015_e50_open_proxy']['detail']
rows = []
for d in det:
    t = pd.Timestamp(d['date']); i = idx.get_loc(t)
    buy = T.loc[T['ent_date'] == t, 'cost'].sum()
    sell = T.loc[(T['exit_date'] == t) & (T['why'] != 'open_end'), 'proceeds'].sum()
    nv = nav.iloc[i - 1]
    r_cc = e50.iloc[i] / e50.iloc[i - 1] - 1
    r_oc = X.loc[t, 'close'] / X.loc[t, 'open'] - 1 if t in X.index else np.nan     # 加權指數當天 開→收（0050 開→收的代理）
    rows.append(dict(date=d['date'], buy_frac=buy / nv, net_frac=max(buy - sell, 0) / nv, r_cc=r_cc, r_oc=r_oc, their=d['contrib_pp']))
D = pd.DataFrame(rows)
D['mine_same'] = D['buy_frac'] * D['r_cc'] * 100
D['gross_oc'] = D['buy_frac'] * D['r_oc'] * 100
D['net_oc'] = D['net_frac'] * D['r_oc'] * 100
print('天數', len(D), ' 研究員寫法重算（買進額×0050 收→收）合計', round(D['mine_same'].sum(), 3), ' 研究員', round(D['their'].sum(), 3), ' 逐日最大差', float((D['mine_same'] - D['their']).abs().max()))
print('改用「開→收」（加權指數代理）× 買進額 合計', round(D['gross_oc'].sum(), 3), ' 絕對值合計', round(D['gross_oc'].abs().sum(), 3))
print('改用「開→收」× 淨賣 0050 額（買進−同日賣股）合計', round(D['net_oc'].sum(), 3), ' 平均淨占比', round(D['net_frac'].mean(), 4), ' 平均買進占比', round(D['buy_frac'].mean(), 4))
print('收→收 與 開→收 的差（＝隔夜跳空部分）合計（買進額）', round((D['mine_same'] - D['gross_oc']).sum(), 3))
