#!/usr/bin/env python3
"""REP-S158 診斷：F2 殘差是否只來自「持有期報酬相同（到 1e-9）的股票」的排名先後。用對齊口徑（fillxr v60any）重算，
對每月把近似同值的 r 以四種方式排先後，得到 F2 的可能範圍，檢查原版 F2 是否落在範圍內。執行：python3 -I -B tie_envelope.py"""
import sys; sys.argv=['x','fillxr','v60any']; sys.path.insert(0,'/home/user/-/research/tw_stock_selection/agents/rep_s158')
import rep_s158 as R, numpy as np, pandas as pd
from scipy.stats import rankdata
P=R.build_panel(); Rt,tr=R.daily_returns(P); U=R.universe(P,tr); M=R.revenue(P['codes']); Z=R.surge_b2(M)
org=pd.read_csv('/home/user/-/research/tw_stock_selection/agents/s156_revenue_momentum_eras/monthly_B2.csv',dtype={'month':str})
org=org[org.F1_A.notna()].set_index('month')
inside=0; res=[]
for ms in org.index:
    m=pd.Period(ms,'M'); k=int(org.loc[ms,'k']); k2=int(org.loc[ms,'k2'])
    z=Z.loc[m].to_numpy(float).copy()
    for j in R.ins15_hidden(P['IDX'],P['cj'],m,k): z[j]=np.nan
    sel=np.flatnonzero(U[k]&np.isfinite(z)); zz=z[sel]; r=np.prod(1+Rt[k+1:k2+1][:,sel],axis=0)-1
    rq=np.round(r,9); rz=rankdata(zz)
    o=np.lexsort((np.arange(len(rq)),rq)); a=np.empty(len(rq)); a[o]=np.arange(1,len(rq)+1)
    o2=np.lexsort((-np.arange(len(rq)),rq)); b=np.empty(len(rq)); b[o2]=np.arange(1,len(rq)+1)
    # extreme tie-breaks: by z ascending / descending within ties
    o3=np.lexsort((zz,rq)); c=np.empty(len(rq)); c[o3]=np.arange(1,len(rq)+1)
    o4=np.lexsort((-zz,rq)); d=np.empty(len(rq)); d[o4]=np.arange(1,len(rq)+1)
    v=[np.corrcoef(rz,x)[0,1] for x in (a,b,c,d)]; avg=np.corrcoef(rz,rankdata(rq))[0,1]
    lo,hi=min(v),max(v); f=org.loc[ms,'F2_A']
    res.append((ms,f,lo,hi,lo-1e-12<=f<=hi+1e-12, int(len(rq)-len(np.unique(rq)))))
d=pd.DataFrame(res,columns=['month','org','lo','hi','inside','nties'])
print('months org F2 within near-tie envelope:', int(d.inside.sum()),'/',len(d))
print(d[~d.inside].head(20).to_string())
print('max envelope width',(d.hi-d.lo).max())
