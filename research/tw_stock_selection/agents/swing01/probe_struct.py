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
