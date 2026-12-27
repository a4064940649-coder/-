#!/usr/bin/env python3
"""上市盤後零股 5 個交易日的敘述統計（資料日以成交價對日 K 收盤認定）。不連網、不算報酬。在研究中心根目錄執行：python3 -I -B agents/data_ops/round100/oddlot_desc.py"""
import json,glob,subprocess,io,os,pandas as pd,numpy as np
R='raw/jb7k6295r7-bot_tw-stock-data'; env=dict(os.environ,GIT_NO_LAZY_FETCH='1')
M={'20261218T122058Z':'2026-12-17','20261221T110547Z':'2026-12-18','20261222T005302Z':'2026-12-21','20261223T110546Z':'2026-12-22','20261224T005251Z':'2026-12-23'}
F=[]
for k,d in M.items():
    o=pd.DataFrame(json.load(open(f'agents/c4d/disp_openapi/raw/{k}_twse_oddlot_afterhours.json')))
    for c in o.columns[2:]: o[c]=pd.to_numeric(o[c].astype(str).str.replace(',',''),errors='coerce')
    b=subprocess.run(['git','-C',R,'cat-file','blob',f'HEAD:data/universe/daily/{d}.csv'],capture_output=True,env=env,check=True).stdout
    q=pd.read_csv(io.BytesIO(b),dtype={'stock_id':str}); q=q[(q.market=='twse')&q.stock_id.str.fullmatch(r'[1-9]\d{3}')&(q.close>0)]
    m=q.merge(o,left_on='stock_id',right_on='Code',how='left'); m['d']=d; F.append(m); print(d,'日K上市普通股',len(q),'對到零股列',int(m.Code.notna().sum()),'零股檔總列',len(o))
x=pd.concat(F); x['cap']=x.close*x.shares/1e8; x['v']=x.TradeValue.fillna(0); x['sh']=x.TradeVolume.fillna(0)
x['pb']=pd.cut(x.close,[0,50,100,200,300,500,1000,1e9],labels=['≤50','50～100','100～200','200～300','300～500','500～1000','>1000'])
x['cb']=pd.cut(x.cap,[0,50,100,500,1000,5000,1e9],labels=['≤50億','50～100','100～500','500～1000','1000～5000','>5000億'])
x['sp']=np.where((x.BestBidPrice>0)&(x.BestAskPrice>0),x.BestAskPrice/x.BestBidPrice-1,np.nan)*100
def T(g): return pd.DataFrame(dict(檔數每日=g.size()/5,零成交pct=g.v.apply(lambda s:(s<=0).mean()*100),成交值中位萬=g.v.median()/1e4,股數中位=g.sh.median(),價差中位pct=g.sp.median(),達3萬pct=g.v.apply(lambda s:(s>=3e4).mean()*100))).round(2)
print(T(x.groupby('pb',observed=True)).to_string()); print(T(x.groupby('cb',observed=True)).to_string())
y=x[x.shares.notna()]; print('Spearman 成交值 對 股價/市值/整股成交值', [round(y[['v',c]].corr('spearman').iloc[0,1],2) for c in ('close','cap','amount')])
r=y[['v','close','cap']].rank(); 
def pc(a,b,c): 
    X=np.c_[np.ones(len(r)),r[c]]; e=lambda z: r[z]-X@np.linalg.lstsq(X,r[z],rcond=None)[0]; return round(np.corrcoef(e(a),e(b))[0,1],2)
print('排除市值後對股價',pc('v','close','cap'),'排除股價後對市值',pc('v','cap','close'))
z=x.assign(big=np.where(x.cap>500,'市值>500億','≤500億')); print(T(z.groupby(['big','pb'],observed=True)).to_string()); print('缺股數',int(x.shares.isna().sum()),len(x))
