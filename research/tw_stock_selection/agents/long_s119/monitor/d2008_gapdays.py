#!/usr/bin/env python3
"""MON-03：2008-10～12 在場日 TX 規則毛報酬減指數規則報酬（百分點），列差最大的日子；另列全年在場日的累積差。只輸出差值。"""
import runpy, json
import pandas as pd
M = runpy.run_path('/home/user/-/research/tw_stock_selection/agents/long_s119/monitor/recalc.py', run_name='lib')
sig, twc = M['sig'], M['twc']
g = M['simulate']('close', cmult=0.0); ir = twc.pct_change(); idx = sig.shift(1) * ir
d = (g - idx.reindex(g.index)).loc['2008-10-01':'2008-12-31']
pos = sig.shift(1).reindex(d.index)
top = d[pos == 1].abs().sort_values(ascending=False).head(8)
rows = [{'date': str(t.date()), 'gap_pp': round(float(d[t]) * 100, 2), 'taiex_ret_pct': round(float(ir[t]) * 100, 2)} for t in top.index]
mon = {m: round(float(((1 + g.loc[m]).prod() - (1 + idx.reindex(g.index).loc[m]).prod())) * 100, 2) for m in ['2008-10', '2008-11', '2008-12']}
o = {'top_gap_days_in_market': rows, 'monthly_gap_pp': mon, 'in_market_days_oct_dec': int((pos == 1).sum())}
json.dump(o, open('/home/user/-/research/tw_stock_selection/agents/long_s119/monitor/d2008_gapdays_out.json', 'w'), ensure_ascii=False, indent=1)
print(json.dumps(o, ensure_ascii=False, indent=0))
