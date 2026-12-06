#!/usr/bin/env python3
"""MON-03 B4（期貨版）：換月日沒有假報酬。比較研究員 TXBH 在換月日（契約切換）與一般日的日報酬分佈，抽 3 個換月日看與加權日報酬的差。只輸出報酬百分比。"""
import json, runpy
import pandas as pd
M = runpy.run_path('/home/user/-/research/tw_stock_selection/agents/long_s119/monitor/recalc.py', run_name='lib')
H, twc = M['H'], M['twc']
nav = pd.read_csv('/home/user/-/research/tw_stock_selection/agents/long_s119/nav_long_s119.csv.gz', parse_dates=['date'], usecols=['date', 'TXBH_strict']).set_index('date'); bh = nav['TXBH_strict'].pct_change().dropna()
roll = H.index[(H != H.shift(1))]; roll = [t for t in roll if t >= pd.Timestamp('2008-01-03')]   # t＝新契約第一天的報酬日
ir = twc.pct_change()
gap = (bh - ir.reindex(bh.index)).abs()
o = {'n_roll_days': len(roll), 'max_abs_TXBH_minus_TAIEX_pct_roll_days': round(float(gap.reindex(roll).max()) * 100, 2),
     'max_abs_TXBH_minus_TAIEX_pct_all_days': round(float(gap.max()) * 100, 2),
     'mean_abs_gap_pct_roll_vs_nonroll': [round(float(gap.reindex(roll).mean()) * 100, 3), round(float(gap.drop(roll, errors='ignore').mean()) * 100, 3)],
     'samples': [{'date': str(t.date()), 'TXBH_ret_pct': round(float(bh[t]) * 100, 2), 'TAIEX_ret_pct': round(float(ir[t]) * 100, 2)} for t in [roll[10], roll[100], roll[200]]]}
json.dump(o, open('/home/user/-/research/tw_stock_selection/agents/long_s119/monitor/b4_out.json', 'w'), ensure_ascii=False, indent=1)
print(o)
