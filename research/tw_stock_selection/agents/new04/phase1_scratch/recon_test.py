import pandas as pd, numpy as np, glob
R='/home/user/-/research/tw_stock_selection/raw/'
fs=sorted(glob.glob(R+'ext_ownership/upstream_tsd/data/meta/foreign_holding/foreign_holding_*.csv.gz'))
S=pd.concat([pd.read_csv(f,dtype={'stock_id':str},usecols=['date','market','stock_id','issued_shares']) for f in fs])
S=S[S.market=='twse']; S['date']=pd.to_datetime(S.date)
E=pd.read_csv('events_cash.csv',dtype={'stock_id':str})
L=E[E.listed_panel&E.gap_start.notna()].copy()
rows=[]
for _,r in L.iterrows():
    s=S[S.stock_id==r.stock_id].sort_values('date')
    b=s[s.date<pd.Timestamp(r.gap_start)]; a=s[s.date>=pd.Timestamp(r.gap_end)]
    if len(b)==0 or len(a)==0: rows.append(np.nan); continue
    rows.append(1-a.issued_shares.iloc[0]/b.issued_shares.iloc[-1])
L['r']=rows
p=L[L.twse_ref.notna()&(L.twse_res_date==L.gap_end)].copy()
p['ref_rec']=(p.twse_prev-10*p.r)/(1-p.r)
p['err']=p.ref_rec/p.twse_ref-1
print(p.err.describe()); print((p.err.abs()<0.005).mean(), (p.err.abs()<0.02).mean())
print(p.loc[p.err.abs()>0.02,['stock_id','gap_end','twse_prev','twse_ref','r','ref_rec','twse_res_reason']].to_string())
q=L[L.gap_end<'2015-08-24']
print(q.r.describe(), q.r.isna().sum())
z=np.load('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont/panel_cs.npz'); IDX=pd.DatetimeIndex(z['IDX']); ci={c:j for j,c in enumerate(z['COLS'].astype(str))}; C=z['C']
out=[]
for _,r in q.iterrows():
    j=ci[r.stock_id]; t=IDX.get_loc(pd.Timestamp(r.gap_end)); s=IDX.get_loc(pd.Timestamp(r.gap_start))
    pv=C[s-1,j]; ref=(pv-10*r.r)/(1-r.r); out.append((r.stock_id,r.gap_end,pv,r.r,ref,C[t,j],C[t,j]/ref-1))
X=pd.DataFrame(out,columns=['code','res','prev','r','ref','C','ret'])
print(X.ret.describe()); print(X[X.ret.abs()>0.071].to_string())
