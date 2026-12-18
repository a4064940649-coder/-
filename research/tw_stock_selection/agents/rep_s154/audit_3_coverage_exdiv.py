import sys, json; sys.path.insert(0,'/home/user/-/research/tw_stock_selection/agents/rep_s154')
import numpy as np, pandas as pd, replib as L
raw=L.assemble('2005-01-03'); P=L.derive(raw,'2006-01-02'); I=P.IDX
Z,M=L.surge(P,'B2','2006-01',True); SG=L.signals(P,Z)
av=L.avail_rows(P,list(Z.index))
last=np.where(P.MK.any(0), P.T-1-np.argmax(P.MK[::-1]>0,axis=0), -1)
gone=last<P.T-1     # 2026-10-22 前已不在面板（下市／轉出）
print('== cross-section per signal month')
rows=[]
for m in Z.index:
    if not (pd.Period('2006-01','M')<=m<=pd.Period('2009-12','M')): continue
    k=av[m]; u=P.U[k]; s=Z.loc[m].to_numpy(); rv=M.loc[m].to_numpy()
    allt=(P.MK[k]==1)&P.has[k]
    rows.append(dict(m=str(m),sig=str(I[k].date()),traded_twse=int(allt.sum()),traded_gone=int((allt&gone).sum()),rev_of_traded=round(float(np.isfinite(rv)[allt].mean()),3),rev_of_gone=round(float(np.isfinite(rv)[allt&gone].mean()),3),
        U=int(u.sum()),U_gone=int((u&gone).sum()),U_rev=int((u&np.isfinite(rv)).sum()),U_Z=int((u&np.isfinite(s)).sum()),U_Z_gone=int((u&gone&np.isfinite(s)).sum()),L_MA=SG[k]['n_ma'] if k in SG else None,nbuy=len(SG[k]['buy']) if k in SG else None))
d=pd.DataFrame(rows); print(d.iloc[::3].to_string())
print(d.assign(y=d.m.str[:4]).groupby('y')[['traded_twse','traded_gone','rev_of_traded','rev_of_gone','U','U_gone','U_Z','U_Z_gone','L_MA','nbuy']].mean().round(2).to_string())
# revenue codes (sii) without price in panel
r=L.revenue_long(True); r['p']=r['month'].dt.to_period('M')
for ym in ('2004-06','2006-06','2007-06'):
    x=r[(r['p']==pd.Period(ym,'M'))&(r['market']=='sii')]; codes=set(x['code'])
    k=int(I.searchsorted(pd.Timestamp(ym+'-15'))); tr=set(P.COLS[(P.MK[max(k-20,0):k+20]==1).any(0)]) if ym>='2005' else None
    if tr is not None:
        c4={c for c in codes if c[0]!='0' and len(c)==4}
        print(ym,'rev sii codes',len(codes),'4-digit',len(c4),'in panel traded ±20d',len(c4&tr),'rev but no price',sorted(c4-tr)[:30],'price but no rev',sorted(tr-codes)[:30])
# ---- trades in ext
nav,tr,st=L.simulate(P,SG)
A,B=pd.Timestamp('2006-01-02'),pd.Timestamp('2007-12-31')
x=tr[(tr.ent_date<=B)].copy()
dpf=pd.read_parquet(L.RS/'data_panel/panel/flag.parquet')
asl=pd.read_csv(L.RS/'raw/pre2015/asoul_twse_2007_2015H1.csv.gz',dtype={'code':str},parse_dates=['date'],usecols=['date','code','xflag','close'])
xf=asl[asl.xflag==1].set_index(['date','code'])['close']
prevC=np.vstack([np.full((1,P.N),np.nan),P.CF[:-1]])
ex=[];big=[]
for j,e,z,c in zip(x.j,x.ent_t,x.exit_t,x.code):
    for t in range(e,z+1):
        d=I[t]
        isx=(d in dpf.index and c in dpf.columns and dpf.at[d,c]==1) if d<pd.Timestamp('2007-01-02') else ((d,c) in xf.index)
        if isx: ex.append((str(d.date()),c,round(P.C[t,j]/prevC[t,j]-1,4),round(P.R[t,j],4), t==e, t==z))
        if abs(P.R[t,j])>0.0705 or abs(P.C[t,j]/prevC[t,j]-1)>0.0705: big.append((str(d.date()),c,round(P.R[t,j],4),round(P.C[t,j]/prevC[t,j]-1,4)))
