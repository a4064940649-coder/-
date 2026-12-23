"""上市除權息涵蓋：由日 K 漲跌價差反推（只算筆數）。在 research/tw_stock_selection 下執行。"""
import glob,json,pandas as pd,numpy as np
N='raw/tsd_extra_new/7e6e6ed4/';F=r'^[1-9]\d{3}$'
pq=lambda p,c:pd.concat([pd.read_parquet(x,columns=c) for x in sorted(glob.glob(p))],ignore_index=True)
ev=lambda p:pd.concat([pd.read_csv(f,dtype=str) for f in sorted(glob.glob(N+'events_raw/first/'+p+'/*.gz'))])
key=lambda t:set(zip(t.date.str[:10],t.stock_id))
dm={x['Code'].strip() for x in json.load(open('raw/official/twse_openapi_delist/20261223/suspendListing.json'))}
off=pd.concat([ev('early/exright'),ev('universe/exright')]);off=off[off.stock_id.str.match(F)];E=key(off);R=key(ev('early/reduce'))|key(ev('universe/reduce'))|key(ev('universe/parvalue'))
byc={}
for d,c in E:byc.setdefault(c,[]).append(pd.Timestamp(d))
def prep(e):
    e=e[e.code.astype(str).str.match(F)&(e.close>0)].copy();e['d']=e.date.astype(str).str[:10];e=e.sort_values(['code','d']).drop_duplicates(['code','d']);cal={d:i for i,d in enumerate(sorted(e.d.unique()))}
    e['i']=e.d.map(cal);e['pc']=e.groupby('code').close.shift();e['pi']=e.groupby('code').i.shift();e['y']=e.d.str[:4];k=list(zip(e.d,e.code));e['E']=[x in E for x in k];e['R']=[x in R for x in k];e['dl']=e.code.isin(dm);e['na']=e.change.isna();e['mis']=((e.close-e.pc).abs()>1e-6)&((e.change-(e.close-e.pc)).abs()>.005);return e
def run(e,lab):
    e=prep(e);h=e[e.pi.notna()];tot=[]
    for y,g in h.groupby('y'):
        adj=g.pi==g.i-1;lit=g[(g.mis|g.na)&~(g.R&~g.E)];m=lit[lit.pi==lit.i-1];o=lit[lit.pi!=lit.i-1];n=sum(k[0][:4]==y for k in E);a=g[g.E]
        s=f'{lab} {y} 不限前日 {int(lit.E.sum())}/{len(lit)}={100*lit.E.mean():.1f}% | 前日有成交 {int(m.E.sum())}/{len(m)}={100*m.E.mean():.1f}% 下市 {int(m[m.dl].E.sum())}/{int(m.dl.sum())} | 前日無成交 {int(o.E.sum())}/{len(o)} | 事件{n}:前日有成交{int((a.pi==a.i-1).sum())} 無成交{int((a.pi!=a.i-1).sum())} 缺價或首日{n-len(a)} | change缺{int(m.na.sum())}'
        if 'xflag' in g:
            x=g[(g.xflag==1)&~(g.R&~g.E)];xa=x[x.pi==x.i-1];xb=x[x.pi!=x.i-1];s+=f' | X母體 前日有成交 {int(xa.E.sum())}/{len(xa)}={100*xa.E.mean():.1f}% 下市 {int(xa[xa.dl].E.sum())}/{int(xa.dl.sum())} 前日無成交 {int(xb.E.sum())}/{len(xb)}'
        print(s);q=m[~m.E];tot.append(q)
    q=pd.concat(tot);q['zero']=q.change==0;q['near']=[min([abs((pd.Timestamp(d)-t).days) for t in byc.get(c,[pd.Timestamp('1900-01-01')])])<=7 for d,c in zip(q.d,q.code)];q['gap']=np.where(q.zero,0,q.pc-(q.close-q.change))
    print(lab,'前日有成交的漏件',len(q),'價差=0',int(q.zero.sum()),'7天內官方表有同股事件',int(q.near.sum()),'隱含參考價低於前收',int((q.gap>0).sum()),'高於',int((q.gap<0).sum()));print(q.groupby('d').size().sort_values(ascending=False).head(12).to_dict());print(q[['d','code','pc','close','change','zero','near']].groupby('d').head(1).head(14).to_string())
e=pq(N+'daily_early/*/*.parquet',['date','code','market','close','change']);run(e[e.market=='twse'],'官方早期')
a=pd.read_csv('raw/pre2015/asoul_twse_2007_2015H1.csv.gz',dtype={'code':str});print(list(a.columns));a=a.rename(columns={'chg':'change'});run(a,'Asoul')
e=pq('raw/tsd_extra/daily/*/*.parquet',['date','code','market','close','change']);e=e[(e.market=='twse')&(e.date.astype(str).str[:10]<='2026-10-22')];run(e,'2015起')
