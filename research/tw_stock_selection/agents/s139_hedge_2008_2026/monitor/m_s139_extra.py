# MON-01：S139 其他檢查（不 import 研究程式）。輸出只含比值／日期／旗標，不含期貨原始價格。
import pandas as pd, numpy as np, json, os, hashlib
R='/home/user/-/research/tw_stock_selection/'
A=R+'agents/'
HERE=os.path.dirname(os.path.abspath(__file__))
out={}
sha=lambda p: hashlib.sha256(open(p,'rb').read()).hexdigest()
# A1 PREREG 第九節 sha256
S=A+'s139_hedge_2008_2026/'
chk={}
for line in open(S+'PREREG.txt',encoding='utf-8'):
    p=line.split()
    if len(p)>=3 and p[0] in ('code','data','ref') and len(p[2])==64:
        path=(S+p[1]) if p[1].startswith('..') else (R+p[1])
        chk[p[1]]=sha(os.path.normpath(path))==p[2]
out['A1_prereg_listed_sha_ok']=chk
out['A1_prereg_sha']=sha(S+'PREREG.txt')
# C1：S139 v2 基底 vs v2 公布 V_BRIDGE
b=pd.read_csv(S+'base_daily.csv.gz',parse_dates=['date']).set_index('date')
v2=pd.read_csv(A+'s75_continuous_2008_2026/v2_2026-11-21/nav_2008_2026_v2.csv.gz',parse_dates=['date']).set_index('date')
d=(b.navC.round(2)-v2.V_BRIDGE).abs()
out['C1_v2_file_readback']=dict(same_index=bool(b.index.equals(v2.index)),max_abs=float(d.max()),n_days_diff=int((d>0.0049).sum()),days=[str(x.date()) for x in d[d>0.0049].index][:5])
lb=pd.read_csv(A+'long_base_v3/base_daily_v2.csv.gz',parse_dates=['date']).set_index('date')
d2=(lb.navC.round(2)-v2.V_BRIDGE).abs(); out['C1_longbase_v2_readback']=dict(max_abs=float(d2.max()),n=int((d2>0.0049).sum()))
# B2 SOX：best 與其他來源逐日比（2007～2009 抽 12 天）
best=pd.read_csv(R+'raw/ext_usmkt/tables/best/SOX.csv.gz',parse_dates=['date']).set_index('date').close
srcs={k:pd.read_csv(R+f'raw/ext_usmkt/tables/by_source/SOX__{k}.csv.gz',parse_dates=['date']).set_index('date').close for k in ('cnyes','sina')}
rng=np.random.default_rng(139)
ds=sorted(rng.choice(best.loc['2007-01-01':'2015-06-30'].index.values,12,replace=False))
rows=[]
for x in ds:
    x=pd.Timestamp(x); r=dict(date=str(x.date()),best=float(best.loc[x]))
    for k,s in srcs.items(): r[k]=float(s.loc[x]) if x in s.index else None
    rows.append(r)
out['B2_SOX_sample']=rows
# 全面：2007-2015H1 best vs sina 相對差
j=pd.concat([best,srcs['sina'],srcs['cnyes']],axis=1,keys=['best','sina','cnyes']).loc['2007-01-01':'2015-06-30']
out['B2_SOX_2007_2015H1_reldiff']={k:dict(n=int(j[k].notna().sum()),n_gt_0p5pct=int(((j[k]/j.best-1).abs()>0.005).sum())) for k in ('sina','cnyes')}
# 200 日線訊號在費半另一來源下是否相同（判斷日）
# B2 台指期：近月收盤 ÷ 加權指數收盤（只輸出比值），抽 12 天；最後交易日 vs 官方最後結算日表
tx=pd.read_csv(R+'raw/ext_taifex/tables/fut_daily_TX.csv.gz',dtype={'expiry':str},parse_dates=['date'])
tx=tx[(tx.session=='regular')&(tx.is_spread==0)]
last=tx[tx.volume>0].groupby('expiry').date.max()
fsp=pd.read_csv(R+'raw/ext_taifex/tables/fsp_index_futures.csv.gz',dtype={'contract_month':str},parse_dates=['final_settlement_date']).set_index('contract_month').final_settlement_date
cm=[e for e in last.index if '200712'<=e<='202610']
mis=[e for e in cm if e in fsp.index and fsp[e]!=last[e]]
out['B4_lastday_vs_fsp']=dict(n_contracts=len(cm),n_in_fsp=int(sum(e in fsp.index for e in cm)),n_mismatch=len(mis),mismatch=[(e,str(last[e].date()),str(fsp[e].date())) for e in mis][:10],
    n_not_wednesday=int(sum(last[e].weekday()!=2 for e in cm)))
