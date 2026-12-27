"""MON 第五輪：自寫元帳（張數不動／等比例動），與 build_basket_mix 隨機比對。純合成。"""
import sys, math, collections
sys.path.insert(0, '/home/user/-/research/tw_stock_selection/agents/n07b_bear_contra_cap')
import numpy as np, n07blib as L
FEE=0.001425*0.28
def tk(p): return .01 if p<10 else .05 if p<50 else .1 if p<100 else .5 if p<500 else 1. if p<1000 else 5.
def slip(v60,p,prev,xs):
    tier=.0015 if v60>=5e8 else .003 if v60>=1e8 else .005
    return max(tier,.003,tk(prev)/prev)+.5*tk(p)/p+xs
def mk(seed):
    r=np.random.default_rng(seed); T,N=70,14
    E=np.cumprod(np.r_[1,1+r.normal(0,.012,T-1)]); EO=np.r_[E[0],E[:-1]*(1+r.normal(0,.006,T-1))]
    base=r.uniform(8,140,N); ro=r.normal(0,.012,(T,N)); rc=np.clip(r.normal(0,.03,(T,N)),-.0999,.0999)
    C=np.empty((T,N)); O=np.empty((T,N)); C[0]=base; O[0]=base
    for t in range(1,T): C[t]=C[t-1]*(1+rc[t]); O[t]=C[t-1]*(1+ro[t])
    HAS=r.random((T,N))>.05; R=np.zeros((T,N)); AOR=np.ones((T,N)); last=np.full(N,T-1); last[r.integers(0,N)]=r.integers(20,55)
    HAS[0]=True
    for j in range(N): HAS[last[j]+1:,j]=False
    CC=np.where(HAS,C,np.nan); O=np.where(HAS,O,np.nan)
    lc=C[0].copy()
    for t in range(1,T):
        for j in range(N):
            if HAS[t,j]: R[t,j]=C[t,j]/lc[j]-1; AOR[t,j]=O[t,j]/lc[j]; lc[j]=C[t,j]
    lim=r.random((T,N)); LU=np.where(lim<.06,CC,CC*1.1); LD=np.where(lim>.94,CC,CC*.9); LD=np.where((lim>.97)&HAS,np.maximum(CC,O),LD)
    AMT=10**r.uniform(5.5,8.5,(T,N)); V60=10**r.uniform(7.4,9,(T,N))
    A=dict(E50=E,E50O=EO,E50C_raw=E*100,R=R,AOR=AOR,C=CC,O=O,LIMUP=LU,LIMDN=LD,HAS=HAS,V60=V60,AMT=AMT,last_listed=last,t0=1,IDX=[f'20{20+i//24}-{1+(i//2)%12:02d}-{1+i%2:02d}' for i in range(T)],etf_tick=lambda p:.05)
    b0=int(r.integers(3,8)); sched={b0:('build',0)}
    for t in sorted(r.choice(np.arange(b0+3,50),3,replace=False)): sched[int(t)]=('build',0)
    sched[int(r.integers(51,58))]=('exit',0)
    lists={e:(None if r.random()<.1 else r.permutation(N)) for e in sched if sched[e][0]=='build'}
    F=np.where(r.random(T)<.25,r.uniform(.45,1.6,T),1.); F[:2]=1
    ban={(int(r.integers(0,N)),A['IDX'][e][:7]) for e in lists}
    return A,sched,lists,F,ban,r.uniform(5e5,4e6)