print('ext trades',len(x),'ex-right/div position-days',len(ex),'mean raw close/prevclose-1 on those days',np.mean([a[2] for a in ex]) if ex else None,'on entry day',sum(a[4] for a in ex),'on exit day',sum(a[5] for a in ex))
print(ex[:60]); print('big moves in held days',big)
print('trade pnl sum closed ext', x[x.why!='open_end'].pnl.sum(), 'nav 2007-12-31',nav.loc['2007-12-31'], 'gone codes among ext trades', sorted(set(x.code[[gone[j] for j in x.j]])))
print('entry open vs limup: buys at open>=+6.5% vs ref', int(sum(P.O[e,j]/P.REF[e,j]-1>=0.065 for j,e in zip(x.j,x.ent_t))), st['cnt'])
ext_cnt=dict(); 
# counts within ext: skipped limit-up etc -> rerun with truncated?  list signal names not bought
nb=0; names=0
for k,v in SG.items():
    if I[k]<=B:
        names+=len(v['buy']); nb+=sum(1 for j in v['buy'] if ((tr.j==j)&(tr.sig_t==k)).any())
print('names listed',names,'bought',nb)
# ---- data_panel vs pre2015 for 2007
a=pd.read_csv(L.RS/'raw/pre2015/asoul_twse_2007_2015H1.csv.gz',dtype={'code':str},parse_dates=['date']); a=a[a.date<'2008-01-01']
for col,f in (('close','close_raw'),('open','open'),('amount','value'),('high','high')):
    dp=pd.read_parquet(L.RS/f'data_panel/panel/{f}.parquet').loc['2007-01-02':'2007-12-31']
    w=a.pivot(index='date',columns='code',values=col); cc=[c for c in w.columns if c in dp.columns]; w=w[cc]; q=dp[cc].reindex(w.index)
    both=w.notna()&q.notna(); print(col,'codes',len(cc),'both',int(both.sum().sum()),'equal',int(((w-q).abs()<1e-6)[both].sum().sum()),'only_long',int((w.notna()&q.isna()).sum().sum()),'only_dp',int((w.isna()&q.notna()).sum().sum()))
# ret-consistency 2007: chg from dp.ret vs asoul change
dpr=pd.read_parquet(L.RS/'data_panel/panel/ret.parquet').loc['2007-01-02':'2007-12-31']; dpc=pd.read_parquet(L.RS/'data_panel/panel/close_raw.parquet').loc['2007-01-02':'2007-12-31']
w=a.assign(change=a['change'].fillna(0)).pivot(index='date',columns='code',values='change'); cc=[c for c in w.columns if c in dpr.columns]
chg=(dpc[cc]-dpc[cc]/(1+dpr[cc])).round(4).reindex(w.index); both=w[cc].notna()&chg.notna()
print('CHG 2007: both',int(both.sum().sum()),'equal(<0.006)',int(((w[cc]-chg).abs()<0.006)[both].sum().sum()))
# ---- fresh-start sensitivity: account opens 2006-10-20
P.t0=int(I.searchsorted(pd.Timestamp('2006-10-20'))); n2,t2,s2=L.simulate(P,SG)
b=pd.Series(P.E50,index=I).reindex(n2.index)
print('fresh start 2006-10-20: cagr',L.cagr(n2),L.drawdown(n2),'final',n2.iloc[-1],'years win',sum(y['win'] for y in L.yearly(n2,b)))
