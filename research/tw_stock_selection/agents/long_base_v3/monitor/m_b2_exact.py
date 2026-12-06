# MON-01：B2／B4 精確重算（監控員自寫成本式：半跳動點＋0.3% 滑價、手續費 0.1425%×2.8 折最低 20 元、證交稅 0.3%；
# 持有期報酬＝進場日收÷開 × 期間每日（收÷參考價，參考價＝收−漲跌價差）× 出場日開÷參考價；原始價取 asoul）
import pandas as pd, numpy as np, json, os
R='/home/user/-/research/tw_stock_selection/'
A=R+'agents/'
FEE,TAX,MINFEE,XS=0.001425*0.28,0.003,20.0,0.003
def tick(p): return 0.01 if p<10 else 0.05 if p<50 else 0.1 if p<100 else 0.5 if p<500 else 1.0 if p<1000 else 5.0
t=pd.read_csv(A+'s75_continuous_2008_2026/v3_2026-11-25_limit7/trades_v3.csv.gz',dtype={'code':str})
t=t[(t.version=='V_BRIDGE')&(t.why=='rule')&(t.exit_date<'2015-06-30')]
raw=pd.read_csv(R+'raw/pre2015/asoul_twse_2007_2015H1.csv.gz',dtype={'code':str},parse_dates=['date']).set_index(['code','date']).sort_index()
codes=set(raw.index.get_level_values(0)); t=t[t.code.isin(codes)]
pick=json.load(open(os.path.dirname(os.path.abspath(__file__))+'/m_b2b4.json'))
keys=[(r['code'],r['ent']) for r in pick['B2_sample']]+[('1104','2008-07-14'),('2457','2010-09-14'),('3048','2014-05-14'),('2014','2008-07-14')]
import glob
tw=pd.concat([pd.read_csv(f,dtype={'code':str},parse_dates=['date']) for f in glob.glob(R+'raw/twt49u/twse-exright/2014/*.csv.gz')]).set_index(['code','date'])['ref_price']
rows=[]
for code,ent in keys:
    x=t[(t.code==code)&(t.ent_date==ent)].iloc[0]
    g=raw.loc[code]; h=g.loc[pd.Timestamp(x.ent_date):pd.Timestamp(x.exit_date)]
    sh=x.shares; o=h.open.iloc[0]
    px=o*(1+0.5*tick(o)/o+XS); gross=sh*px; cost=gross+max(MINFEE,gross*FEE)
    ref=h.close-h.change.fillna(0)
    for dd in ref.index:
        if (code,dd) in tw.index: ref.loc[dd]=tw.loc[(code,dd)]  # 2014 起引擎用 TWT49U 參考價（EXRIGHT_FIX）
    rr=(h.close/ref).iloc[1:-1].prod()
    ox=h.open.iloc[-1]; refx=ref.iloc[-1]
    v=sh*h.close.iloc[0]*rr*(ox/refx)
    # 出場價：成交參考價 ox，滑價後
    sl=0.5*tick(ox)/ox+XS; g2=v*(1-sl); proceeds=g2-max(MINFEE,g2*FEE)-g2*TAX
    rows.append(dict(code=code,ent=x.ent_date,exit=x.exit_date,shares=int(sh),cost_engine=round(x.cost,2),cost_mine=round(cost,2),
       cost_diff=round(x.cost-cost,4),proceeds_engine=round(x.proceeds,2),proceeds_mine=round(proceeds,2),proceeds_diff=round(x.proceeds-proceeds,4)))
d=pd.DataFrame(rows); print(d.to_string())
json.dump(rows,open(os.path.dirname(os.path.abspath(__file__))+'/m_b2_exact.json','w'),ensure_ascii=False,indent=1,default=str)
