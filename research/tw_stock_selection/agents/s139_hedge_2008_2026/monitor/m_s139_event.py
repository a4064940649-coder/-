# MON-01：D3 核對「拿掉 2008 事件後 P1 A 6.71%／−49.21%」與逐年報酬（用監控員自己的 A 日報酬，v2 與 v3）
import pandas as pd, numpy as np, json, os
HERE=os.path.dirname(os.path.abspath(__file__))
src=open(HERE+'/m_s139_recalc.py').read().split("out={}\nfor tag")[0]
g={'__file__':HERE+'/m_s139_recalc.py'}; exec(compile(src,'defs','exec'),g)
A=g['A']; out={}
for tag,p in (('v2',A+'s139_hedge_2008_2026/base_daily.csv.gz'),('v3',A+'long_base_v3/base_daily_v3.csv.gz')):
    b=g['load_base'](p); risk,_=g['risk_at'](b.index); held=g['fut_frame'](b.index)
    rA,_,_=g['run'](b,risk,held); rO=b.navC.pct_change().loc[rA.index]
    o={}
    for end in ('2009-06-10','2009-06-11'):
        r2=rA.copy(); m=(r2.index>=pd.Timestamp('2008-01-03'))&(r2.index<=pd.Timestamp(end)); r2[m]=rO[m]
        o['drop2008_to_'+end]=g['stats'](r2,'2008-01-03','2015-06-30')
    def yr(r):
        n=(1+r).cumprod(); y=n.groupby(n.index.year).last(); y0=pd.concat([pd.Series([1.0],index=[2007]),y]); return {int(k):round(v*100,2) for k,v in y0.pct_change().dropna().items()}
    o['yearly_A']=yr(rA); o['yearly_orig']=yr(rO)
    out[tag]=o
print(json.dumps(out,ensure_ascii=False,indent=1)); json.dump(out,open(HERE+'/m_s139_event.json','w'),ensure_ascii=False,indent=1)
