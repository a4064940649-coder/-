import glob,json,pandas as pd,numpy as np,pickle
N='raw/tsd_extra_new/7e6e6ed4/';four=r'^[1-9]\d{3}$'
e=pd.concat([pd.read_parquet(f,columns=['date','code','name','market','close','change','limit']) for f in sorted(glob.glob(N+'daily_early/*/*.parquet'))],ignore_index=True);e=e[(e.market=='twse')&e.code.str.match(four)];e['d']=e.date.astype(str).str[:10];e=e[e.close>0].sort_values(['code','d'])
cal=sorted(e.d.unique());ix={d:i for i,d in enumerate(cal)};e['i']=e.d.map(ix);e['pc']=e.groupby('code').close.shift(1);e['pi']=e.groupby('code').i.shift(1)
ev=pd.concat([pd.read_csv(f,dtype=str) for f in sorted(glob.glob(N+'events_raw/first/early/exright/*.gz'))]);ev=ev[ev.stock_id.str.match(four)];ev['d']=ev.date.str[:10];E=set(zip(ev.d,ev.stock_id));V=dict(zip(zip(ev.d,ev.stock_id),zip(ev.pre_close.astype(float),ev.ref_price.astype(float))))
rd=pd.concat([pd.read_csv(f,dtype=str) for f in sorted(glob.glob(N+'events_raw/first/early/reduce/*.gz'))]);RD=set(zip(rd.date.str[:10],rd.stock_id))
dm={x['Code'].strip():x['DelistingDate'] for x in json.load(open('raw/official/twse_openapi_delist/20261223/suspendListing.json'))}
c=e[(e.pi==e.i-1)].copy();c['x']=(c.close-c.pc).abs()>1e-6;c['bad']=c.x&((c.change-(c.close-c.pc)).abs()>.005);c['nochg']=c.x&(c.change.isna()|(c.change==0))
c['inE']=[k in E for k in zip(c.d,c.code)];c['inR']=[k in RD for k in zip(c.d,c.code)];c['y']=c.d.str[:4];c['dl']=c.code.isin(dm)
for y,g in c.groupby('y'):
    b=g[g.bad];n=len([k for k in E if k[0][:4]==y]);print(y,'漲跌價差與前收對不上',len(b),'在官方除權息表',int(b.inE.sum()),f'{100*b.inE.mean():.1f}%','減資',int((b.inR&~b.inE).sum()),'其中後來下市',int(b.dl.sum()),f'{100*b[b.dl].inE.mean():.1f}%','｜官方表',n,'表中事件前收=日K前收',round(np.mean([abs(V[k][0]-p)<.0051 for k,p in zip(zip(g.d,g.code),g.pc) if k in V]),4))
b=c[c.bad&~c.inE&~c.inR];print(b[['d','code','name','pc','close','change']].sample(min(12,len(b)),random_state=1).to_string())
