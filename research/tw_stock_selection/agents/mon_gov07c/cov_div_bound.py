"""上市除權息涵蓋：保守下界、日期順延、減資候選（只算筆數）。"""
import re,sys,io,contextlib,pandas as pd,numpy as np,bisect
src=open(sys.argv[1]).read().split("\ne=pq(N+'daily_early")[0];exec(src)
def go(e,lab,ys):
    raw=e;e=prep(e);days=sorted(e.d.unique());D=set(days);nx=lambda d:days[bisect.bisect_left(days,d)] if d<=days[-1] else None
    sh={(nx(d),c) for d,c in E if d not in D and days[0]<=d<=days[-1]};E2=E|sh;h=e[e.pi.notna()].copy();h['E2']=[k in E2 for k in zip(h.d,h.code)];have=set(zip(e.d,e.code));res=[]
    for y,g in h[h.y.isin(ys)].groupby('y'):
        b=g[(g.mis|g.na)&~(g.R&~g.E)];m=b[b.pi==b.i-1];o=b[b.pi!=b.i-1];ey={c for d,c in E if d[:4]==y}
        dn=o[(o.close<o.pc)&(o.change==0)];lost={c for c in dn.code if c not in ey};al={c for c in o.code if c not in ey}
        n=int(m.E.sum());M=len(m);non=[k for k in E if k[0][:4]==y and k[0] not in D];np_=[k for k in E if k[0][:4]==y and k[0] in D and k not in have]
        print(lab,y,f'主要 {n}/{M}={100*n/M:.1f}% | 休市日順延後 {int(m.E2.sum())}/{M}={100*m.E2.mean():.1f}% | 前日無成交 {len(o)}日 {o.code.nunique()}家 | 該年無官方事件且曾下跌 {len(lost)}家 → 下界 {100*n/(M+len(lost)):.1f}% | 不論漲跌 {len(al)}家 → {100*n/(M+len(al)):.1f}% | 事件落休市日 {len(non)} 當日無成交 {len(np_)}')
        res.append(m[~m.E2])
        L=g[(g.i-g.pi>=5)&(g.change==0)&((g.close/g.pc-1).abs()>.105)];k=int(L.R.sum());print('   停牌≥5日且價格跳動>10.5%',len(L),'其中在減資/面額表',k,'；減資表該年四碼',sum(x[0][:4]==y and bool(re.match(F,x[1])) for x in R),'往上跳',int((L.close>L.pc).sum()))
    q=pd.concat(res);print(lab,'順延後仍漏',len(q));print(q[['d','code','pc','close','change']].to_string())
c=['date','code','market','close','change'];e=pq(N+'daily_early/*/*.parquet',c);go(e[e.market=='twse'],'早期',[str(y) for y in range(2004,2015)])
e=pq('raw/tsd_extra/daily/*/*.parquet',c);go(e[(e.market=='twse')&(e.date.astype(str).str[:10]<='2026-10-22')],'2015起',[str(y) for y in range(2015,2027)])
# 順延事件中日 K 漲跌價差記 0 的筆數（引擎不會還原的日子）
for lab,p,cut in(('早期',N+'daily_early/*/*.parquet','2014-12-31'),('2015起','raw/tsd_extra/daily/*/*.parquet','2026-10-22')):
    e=pq(p,c);e=prep(e[(e.market=='twse')&(e.date.astype(str).str[:10]<=cut)]);z=e[(e.pi==e.i-1)&e.mis&~e.E&~e.R&(e.change==0)];print(lab,'未還原',len(z),list(zip(z.d,z.code)))
