import glob,os,json,pickle,re,collections,pandas as pd,numpy as np
SC='/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/';N='raw/tsd_extra_new/7e6e6ed4/';four=r'^[1-9]\d{3}$'
KM,dm,NV,T,TP,TL,A,AL,F,names=pickle.load(open(SC+'mon_union/d.pkl','rb'))
rd=lambda p,c:pd.concat([pd.read_parquet(f,columns=c) for f in sorted(glob.glob(p))],ignore_index=True)
e=rd(N+'daily_early/*/*.parquet',['date','code','market','open','close']);e['code']=e.code.astype(str);e['d']=e.date.astype(str).str[:10];e5=e[(e.code=='0050')];e=e[e.code.str.match(four)]
# 1 營收：上市/上櫃，字面分母(四碼含KY/DR)
ext=pd.read_csv(SC+'s154/cache_ext/tw_revenue_ext.csv',dtype=str,usecols=['month','code','revenue_k_twd']);X=set(zip(ext.month.str[:7],ext.code))
ke=e.assign(m=e.d.str[:7]).drop_duplicates(['m','code'])[['m','code','market']];ke['market']=ke.market.map({'twse':'sii','tpex':'otc'})
K2=pd.concat([ke,KM.rename(columns={'month':'m'})[lambda x:x.m>='2015-01'][['m','code','market']]]);K2=K2.drop_duplicates(['m','code'])
K2['h']=[(m,c) in X for m,c in zip(K2.m,K2.code)];K2['dl']=[mk=='sii' and c in dm and dm[c][0]>m+'-31' for m,c,mk in zip(K2.m,K2.code,K2.market)];K2['y']=K2.m.str[:4]
print('營收(延伸檔/N0；分母含KY/DR)');
for y,g in K2.groupby('y'):
    a=g[g.market=='sii'];b=g[g.market=='otc'];d=g[g.dl];mm=a.groupby('m').h.mean();mo=b.groupby('m').h.mean() if len(b) else None
    print(y,'上市',int(a.h.sum()),len(a),f'{100*a.h.mean():.1f}','最低月',mm.idxmin(),f'{100*mm.min():.1f}','下市',int(d.h.sum()),len(d),f'{100*d.h.mean():.1f}','｜上櫃',(int(b.h.sum()),len(b),f'{100*b.h.mean():.1f}',mo.idxmin(),f'{100*mo.min():.1f}') if len(b) else '-')
# 2 日K 上市 面板 vs 官方早期
z=np.load(SC+'s154/cache_ext/panel_cs.npz');idx=pd.DatetimeIndex(z['IDX']);cols=z['COLS'].astype(str);C=z['C'];O=z['O'];MK=z['MK'];di={str(x)[:10]:i for i,x in enumerate(idx)};ci={c:j for j,c in enumerate(cols)}
q=e[(e.market=='twse')&(e.d>='2005')].copy();q['i']=q.d.map(di);q['j']=q.code.map(ci);ok=q.i.notna()&q.j.notna();pc=np.full(len(q),np.nan);po=pc.copy();i=q.i[ok].astype(int);j=q.j[ok].astype(int);pc[ok.values]=C[i,j];po[ok.values]=O[i,j];q['pc']=pc;q['po']=po;q['y']=q.d.str[:4];q['dl']=[c in dm and dm[c][0]>d for c,d in zip(q.code,q.d)]
print('日K上市：官方早期有成交→面板有')
for y,g in q[q.close>0].groupby('y'):
    h=g.pc>0;s=(g.pc-g.close).abs()<1e-6;so=(g.po-g.open).abs()<1e-6;d=g[g.dl];print(y,int(h.sum()),len(g),f'{100*h.mean():.2f}','開收皆同',f'{100*(s&so)[h].mean():.3f}','下市',int((d.pc>0).sum()),len(d),f'{100*(d.pc>0).mean():.2f}')
# 3 除權息
def ev(p):
    L=[pd.read_csv(f,dtype=str) for f in sorted(glob.glob(N+'events_raw/first/'+p+'/*.gz'))];return pd.concat([x for x in L if len(x)])
E=pd.concat([ev('early/exright'),ev('universe/exright')]);E=E[E.stock_id.str.match(four)];E['date']=E.date.str[:10]
W=pd.concat([pd.read_csv(f,dtype=str) for f in sorted(glob.glob('raw/twt49u/twse-exright/*/*.csv.gz'))]);W=W[W.code.str.match(four)];Ws=set(zip(W.date.str[:10],W.code));Es=set(zip(E.date,E.stock_id))
a=pd.read_csv('raw/pre2015/asoul_twse_2007_2015H1.csv.gz',dtype={'code':str});print('asoul欄',list(a.columns));xf=a[(a.xflag==1)|(a.xflag==True)] if 'xflag' in a else a.iloc[:0];Xs={(str(d)[:10],c) for d,c in zip(xf.date,xf.code) if re.match(four,c)}
for y in range(2003,2027):
    y=str(y);es={k for k in Es if k[0][:4]==y};ws={k for k in Ws if k[0][:4]==y};xs={k for k in Xs if k[0][:4]==y};u=es|xs
    print('除權息',y,'官方原檔',len(es),'現用twt49u',len(ws),'交集',len(es&ws),'｜Asoul除權息旗標',len(xs),'原檔含',len(xs&es),'原檔多',len(es-xs))
m=E.merge(W,left_on=['date','stock_id'],right_on=['date','code']);print('參考價同',float(((m.ref_price_x.astype(float)-m.ref_price_y.astype(float)).abs()<.0051).mean()),len(m),m.date.min())
# 4 0050
E0=pd.concat([ev('early/exright'),ev('universe/exright')]);E0=E0[E0.stock_id=='0050'];s=pd.read_csv('agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv');s=s.set_index('date').adj;c5=e5.set_index('d').close
for r in E0.itertuples():
    d=r.date[:10]
    if d<'2015' and d in c5.index:
        pv=c5.index[c5.index.get_loc(d)-1];imp=c5[pv]-c5[d]*s[pv]/s[d] if d in s.index and pv in s.index else None;print('0050',d,r.value,'含息檔隱含',None if imp is None else round(float(imp),3))
print('0050 2015+ 原檔事件',E0[E0.date>='2015'].date.tolist())
import gzip,hashlib;g=glob.glob('raw/ext_macro/cbc/10359*/A13Rate.csv.gz')[0];h=hashlib.sha256(gzip.open(g).read()).hexdigest();print('A13',h[:12]);print([ (f,hashlib.sha256((gzip.open(f) if f.endswith('gz') else open(f,'rb')).read()).hexdigest()[:12]) for f in glob.glob('raw/official/cbc_a13rate/20261223/*') if 'MANI' not in f])
