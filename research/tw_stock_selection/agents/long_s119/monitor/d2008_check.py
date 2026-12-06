#!/usr/bin/env python3
"""MON-03：抽查 FINDINGS「2008 段內 −27.8% 來自反覆進出、3.5% 跌停與期指價差、成本」。只輸出百分比與次數。"""
import json, runpy
import pandas as pd, numpy as np
M = runpy.run_path('/home/user/-/research/tw_stock_selection/agents/long_s119/monitor/recalc.py', run_name='lib')
sig, twc, cal, C, H = M['sig'], M['twc'], M['cal'], M['C'], M['H']
net = M['simulate']('close'); gross = M['simulate']('close', cmult=0.0)
ir = twc.pct_change()
idx_rule = (sig.shift(1) * ir)                      # 指數收盤對收盤、不扣成本、同規則
txr = pd.Series({t: C.at[t, H[t]] / C.at[cal[cal.get_loc(t) - 1], H[t]] - 1 for t in cal[cal >= '2008-01-03']})
def dd(r, a, b):
    x = r[(r.index >= a) & (r.index <= b)]; eq = (1 + x).cumprod(); eq = pd.concat([pd.Series([1.0]), eq.reset_index(drop=True)])
    return round(float((eq / eq.cummax() - 1).min()) * 100, 2)
def cum(r, a, b):
    x = r[(r.index >= a) & (r.index <= b)]; return round(float((1 + x).prod() - 1) * 100, 2)
A, B = '2008-05-20', '2009-03-03'   # 峰 2008-05-19 收盤之後到谷
basis = pd.Series({t: C.at[t, H[t]] / twc[t] - 1 for t in cal[(cal >= '2008-09-01') & (cal <= '2008-12-31')]})
flips = sig.loc['2008-05-19':'2009-03-03'].diff().abs().sum()
o = {
 'window_peak_to_trough': [A, B],
 'S119_close_net_cum_pct': cum(net, A, B), 'S119_close_gross_cum_pct': cum(gross, A, B),
 'index_rule_nocost_cum_pct': cum(idx_rule, A, B), 'index_rule_nocost_dd_in_2008-05..2009-03_pct': dd(idx_rule, '2008-05-01', '2009-03-31'),
 'cost_drag_pp_(gross-net)': round(cum(gross, A, B) - cum(net, A, B), 2),
 'TXrule_gross_minus_indexrule_pp_2008-11-01..12-31': round(cum(gross, '2008-11-01', '2008-12-31') - cum(idx_rule, '2008-11-01', '2008-12-31'), 2),
 'TXrule_gross_minus_indexrule_pp_2008-10-01..12-31': round(cum(gross, '2008-10-01', '2008-12-31') - cum(idx_rule, '2008-10-01', '2008-12-31'), 2),
 'signal_flips_2008-05-19..2009-03-03': int(flips),
 'taiex_max_abs_daily_ret_pct_2008-10-15..12-31': round(float(ir.loc['2008-10-15':'2008-12-31'].abs().max()) * 100, 2),
 'taiex_max_abs_daily_ret_pct_2008-01..09': round(float(ir.loc['2008-01-02':'2008-09-30'].abs().max()) * 100, 2),
 'tx_minus_taiex_basis_min_pct_2008-09..12': round(float(basis.min()) * 100, 2),
 'basis_min_date': str(basis.idxmin().date()),
 'corr_TXnear_vs_TAIEX_daily_2008-2026': round(float(pd.concat([txr, ir], axis=1).dropna().corr().iloc[0, 1]), 3),
}
json.dump(o, open('/home/user/-/research/tw_stock_selection/agents/long_s119/monitor/d2008_out.json', 'w'), ensure_ascii=False, indent=1)
for k, v in o.items(): print(k, v)

# 追加：跌停 3.5% 只限跌幅？看下跌日；10-28 單日差；淨值版 11～12 月差；2008 年曆年段（longlib 口徑）
o2 = {
 'taiex_min_daily_ret_pct_2008-10-15..11-30': round(float(ir.loc['2008-10-15':'2008-11-30'].min()) * 100, 2),
 'taiex_days_down_beyond_3.6pct_2008-10-15..11-30': int((ir.loc['2008-10-15':'2008-11-30'] < -0.036).sum()),
 'taiex_days_down_3.4_to_3.6pct_2008-10-15..11-30': int(((ir.loc['2008-10-15':'2008-11-30'] <= -0.034) & (ir.loc['2008-10-15':'2008-11-30'] >= -0.036)).sum()),
 'TX_minus_TAIEX_pp_2008-10-28': round(float(txr.get(pd.Timestamp('2008-10-28')) - ir.get(pd.Timestamp('2008-10-28'))) * 100, 2),
 'S119net_minus_indexrule_pp_2008-11..12': round(cum(net, '2008-11-01', '2008-12-31') - cum(idx_rule, '2008-11-01', '2008-12-31'), 2),
 'S119net_minus_indexrule_pp_2008-10..12': round(cum(net, '2008-10-01', '2008-12-31') - cum(idx_rule, '2008-10-01', '2008-12-31'), 2),
 'cal2008_dd_S119_close_net': dd(net, '2008-01-03', '2008-12-31'), 'cal2008_dd_index_rule': dd(idx_rule, '2008-01-03', '2008-12-31'),
 'cal2008_dd_S119_close_gross': dd(gross, '2008-01-03', '2008-12-31'),
}
o.update(o2)
json.dump(o, open('/home/user/-/research/tw_stock_selection/agents/long_s119/monitor/d2008_out.json', 'w'), ensure_ascii=False, indent=1)
for k, v in o2.items(): print(k, v)
