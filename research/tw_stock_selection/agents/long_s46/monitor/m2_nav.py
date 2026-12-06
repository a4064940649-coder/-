# MON-18：自寫最小程式，從 nav 檔重算分段年化（245 日）、日曆天、MDD（含段前一天）、七段空頭（段內），對 results.json；不 import 研究員或 longlib
import json, numpy as np, pandas as pd
H='/home/user/-/research/tw_stock_selection/agents/long_s46/'
r=json.load(open(H+'results.json'))
SEGS={'train':('2008-01','2018-12'),'valid':('2019-01','2026-10'),'A_0801_1506':('2008-01','2015-06'),'B_1507_1812':('2015-07','2018-12'),'full':('2008-01','2026-10')}
BEARS={'2008':('2008-01-01','2008-12-31'),'2011':('2011-01-01','2011-12-31'),'2015':('2015-01-01','2015-12-31'),'2018':('2018-01-01','2018-12-31'),
 '2020上半':('2020-01-01','2020-06-30'),'2022':('2022-01-01','2022-12-31'),'2024-07～2025-04':('2024-07-01','2025-04-30')}
def seg(nav,a,b):
    ix=nav.index; st=pd.Timestamp(a+'-01'); en=pd.Timestamp(b+'-01')+pd.offsets.MonthEnd(0)
    inwin=nav[(ix>=st)&(ix<=en)]
    before=nav[ix<st]
    s=pd.concat([before.iloc[-1:],inwin]) if len(before) else inwin
    n=len(s)-1
    c245=(s.iloc[-1]/s.iloc[0])**(245/n)-1
    yrs=(s.index[-1]-s.index[0]).days/365.25
    ccal=(s.iloc[-1]/s.iloc[0])**(1/yrs)-1
    mdd=float((s/s.cummax()-1).min())
    return c245,ccal,mdd
def bear(nav,a,b):
    s=nav.loc[a:b]; return float((s/s.cummax()-1).min())
def stats(nav):
    o={k:seg(nav,*v) for k,v in SEGS.items()}; o['bears']={k:bear(nav,*v) for k,v in BEARS.items()}; return o
def cmp(nav,ref):
    o=stats(nav); m=0
    for k in SEGS:
        for i,f in enumerate(('CAGR','CAGR_cal','maxDD')):
            m=max(m,abs(o[k][i]-ref[k][f])*100)
    for k in BEARS: m=max(m,abs(o['bears'][k]-ref['bears'][k])*100)
    m=max(m,abs(nav.iloc[-1]-ref['final'])/ref['final']*100)
    return m,o
nm=pd.read_csv(H+'nav_main.csv.gz',index_col=0,parse_dates=True)
print('nav_main',nm.shape,nm.index[0].date(),nm.index[-1].date())
mx=0
for k in r['paths']:
    d,_=cmp(nm[k],r['paths'][k]['100萬|+0']); mx=max(mx,d)
print('45 格主路徑 max diff (pp)',mx)
d,o=cmp(nm['g10_L20_D10'],r['paths']['g10_L20_D10']['100萬|+0'])
print('主格',{k:[round(x*100,3) for x in v] for k,v in o.items() if k!='bears'},{k:round(v*100,2) for k,v in o['bears'].items()})
print('主格 == base_v3_nohook 逐位',bool((nm['g10_L20_D10']==nm['base_v3_nohook']).all()))
b3=pd.read_csv('/home/user/-/research/tw_stock_selection/agents/long_base_v3/base_daily_v3.csv.gz',index_col=0,parse_dates=True)
print('base_daily_v3 cols',list(b3.columns)[:6]); bc=b3['navC'] if 'navC' in b3 else b3.iloc[:,0]
print('主格 vs long_base_v3 navC 同日期',bool(bc.index.equals(nm.index)),'max abs diff 元',float((bc-nm['g10_L20_D10']).abs().max()))
e=nm['e0050']; oe=stats(e); print('0050',{k:[round(x*100,2) for x in v] for k,v in oe.items() if k!='bears'},{k:round(v*100,2) for k,v in oe['bears'].items()})
# 家族主路徑七段中位數
bt={b:[bear(nm[k],*BEARS[b])*100 for k in r['paths']] for b in BEARS}
print('family main path bears median/min/max',{b:(round(float(np.median(v)),2),round(max(v),2),round(min(v),2)) for b,v in bt.items()})
del nm
npth=pd.read_csv(H+'nav_paths_v3.csv.gz',index_col=0,parse_dates=True)
cells=sorted(set(c.split('|')[0] for c in npth.columns)); print('nav_paths cells',len(cells),cells, npth.shape)
mx=0
for c in npth.columns:
    k,cap,s=c.split('|'); d,_=cmp(npth[c],r['paths'][k][cap+'|'+s]); mx=max(mx,d)
print('11 格 × 20 條 max diff (pp)',mx)
print('saved_paths in results',r['top']['saved_paths'])
