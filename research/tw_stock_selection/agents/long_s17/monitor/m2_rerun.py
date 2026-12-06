# MON-19：獨立重算 7 定義 × B2／MASK 分數（自寫：讀原始月營收、自寫 z 值、自寫 IFRS k_n），自寫 selector，用引擎 longtool 重跑 14 組合 × 20 條，對 nav_paths。
# 不 import 研究員程式（s17long.py、run_long_s17.py）。只 import 引擎 longtool（及其 cslib.ins15_mask_row、rev_avail_days）。python3 -I -B m2_rerun.py
import sys, json, time, gc, resource
import numpy as np, pandas as pd
AG='/home/user/-/research/tw_stock_selection/agents/'; H=AG+'long_s17/'
sys.path.insert(0, AG+'long_tool')
import longtool as T
from longtool import cslib
t0=time.time(); rss=lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024)
P,U=T.panel(); COLS=[str(c) for c in P.COLS]
REV='/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv'
r=pd.read_csv(REV,dtype={'code':str})
r['month']=pd.PeriodIndex(pd.to_datetime(r['month']),freq='M')
r['pri']=np.where(r['market']=='sii',0,1)
r=r.sort_values(['month','code','pri']).drop_duplicates(['month','code'])
R=r.pivot(index='month',columns='code',values='revenue_k_twd')
R=R.reindex(pd.period_range(R.index.min(),R.index.max(),freq='M')).reindex(columns=COLS)
R=R.where(R>0)
print('rev months',R.index.min(),R.index.max(),'cols with any',int(R.notna().any().sum()),flush=True)
M=R.index; BRK=pd.Period('2013-01','M')
WIN={'STD':24,'W12':12,'W36':36,'RATE':24,'SM3':24,'NOMU':24,'ROB':24}
DEFS=list(WIN)
def Dof(A,d):   # A ndarray months×N
    if d=='SM3':
        s3=np.full_like(A,np.nan); s3[2:]=A[2:]+A[1:-1]+A[:-2]
        o=np.full_like(A,np.nan); o[12:]=s3[12:]-s3[:-12]; return o
    o=np.full_like(A,np.nan)
    if d=='RATE':
        with np.errstate(divide='ignore',invalid='ignore'): o[12:]=A[12:]/A[:-12]-1
        o[~np.isfinite(o)]=np.nan; return o
    o[12:]=A[12:]-A[:-12]; return o
def cross(d):
    if d=='SM3': return np.array([(m>=BRK) and (m<=pd.Period('2014-02','M')) for m in M])
    return np.array([m.year==2013 for m in M])
def Zof(D,d):
    w=WIN[d]; Tn,N=D.shape; Z=np.full_like(D,np.nan)
    for i in range(w,Tn):
        V=D[i-w:i]; cur=D[i]; ok=np.isfinite(V).all(0)&np.isfinite(cur)
        if not ok.any(): continue
        v=V[:,ok]
        if d=='ROB':
            c=np.median(v,0); s=1.4826*np.median(np.abs(v-c),0)
        else:
            mu=v.mean(0); s=np.sqrt(((v-mu)**2).sum(0)/(w-1)); c=mu if d!='NOMU' else 0*mu
        sc=np.abs(v).mean(0); good=s>1e-9*(sc+1e-12)
        z=np.full(v.shape[1],np.nan); z[good]=(cur[ok][good]-c[good])/s[good]
        Z[i,ok]=z
    return Z
A0=R.to_numpy(float)
def jump(y,n):
    ia=[M.get_loc(pd.Period(f'{y}-{q:02d}','M')) for q in range(1,n+1)]
    ib=[M.get_loc(pd.Period(f'{y-1}-{13-q:02d}','M')) for q in range(1,n+1)]
    a=A0[ia]; b=A0[ib]
    sa=np.where(np.isfinite(a).all(0),np.nansum(a,0),np.nan); sb=np.where(np.isfinite(b).all(0),np.nansum(b,0),np.nan)
    with np.errstate(divide='ignore',invalid='ignore'): return np.log(sa/sb)
def kn(n):
    pri=np.vstack([jump(y,n) for y in (2008,2009,2010,2011,2012)])
    cnt=np.isfinite(pri).sum(0)
    with np.errstate(all='ignore'): med=np.nanmedian(pri,0)
    a=jump(2013,n)-med; a[cnt<3]=np.nan
    return np.exp(np.clip(a,0,None))
K={n:kn(n) for n in (1,2,3)}
pre=np.array([m<BRK for m in M])
Z={}
for rule in ('B2','MASK'):
    for d in DEFS:
        cr=cross(d); D=Dof(A0,d); D[cr]=np.nan; Zz=Zof(D,d)
        if rule=='B2':
            for n in (1,2,3):
                kv=K[n]; A=A0.copy(); A[pre]=A[pre]*np.where(np.isfinite(kv),kv,1.0)[None,:]
                Dn=Dof(A,d); Dn[np.ix_(cr,~np.isfinite(kv))]=np.nan
                Zn=Zof(Dn,d)
                rows=(np.array([m==pd.Period(f'2013-{n:02d}','M') for m in M]) if n<3 else np.array([m>=pd.Period('2013-03','M') for m in M]))
                Zz[rows]=Zn[rows]
        Zz[np.array([m<pd.Period('2008-01','M') for m in M])]=np.nan
        Z[(rule,d)]=Zz
