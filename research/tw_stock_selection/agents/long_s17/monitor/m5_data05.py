# MON-19：DATA-05 影響評估——去掉受影響的 2008～2009（訓練段改 2010-01～2018-12、2010-03～2018-12），重算 P3、名次、各定義對 STD 標籤。python3 -I -B m5_data05.py
import numpy as np, pandas as pd
H='/home/user/-/research/tw_stock_selection/agents/long_s17/'
NP=pd.read_csv(H+'nav_paths_v3.csv.gz',index_col=0,parse_dates=True)
DEFS=['STD','W12','W36','RATE','SM3','NOMU','ROB']; PK=[f'{c}萬|+{s}' for s in range(4) for c in (60,80,100,150,200)]
def c245(nav,a,b):
    ix=nav.index; w=nav[(ix>=a)&(ix<=b)]; pre=nav[ix<a]; s=pd.concat([pre.iloc[-1:],w]); return ((s.iloc[-1]/s.iloc[0])**(245/(len(s)-1))-1)*100
lab=lambda n,m:'好' if n>=15 and m>=2 else ('差' if n<=5 and m<=-2 else '差不多')
for a in ('2010-01-01','2010-03-01'):
    for cell in ('W10_70','WN_70'):
        v={d:[c245(NP[f'{d}|{cell}|{p}'],a,'2018-12-31') for p in PK] for d in DEFS}
        med={d:float(np.median(x)) for d,x in v.items()}; fm=float(np.median(list(med.values())))
        rk=1+sum(med[d]>med['STD'] for d in DEFS[1:])
        labs={d:(sum((np.array(v[d])-np.array(v['STD']))>1e-9),round(float(np.median(np.array(v[d])-np.array(v['STD']))),2)) for d in DEFS[1:]}
        print(a,cell,'STD',round(med['STD'],2),'rank',rk,'fam',round(fm,2),'P3',round(med['STD']-fm,2),{d:(x[0],x[1],lab(*x)) for d,x in labs.items()})
