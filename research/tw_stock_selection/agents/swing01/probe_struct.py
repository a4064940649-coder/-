#!/usr/bin/env python3
"""SWING-01 結構探查（只看欄位、單位、起訖、筆數；不算任何報酬）。python3 -I -B probe_struct.py"""
import numpy as np, pandas as pd, glob
C='/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont/'
z=np.load(C+'panel_cs.npz',allow_pickle=False)
print('keys',z.files); IDX=pd.DatetimeIndex(z['IDX']); COLS=z['COLS']
print('T,N',len(IDX),len(COLS),IDX[0].date(),IDX[-1].date())
i=IDX.get_loc(pd.Timestamp('2016-03-02')); j=list(COLS).index('2330')
for k in ('O','H','L','C','VOL','AMT','CHG','MK'): print(k, z[k][i,j])
print('VOL*C/AMT median 2016-03-02:', np.nanmedian(z['VOL'][i]*z['C'][i]/z['AMT'][i]))
i2=IDX.get_loc(pd.Timestamp('2014-06-03')); print('VOL*C/AMT median 2014-06-03:', np.nanmedian(z['VOL'][i2]*z['C'][i2]/z['AMT'][i2]))
e=pd.read_csv(C+'e50_ohlc.csv'); print(e.head(2)); print(e.tail(1))
s=pd.read_csv('/home/user/-/research/tw_stock_selection/agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'); print(s.head(2)); print(s.tail(1))
fi=sorted(glob.glob('/home/user/-/research/tw_stock_selection/raw/tsd_extra/inst_twse/2016/*.parquet'))[2]; d=pd.read_parquet(fi); x=d[(d.code=='2330')].head(2); print(x)
fh=sorted(glob.glob('/home/user/-/research/tw_stock_selection/raw/ext_ownership/upstream_tsd/data/meta/foreign_holding/*'))[:3]; print(fh)
# ---- 第二輪探查（2026-12-06，同樣不算報酬）
import os
R='/home/user/-/research/tw_stock_selection/raw/'
a=pd.read_parquet('/home/user/-/research/tw_stock_selection/agents/o_pead_margin_surprise_low_attention/data/fin_long.parquet')
print('fin_long dup code-period:', int(a.duplicated(['code','period']).sum()), 'eps_s null share', float(a.eps_s.isna().mean()))
print(a[a.code=='2330'][['period','report','eps_s','eps_ytd']].head(6))
d=pd.read_csv(R+'ext_ownership/upstream_tsd/data/meta/disposal.csv.gz',dtype={'stock_id':str}); print(d.head(2).T); print(d.announce_date.min(), len(d))
f=sorted(glob.glob(R+'tsd_extra/fulldelivery_twse/*/*.parquet')); print(len(f), f[0]); print(pd.read_parquet(f[0]).head(2))
zi=np.load(C+'innov.npz',allow_pickle=False); print('innov', zi['A'].shape, int(zi['A'].sum()))
fd=pd.read_parquet(sorted(glob.glob(R+'tsd_extra/filing_dates/2014/*.parquet'))[0]); print(fd.doc_type.unique()[:20]); print(fd.uploaded_at.dt.hour.describe())
g=pd.read_csv(R+'ext_ownership/upstream_tsd/data/meta/foreign_holding/foreign_holding_2014.csv.gz',dtype={'stock_id':str}); print(g.head(2).T); print(g.date.unique()[:3])
p=pd.read_parquet(sorted(glob.glob(R+'tsd_extra/per_twse/2016/*.parquet'))[0]); print(p[p.code=='2330'].head(2))
