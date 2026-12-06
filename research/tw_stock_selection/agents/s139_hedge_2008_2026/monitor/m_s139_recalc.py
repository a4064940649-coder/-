# MON-01 監控員自寫最小程式（不 import s134lib／s135lib／longlib／任何研究程式）：
# 依 PREREG 文字重算 S139 A（費半 200 日線＋放空台指期近月，名目＝1.0×前一天收盤 stockfrac×帳戶開盤值）
# 基底：v2（S139 本身 base_daily.csv.gz）與 v3（long_base_v3/base_daily_v3.csv.gz）。
# 台指期只在本機讀；輸出只含衍生報酬數字，不含任何期貨原始價格。
import pandas as pd, numpy as np, json, os, sys
R='/home/user/-/research/tw_stock_selection/'
A=R+'agents/'
HERE=os.path.dirname(os.path.abspath(__file__))
MULT=200.0; FUT_FEE=50.0; FUT_TAX=0.00002
C_SB,C_SS,C_EB,C_ES=0.004399,0.007399,0.000899,0.001899

def load_base(p):
    b=pd.read_csv(p,parse_dates=['date']).set_index('date')
    b['exec_day']=b.exec_day.astype(str)=='True'
    return b

# ---------- 費半訊號（自己對齊：台股日 t 用「美股日期 < t」的最後一個收盤；美股收盤在台北清晨 4～5 點，早於台股開盤）
sox=pd.read_csv(R+'raw/ext_usmkt/tables/best/SOX.csv.gz',parse_dates=['date']).set_index('date')['close'].dropna().sort_index()
ma=sox.rolling(200,min_periods=200).mean()
flag=(sox<ma).astype(float).where(ma.notna())
def risk_at(tw_dates):
    pos=np.searchsorted(sox.index.values,tw_dates.values,side='left')-1
    return pd.Series(flag.values[pos],index=tw_dates), pd.Series(sox.index.values[pos],index=tw_dates)

# ---------- 台指期近月（自己寫）
tx=pd.read_csv(R+'raw/ext_taifex/tables/fut_daily_TX.csv.gz',dtype={'expiry':str},usecols=['date','expiry','session','is_spread','open','close','settle','volume'],parse_dates=['date'])
tx=tx[(tx.session=='regular')&(tx.is_spread==0)]
tx['c']=tx.close.fillna(tx.settle)
lastday=tx[tx.volume>0].groupby('expiry').date.max()
CL=tx.pivot_table(index='date',columns='expiry',values='c',aggfunc='last')
OP=tx.pivot_table(index='date',columns='expiry',values='open',aggfunc='last')
def fut_frame(dates):
    dates=list(dates); held=[]
    exps=sorted(lastday.index)
    for i,t in enumerate(dates):
        nx=dates[i+1] if i+1<len(dates) else t+pd.Timedelta(days=1)
        h=None
        for e in exps:
            if lastday[e]>nx and t in CL.index and pd.notna(CL.at[t,e]): h=e; break
        held.append(h)
    return held

def run(b,risk,held,h=1.0,cm=1.0,start='2008-01-03'):
    D=b.index; navC=b.navC.values; navO=b.navO.values; sf=b.stockfrac.values; ex=b.exec_day.values
    i0=int(np.searchsorted(D.values,np.datetime64(start)))
    X=navC[i0-1]; Cc=0.0; U=0.0; prev=X; out=[]; minC=0.0; nopen=0; hed=[]
    side=lambda u,px: u*(FUT_FEE/MULT+FUT_TAX*px)*cm
    for t in range(i0,len(D)):
        e_prev=held[t-1]; d=D[t]; dp=D[t-1]
        X*=navO[t]/navC[t-1]
        if e_prev is not None:
            pcp=CL.at[dp,e_prev]; o=OP.at[d,e_prev] if d in OP.index else np.nan
            if not np.isfinite(o): o=pcp; nopen+=1
            pc=CL.at[d,e_prev]
        if U!=0: Cc-=U*(o-pcp)
        if ex[t] or t==i0:
            s=sf[t-1] if np.isfinite(sf[t-1]) else 0.0
            if ex[t] and Cc!=0:
                cst=(Cc*(s*C_SB+(1-s)*C_EB) if Cc>0 else -Cc*(s*C_SS+(1-s)*C_ES))*cm
                X+=Cc; Cc=-cst
            Ut=h*s*X/o if risk.iloc[t]>0.5 else 0.0
            if abs(Ut-U)>1e-15: Cc-=side(abs(Ut-U),o)
            U=Ut
        X*=navC[t]/navO[t]
        if U!=0:
            Cc-=U*(pc-o)
            if held[t]!=e_prev: Cc-=2*side(U,pc)
        tot=X+Cc; out.append(tot/prev-1); prev=tot; minC=min(minC,Cc/tot)
        hed.append(U*(CL.at[d,held[t]])/tot if U!=0 else 0.0)
    return pd.Series(out,index=D[i0:]), dict(minC=minC,n_open_fill=nopen), pd.Series(hed,index=D[i0:])

