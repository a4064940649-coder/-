import sys; sys.path.insert(0,'/home/user/-/research/tw_stock_selection/agents/rep_s154')
import numpy as np, pandas as pd, replib as L
raw=L.assemble('2005-01-03'); P=L.derive(raw,'2006-01-02')
I=P.IDX
# 1 price sanity: |R|>7.2% cells by year 2005-2008
for y in (2005,2006,2007,2008,2009):
    m=(I.year==y); r=P.R[m]; has=P.has[m]; tw=P.MK[m]==1
    big=has&tw&(np.abs(r)>0.0705)
    u7,d7=L.price_limits(P.REF[m],0.07,0.07); c=P.C[m]
    print(y,'traded',int((has&tw).sum()),'|R|>7.05%',int(big.sum()),'close>limup7',int((has&(c>u7+1e-6)).sum()),'close<limdn7',int((has&(c<d7-1e-6)).sum()),'at_up',int((has&(np.abs(c-u7)<1e-6)).sum()),'at_dn',int((has&(np.abs(c-d7)<1e-6)).sum()), 'R==0&C!=prevC', int((has&(r==0)&(np.abs(c-np.vstack([np.full((1,P.N),np.nan),P.CF[:-1]])[m])>1e-9)).sum()))
# biggest R in 2005-2007
m=np.flatnonzero((I.year>=2005)&(I.year<=2007))
r=P.R[m]; ii=np.argwhere((np.abs(r)>0.12)&P.has[m])
print('n |R|>12% 2005-07',len(ii)); 
for a,b in ii[:40]: print(I[m[a]].date(),P.COLS[b],round(r[a,b],4),P.C[m[a],b],P.CF[m[a]-1,b] if m[a]>0 else None)
# 2 EW/VW panel return vs TAIEX
tw=pd.read_csv('/home/user/jonatw/finlab-txd/data/raw/taiex_twii.csv',parse_dates=['date']).set_index('date')['close']
e=L.e50_total_return()
for y in (2005,2006,2007,2008):
    m=(I.year==y); t=np.flatnonzero(m)
    amt=np.nan_to_num(P.AMT)
    # proxy weights: 60d avg amount lagged
    w=pd.DataFrame(np.where(P.MK==1,amt,0)).rolling(60,min_periods=20).mean().shift(1).to_numpy()
    ew=[];vw=[]
    for k in t:
        ok=(P.MK[k]==1)&P.has[k]&np.isfinite(w[k])
        if ok.sum()<50: ew.append(np.nan);vw.append(np.nan);continue
        ew.append(P.R[k][ok].mean()); vw.append((P.R[k][ok]*w[k][ok]).sum()/w[k][ok].sum())
    ew=pd.Series(ew,index=I[t]);vw=pd.Series(vw,index=I[t]); ix=tw.reindex(I).pct_change().reindex(I[t]); e5=e.reindex(I).ffill().pct_change().reindex(I[t])
    print(y,'EW',round((1+ew.fillna(0)).prod()-1,4),'turnoverW',round((1+vw.fillna(0)).prod()-1,4),'TAIEX',round((1+ix.fillna(0)).prod()-1,4),'0050TR',round((1+e5.fillna(0)).prod()-1,4),'corr(vw,taiex)',round(vw.corr(ix),4),'corr(0050,taiex)',round(e5.corr(ix),4),'n0050 zero-ret days',int((e5==0).sum()),'missing0050',int(e.reindex(I[t]).isna().sum()))
