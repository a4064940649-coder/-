# MON-01：抽 10 天，用 s75 v3 trades 的持股股數＋原始價（2015 前 asoul、2015 起 tsd_extra/daily）重算
#  (a) 前一天收盤個股市值 Σ股數×收盤  vs  stockfrac[t−1]×navC[t−1]
#  (b) 當天開盤淨值 ≈ (navC[t−1]−個股市值)×e50O[t]/e50C[t−1] + Σ股數×開盤[t]（假設收盤現金已掃進 0050）  vs  navO[t]
# 只抽非換股日、持有期間無除權息（漲跌價差＝收−前收）的天。
import pandas as pd, numpy as np, json, os, glob
R='/home/user/-/research/tw_stock_selection/'
A=R+'agents/'
HERE=os.path.dirname(os.path.abspath(__file__))
b=pd.read_csv(A+'long_base_v3/base_daily_v3.csv.gz',parse_dates=['date']).set_index('date')
b['ex']=b.exec_day.astype(str)=='True'
t=pd.read_csv(A+'s75_continuous_2008_2026/v3_2026-11-25_limit7/trades_v3.csv.gz',dtype={'code':str},parse_dates=['ent_date','exit_date'])
t=t[t.version=='V_BRIDGE']
pre=pd.read_csv(R+'raw/pre2015/asoul_twse_2007_2015H1.csv.gz',dtype={'code':str},parse_dates=['date'],usecols=['date','code','open','close','change'])
def post(months):
    fs=[R+f'raw/tsd_extra/daily/{m[:4]}/{m}.parquet' for m in months]
    d=pd.concat([pd.read_parquet(f,columns=['date','code','open','close','change']) for f in fs]); d['date']=pd.to_datetime(d.date); return d
D=list(b.index)
rng=np.random.default_rng(20261206)
cand=[d for i,d in enumerate(D[1:],1) if not b.ex.iloc[i] and not b.ex.iloc[i-1] and b.stockfrac.iloc[i-1]>0.2]
pre_c=[d for d in cand if d<pd.Timestamp('2015-06-01')]; post_c=[d for d in cand if d>pd.Timestamp('2015-08-01')]
rows=[]
def check(d,px):
    i=D.index(d); p=D[i-1]
    h=t[(t.ent_date<=p)&(t.exit_date>d)]
    if len(h)==0: return None
    S=0.0; SO=0.0; flag=[]
    for _,x in h.iterrows():
        g=px[px.code==x.code].set_index('date').sort_index().loc[x.ent_date:d]
        if p not in g.index or d not in g.index: return None
        pc=g.close.shift(1); bad=((g.change-(g.close-pc)).abs()>0.006)&pc.notna()
        if bad.any(): return None
        S+=x.shares*g.close.loc[p]; SO+=x.shares*g.open.loc[d]
    sfS=b.stockfrac.loc[p]*b.navC.loc[p]
    navO_pred=(b.navC.loc[p]-S)*b.e50O.loc[d]/b.e50C.loc[p]+SO
    return dict(date=str(d.date()),n_hold=len(h),stock_val_mine=round(S,2),sf_x_navC=round(sfS,2),rel_a=round(S/sfS-1,6),
                navO_mine=round(navO_pred,2),navO_base=round(b.navO.loc[d],2),rel_b=round(navO_pred/b.navO.loc[d]-1,6))
for pool,src in ((pre_c,'pre'),(post_c,'post')):
    got=0
    for d in rng.permutation(pool):
        d=pd.Timestamp(d)
        if src=='pre': px=pre
        else:
            ms=sorted({(d-pd.Timedelta(days=k)).strftime('%Y-%m') for k in range(0,130,20)}|{d.strftime('%Y-%m')})
            ms=[m for m in ms if m>='2015-01']; px=post(ms)
        r=check(d,px)
        if r: rows.append(r); got+=1
        if got>=5: break
print(pd.DataFrame(rows).to_string())
json.dump(rows,open(HERE+'/m_navO.json','w'),ensure_ascii=False,indent=1)
