# MON-01：base_daily_v3 欄位合理性（stockfrac、exec_day、sig_day、navO）。監控員自寫，不 import 研究程式。
import pandas as pd, numpy as np, json, os
R='/home/user/-/research/tw_stock_selection/'
A=R+'agents/'
HERE=os.path.dirname(os.path.abspath(__file__))
b=pd.read_csv(A+'long_base_v3/base_daily_v3.csv.gz',parse_dates=['date'])
b['exec_day']=b.exec_day.astype(str)=='True'; b['sig_day']=b.sig_day.astype(str)=='True'
t=pd.read_csv(A+'s75_continuous_2008_2026/v3_2026-11-25_limit7/trades_v3.csv.gz',dtype={'code':str},parse_dates=['sig_date','ent_date','exit_date'])
t=t[t.version=='V_BRIDGE']
out={}
sf=b.stockfrac.dropna()
out['stockfrac']=dict(min=float(sf.min()),max=float(sf.max()),n_lt0=int((sf<-1e-12).sum()),n_gt1=int((sf>1+1e-12).sum()),mean=float(sf.mean()),n_zero=int((sf==0).sum()))
D=b.date.tolist(); pos={d:i for i,d in enumerate(D)}
ex=set(b.date[b.exec_day]); sg=set(b.date[b.sig_day])
# exec 必為 sig 的次一交易日
nxt=[D[pos[d]+1] for d in sorted(sg) if pos[d]+1<len(D)]
out['exec_eq_next_of_sig']=bool(set(nxt)==ex)
ent=set(t.ent_date); exr=set(t[t.why=='rule'].exit_date); sgt=set(t.sig_date)
out['all_ent_dates_in_exec']=bool(ent<=ex); out['n_ent_dates']=len(ent)
out['rule_exit_dates_in_exec']=dict(n=len(exr),n_not_exec=len(exr-ex),not_exec=[str(x.date()) for x in sorted(exr-ex)][:10])
out['all_sig_dates_in_sig']=bool(sgt<=sg)
rng=np.random.default_rng(1206)
samp=sorted(rng.choice(sorted(ent),20,replace=False))
out['sample20']=[dict(ent=str(d.date()),exec_day=bool(d in ex),prev_is_sig=bool(D[pos[d]-1] in sg)) for d in samp]
# 持股與 stockfrac>0 一致：收盤持有＝ent_date ≤ d < exit_date（open_end 沒有出場日→持有到最後）
t['exit_fill']=t.exit_date.fillna(pd.Timestamp('2100-01-01'))
dd=b.date.values
held=np.zeros(len(b),int)
for _,x in t.iterrows():
    held[(dd>=np.datetime64(x.ent_date))&(dd<np.datetime64(x.exit_fill))]+=1
s=b.stockfrac.fillna(0).values
out['held_vs_stockfrac']=dict(days_held_but_sf0=int(((held>0)&(s<=0)).sum()),days_nohold_but_sfpos=int(((held==0)&(s>1e-12)).sum()))
json.dump(out,open(HERE+'/m_fields.json','w'),ensure_ascii=False,indent=1,default=str)
print(json.dumps(out,ensure_ascii=False,indent=1,default=str))
