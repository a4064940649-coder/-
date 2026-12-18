import sys, json; sys.path.insert(0,'/home/user/-/research/tw_stock_selection/agents/rep_s154')
import numpy as np, pandas as pd, replib as L
raw=L.assemble('2005-01-03'); P=L.derive(raw,'2006-01-02'); I=P.IDX
r=L.revenue_long(True); r['otc']=(r['market']!='sii').astype(int); r=r.sort_values(['month','code','otc']).drop_duplicates(['month','code'])
Mall=r.pivot(index='month',columns='code',values='revenue_k_twd'); Mall.index=pd.PeriodIndex(Mall.index,freq='M'); Mall=Mall.reindex(pd.period_range(Mall.index.min(),Mall.index.max(),freq='M')); Mall=Mall.where(Mall>0)
mk=r.pivot(index='month',columns='code',values='market'); mk.index=pd.PeriodIndex(mk.index,freq='M')
D=Mall-Mall.shift(12); Zall=L.zscore24(D)
Z,M=L.surge(P,'B2','2006-01',True); SG=L.signals(P,Z); av=L.avail_rows(P,list(Z.index))
dpc=pd.read_parquet(L.RS/'data_panel/panel/close_raw.parquet')
tot=0; rowsout=[]
allmiss=set()
for m in pd.period_range('2006-01','2007-12',freq='M'):
    k=av[m]; sii=[c for c in Mall.columns if mk.at[m,c]=='sii' and len(c)==4 and c[0]!='0'] if m in mk.index else []
    inpanel=set(P.COLS[(P.MK[k]==1)])
    miss=[c for c in sii if c not in inpanel]; allmiss|=set(miss)
    s=Z.loc[m].to_numpy(); ok=P.U[k]&np.isfinite(s)&P.ABOVE60[k]; thr10=np.sort(s[ok])[-10] if ok.sum()>=10 else np.nan
    hi=[(c,round(float(Zall.at[m,c]),2)) for c in miss if np.isfinite(Zall.at[m,c]) and Zall.at[m,c]>=thr10]
    tot+=len(hi); rowsout.append((str(m),len(sii),len(miss),round(float(thr10),2),hi))
for x in rowsout: print(x)
print('total month-names missing from price panel with SURGE >= 10th-place score:',tot)
print('codes ever missing (sii revenue, no TWSE price row on signal day):',len(allmiss))
never=[c for c in sorted(allmiss) if c not in P.cj]; print('never in panel columns',len(never),never)
inp=[c for c in sorted(allmiss) if c in P.cj]
print('in panel columns but not listed that day (later listing / suspended):',len(inp))
for c in never: 
    x=Mall[c].dropna(); print(c, 'rev months',str(x.index.min()),str(x.index.max()), 'in data_panel',c in dpc.columns, 'markets',sorted(set(mk[c].dropna())))
import json as js
du=set(js.load(open(L.RS/'data_panel/panel/delisted_unknown.json'))); print('delisted_unknown n',len(du))
# 2460 path
j=P.cj['2460']; a=int(I.searchsorted(pd.Timestamp('2006-07-10'))); b=int(I.searchsorted(pd.Timestamp('2006-11-15')))
print(pd.DataFrame(dict(O=P.O[a:b,j],C=P.C[a:b,j],R=P.R[a:b,j].round(4),AMT=P.AMT[a:b,j]),index=I[a:b]).iloc[::6].to_string())
print('2460 G ratio',P.G[b-1,j]/P.G[a,j], 'n limit-up closes', int((np.abs(P.C[a:b,j]-P.LIMUP[a:b,j])<1e-6).sum()))
