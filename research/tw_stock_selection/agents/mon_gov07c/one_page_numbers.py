import sys,math,numpy as np,pandas as pd
R='/home/user/-/research/tw_stock_selection'
sys.path[:0]=[R+'/benchmark']
import benchlib as B
nv=pd.read_csv(R+'/agents/s75_continuous_2008_2026/v3_2026-11-25_limit7/nav_2008_2026_v3.csv.gz',parse_dates=['date']).set_index('date')
D=B.Data(start=nv.index[0]); b=pd.Series(B.b_0050(D)['ret']).reindex(nv.index)
n=len(nv)-1; dpy=n/((nv.index[-1]-nv.index[0]).days/365.25); z=2.449998
print('0050 檔筆數',b.notna().sum(),'dpy',round(dpy,2), nv.columns.tolist())
for c in('V_BRIDGE','V_MASK'):
    v=nv[c].to_numpy(float); x=pd.Series(v[1:]/v[:-1]-1-b.to_numpy()[1:],index=nv.index[1:])
    for s,(a,e) in {'2008-18':(2008,2018),'2019-26':(2019,2026),'全期':(2008,2026)}.items():
        y=x[(x.index.year>=a)&(x.index.year<=e)].to_numpy(); m=y.sum()/len(y); sd=math.sqrt(((y-m)**2).sum()/(len(y)-1))
        te=sd*math.sqrt(dpy)*100
        print(c,s,len(y),'每年多',round(m*dpy*100,2),'跳動',round(te,2),'要多賺',round(z/math.sqrt(1450/dpy)*te,2))
