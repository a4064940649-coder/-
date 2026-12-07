import sys; sys.path.insert(0,'/home/user/-/research/tw_stock_selection/benchmark')
import numpy as np, pandas as pd, benchlib as B
orig=B.load_calendar_and_e50
full=B.Data()
res={}
for cut in ['2011-08-10','2016-06-15','2020-03-19','2025-06-12']:
    def trunc(*a,**k):
        IDX,C,TR,s=orig(); m=IDX<=pd.Timestamp(cut); return IDX[m],C[m],TR[m],s[s.index<=pd.Timestamp(cut)]
    B.load_calendar_and_e50=trunc; Dt=B.Data(); B.load_calendar_and_e50=orig
    for tv in (0.1,0.2):
        a=B.b_vol(full,tv)['ret']; b=B.b_vol(Dt,tv)['ret']
        # 截斷資料最後一個月不判斷；比較到截斷月前一個月底後第一個成交日（之前完全相同）
        lastm=pd.Timestamp(cut).to_period('M')
        common=b.index[b.index.to_period('M')<lastm]
        res[(cut,tv)]=float((a.reindex(common)-b.reindex(common)).abs().max())
print(res)
