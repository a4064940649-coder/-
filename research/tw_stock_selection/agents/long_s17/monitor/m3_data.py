# MON-19：B2 抽查（價格、營收對原始檔／第二來源）、B3 訊號日 vs 申報期限、B4 淨值異常日、DATA-05 影響（2010-01～2018-12 子段）。python3 -I -B m3_data.py
import sys, glob, json
import numpy as np, pandas as pd
AG='/home/user/-/research/tw_stock_selection/agents/'; H=AG+'long_s17/'; RAW='/home/user/-/research/tw_stock_selection/raw/'
sys.path.insert(0, AG+'long_tool')
import longtool as T
P,U=T.panel(); COLS=[str(c) for c in P.COLS]; IDX=P.IDX
# ---- B2 營收：tw_revenue.csv vs revenue_raw（early 2003～2014、revenue_hist 2015 起）
REV='/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv'
rv=pd.read_csv(REV,dtype={'code':str}); rv['m']=rv['month'].str[:7]
picks=[('2330','2008-10'),('2317','2009-03'),('1101','2010-06'),('2454','2011-12'),('2412','2012-12'),('2002','2013-01'),('2882','2013-03'),
       ('2408','2014-07'),('1325','2016-05'),('2603','2020-11'),('3008','2022-08'),('2383','2024-07'),('6505','2026-09')]
print('== B2 revenue: code month | tw_revenue.csv | raw second source')
nd=0
for c,m in picks:
    a=rv[(rv.code==c)&(rv.m==m)&(rv.market=='sii')]['revenue_k_twd']
    a=float(a.iloc[0]) if len(a) else None
    f=(RAW+f'tsd_extra/revenue_raw/first/early/revenue/{m}_twse.csv.gz') if m<'2015' else (RAW+f'tsd_extra/revenue_raw/first/mops/revenue_hist/{m}_twse.csv.gz')
    try:
        b=pd.read_csv(f,dtype={'stock_id':str}); b=b[b.stock_id==c]['當月營收']; b=float(b.iloc[0]) if len(b) else None
    except FileNotFoundError: b='nofile'
    ok=(a is not None and isinstance(b,float) and abs(a-b)<=0.5); nd+=0 if ok else 1
    print(c,m,a,b,'OK' if ok else 'DIFF')
print('revenue mismatches',nd)
# ---- B2 價格：面板收盤 vs 原始日 K
pp=[('2330','2008-03-12'),('2317','2009-07-15'),('1101','2010-11-10'),('2454','2011-04-12'),('2412','2012-09-11'),('2882','2013-05-13'),
    ('2002','2014-02-12'),('2408','2016-03-11'),('1325','2018-06-12'),('2603','2021-07-12'),('3008','2023-01-11'),('2383','2025-04-10'),('0050','2012-03-12')]
a=pd.read_csv(RAW+'pre2015/asoul_twse_2007_2015H1.csv.gz',usecols=['date','code','close'],dtype={'code':str})
a=a[a.code.isin([x[0] for x in pp])]; a['date']=a['date'].astype(str)
bs=[]
for y in ('2016','2018','2021','2023','2025'):
    for f in glob.glob(RAW+f'tsd_extra/daily/{y}/*.parquet'):
        d=pd.read_parquet(f,columns=['date','code','close']); d=d[d.code.isin([x[0] for x in pp])]; d['date']=d['date'].astype(str); bs.append(d)
b=pd.concat(bs) if bs else pd.DataFrame(columns=['date','code','close'])
print('== B2 price: code date | panel close | raw close')
npm=0
for c,dt in pp:
    t=int(np.searchsorted(IDX.values,np.datetime64(dt))); assert str(IDX[t].date())==dt,(dt,IDX[t])
    pc=float(P.C[t,P.ci[c]]) if c!='0050' else float('nan')
    src=a if dt<'2015-01-01' else b
    x=src[(src.code==c)&(src.date.str[:10]==dt)]['close']; xc=float(x.iloc[0]) if len(x) else None
    if c=='0050': print(c,dt,'(0050 not in stock cols) raw',xc); continue
    ok=xc is not None and abs(pc-xc)<1e-6; npm+=0 if ok else 1
    print(c,dt,pc,xc,'OK' if ok else 'DIFF')
print('price mismatches',npm)
# ---- B3：每個 STD 訊號列的訊號日 > 營收月次月 10 日（含例外延後）
RT=T.surge_rt('B2'); av=RT['av']; bad=[]
from longtool import cslib
ext=cslib.deadline_exceptions()
for m,k in av.items():
    if k>=P.T or m<pd.Period('2008-01','M'): continue
    dl=(m+1).to_timestamp()+pd.Timedelta(days=9)
    if m in ext: dl=max(dl,ext[m])
    if not IDX[k]>dl: bad.append((str(m),str(IDX[k].date())))
print('B3 signal rows with signal date <= deadline:',len(bad),bad[:5],' exceptions:',{str(k):str(v.date()) for k,v in ext.items()})
# 15 日期限遮罩實際有作用的訊號列數（抽 STD B2）
nmask=0;nr=0
for m,k in av.items():
    if k>=P.T or m<pd.Period('2008-01','M') or m not in RT['S'].index: continue
    s=RT['S'].loc[m].to_numpy(); s2=cslib.ins15_mask_row(P,m,k,s); nr+=1; nmask+=int((np.isfinite(s)&~np.isfinite(s2)).sum())
print('ins15 mask: rows',nr,'cells hidden',nmask)
# ---- B4：280 條路徑單日淨值變動極端值
NP=pd.read_csv(H+'nav_paths_v3.csv.gz',index_col=0,parse_dates=True)
R=NP.pct_change().iloc[1:]
mx=R.max().max(); mn=R.min().min()
print('B4 daily nav return max',mx,'at',R.max().idxmax(),R.max(axis=1).idxmax().date(),' min',mn,'at',R.min(axis=1).idxmin().date())
e=pd.read_csv(H+'nav_main.csv.gz',index_col=0,parse_dates=True)['e0050'].pct_change()
big=R.max(axis=1); print('days any path >+9%:',[(str(d.date()),round(v*100,2),round(e.loc[d]*100,2)) for d,v in big[big>0.09].items()][:15])
sm=R.min(axis=1); print('days any path <-9%:',[(str(d.date()),round(v*100,2),round(e.loc[d]*100,2)) for d,v in sm[sm<-0.09].items()][:15])
del NP,R
