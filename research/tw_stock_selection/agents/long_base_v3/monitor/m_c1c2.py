# MON-01 監控員自寫：C1 逐日差、C2 分段年化／MDD／七段空頭（不 import longlib）
import pandas as pd, numpy as np, json, sys, os
A='/home/user/-/research/tw_stock_selection/agents/'
b=pd.read_csv(A+'long_base_v3/base_daily_v3.csv.gz',parse_dates=['date']).set_index('date')
n=pd.read_csv(A+'s75_continuous_2008_2026/v3_2026-11-25_limit7/nav_2008_2026_v3.csv.gz',parse_dates=['date']).set_index('date')
out={}
same_idx=b.index.equals(n.index)
d=(b.navC.round(2)-n.V_BRIDGE).abs()
out['C1']=dict(same_index=bool(same_idx),n=len(b),max_abs_diff_round2=float(d.max()),n_diff=int((d>0.0049).sum()),
  max_abs_diff_raw=float((b.navC-n.V_BRIDGE).abs().max()))
nav=b.navC
r=nav.pct_change().dropna()
def seg(s,e):
    rr=r[(r.index>=s)&(r.index<=e)]
    g=(1+rr).prod()
    c245=g**(245/len(rr))-1
    d0=nav[nav.index<rr.index[0]].index[-1]  # 段前一天
    days=(rr.index[-1]-d0).days
    ccal=g**(365.25/days)-1
    path=nav.loc[d0:rr.index[-1]]
    mdd=(path/path.cummax()-1).min()
    return dict(n=len(rr),cagr245=round(c245*100,4),cagr_cal=round(ccal*100,4),mdd_incl_base=round(mdd*100,4),total=round((g-1)*100,4))
segs={'P_2008_2015H1':('2008-01-01','2015-06-30'),'P_2015H2_2018':('2015-07-01','2018-12-31'),
      'P_2019_2026':('2019-01-01','2026-10-31'),'FULL':('2008-01-01','2026-12-31'),'P_2015H2_2021':('2015-07-01','2021-12-31'),'P_2022_2026':('2022-01-01','2026-12-31')}
out['segs']={k:seg(*v) for k,v in segs.items()}
# 公布口徑：全期日曆天以 2008-01-02 起
full=nav.iloc[-1]/nav.iloc[0]; days=(nav.index[-1]-nav.index[0]).days
out['full_cal_from_first']=round((full**(365.25/days)-1)*100,4)
dd=nav/nav.cummax()-1; t=dd.idxmin(); p=nav.loc[:t].idxmax()
rec=nav.loc[t:][nav.loc[t:]>=nav.loc[p]].index
out['mdd']=dict(mdd=round(dd.min()*100,4),peak=str(p.date()),trough=str(t.date()),rec=str(rec[0].date()) if len(rec) else None)
bears={'2008':('2008-01-01','2008-12-31'),'2011':('2011-01-01','2011-12-31'),'2015':('2015-01-01','2015-12-31'),
 '2018':('2018-01-01','2018-12-31'),'2020H1':('2020-01-01','2020-06-30'),'2022':('2022-01-01','2022-12-31'),'2024_07_2025_04':('2024-07-01','2025-04-30')}
bo={}
for k,(s,e) in bears.items():
    p_in=nav.loc[s:e]; m1=(p_in/p_in.cummax()-1).min()
    d0=nav[nav.index<pd.Timestamp(s)].index
    p_b=nav.loc[d0[-1]:e] if len(d0) else p_in; m2=(p_b/p_b.cummax()-1).min()
    bo[k]=dict(in_seg=round(m1*100,4),incl_base=round(m2*100,4))
out['bears']=bo
# 逐年
y=nav.groupby(nav.index.year).last(); y0=pd.concat([pd.Series([nav.iloc[0]],index=[2007]),y])
out['yearly']={int(k):round(v*100,4) for k,v in (y0.pct_change().dropna()).items()}
# 0050
e=b.e50C; ef=e.iloc[-1]/e.iloc[0]; out['e50_full_cal']=round((ef**(365.25/days)-1)*100,4)
print(json.dumps(out,ensure_ascii=False,indent=1))
json.dump(out,open(os.path.dirname(os.path.abspath(__file__))+'/m_c1c2.json','w'),ensure_ascii=False,indent=1)
