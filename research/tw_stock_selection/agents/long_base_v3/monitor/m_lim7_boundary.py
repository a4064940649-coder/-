# MON-01：跨級距（參考價 <10、×1.07 ≥10 等）時漲停價用哪個跳動點：看 2007～2015-05 實際最高收盤
import pandas as pd, numpy as np, json, os
R='/home/user/-/research/tw_stock_selection/'
def tick(p): return np.select([p<10,p<50,p<100,p<500,p<1000],[0.01,0.05,0.1,0.5,1.0],5.0)
x=pd.read_csv(R+'raw/pre2015/asoul_twse_2007_2015H1.csv.gz',dtype={'code':str},parse_dates=['date'])
x=x[(x.close>0)&(x.date<'2015-06-01')]
x['ref']=x.close-x.change
u=x.ref*1.07
x['lim_tick_at_limit']=np.floor(u/tick(u)+1e-9)*tick(u)
x['lim_tick_at_ref']=np.floor(u/tick(x.ref)+1e-9)*tick(x.ref)
b=x[(tick(u)!=tick(x.ref))&(x.change!=0)]
hi=b[b.close>=b[['lim_tick_at_limit','lim_tick_at_ref']].min(axis=1)-1e-9]
r=dict(n_boundary_rows=len(b),n_close_at_or_above_lower_formula=len(hi),
  n_close_eq_tick_at_limit=int((abs(hi.close-hi.lim_tick_at_limit)<1e-6).sum()),
  n_close_gt_tick_at_limit=int((hi.close>hi.lim_tick_at_limit+1e-6).sum()),
  examples=hi[['date','code','ref','close','lim_tick_at_limit','lim_tick_at_ref']].head(8).astype(str).values.tolist())
# 全期：收盤高於 7% 漲停價（tick 在漲停價級距）的列數
allabove=x[(x.change!=0)&(x.close>x.lim_tick_at_limit+1e-6)]
r['n_rows_close_above_limup_all_2007_2015_05']=len(allabove); r['n_rows']=len(x)
r['above_examples']=allabove[['date','code','ref','close','lim_tick_at_limit']].head(11).astype(str).values.tolist()
print(json.dumps(r,ensure_ascii=False,indent=1))
json.dump(r,open(os.path.dirname(os.path.abspath(__file__))+'/m_lim7_boundary.json','w'),ensure_ascii=False,indent=1)
