# MON-19：從 nav 檔獨立重算 LONG-S17 主要數字（不 import 研究員程式、不 import longlib）。python3 -I -B m1_nav.py
import json, math, sys
import numpy as np, pandas as pd
from statistics import NormalDist
H='/home/user/-/research/tw_stock_selection/agents/long_s17/'
r=json.load(open(H+'results.json'))
DEFS=['STD','W12','W36','RATE','SM3','NOMU','ROB']; CELLS=['W10_70','WN_70']
PK=[f'{c}萬|+{s}' for s in range(4) for c in (60,80,100,150,200)]
SEGS={'train':('2008-01','2018-12'),'valid':('2019-01','2026-10'),'A':('2008-01','2015-06'),'B':('2015-07','2018-12'),
      'full':('2008-01','2026-10'),'v1923':('2019-01','2023-12'),'v24':('2024-01','2026-10'),'t0918':('2009-01','2018-12'),
      'ifrs':('2013-01','2015-12'),'t1018':('2010-01','2018-12')}
BEARS={'2008':('2008-01-01','2008-12-31'),'2011':('2011-01-01','2011-12-31'),'2015':('2015-01-01','2015-12-31'),'2018':('2018-01-01','2018-12-31'),
       '2020H1':('2020-01-01','2020-06-30'),'2022':('2022-01-01','2022-12-31'),'2425':('2024-07-01','2025-04-30')}
def seg(nav,a,b):
    ix=nav.index; st=pd.Period(a,'M').to_timestamp(); en=pd.Period(b,'M').to_timestamp(how='end')
    w=nav[(ix>=st)&(ix<=en)]; pre=nav[ix<st]
    s=pd.concat([pre.iloc[-1:],w]) if len(pre) else w
    n=len(s)-1; g=s.iloc[-1]/s.iloc[0]
    yrs=(s.index[-1]-s.index[0]).days/365.25
    rr=s.pct_change().iloc[1:]
    return dict(c=(g**(245/n)-1)*100, cal=(g**(1/yrs)-1)*100, mdd=float((s/s.cummax()-1).min())*100, rr=rr)
def dsr(rr,N):
    sd=rr.std(ddof=1); sh=rr.mean()/sd*math.sqrt(245); sk=float(rr.skew()); ku=float(rr.kurt()+3); n=len(rr)
    nd=NormalDist(); sr=sh/math.sqrt(245); v=0.25/245; g=0.5772156649
    em=math.sqrt(v)*((1-g)*nd.inv_cdf(1-1/N)+g*nd.inv_cdf(1-1/(N*math.e)))
    den=math.sqrt(max(1e-12,1-sk*sr+(ku-1)/4*sr*sr))
    return sh, nd.cdf((sr-em)*math.sqrt(n-1)/den)
out={}
NP=pd.read_csv(H+'nav_paths_v3.csv.gz',index_col=0,parse_dates=True)
NM=pd.read_csv(H+'nav_main.csv.gz',index_col=0,parse_dates=True)
# 1. 每條路徑各段
S={}
for cell in CELLS:
    for d in DEFS:
        for p in PK:
            nav=NP[f'{d}|{cell}|{p}']
            S[(cell,d,p)]={k:{x:v for x,v in seg(nav,*ab).items() if x!='rr'} for k,ab in SEGS.items()}
            S[(cell,d,p)]['bears']={k:float((nav.loc[a:b]/nav.loc[a:b].cummax()-1).min())*100 for k,(a,b) in BEARS.items()}
            # 對 results paths
maxdiff=0.0
for cell in CELLS:
    for d in DEFS:
        for p in PK:
            ref=r['paths'][f'{d}|{cell}'][p]
            for k,rk in (('train','train'),('valid','valid'),('full','full'),('A','A_0801_1506'),('B','B_1507_1812'),('v1923','v_1901_2312'),('v24','v_2401_2610')):
                if rk in ref:
                    rv=ref[rk]; rc=rv['CAGR'] if isinstance(rv,dict) else rv
                    maxdiff=max(maxdiff,abs(S[(cell,d,p)][k]['c']-rc*100))
print('paths: max |my CAGR - results.paths| pp =',maxdiff)
# 2. 家族統計
fam={}
for cell in CELLS:
    fam[cell]={}
    for k in SEGS:
        for metric in ('c','cal'):
            med={d:float(np.median([S[(cell,d,p)][k][metric] for p in PK])) for d in DEFS}
            mdd={d:float(np.median([S[(cell,d,p)][k]['mdd'] for p in PK])) for d in DEFS}
            allp=[S[(cell,d,p)][k][metric] for d in DEFS for p in PK]
            rank=1+sum(med[d]>med['STD'] for d in DEFS if d!='STD')
            rdd=1+sum(mdd[d]>mdd['STD'] for d in DEFS if d!='STD')
            fm=float(np.median(list(med.values())))
            fam[cell][(k,metric)]=dict(STD=med['STD'],rank=rank,rank_dd=rdd,fam_med=fm,mn=min(med.values()),mx=max(med.values()),
                                      p140=float(np.median(allp)),p10=float(np.percentile(allp,10)),P3=med['STD']-fm,meds=med,order=sorted(DEFS,key=lambda d:-med[d]))
