import pandas as pd, numpy as np, math, statistics as st
R='/home/user/-/research/tw_stock_selection/agents/'
L=pd.read_csv(R+'s158_monitor/monitor_log.csv',dtype=str)
Y={'M1':2.1433638898848706,'M2':0.0365708487380747,'M3':0.75}; RD={'M1':0.,'M2':0.,'M3':0.5}
f1=[float(x) for x in L.F1]; f2=[float(x) for x in L.F2]
bad=0; nwin=0
for i in range(len(L)):
    if i<35:
        assert L.M1[i] is np.nan or pd.isna(L.M1[i]); continue
    a=f1[i-35:i+1]; b=f2[i-35:i+1]; nwin+=1
    m1=st.mean(a)/(st.stdev(a)/6); m2=sum(b)/36; m3=sum(x>0 for x in a)/36
    for k,v in (('M1',m1),('M2',m2),('M3',m3)):
        lv=float(L[k][i]); 
        if abs(lv-v)>1e-12: bad+=1; print('diff',L.rev_month[i],k,lv,v)
        fl='紅線' if v<=RD[k] else ('黃線' if v<=Y[k] else '')
        if (L[k+'_flag'][i] if isinstance(L[k+'_flag'][i],str) else '')!=fl: bad+=1; print('flag',L.rev_month[i],k)
print('windows',nwin,'bad',bad)
# months consecutive? gaps?
ms=pd.PeriodIndex(L.rev_month,freq='M'); print('gaps',[str(m) for m,n in zip(ms[:-1],ms[1:]) if n!=m+1])
rp=pd.read_csv(R+'rep_s158/monthly_rep_fillxr_v60any.csv',dtype={'month':str}).set_index('month')
x=L.set_index('rev_month')
d1=(x.F1.astype(float)-rp.F1).abs(); d2=(x.F2.astype(float)-rp.F2).abs()
print('vs REP F1 max',d1.max(),'F2 max',d2.max(),'n same',(x.n.astype(int)==rp.n_A).mean(),'sig same',(x.sig_date==rp.sig_date).mean(),'hold_end same',(x.hold_end==rp.next_sig_date).mean())
rw=pd.read_csv(R+'rep_s158/monitor_history_rep_fillxr_v60any.csv',dtype={'end_month':str}).set_index('end_month')
w=x.loc[rw.index]
for k in ('M1','M2','M3'): print(k,'max diff vs REP',(w[k].astype(float)-rw[k]).abs().max())
# spot table
for m in ['2008-12','2014-06','2016-06','2020-04','2025-08','2026-08']:
    print(m,x.loc[m,['n','F1','F2','M1','M2','M3','M1_flag','M2_flag','M3_flag']].tolist(), 'REP', rp.loc[m,['n_A','F1','F2']].tolist())
