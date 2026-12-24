import glob,pandas as pd,numpy as np,json,re,sys,hashlib
SC=sys.argv[1];F=r'^[1-9]\d{3}$'
for nm in('s75/cache_cont','s154/cache_ext'):
    I=pd.DatetimeIndex(np.load(f'{SC}/{nm}/panel_cs.npz')['IDX']);f=lambda a,b:[str(x.date()) for x in I[(I>=a)&(I<=b)]];print(nm,{k:(v[0],v[-1],len(v)) for k,v in dict(P=f('2006-01-01','2007-12-31') or [''],D=f('2008-01-01','2018-12-31'),a=f('2008-01-01','2012-12-31'),b=f('2013-01-01','2018-12-31'),H=f('2018-12-28','2026-10-22')).items()},f('2018-12-20','2019-01-05'))
dm={x['Code'].strip():x['DelistingDate'] for x in json.load(open('raw/official/twse_openapi_delist/20261223/suspendListing.json'))}
dl={c:f"{int(re.sub('[^0-9]','',d)[:-4])+1911}-{re.sub('[^0-9]','',d)[-4:-2]}-{re.sub('[^0-9]','',d)[-2:]}" for c,d in dm.items()}
e=pd.concat([pd.read_parquet(f,columns=['date','code','market','close']) for y in(2004,2005,2006,2007) for f in glob.glob(f'raw/tsd_extra_new/7e6e6ed4/daily_early/{y}/*.parquet')]);e['code']=e.code.astype(str);e=e[(e.market=='twse')&e.code.str.match(F)];e['m']=e.date.astype(str).str[:7];K=e.drop_duplicates(['m','code'])[['m','code']]
x=pd.read_csv(SC+'/s154/cache_ext/tw_revenue_ext.csv',dtype=str,usecols=['month','code']);X=set(zip(x.month.str[:7],x.code));print('延伸檔sha',hashlib.sha256(open(SC+'/s154/cache_ext/tw_revenue_ext.csv','rb').read()).hexdigest(),x.month.min(),x.month.max())
fs=sorted(glob.glob('raw/tsd_extra/revenue_raw/first/early/revenue/*'));print(len(fs),fs[0],fs[-1]);d=pd.read_csv(fs[30],dtype=str);print(list(d.columns))
U=set()
for f in fs:
    m=re.search(r'(200[3-7])-?(\d\d)',f.split('/')[-1])
    if not m:continue
    t=pd.read_csv(f,dtype=str);cc=[c for c in t.columns if c in('code','stock_id','公司代號')][0];U|={(m[1]+'-'+m[2],c.strip()) for c in t[cc]}
for y in('2004','2005','2006','2007'):
    g=K[K.m.str[:4]==y];k=list(zip(g.m,g.code));D=[q for q in k if q[1] in dl and dl[q[1]]>q[0]+'-31'];r=lambda S,L:f'{100*np.mean([q in S for q in L]):.1f}%';print(y,'上市',r(X,k),'併上游MOPS',r(X|U,k),'下市 n',len(D),r(X,D),'併',r(X|U,D))
