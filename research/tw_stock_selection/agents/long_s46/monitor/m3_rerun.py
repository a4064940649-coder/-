# MON-18：用引擎 longtool 重跑（不 import 研究員程式）。自寫 RET_L、selector、分段統計。
# 階段 1：45 格 × 4 位移只產生訊號（T._signal），自算邊界個案、名單、與 float/平手不通過差異；抽樣月份自算 60 日線與 SURGE 排名、截斷未來價格重算名單。
# 階段 2：11 格（含訓練名次 22～29 與驗證中位數附近、未存 nav_paths 的格）× 20 條路徑重跑，對 results.json。
# 階段 3：「平手不通過」口徑 20 條路徑（只重跑名單有變的 格×位移），重算訓練／驗證 P3 與名次。
import sys, json, time, itertools, gc, resource
import numpy as np, pandas as pd
AG='/home/user/-/research/tw_stock_selection/agents/'
H=AG+'long_s46/'
sys.path.insert(0, AG+'long_tool')
import longtool as T
t0=time.time(); rss=lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024)
r=json.load(open(H+'results.json'))
P,U=T.panel(); RT=T.surge_rt('B2')
G=np.asarray(P.G,dtype=float)
def myshift_ret(L):
    o=np.full(G.shape,np.nan); o[L:]=G[L:]/G[:-L]-1; return o
RET={L:myshift_ret(L) for L in (10,20,40)}
print('my RET20 == P.RET20 (nan-equal)',bool(np.array_equal(RET[20],np.asarray(P.RET20),equal_nan=True)),'max|diff|',float(np.nanmax(np.abs(RET[20]-np.asarray(P.RET20)))),flush=True)
GATES=(0.0,0.05,0.10,0.15,0.20);LBS=(10,20,40);DEPTHS=(8,10,12)
cid=lambda g,L,d:f'g{int(round(g*100))}_L{L}_D{d}'
CELLS=list(itertools.product(GATES,LBS,DEPTHS)); ALL=[cid(*c) for c in CELLS]; CK='g10_L20_D10'
OUT={}
# ---------- 階段 1
SAMPLE_K=None
lists={}; ties={}; tieex_lists={}; mism_rank=[0,0]; trunc_chk=[0,0]
def mk(g,L,D,shift,rec,rec_ex,ck_rank=False):
    R=RET[L]
    def sel(c):
        k=c.k; pool=c.ranked_ma[:D]; x=R[k,pool]
        ok=x>g; okx=ok&~(np.abs(x-g)<1e-9)
        for i in np.flatnonzero(np.abs(x-g)<1e-9):
            ties.setdefault((cid(g,L,D),shift),[]).append((str(c.date.date()),str(P.COLS[pool[i]]),repr(float(x[i])),bool(x[i]>g)))
        out=[int(j) for j in pool[ok][:10]]
        rec.append((k,tuple(out))); rec_ex.append((k,tuple(int(j) for j in pool[okx][:10])))
        if ck_rank:
            # 自算：60 日線（只用 ≤k）、L_MA 排名（score 由高到低，stable）、截斷未來價格的 RET_L
            Gt=G[:k+1]
            ma=np.nanmean(Gt[k-59:k+1],axis=0) if True else None
            fma=Gt[k]>ma
            s=c.score; el=c.eligible&fma
            idx=np.flatnonzero(el); my=idx[np.argsort(-s[idx],kind='stable')]
            mism_rank[0]+=1; mism_rank[1]+=int(not np.array_equal(my[:20],c.ranked_ma[:20]))
            Rt=Gt[k]/Gt[k-L]-1
            mine=[int(j) for j in my[:D] if Rt[j]>g][:10]
            trunc_chk[0]+=1; trunc_chk[1]+=int(mine!=out)
        return out
    return sel
for (g,L,D) in CELLS:
    k=cid(g,L,D)
    for s in (0,1,2,3):
        rec=[];recx=[]
        T._signal(P,U,RT,s,mk(g,L,D,s,rec,recx,ck_rank=(s in (0,3) and k in ('g10_L20_D10','g0_L10_D8','g20_L40_D12','g5_L40_D10','g15_L10_D12'))))
        lists[(k,s)]=rec; tieex_lists[(k,s)]=recx
print('stage1 signals',f'{time.time()-t0:.0f}s',rss(),'MB',flush=True)
nt=sum(len(v) for v in ties.values()); npass=sum(sum(x[3] for x in v) for v in ties.values())
print('my ties',nt,'float pass',npass, 'researcher 1010/441')
rt=r['boundary_ties']; diff=0
for k in ALL:
    for s in range(4):
        a=sorted((x[0],x[1],x[2],x[3]) for x in ties.get((k,s),[])); b=sorted((x['sig_date'],x['code'],x['ret'],x['passed']) for x in rt[k][str(s)])
        diff+=int(a!=b)
print('tie lists differing (cell,shift) vs results',diff)
print('current cell ties',{s:ties.get((CK,s)) for s in range(4)})
print('rank check (own MA60 & sort) rows',mism_rank,'truncated-future list check rows',trunc_chk)
changed={(k,s) for (k,s) in lists if [x[1] for x in lists[(k,s)]]!=[x[1] for x in tieex_lists[(k,s)]]}
print('cell×shift whose list changes under 平手不通過:',len(changed), 'current:',sorted(s for (k,s) in changed if k==CK))
# 名單平均與 0 檔月數（位移 0）對 probe_log
pl={}
for k in ALL:
    n=[len(x[1]) for x in lists[(k,0)]]; pl[k]=(len(n),round(float(np.mean(n)),3),sum(1 for z in n if z==0))
