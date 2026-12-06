import pandas as pd, numpy as np
z=np.load('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont/panel_cs.npz')
IDX=pd.DatetimeIndex(z['IDX']); ci={c:j for j,c in enumerate(z['COLS'].astype(str))}; C=z['C']; AMT=z['AMT']; MK=z['MK']
keep=(IDX>=pd.Timestamp('2008-01-02'))&(IDX<=pd.Timestamp('2026-10-22'))
w=IDX[keep]; cut=w[int(len(w)*0.6)]; print('n days',len(w),'60% day',cut)
has=np.isfinite(C)&(C>0); A0=np.where(has&np.isfinite(AMT),AMT,0.0)
amt60=pd.DataFrame(A0).rolling(60,min_periods=60).mean().to_numpy()
E=pd.read_csv('events_cash.csv',dtype={'stock_id':str})
E=E.sort_values(['stock_id','date'])
# first-time: no prior cash board event same company within 1095 days (events list since 1999)
E['first']=True
for s,g in E.groupby('stock_id'):
    d=pd.to_datetime(g.date).values
    for k in range(1,len(d)):
        if (d[k]-d[:k]).min()<=np.timedelta64(1095,'D'): E.loc[g.index[k],'first']=False
rows=[]
for i,r in E.iterrows():
    e=int(np.searchsorted(IDX.values,np.datetime64(pd.Timestamp(r.date)),'right'))
    if r.stock_id not in ci or e>=len(IDX): rows.append((None,np.nan,np.nan,False)); continue
    j=ci[r.stock_id]; t=e-1
    rows.append((IDX[e],amt60[t,j],C[t,j], bool(MK[t,j]==1 and MK[e,j]==1)))
E['entry']=[x[0] for x in rows]; E['amt60']=[x[1] for x in rows]; E['px']=[x[2] for x in rows]; E['lst']=[x[3] for x in rows]
E=E[E.lst&(E.entry>=pd.Timestamp('2008-01-02'))&(E.entry<=pd.Timestamp('2026-10-22'))]
E['seg']=np.where(E.entry<pd.Timestamp('2019-05-01'),'train','valid')
E['liq30']=E.amt60>=3e7; E['liq10']=E.amt60>=1e7; E['px10']=E.px>=10
print(E.groupby('seg').agg(n=('lst','size'),liq30=('liq30','sum'),liq10=('liq10','sum'),px10=('px10','sum'),first=('first','sum')))
E['ok30']=E.liq30&E.px10; E['ok10']=E.liq10&E.px10
print(E.groupby('seg').agg(ok30=('ok30','sum'),ok10=('ok10','sum')))
print(E[E.ok10].groupby('seg')['first'].sum())
print(E.groupby(E.entry.dt.year).agg(n=('lst','size'),ok10=('ok10','sum'),ok30=('ok30','sum')).T.to_string())
for th in [0,2e6,5e6,1e7]:
    print(th, E[(E.amt60>=th)].groupby('seg').size().to_dict())
print(E.groupby('seg').amt60.describe())
