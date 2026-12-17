import sys, numpy as np, pandas as pd
sys.path.insert(0,'/home/user/-/research/tw_stock_selection/agents/s143_quality_invest')
sys.path.insert(0,'/home/user/-/research/tw_stock_selection/raw/tsd_extra')
import tsd_extra_load as XL
from s143lib import deadline, qend
fd=XL.load('filing_dates', columns=['code','year','season','uploaded_at','doc_type','corrected'])
fd['kq']=fd.year*4+fd.season-1
g=fd.groupby(['code','kq']).uploaded_at.min().reset_index()
g['F']=g.uploaded_at.dt.normalize()
g['lag']=(g.F-g.kq.map(lambda k:qend(int(k)))).dt.days
g['early']=(g.kq.map(lambda k:deadline(int(k)))-g.F).dt.days
print(g.groupby(g.kq%4+1).lag.describe().to_string())
print(g.early.describe(percentiles=[.01,.05,.25,.5,.75,.95,.99]).to_string())
p=g.pivot(index='code',columns='kq',values='lag')
adv=p.shift(4,axis=1)-p
print('ADV1 all', adv.stack().describe(percentiles=[.01,.05,.1,.25,.5,.75,.9,.95,.99]).to_string())
a=adv.stack()
for th in (1,3,5,7,10,14,20,30): print(th, round((a>=th).mean(),3), round((a<=-th).mean(),3))
# upload hour distribution
print(g.uploaded_at.dt.hour.value_counts().sort_index().to_string())
# corrected share & those whose min-upload has corrected flag
print(fd.groupby('corrected').size())
print((g.lag<0).sum(), (g.lag>200).sum())
