# MON-01：前視敏感度——2015 前帳戶開盤值裡的 0050 用的是當天收盤（e50O＝e50C）。改用「前一天收盤」估開盤帳戶值來定空單口數，重算 A（v2、v3）。
# 另列：台指期近月÷加權指數偏離 >3% 的日期（只輸出比值）；最後交易日與官方最後結算日不同的契約是否全在 2008-10 前且差 1 個交易日。
import pandas as pd, numpy as np, json, os
HERE=os.path.dirname(os.path.abspath(__file__))
src=open(HERE+'/m_s139_recalc.py').read().split("out={}\nfor tag")[0]   # 只取函式與資料（監控員自己的程式）
g={'__file__':HERE+'/m_s139_recalc.py'}; exec(compile(src,'m_s139_recalc_defs','exec'),g)
A=g['A']; R=g['R']
out={}
for tag,p in (('v2',A+'s139_hedge_2008_2026/base_daily.csv.gz'),('v3',A+'long_base_v3/base_daily_v3.csv.gz')):
    b=g['load_base'](p); risk,_=g['risk_at'](b.index); held=g['fut_frame'](b.index)
    alt=b.navO-(1-b.stockfrac.shift(1))*b.navC.shift(1)*(b.e50O/b.e50C.shift(1)-1)
    pre=b.index<pd.Timestamp('2015-01-05')
    fac=pd.Series(1.0,index=b.index); fac[pre]=(alt/b.navO)[pre].fillna(1.0)
    # 包一層：口數用 X×fac
    D=b.index; navC=b.navC.values; navO=b.navO.values; sf=b.stockfrac.values; ex=b.exec_day.values; CL=g['CL']; OP=g['OP']
    C_SB,C_SS,C_EB,C_ES=g['C_SB'],g['C_SS'],g['C_EB'],g['C_ES']
    side=lambda u,px: u*(50/200+0.00002*px)
    i0=1; X=navC[0]; Cc=0.0; U=0.0; prev=X; r=[]
    for t in range(i0,len(D)):
        e=held[t-1]; d=D[t]; dp=D[t-1]
        X*=navO[t]/navC[t-1]
        pcp=CL.at[dp,e]; o=OP.at[d,e]; pc=CL.at[d,e]
        if U!=0: Cc-=U*(o-pcp)
        if ex[t] or t==i0:
            s=sf[t-1] if np.isfinite(sf[t-1]) else 0.0
            if ex[t] and Cc!=0:
                cst=Cc*(s*C_SB+(1-s)*C_EB) if Cc>0 else -Cc*(s*C_SS+(1-s)*C_ES)
                X+=Cc; Cc=-cst
            Ut=s*X*fac.iloc[t]/o if risk.iloc[t]>0.5 else 0.0
            if abs(Ut-U)>1e-15: Cc-=side(abs(Ut-U),o)
            U=Ut
        X*=navC[t]/navO[t]
        if U!=0:
            Cc-=U*(pc-o)
            if held[t]!=e: Cc-=2*side(U,pc)
        tot=X+Cc; r.append(tot/prev-1); prev=tot
    r=pd.Series(r,index=D[i0:])
    out[tag]=dict(P1=g['stats'](r,'2008-01-03','2015-06-30'),FULL=g['stats'](r,'2008-01-03','2026-10-22'))
tx=pd.read_csv(R+'raw/ext_taifex/tables/fut_daily_TX.csv.gz',dtype={'expiry':str},parse_dates=['date'])
tx=tx[(tx.session=='regular')&(tx.is_spread==0)]
near=tx.sort_values('expiry').groupby('date').first()
tw=pd.read_csv('/home/user/jonatw/finlab-txd/data/raw/taiex_twii.csv',parse_dates=['date']).set_index('date').close
rr=(near.close/tw).dropna().loc['2008-01-01':'2026-10-22']
out['TX_ratio_outside_3pct']={str(k.date()):round(float(v),4) for k,v in rr[(rr-1).abs()>0.03].items()}
last=tx[tx.volume>0].groupby('expiry').date.max()
fsp=pd.read_csv(R+'raw/ext_taifex/tables/fsp_index_futures.csv.gz',dtype={'contract_month':str},parse_dates=['final_settlement_date']).set_index('contract_month').final_settlement_date
days=sorted(tx.date.unique())
mm=[]
for e in last.index:
    if '200712'<=e<='202610' and e in fsp.index and fsp[e]!=last[e]:
        k=days.index(np.datetime64(last[e])); mm.append(dict(e=e,next_trading_day_is_fsp=bool(pd.Timestamp(days[k+1])==fsp[e])))
out['lastday_ne_fsp']=dict(n=len(mm),all_before_200810=all(x['e']<'200810' for x in mm),all_next_day=all(x['next_trading_day_is_fsp'] for x in mm))
print(json.dumps(out,ensure_ascii=False,indent=1))
json.dump(out,open(HERE+'/m_s139_sens.json','w'),ensure_ascii=False,indent=1)
