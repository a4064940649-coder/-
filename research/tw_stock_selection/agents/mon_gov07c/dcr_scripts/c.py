import glob,json,pandas as pd,numpy as np,collections
N='raw/tsd_extra_new/7e6e6ed4/';four=r'^[1-9]\d{3}$'
dm={x['Code'].strip() for x in json.load(open('raw/official/twse_openapi_delist/20261223/suspendListing.json'))}
def ev(p):return pd.concat([pd.read_csv(f,dtype=str) for f in sorted(glob.glob(N+'events_raw/first/'+p+'/*.gz'))])
def run(e,E,R,lab):
    e=e[e.close>0].sort_values(['code','d']);cal=sorted(e.d.unique());ix={d:i for i,d in enumerate(cal)};e['i']=e.d.map(ix);e['pc']=e.groupby('code').close.shift(1);e['pi']=e.groupby('code').i.shift(1)
    c=e[(e.pi==e.i-1)].copy();c=c[((c.close-c.pc).abs()>1e-6)&((c.change-(c.close-c.pc)).abs()>.005)|c.change.isna()];c['E']=[k in E for k in zip(c.d,c.code)];c['R']=[k in R for k in zip(c.d,c.code)];c['y']=c.d.str[:4]
    for y,g in c.groupby('y'):
        g=g[~g.R|g.E];print(lab,y,len(g),int(g.E.sum()),f'{100*g.E.mean():.1f}%','下市',int(g.code.isin(dm).sum()),f'{100*g[g.code.isin(dm)].E.mean():.1f}%')
    m=c[~c.E&~c.R];print('漏集中日',m.d.value_counts().head(12).to_dict())
f=lambda t:set(zip(t.date.str[:10],t.stock_id))
e=pd.concat([pd.read_parquet(x,columns=['date','code','market','close','change']) for x in sorted(glob.glob(N+'daily_early/*/*.parquet'))],ignore_index=True);e=e[(e.market=='twse')&e.code.str.match(four)];e['d']=e.date.astype(str).str[:10];run(e,f(ev('early/exright')),f(ev('early/reduce')),'早期')
e=pd.concat([pd.read_parquet(x,columns=['date','code','market','close','change']) for x in sorted(glob.glob('raw/tsd_extra/daily/*/*.parquet'))],ignore_index=True);e=e[(e.market=='twse')&e.code.str.match(four)];e['d']=e.date.astype(str).str[:10];e=e[e.d<='2026-10-22'];W=pd.concat([pd.read_csv(x,dtype=str) for x in glob.glob('raw/twt49u/twse-exright/*/*.csv.gz')]);run(e,set(zip(W.date.str[:10],W.code)),f(ev('universe/reduce'))|f(ev('universe/parvalue')),'2015起 twt49u')