def ledger(A,sched,lists,F,ban,cap,lots,cm,xs,ref):
    C,O,HAS=A['C'],A['O'],A['HAS']; T,N=C.shape
    a=float(cap); v={}; tgt={}; pend=set(); scale=1.; M=np.full(T,np.nan); M[1]=A['E50'][1]; pre={}; tr=[]; over=0.
    def lastc(t,j):
        while not np.isfinite(C[t,j]): t-=1
        return C[t,j]
    v6=lambda t,j:A['V60'][t-1,j]
    for t in range(2,T):
        prev=a+sum(v.values())
        ao=a*A['E50O'][t]/A['E50'][t-1]; vo={j:x*A['AOR'][t,j] for j,x in v.items()}
        po=ao+sum(vo.values()); cost=0.; used=collections.Counter(); usedn=collections.Counter()
        f=F[t]
        if f!=1:
            if lots:
                ao+=(f-1)*po
                if ao<0:
                    left={};mx={};n={j:0. for j in vo}
                    for j in vo:
                        ok=HAS[t,j] and O[t,j]>A['LIMDN'][t,j]+1e-9
                        left[j]=vo[j]/(O[t,j]*1000) if ok else 0; mx[j]=math.floor(.05*A['AMT'][t,j]/(O[t,j]*1000)) if ok else 0
                    def c1(j):
                        g=n[j]*O[t,j]*1000
                        return cm*(g*(slip(v6(t,j),O[t,j],lastc(t-1,j),xs)+.003)+max(20,FEE*g))
                    net=lambda:sum(n[j]*O[t,j]*1000-c1(j) for j in n if n[j]>0)
                    go=True
                    while go and net()<-ao:
                        go=False
                        for j in sorted(n)[::-1]:
                            if net()>=-ao: break
                            if left[j]>1e-9 and usedn[j]<mx[j]:
                                q=min(1.,left[j]); n[j]+=q; left[j]-=q; usedn[j]+=1; go=True
                    if net()<-ao-1e-6: return None
                    ao+=net()
                    for j in n:
                        if n[j]>0:
                            g=n[j]*O[t,j]*1000; vo[j]-=g; used[j]+=g; tr.append((t,j,'flow_sell',round(n[j],6)))
                            if j in tgt: tgt[j]=min(tgt[j],math.floor(vo[j]/(O[t,j]*1000)+1e-6))
            else:
                cost+=cm*sum(max(0,20-FEE*abs(f-1)*x) for x in vo.values()); ao*=f; vo={j:x*f for j,x in vo.items()}; scale/=f
        a=ao*A['E50'][t]/A['E50O'][t]; v={j:x*(1+A['R'][t,j])/A['AOR'][t,j] for j,x in vo.items()}
        for j in [j for j in v if v[j]*scale<.5]: a+=v.pop(j); tgt.pop(j,None); pend.discard(j)
        P=a+sum(v.values()); a0=a
        act=sched.get(t)
        for j in [j for j in v if t>A['last_listed'][j]]:
            x=v.pop(j)*scale; tgt.pop(j,None); p=lastc(t-1,j)
            c=min(cm*(x*(slip(v6(t,j),p,p,xs)+.003)+max(20,FEE*x)),x); a+=(x-c)/scale; tr.append((t,j,'delist',0))
        if act: scale=1.; pre[t]=P
        px=lambda j:lastc(t,j) if np.isfinite(C[t,j]) else (C[t-1,j] if np.isfinite(C[t-1,j]) else 0)
        capn=lambda j:max(0,math.floor(.05*A['AMT'][t,j]/(C[t,j]*1000)+1e-12)-usedn[j])
        build=bool(act and act[0]=='build')
        if act and not build: tgt={}
        if build:
            cand=lists[t]
            if cand is None: tgt={}
            else:
                nm=[int(j) for j in cand if (int(j),A['IDX'][t][:7]) not in ban][:5]
                want={j:(math.floor(.1*ref[t]/(px(j)*1000)+1e-12) if px(j)>0 else 0) for j in nm}
                stuck={}
                for j,x in v.items():
                    if not HAS[t,j]: stuck[j]=x; continue
                    u=C[t,j]*1000; q=x/u; h=math.floor(q+.5)
                    if C[t,j]<=A['LIMDN'][t,j]+1e-9: stuck[j]=max(x,h*u) if j in want else x; continue
                    if j in want: q=max(q,h)
                    k=capn(j); stuck[j]=0 if k>=math.ceil(q-1e-9) else (q-k)*u
                oth=sum(x for j,x in stuck.items() if j not in want); lim=.5*P
                tot=lambda:oth+sum(max(want[j]*px(j)*1000,stuck.get(j,0)) for j in want)
                while tot()>lim+1e-6:
                    ch=False
                    for j in sorted(want)[::-1]:
                        if tot()>lim+1e-6 and want[j]>0 and want[j]*px(j)*1000>stuck.get(j,0)+1e-6: want[j]-=1; ch=True
                    if not ch: break
                tgt=want
        for j in sorted(set(v)|set(tgt)):
            if not act and not((j in v and tgt.get(j,0)==0) or j in pend): continue
            if not HAS[t,j]:
                if build and j in v: pend.add(j)
                continue
            u=C[t,j]*1000; s=slip(v6(t,j),C[t,j],lastc(t-1,j),xs); up=C[t,j]>=A['LIMUP'][t,j]-1e-9; dn=C[t,j]<=A['LIMDN'][t,j]+1e-9; g=tgt.get(j,0); w=v.get(j,0)*scale; k=capn(j)
            def mv(d,c):
                global_[0]-=d/scale; v[j]=v.get(j,0)+d/scale; global_[1]+=c*cm/scale
            global_=[a,cost]
            if build and g>0 and w>0:
                h=math.floor(w/u+.5); r=w-h*u
                if abs(r)>=.01 and not(r>0 and dn) and not(r<0 and up): mv(-r,abs(r)*(s+FEE+(.003 if r>0 else 0))); w=h*u
            hq=math.floor(w/u+.5) if build and g>0 else w/u
            dl=0.
            if build and g>hq:
                n=0 if up else min(g-hq,k); tgt[j]=hq+n
                if n>0: mv(n*u,n*u*s+max(20,FEE*n*u)); tr.append((t,j,'buy',n)); dl=n*u
            elif g<hq-1e-9:
                if dn or k<1: pend.add(j)
                else:
                    q=w/u; need=math.floor(q-g+1e-9) if g>0 else math.ceil(q-1e-9); n=min(need,k)
                    if n>0:
                        if g==0 and n>=need:
                            wh=math.floor(q+1e-9); amt=wh*u; ra=max(0,q-wh)*u
                            c=(amt*(s+.003)+max(20,FEE*amt)) if wh>0 else 0
                            if ra>=.01: c+=ra*(s+.003)+(FEE*ra if wh>0 else max(20,FEE*ra))
                            mv(-w,c); dl=w
                            if wh: tr.append((t,j,'sell',wh))
                        else: mv(-n*u,n*u*(s+.003)+max(20,FEE*n*u)); tr.append((t,j,'sell',n)); dl=n*u
                    if need>k: pend.add(j)
                    else: pend.discard(j)
            if used[j]>0 and dl>0: over=max(over,(used[j]+dl)/(.05*A['AMT'][t,j])-1)
            a,cost=global_
            if v.get(j,0)*scale<.5:
                if j in v: a+=v.pop(j)
                if g==0: tgt.pop(j,None)
                pend.discard(j)
        d=(a-a0)*scale
        if abs(d)>.01: cost+=cm*(abs(d)*(.001+(.001 if d<0 else 0))+max(20,FEE*abs(d)))/scale
        a-=cost; M[t]=M[t-1]*(a+sum(v.values()))/prev/f
    return M,pre,tr,over
