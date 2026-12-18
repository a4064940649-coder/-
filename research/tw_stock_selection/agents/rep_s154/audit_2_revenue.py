import sys, glob; sys.path.insert(0,'/home/user/-/research/tw_stock_selection/agents/rep_s154')
import numpy as np, pandas as pd, replib as L
from pathlib import Path
# ---- early raw all months 2003-01..2014-12
fr=[]
for f in sorted(glob.glob(str(L.REV_EARLY/'*.csv.gz'))):
    d=pd.read_csv(f,dtype={'stock_id':str}); fr.append(d[['stock_id','period','market','當月營收','去年當月營收','上月營收']])
E=pd.concat(fr,ignore_index=True); 
for c in ('當月營收','去年當月營收','上月營收'): E[c]=pd.to_numeric(E[c],errors='coerce')
print('early raw rows',len(E),E['period'].min(),E['period'].max())
cnt=E.groupby(['period','market']).size().unstack()
print(cnt.loc[['2003-01','2004-01','2005-01','2006-01','2006-12','2007-12','2008-12','2012-12','2014-12']])
S=pd.read_csv(L.REV_CSV,dtype={'code':str}); S['period']=S['month'].str[:7]
c2=S.groupby(['period','market']).size().unstack()
print(c2.loc[['2005-01','2006-01','2006-12','2007-12','2008-12','2012-12','2013-01','2014-12','2020-01']])
# overlap compare 2005-2012 (twse<->sii)
a=E[(E['market']=='twse')].rename(columns={'stock_id':'code'}); b=S[S['market']=='sii']
m=a.merge(b,on=['code','period'],how='outer',indicator=True); m=m[(m['period']>='2005-01')&(m['period']<='2012-12')]
print(m['_merge'].value_counts().to_dict())
bo=m[m['_merge']=='both']; print('both',len(bo),'equal',int((bo['當月營收']==bo['revenue_k_twd']).sum()), 'maxabsdiff',float((bo['當月營收']-bo['revenue_k_twd']).abs().max()))
for y in ('2005','2006','2007'):
    mm=m[m['period'].str[:4]==y]; print(y, mm['_merge'].value_counts().to_dict())
# otc compare
a=E[(E['market']=='tpex')].rename(columns={'stock_id':'code'}); b=S[S['market']!='sii']
m2=a.merge(b,on=['code','period'],how='outer',indicator=True); m2=m2[(m2['period']>='2005-01')&(m2['period']<='2007-12')]
print('otc 2005-07',m2['_merge'].value_counts().to_dict(), S['market'].unique())
# ---- vintage test: file m 當月營收 vs file m+12 去年當月營收 ; and file m+1 上月營收
d0=E[E['period']<='2004-12']; dd=d0[d0.duplicated(['stock_id','period','market'],keep=False)]; print('dups 2003-04 same market',len(dd)); dx=d0[d0.duplicated(['stock_id','period'],keep=False)]; print('dups 2003-04 cross market',len(dx), dx.head(6).to_string())
print('dup rows by year', E[E.duplicated(['stock_id','period','market'],keep=False)].groupby(E['period'].str[:4]).size().to_dict())
E=E.drop_duplicates(['stock_id','period'],keep='first')
E['p']=pd.PeriodIndex(E['period'],freq='M')
cur=E.set_index(['stock_id','p'])['當月營收']
nxt=E.copy(); nxt['p']=nxt['p']-12; ly=nxt.set_index(['stock_id','p'])['去年當月營收']
j=pd.concat([cur.rename('cur'),ly.rename('ly_in_next_year')],axis=1).dropna()
j['y']=[p.year for p in j.index.get_level_values(1)]
j['same']=(j['cur']-j['ly_in_next_year']).abs()<=1; j['rel']=(j['ly_in_next_year']/j['cur']-1).abs()
print(j.groupby('y').agg(n=('same','size'),same=('same','mean'),rel_gt5pct=('rel',lambda x:(x>0.05).mean()),rel_gt20pct=('rel',lambda x:(x>0.20).mean())).round(4))
nx=E.copy(); nx['p']=nx['p']-1; lm=nx.set_index(['stock_id','p'])['上月營收']
j2=pd.concat([cur.rename('cur'),lm.rename('lm_in_next')],axis=1).dropna(); j2['y']=[p.year for p in j2.index.get_level_values(1)]
j2['same']=(j2['cur']-j2['lm_in_next']).abs()<=1
print(j2.groupby('y')['same'].agg(['size','mean']).round(4))
# 2003-01 file 去年當月 exists -> 2002 data exists; fraction of nonpositive revenue
print('nonpositive or nan 2003-2005 twse', float(((E['當月營收']<=0)|E['當月營收'].isna())[(E['market']=='twse')&(E['period']<='2005-12')].mean()))