for cell in CELLS:
    print('=====',cell)
    for k in SEGS:
        for metric in ('c','cal') if k in ('valid','full') else ('c',):
            f=fam[cell][(k,metric)]
            print(f"{k:6s} {metric:3s} STD {f['STD']:7.2f} rank {f['rank']}/7 ddrank {f['rank_dd']} fam {f['fam_med']:6.2f} [{f['mn']:.2f},{f['mx']:.2f}] 140med {f['p140']:6.2f} P10 {f['p10']:6.2f} P3 {f['P3']:+.4f}  order {'>'.join(f['order'])}")
    print('per-def medians train/valid/A/B/full:')
    for d in DEFS:
        print(' ',d,' '.join(f"{fam[cell][(k,'c')]['meds'][d]:7.2f}" for k in ('train','valid','A','B','full')),
              ' fullMDDmed',f"{np.median([S[(cell,d,p)]['full']['mdd'] for p in PK]):.2f}")
# 對 results families
md=0
for cell in CELLS:
    for k,rk in (('train','train'),('valid','valid'),('full','full'),('A','A_0801_1506'),('B','B_1507_1812'),('v1923','v_1901_2312'),('v24','v_2401_2610')):
        rf=r['families'][cell][rk]
        for a,b in (('STD','STD_median'),('fam_med','family_median'),('P3','P3'),('p140','pooled140_median'),('p10','pooled140_p10')):
            if b in rf:
                md=max(md,abs(fam[cell][(k,'c')][a]-rf[b]*(100 if abs(rf[b])<5 else 1)))
print('families keys sample',list(r['families']['W10_70']['train'].keys())[:20])
# 3. 逐條配對 vs STD
vs={}
for cell in CELLS:
    for d in DEFS[1:]:
        o={}
        for k in ('train','valid','A','B','v1923','v24','full'):
            df=[S[(cell,d,p)][k]['c']-S[(cell,'STD',p)][k]['c'] for p in PK]
            o[k]=(sum(x>1e-9 for x in df),float(np.median(df)))
        dd=[S[(cell,d,p)]['full']['mdd']-S[(cell,'STD',p)]['full']['mdd'] for p in PK]
        o['mdd']=(sum(x>0 for x in dd),float(np.median(dd)))
        o['bears']={b:(sum(S[(cell,d,p)]['bears'][b]-S[(cell,'STD',p)]['bears'][b]>0 for p in PK),float(np.median([S[(cell,d,p)]['bears'][b]-S[(cell,'STD',p)]['bears'][b] for p in PK]))) for b in BEARS}
        lab=lambda n,m:'好' if n>=15 and m>=2 else ('差' if n<=5 and m<=-2 else '差不多')
        o['lab']=(lab(*o['train']),lab(*o['valid']))
        vs[(cell,d)]=o
        print(cell,d,'train',o['train'][0],f"{o['train'][1]:+.2f}",'valid',o['valid'][0],f"{o['valid'][1]:+.2f}",o['lab'],
              'sub A/B/1923/24',' '.join(f"{o[k][1]:+.2f}" for k in ('A','B','v1923','v24')),'MDD',o['mdd'][0],f"{o['mdd'][1]:+.2f}")
        print('     bears (n shallower, med):',{b:(v[0],round(v[1],2)) for b,v in o['bears'].items()})
# 4. 主路徑七段、主格分段、DSR
print('===== main path bears (nav_main)')
for c in NM.columns:
    nav=NM[c]
    print(f"{c:22s}",' '.join(f"{float((nav.loc[a:b]/nav.loc[a:b].cummax()-1).min())*100:7.2f}" for a,b in BEARS.values()))
print('family140 bears median W10/WN:',{b:(round(float(np.median([S[('W10_70',d,p)]['bears'][b] for d in DEFS for p in PK])),2),round(float(np.median([S[('WN_70',d,p)]['bears'][b] for d in DEFS for p in PK])),2)) for b in BEARS})
base=NM['base_v3_W10_70_nohook']
print('base == STD|W10_70 main:',float((base-NM['STD|W10_70']).abs().max()), ' WN base == STD|WN_70:',float((NM['base_v3_WN_70_nohook']-NM['STD|WN_70']).abs().max()))
for cname in ('STD|W10_70','STD|WN_70','e0050','NOMU|WN_70'):
    nav=NM[cname]
    for k in ('A','B','train','valid','full'):
        x=seg(nav,*SEGS[k])
        if cname=='e0050' and k!='full':
            print(cname,k,f"{x['c']:.2f} mdd {x['mdd']:.2f}"); continue
        sh,d55=dsr(x['rr'],4355); _,d56=dsr(x['rr'],4356); _,d57=dsr(x['rr'],4357)
        print(cname,k,f"cagr {x['c']:.3f} cal {x['cal']:.3f} mdd {x['mdd']:.3f} sharpe {sh:.3f} calmar {x['c']/abs(x['mdd']):.3f} DSR N4355 {d55:.4f} N4356 {d56:.4f} N4357 {d57:.4f}")
# 0050 八項基準
e=NM['e0050']; ix=e.index
print('0050 valid',seg(e,*SEGS['valid'])['c'],'full',seg(e,*SEGS['full'])['c'])
mid=ix[(len(ix)-1)//2]; print('mid date',mid.date(), 'eight_0050 results',r['eight_0050'])
json.dump({'fam':{c:{f'{k}|{m}':{kk:vv for kk,vv in v.items()} for (k,m),v in fam[c].items()} for c in CELLS},
           'vs':{f'{c}|{d}':v for (c,d),v in vs.items()}},open(H+'monitor/m1_out.json','w'),ensure_ascii=False,indent=1,default=str)
