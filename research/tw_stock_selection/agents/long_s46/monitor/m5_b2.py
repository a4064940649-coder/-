# MON-18 B2：用原始日K（pre2015 asoul、tsd_extra/daily）重算 results.json 邊界個案的 RET_L（收盤比），對 17 位 RET
import json, glob, numpy as np, pandas as pd
R='/home/user/-/research/tw_stock_selection/raw/'
r=json.load(open('/home/user/-/research/tw_stock_selection/agents/long_s46/results.json'))
rows=[]
for k,v in r['boundary_ties'].items():
    L=int(k.split('_')[1][1:]); g=int(k.split('_')[0][1:])/100
    for s,l in v.items():
        for x in l: rows.append((x['sig_date'],x['code'],L,g,float(x['ret']),x['passed']))
rows=sorted(set(rows))
# 抽樣：每年取 1 筆不同代號，至少 14 筆
pick=[];seen=set()
for x in rows:
    y=x[0][:4]
    if y not in seen: pick.append(x); seen.add(y)
pick+= [x for x in rows if x[0]=='2021-07-14' and x[1]=='2383'][:1]
codes=sorted(set(x[1] for x in pick))
a=pd.read_csv(R+'pre2015/asoul_twse_2007_2015H1.csv.gz',usecols=['date','code','close'],dtype={'code':str})
cal_a=sorted(a['date'].unique()); a=a[a.code.isin(codes)]
b=[]
for f in sorted(glob.glob(R+'tsd_extra/daily/*/*.parquet')):
    d=pd.read_parquet(f,columns=['date','code','market','close']); d=d[d.market.astype(str).str.contains('上市|twse|TWSE',regex=True)|d.code.isin(['0050'])]
    b.append(d[['date','code','close']].assign(cal=1) if False else d[['date','code','close']])
b=pd.concat(b); b['date']=b['date'].astype(str)
cal_b=sorted(b['date'].unique()); b=b[b.code.isin(codes)]
px=pd.concat([a[a.date<'2015-01-01'],b[b.date>='2015-01-01']]).drop_duplicates(['date','code']).pivot(index='date',columns='code',values='close')
cal=sorted(set([d for d in cal_a if d<'2015-01-01'])|set([d for d in cal_b if d>='2015-01-01']))
px=px.reindex(cal)
print(f'{"sig_date":10} {"code":5} L  g     RET(results)          raw close ratio-1      diff')
for (dt,c,L,g,ret,ps) in pick:
    i=cal.index(dt); c0=px[c].iloc[i-L]; c1=px[c].iloc[i]
    rr=c1/c0-1
    print(dt,c,L,g,repr(ret),repr(float(rr)),f'{(rr-ret):.2e}', cal[i-L], c0, c1)
