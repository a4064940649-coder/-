import glob,pandas as pd,numpy as np,json,sys,pickle
SC=sys.argv[1]
KM,dm,*_=pickle.load(open(SC+'mon_union/d.pkl','rb'))
e=pd.concat([pd.read_parquet(f,columns=['date','code','market','open','close']) for f in glob.glob('raw/tsd_extra_new/7e6e6ed4/daily_early/*/*.parquet')]);e['code']=e.code.astype(str);e['d']=e.date.astype(str).str[:10];q=e[(e.market=='twse')&e.code.str.match(r'^[1-9]\d{3}$')&(e.d>='2005')&(e.close>0)].copy()
z=np.load(SC+'s154/cache_ext/panel_cs.npz');I={str(x)[:10]:i for i,x in enumerate(pd.DatetimeIndex(z['IDX']))};J={c:i for i,c in enumerate(z['COLS'].astype(str))};i=q.d.map(I);j=q.code.map(J);ok=(i.notna()&j.notna()).values
for k in('C','O'):
    a=np.full(len(q),np.nan);a[ok]=z[k][i[ok].astype(int),j[ok].astype(int)];q[k]=a
q['dl']=[c in dm and dm[c][0]>d for c,d in zip(q.code,q.d)]
for y,g in q.groupby(q.d.str[:4]):
    h=g.C>0;x=g[g.dl];print(y,len(g),f'{100*h.mean():.2f}',f'{100*(x.C>0).mean():.2f}',f'{100*(((g.C-g.close).abs()<1e-6)&((g.O-g.open).abs()<1e-6))[h].mean():.3f}')