if __name__=='__main__':
    n=int(sys.argv[1]); st=collections.Counter(); worst={}; ov=0
    for sd in range(n):
        A,sched,lists,F,ban,cap=mk(sd); r=np.random.default_rng(10**6+sd); cm=float(r.choice([1,2])); xs=float(r.choice([0,.002]))
        for lots in (True,False):
            ref={e:cap*float(r.uniform(.7,1.3)) for e in sched}
            o=ledger(A,sched,lists,F,ban,cap,lots,cm,xs,ref)
            if o is None: st['short']+=1; continue
            M,pre,tr,over=o; ov=max(ov,over); st['over']+=over>1e-9
            m=L.build_basket_mix(A,sched,lambda e:lists.get(e),ref,pre,cm=cm,xslip=xs,ban=ban,units=np.cumprod(F)*cap/A['E50'][1],lots=lots,ev=(F!=1))
            if m['short_fail']: st['prog_short']+=1; continue
            d=np.nanmax(np.abs(m['E50'][1:]/M[1:]-1)); st[f'cmp{lots}']+=1
            t2=[(x['t'],x['j'],x['side'],round(x['lots'],6) if x['side']!='delist' else 0) for x in m['trades'] if x['side'] in('buy','sell','flow_sell','delist')]
            same=sorted(t2)==sorted(tr); st['ntr']+=len(tr)
            for x in tr: st[x[2]]+=1
            worst['max']=max(worst.get('max',0),d if same else 9)
            if d>1e-9 or not same: st[f'bad{lots}']+=1; worst.setdefault((sd,lots),(d,same))
    print(dict(st)); print('worst',list(worst.items())[:12]); print('max overshoot of 5%',ov)