print('list stats shift0 sample',{k:pl[k] for k in ('g10_L20_D10','g20_L10_D8','g0_L40_D12')})
# 名單（位移 0）對 results 主路徑 lists_shift0 平均
mx=0
for k in ALL:
    ls=r['cells'][k]['lists_shift0']; n=[len(x[1]) for x in lists[(k,0)]]
    dates=[str(P.IDX[x[0]].date()) for x in lists[(k,0)]]
    for per,(a,b) in {'A_0801_1506':('0000','2015-07-01'),'B_1507_1812':('2015-07-01','2019-01-01'),'valid':('2019-01-01','9999')}.items():
        m=[z for z,d in zip(n,dates) if a<=d<b]
        mx=max(mx,abs(np.mean(m)-ls[per]['list_mean']), abs(sum(1 for z in m if z==0)-ls[per]['zero_months']))
print('list mean/zero months vs results lists_shift0 max diff',mx,flush=True)
# ---------- 分段
SEGS={'train':('2008-01','2018-12'),'valid':('2019-01','2026-10'),'A_0801_1506':('2008-01','2015-06'),'B_1507_1812':('2015-07','2018-12'),'full':('2008-01','2026-10')}
def seg(nav,a,b):
    ix=nav.index; st=pd.Timestamp(a+'-01'); en=pd.Timestamp(b+'-01')+pd.offsets.MonthEnd(0)
    s=pd.concat([nav[ix<st].iloc[-1:],nav[(ix>=st)&(ix<=en)]]); n=len(s)-1
    return (s.iloc[-1]/s.iloc[0])**(245/n)-1, float((s/s.cummax()-1).min())
CAPS=(6e5,8e5,1e6,1.5e6,2e6)
def mysel(g,L,D,ex=False):
    R=RET[L]
    def sel(c):
        pool=c.ranked_ma[:D]; x=R[c.k,pool]; ok=x>g
        if ex: ok=ok&~(np.abs(x-g)<1e-9)
        return [int(j) for j in pool[ok][:10]]
    return sel
# ---------- 階段 2
RER=['g20_L40_D10','g20_L40_D8','g10_L20_D10','g0_L10_D10','g20_L20_D10','g20_L20_D8','g10_L10_D8','g10_L40_D10','g10_L10_D10','g0_L10_D8','g15_L10_D12']
nm=pd.read_csv(H+'nav_main.csv.gz',index_col=0,parse_dates=True,usecols=['date']+RER)
st2={}
for k in RER:
    g,L,D=CELLS[ALL.index(k)]; st2[k]={}; md=0
    for s in (0,1,2,3):
        for cap in CAPS:
            res=T.run(shift=s,capital=cap,selector=mysel(g,L,D)); nav=res.nav
            pk=f'{int(cap/1e4)}萬|+{s}'
            o={seg_:seg(nav,*v) for seg_,v in SEGS.items()}; st2[k][pk]=o
            ref=r['paths'][k][pk]
            md=max(md,max(abs(o[x][0]-ref[x]['CAGR'])*100 for x in SEGS),max(abs(o[x][1]-ref[x]['maxDD'])*100 for x in SEGS),abs(nav.iloc[-1]/ref['final']-1)*100)
            if pk=='100萬|+0':
                md=max(md,float((nav-nm[k]).abs().max()/nav.iloc[-1]*100))
            del res,nav
    gc.collect()
    meds={x:float(np.median([st2[k][p][x][0] for p in st2[k]]))*100 for x in ('train','valid','full')}
    refm={x:r['cells'][k]['path_median'][x]*100 for x in ('train','valid','full')}
    print('rerun',k,'20-path medians',{x:round(v,4) for x,v in meds.items()},'results',{x:round(v,4) for x,v in refm.items()},'max path diff pp',md,f'{time.time()-t0:.0f}s',rss(),'MB',flush=True)
del nm
# ---------- 階段 3：平手不通過 20 條
need=sorted(changed)
TX={k:{p:{x:r['paths'][k][p][x]['CAGR'] for x in ('train','valid','full')} for p in r['paths'][k]} for k in ALL}
n3=0
for (k,s) in need:
    g,L,D=CELLS[ALL.index(k)]
    for cap in CAPS:
        res=T.run(shift=s,capital=cap,selector=mysel(g,L,D,ex=True)); n3+=1
        pk=f'{int(cap/1e4)}萬|+{s}'
        TX[k][pk]={x:seg(res.nav,*SEGS[x])[0] for x in ('train','valid','full')}
        del res
    gc.collect()
print('stage3 runs',n3,f'{time.time()-t0:.0f}s',rss(),'MB',flush=True)
for x in ('train','valid','full'):
    m={k:float(np.median([TX[k][p][x] for p in TX[k]])) for k in ALL}; fm=float(np.median(list(m.values())))
    allp=[TX[k][p][x] for k in ALL for p in TX[k]]
    print('平手不通過 20條',x,'current',round(m[CK]*100,4),'rank',1+sum(v>m[CK] for v in m.values()),'fam med',round(fm*100,4),'P3',round((m[CK]-fm)*100,4),'900 med',round(float(np.median(allp))*100,4),'P10',round(float(np.percentile(allp,10))*100,4))
print('done',f'{time.time()-t0:.0f}s',rss(),'MB')