print('scores built',f'{time.time()-t0:.0f}s',rss(),'MB',flush=True)
OUT={}
# 對引擎 STD 分數
for rule in ('B2','MASK'):
    RT=T.surge_rt(rule); S=RT['S']
    E=S.reindex(index=M).to_numpy(float) if not isinstance(S,dict) else None
    mine=Z[(rule,'STD')]
    both=np.isfinite(E)&np.isfinite(mine)
    OUT[f'STD_{rule}_vs_engine']=dict(nan_mismatch=int((np.isfinite(E)!=np.isfinite(mine)).sum()),max_rel=float(np.nanmax(np.abs(E[both]-mine[both])/np.maximum(1,np.abs(E[both])))))
    print('STD',rule,'vs engine surge_rt',OUT[f'STD_{rule}_vs_engine'],flush=True)
row={str(m):i for i,m in enumerate(M)}
first={}
for d in DEFS:
    nz=np.isfinite(Z[('B2',d)]).sum(1); fm=[str(M[i]) for i in range(len(M)) if nz[i]>0]
    first[d]=fm[0] if fm else None
print('first month with any score',first)
# selector（照 PREREG 第三節文字）
gate_log={}
def mk(rule,d,log=None,gate_masked=False):
    Zr=Z[(rule,d)]
    def sel(c):
        i=row.get(c.month); s=Zr[i] if i is not None else np.full(P.N,np.nan)
        k=c.k; k0=k-c.shift
        s_m=cslib.ins15_mask_row(P,pd.Period(c.month,'M'),k,s)
        if gate_masked:
            s0=cslib.ins15_mask_row(P,pd.Period(c.month,'M'),k0,s); nv=int((U[k0]&np.isfinite(s0)).sum())
        else:
            nv=int((U[k0]&np.isfinite(s)).sum())
        if log is not None: log.append((c.month,c.shift,nv,int((U[k0]&np.isfinite(cslib.ins15_mask_row(P,pd.Period(c.month,'M'),k0,s))).sum())))
        if nv<50: return dict(targets=[],keep=list(range(P.N)))
        ok=U[k]&np.isfinite(s_m)&P.F_MA60[k]
        o=np.flatnonzero(ok)[np.argsort(-s_m[ok],kind='stable')]
        pool=o[:10]; tg=pool[P.RET20[k,pool]>0.10][:10]
        return dict(targets=[int(j) for j in tg],keep=[int(j) for j in o[:20]])
    return sel
# gate 檢查（位移 0；未遮罩 vs 遮罩後的有值檔數）
for d in DEFS:
    lg=[]; T._signal(P,U,T.surge_rt('B2'),0,mk('B2',d,log=lg))
    gate_log[d]=dict(no_rebal=[x[0] for x in lg if x[2]<50], no_rebal_if_masked=[x[0] for x in lg if x[3]<50],
                     differ=[x for x in lg if (x[2]<50)!=(x[3]<50)])
    print('gate',d,'unmasked<50:',gate_log[d]['no_rebal'],'masked<50 differs:',gate_log[d]['differ'],flush=True)
OUT['gate']=gate_log
# 14 組合 × 20 條重跑
NP=pd.read_csv(H+'nav_paths_v3.csv.gz',index_col=0,parse_dates=True)
SEG={'train':('2008-01-01','2018-12-31'),'valid':('2019-01-01','2026-10-31'),'full':('2008-01-01','2026-10-31')}
def c245(nav,a,b):
    ix=nav.index; w=nav[(ix>=a)&(ix<=b)]; pre=nav[ix<a]; s=pd.concat([pre.iloc[-1:],w]) if len(pre) else w
    return ((s.iloc[-1]/s.iloc[0])**(245/(len(s)-1))-1)*100
res={}
for cell,kw in (('W10_70',{}),('WN_70',dict(sizing='WN'))):
    for d in DEFS:
        md=0.0; meds={x:[] for x in SEG}
        for s in range(4):
            for cap in (6e5,8e5,1e6,1.5e6,2e6):
                nav=T.run(shift=s,capital=cap,selector=mk('B2',d),**kw).nav
                ref=NP[f'{d}|{cell}|{int(cap/1e4)}萬|+{s}']
                md=max(md,float((nav.reindex(ref.index)/ref-1).abs().max()))
                for x,(a,b) in SEG.items(): meds[x].append(c245(nav,a,b))
                del nav; gc.collect()
        res[f'{d}|{cell}']=dict(max_rel_nav_diff=md,**{x:float(np.median(v)) for x,v in meds.items()})
        print('rerun',d,cell,res[f'{d}|{cell}'],f'{time.time()-t0:.0f}s',rss(),'MB',flush=True)
OUT['rerun']=res
# 遮罩後 gate 的影響（只對 gate 有差的定義，主路徑）
for d in DEFS:
    if gate_log[d]['differ']:
        for cell,kw in (('W10_70',{}),('WN_70',dict(sizing='WN'))):
            nav=T.run(selector=mk('B2',d,gate_masked=True),**kw).nav
            OUT.setdefault('gate_masked_main',{})[f'{d}|{cell}']={x:c245(nav,a,b) for x,(a,b) in SEG.items()}
            print('gate-masked main path',d,cell,OUT['gate_masked_main'][f'{d}|{cell}'],flush=True)
json.dump(OUT,open(H+'monitor/m2_out.json','w'),ensure_ascii=False,indent=1,default=str)
print('done',f'{time.time()-t0:.0f}s',rss(),'MB')
