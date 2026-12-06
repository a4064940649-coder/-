# MON-01：v3 7% 漲停價核對（2015-06 前）。監控員自寫：漲停價＝floor(參考價×1.07 ÷ 跳動點)×跳動點，跳動點依漲停價所在級距；
# 參考價＝收−漲跌價差（asoul 原始）。看 3 天裡「收盤＝最高且漲幅 ≥6%」的股票，收盤是否剛好等於算出的漲停價；並看有沒有收盤高於漲停價。
import pandas as pd, numpy as np, json, os
R='/home/user/-/research/tw_stock_selection/'
def tick(p): return np.select([p<10,p<50,p<100,p<500,p<1000],[0.01,0.05,0.1,0.5,1.0],5.0)
raw=pd.read_csv(R+'raw/pre2015/asoul_twse_2007_2015H1.csv.gz',dtype={'code':str},parse_dates=['date'])
days=['2009-03-20','2011-12-01','2014-10-27']
out={}
for d in days:
    x=raw[(raw.date==d)&(raw.close>0)].copy()
    x['ref']=x.close-x.change
    u=x.ref*1.07; x['limup']=np.floor(u/tick(u)+1e-9)*tick(u)
    dn=x.ref*0.93; x['limdn']=np.ceil(dn/tick(dn)-1e-9)*tick(dn)
    x['r']=x.close/x.ref-1
    top=x[(x.r>=0.06)&(x.close==x.high)]
    eq=(np.abs(top.close-top.limup)<1e-6)
    above=x[x.close>x.limup+1e-6]; below=x[x.close<x.limdn-1e-6]
    bot=x[(x.r<=-0.06)&(x.close==x.low)]; eqd=(np.abs(bot.close-bot.limdn)<1e-6)
    out[d]=dict(n_stocks=len(x),n_up_candidates=len(top),n_close_eq_limup=int(eq.sum()),mismatch=top[~eq][['code','ref','close','limup']].values.tolist(),
        n_close_above_limup=len(above),above=above[['code','ref','close','limup']].values.tolist()[:5],
        n_dn_candidates=len(bot),n_close_eq_limdn=int(eqd.sum()),n_close_below_limdn=len(below),
        examples=top[['code','ref','close','limup']].head(4).values.tolist())
print(json.dumps(out,ensure_ascii=False,indent=1,default=str))
json.dump(out,open(os.path.dirname(os.path.abspath(__file__))+'/m_lim7.json','w'),ensure_ascii=False,indent=1,default=str)
