# MON-18：只用 results.json 的 paths（每格 20 條各段數字）重算家族統計；不 import 研究員程式
import json, sys, itertools
import numpy as np
H='/home/user/-/research/tw_stock_selection/agents/long_s46/'
r=json.load(open(H+'results.json'))
G=(0.0,0.05,0.10,0.15,0.20);LB=(10,20,40);D=(8,10,12)
cid=lambda g,L,d:f'g{int(round(g*100))}_L{L}_D{d}'
ALL=[cid(*c) for c in itertools.product(G,LB,D)]; CK='g10_L20_D10'
P=r['paths']; assert sorted(P)==sorted(ALL)
keys=sorted(P[CK]); assert len(keys)==20 and all(sorted(P[k])==keys for k in ALL)
def med(k,seg,f='CAGR'): return float(np.median([P[k][p][seg][f] for p in keys]))
out={}
for seg,f in [('train','CAGR'),('valid','CAGR'),('A_0801_1506','CAGR'),('B_1507_1812','CAGR'),('full','CAGR'),('valid','CAGR_cal'),('full','CAGR_cal')]:
    m={k:med(k,seg,f) for k in ALL}; dd={k:med(k,seg,'maxDD') for k in ALL}
    fm=float(np.median(list(m.values())))
    srt=sorted(m.values()); assert fm==srt[22]
    rank=1+sum(v>m[CK] for v in m.values()); rdd=1+sum(v>dd[CK] for v in dd.values())
    allp=np.array([P[k][p][seg][f] for k in ALL for p in keys])
    o=dict(cur=m[CK]*100,rank=rank,rank_dd=rdd,fam_med=fm*100,mn=min(m.values())*100,mx=max(m.values())*100,
           p900=float(np.median(allp))*100,p10=float(np.percentile(allp,10))*100,P3=(m[CK]-fm)*100,
           med_cell=[k for k in ALL if m[k]==fm][0], n_unique=len(set(m.values())))
    R=r['families'][seg+('_cal' if f=='CAGR_cal' else '')]['main45']
    o['diff_vs_results']=max(abs(o['cur']-R['current_median']*100),abs(o['fam_med']-R['family_median']*100),abs(o['p900']-R['all_paths_median']*100),
        abs(o['p10']-R['all_paths_p10']*100),abs(o['P3']-R['current_minus_median_pp']))
    o['rank_match']=(o['rank']==R['current_rank'] and o['rank_dd']==R['current_rank_dd'])
    out[seg+'|'+f]=o
    print(seg,f,{a:(round(b,4) if isinstance(b,float) else b) for a,b in o.items()})
    if seg=='train' and f=='CAGR':
        srt=sorted(ALL,key=lambda k:-m[k]); print(' train order:',[(i+1,k,round(m[k]*100,3)) for i,k in enumerate(srt)])
    if seg=='valid' and f=='CAGR':
        srt=sorted(ALL,key=lambda k:-m[k]); print(' valid order top/med:',[(i+1,k,round(m[k]*100,3)) for i,k in enumerate(srt)][:3],[(i+1,k,round(m[k]*100,3)) for i,k in enumerate(srt)][20:26])
# 子家族
SUB=dict(A15=[cid(g,L,10) for g in G for L in LB],B3=[cid(0.1,20,d) for d in D],gate5=[cid(g,20,10) for g in G],lb3=[cid(0.1,L,10) for L in LB])
for seg in ('train','valid'):
    for n,mem in SUB.items():
        m={k:med(k,seg) for k in mem}; fm=float(np.median(list(m.values())))
        print('sub',seg,n,'rank',1+sum(v>m[CK] for v in m.values()),'P3',round((m[CK]-fm)*100,3),'res',round(r['families'][seg][n]['current_minus_median_pp'],3),r['families'][seg][n]['current_rank'])
# 每格對現行
lab={}
for k in ALL:
    o={}
    for seg in ('train','valid'):
        d=np.array([P[k][p][seg]['CAGR']-P[CK][p][seg]['CAGR'] for p in keys])*100
        npos=int((d>1e-9).sum()); md=float(np.median(d))
        o[seg]=(npos,md,'好' if npos>=15 and md>=2 else ('差' if npos<=5 and md<=-2 else '差不多'))
    lab[k]=o
from collections import Counter
print('valid labels',Counter(lab[k]['valid'][2] for k in ALL if k!=CK),'train labels',Counter(lab[k]['train'][2] for k in ALL if k!=CK))
print('g15_L20_D12 valid',lab['g15_L20_D12']['valid'],'g15_L20_D10',lab['g15_L20_D10']['valid'],'g15_L40_D8 train',lab['g15_L40_D8']['train'])
# Spearman
import pandas as pd
o=json.load(open('/home/user/-/research/tw_stock_selection/agents/s46_momentum_gate_family/results.json'))
om=pd.Series({k:o['cells'][k]['path']['median'] for k in ALL})
lv=pd.Series({k:med(k,'valid','CAGR_cal') for k in ALL}); lv245=pd.Series({k:med(k,'valid') for k in ALL}); lt=pd.Series({k:med(k,'train') for k in ALL})
sp=lambda a,b: float(a.rank().corr(b.rank()))
print('spearman orig vs valid_cal',sp(om,lv),'vs valid245',sp(om,lv245),'vs train',sp(om,lt),'valid_cal vs train',sp(lv,lt))
print('results:',r['orig_s46']['spearman_orig_vs_long_valid_cal'],r['orig_s46']['spearman_orig_vs_long_train'])
# 拔掉一維：各回看期內排名
for L in LB:
    mem=[cid(g,L,d) for g in G for d in D]
    print('L',L,'spearman orig vs train within',round(sp(om[mem],lt[mem]),3),'orig vs valid within',round(sp(om[mem],lv[mem]),3),'mean train',round(lt[mem].mean()*100,3),'mean valid',round(lv245[mem].mean()*100,3))
# 鄰居
for seg in ('train','valid','full'):
    print('nb',seg,[round((med(CK,seg)-med(k,seg))*100,2) for k in [cid(.05,20,10),cid(.15,20,10),cid(.1,10,10),cid(.1,40,10),cid(.1,20,8),cid(.1,20,12)]])
# 期望值
print('expectation',r['expectation'])