def stats(r,s,e,incl_base=False):
    rr=r.loc[s:e]; g=(1+rr).prod(); c=g**(245/len(rr))-1
    nav=(1+rr).cumprod()
    if incl_base: nav=pd.concat([pd.Series([1.0]),nav.reset_index(drop=True)])
    mdd=(nav/nav.cummax()-1).min()
    return dict(cagr=round(c*100,2),mdd=round(mdd*100,2),calmar=round(c/abs(mdd),3))
def bears(r):
    B={'2008':('2008-01-01','2008-12-31'),'2011':('2011-01-01','2011-12-31'),'2015':('2015-01-01','2015-12-31'),'2018':('2018-01-01','2018-12-31'),
       '2020H1':('2020-01-01','2020-06-30'),'2022':('2022-01-01','2022-12-31'),'2024-07~2025-04':('2024-07-01','2025-04-30')}
    nav=(1+r).cumprod(); o={}
    for k,(s,e) in B.items():
        p=nav.loc[s:e]; o[k]=round(((p/p.cummax()-1).min())*100,2)
    return o

out={}
for tag,p in (('v2',A+'s139_hedge_2008_2026/base_daily.csv.gz'),('v3',A+'long_base_v3/base_daily_v3.csv.gz')):
    b=load_base(p)
    risk,usd=risk_at(b.index)
    held=fut_frame(b.index)
    rA,info,hed=run(b,risk,held)
    rO=b.navC.pct_change().loc['2008-01-03':]
    o={}
    for nm,r in (('orig',rO),('A',rA)):
        o[nm]=dict(P1=stats(r,'2008-01-03','2015-06-30'),P1_incl_base=stats(r,'2008-01-03','2015-06-30',True),
                   P2=stats(r,'2015-07-01','2021-12-31'),P3=stats(r,'2022-01-01','2026-10-22'),FULL=stats(r,'2008-01-03','2026-10-22'),bears=bears(r))
    o['A_info']=info; o['A_info']['risk_frac_all_days']=round(float(risk.loc['2008-01-03':].mean()),4)
    jd=[d for i,d in enumerate(b.index) if (b.exec_day.iloc[i] or str(d.date())=='2008-01-03') and d<=pd.Timestamp('2015-06-30')]
    o['P1_judge_days']=len(jd); o['P1_judge_high']=int((risk.loc[jd]>0.5).sum())
    o['n_held_none']=int(sum(1 for x in held[1:] if x is None))
    if tag=='v2':
        nv=pd.read_csv(A+'s139_hedge_2008_2026/nav_s139.csv.gz',parse_dates=['date']).set_index('date')
        mine=(1+rA).cumprod()*b.navC.iloc[0]
        o['vs_nav_s139_A_max_rel_diff']=float((mine/nv.A_fut.loc[mine.index]-1).abs().max())
        o['vs_nav_s139_hedge_frac_max_abs_diff']=float((hed-nv.A_short_notional_frac.loc[hed.index]).abs().max())
    # 對齊表比較
    al=pd.read_csv(R+'raw/ext_usmkt/tables/tw_us_alignment.csv.gz',parse_dates=['tw_date','us_close_date']).set_index('tw_date')
    ucd=al.us_close_date.reindex(b.index)
    pos2=np.searchsorted(sox.index.values,ucd.values,side='right')-1
    usd2=pd.Series(sox.index.values[pos2],index=b.index)
    o['align_vs_mine_same_us_date_frac']=float((usd2==usd).mean())
    o['align_us_close_date_lt_tw_date_all']=bool((ucd<b.index.to_series()).all())
    o['n_days_mine_differs']=int((usd2!=usd).sum())
    out[tag]=o
    if tag=='v2':
        b2=load_base(A+'s139_hedge_2008_2026/base_daily_x2.csv.gz')
    else:
        b2=load_base(A+'long_base_v3/base_daily_v3_x2.csv.gz')
    rA2,_,_=run(b2,risk_at(b2.index)[0],held,cm=2.0); rO2=b2.navC.pct_change().loc['2008-01-03':]
    out[tag+'_x2']=dict(orig=dict(P1=stats(rO2,'2008-01-03','2015-06-30'),FULL=stats(rO2,'2008-01-03','2026-10-22')),
                         A=dict(P1=stats(rA2,'2008-01-03','2015-06-30'),FULL=stats(rA2,'2008-01-03','2026-10-22')))
print(json.dumps(out,ensure_ascii=False,indent=1))
json.dump(out,open(HERE+'/m_s139_recalc.json','w'),ensure_ascii=False,indent=1)