tw=pd.read_csv('/home/user/jonatw/finlab-txd/data/raw/taiex_twii.csv',parse_dates=['date']).set_index('date').close
near=tx.sort_values('expiry').groupby('date').first()
dd=sorted(rng.choice(near.loc['2008-01-01':'2015-06-30'].index.values,12,replace=False))
out['B2_TX_near_over_TAIEX_ratio']=[dict(date=str(pd.Timestamp(x).date()),ratio=round(float(near.loc[x,'close']/tw.loc[x]),4)) for x in dd if x in tw.index]
rr=(near.close/tw).dropna().loc['2008-01-01':'2026-10-22']
out['B2_TX_ratio_all']=dict(n=len(rr),min=round(float(rr.min()),4),max=round(float(rr.max()),4),n_outside_3pct=int(((rr-1).abs()>0.03).sum()))
# 換月日：持有契約改變的那天，其次一交易日＝舊契約最後交易日
D=list(b.index); held=[]
exps=sorted(last.index)
CLd=set(zip(tx.date,tx.expiry))
for i,t in enumerate(D):
    nx=D[i+1] if i+1<len(D) else t+pd.Timedelta(days=1)
    held.append(next((e for e in exps if last[e]>nx and (t,e) in CLd),None))
rolls=[(D[i],held[i-1],held[i]) for i in range(1,len(D)) if held[i]!=held[i-1]]
ok=[ (i+1<len(D)) for i in range(0)]
bad=[]
for t,o,n in rolls:
    k=D.index(t)
    if k+1<len(D) and D[k+1]!=last[o]: bad.append((str(t.date()),o,n))
out['B4_rolls']=dict(n=len(rolls),n_next_day_not_lastday=len(bad),bad=bad[:10],first3=[(str(t.date()),o,n) for t,o,n in rolls[:3]])
# S139 自己的 nav 檔：P1 風險天比例、有空單天比例、空單平均占比
nv=pd.read_csv(S+'nav_s139.csv.gz',parse_dates=['date']).set_index('date')
p1=nv.loc['2008-01-03':'2015-06-30']
out['P1_short_days_frac']=round(float((p1.A_short_notional_frac>0).mean()),4)
out['P1_mean_short_when_on']=round(float(p1.A_short_notional_frac[p1.A_short_notional_frac>0].mean()),4)
# B3 前視敏感度：2015 前 navO 的 0050 部分用的是當天收盤（e50O＝e50C），改用前一天收盤估帳戶開盤值，看 A 的空單規模差多少
b['ex']=b.exec_day.astype(str)=='True'
pre=b.index<pd.Timestamp('2015-01-05')
alt=b.navO-(1-b.stockfrac.shift(1))*b.navC.shift(1)*(b.e50O/b.e50C.shift(1)-1)
rel=(alt/b.navO-1)[pre&b.ex]
out['B3_navO_0050_sameday_close_effect_on_exec_days_pre2015']=dict(n=int(rel.notna().sum()),max_abs_rel=round(float(rel.abs().max()),5),mean_abs_rel=round(float(rel.abs().mean()),5))
print(json.dumps(out,ensure_ascii=False,indent=1,default=str))
json.dump(out,open(HERE+'/m_s139_extra.json','w'),ensure_ascii=False,indent=1,default=str)
