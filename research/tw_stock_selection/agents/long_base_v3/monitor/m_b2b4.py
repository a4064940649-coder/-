# MON-01：B2 抽 2008～2014 的 10 筆 V_BRIDGE 交易，用 asoul 原始價核對進出價；B4 抽除權息／減資事件
import pandas as pd, numpy as np, json, os
R='/home/user/-/research/tw_stock_selection/'
A=R+'agents/'
t=pd.read_csv(A+'s75_continuous_2008_2026/v3_2026-11-25_limit7/trades_v3.csv.gz',dtype={'code':str})
t=t[(t.version=='V_BRIDGE')&(t.why=='rule')]
raw=pd.read_csv(R+'raw/pre2015/asoul_twse_2007_2015H1.csv.gz',dtype={'code':str},parse_dates=['date'])
raw=raw.set_index(['code','date']).sort_index()
e=t[(t.ent_date<'2015-01-01')]
# 只抽出場也在 2015-06 前的
e=e[e.exit_date<'2015-06-30']
codes=set(raw.index.get_level_values(0))
n_nocov=int((~e.code.isin(codes)).sum()); print('不在 asoul 的交易',n_nocov)
e=e[e.code.isin(codes)]
s=e.sample(10,random_state=20261206)
rows=[]
for _,x in s.iterrows():
    g=raw.loc[x.code]
    eo=g.loc[pd.Timestamp(x.ent_date),'open']; xo=g.loc[pd.Timestamp(x.exit_date),'open']
    h=g.loc[pd.Timestamp(x.ent_date):pd.Timestamp(x.exit_date)]
    pc=h.close.shift(1)
    exev=((h.change-(h.close-pc)).abs()>0.006)&pc.notna()   # 漲跌價差≠收−前收 → 除權息或減資等
    buy_rate=x.cost/(x.shares*eo)-1
    gross_raw=xo/eo   # 未含除權息的原始價比
    sell_rate=1-x.proceeds/(x.shares*xo)
    rows.append(dict(code=x.code,ent=x.ent_date,exit=x.exit_date,shares=int(x.shares),raw_open_ent=eo,raw_open_exit=xo,
        implied_buy_rate=round(buy_rate,6),implied_sell_rate_if_noevent=round(sell_rate,6),ex_events=[str(d.date()) for d in h.index[exev]],
        engine_ret=round(x.ret,6)))
out={'B2_sample':rows,'n_trades_2008_2015H1_not_in_asoul':n_nocov}
print(pd.DataFrame(rows).to_string())
# B4：交易持有期間有除權息／減資（漲跌價差≠收−前收）的 2008～2014 交易，找 3 筆
ev=[]
for _,x in e.iterrows():
    g=raw.loc[x.code]; h=g.loc[pd.Timestamp(x.ent_date):pd.Timestamp(x.exit_date)]
    pc=h.close.shift(1); m=((h.change-(h.close-pc)).abs()>0.006)&pc.notna()
    if m.any():
        for d in h.index[m]:
            r=h.loc[d]; p=pc.loc[d]
            ev.append(dict(code=x.code,ent=x.ent_date,exit=x.exit_date,ev_date=str(d.date()),prev_close=p,close=r.close,change=r.change,
              raw_close_ret=round(r.close/p-1,4),ref=round(r.close-r.change,4),ret_vs_ref=round(r.close/(r.close-r.change)-1,4)))
evd=pd.DataFrame(ev); print(len(evd)); print(evd.to_string())
out['B4_events_in_holdings_2008_2014']=ev
json.dump(out,open(os.path.dirname(os.path.abspath(__file__))+'/m_b2b4.json','w'),ensure_ascii=False,indent=1,default=str)
