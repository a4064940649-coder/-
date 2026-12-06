# MON-19 C1：nav_main 原版／STD 主路徑 vs long_base_v3/base_daily_v3.csv.gz navC。python3 -I -B m6_base.py
import pandas as pd
A='/home/user/-/research/tw_stock_selection/agents/'
b=pd.read_csv(A+'long_base_v3/base_daily_v3.csv.gz',index_col=0,parse_dates=True)['navC']
n=pd.read_csv(A+'long_s17/nav_main.csv.gz',index_col=0,parse_dates=True)
for c in ('base_v3_W10_70_nohook','STD|W10_70'):
    x=n[c]; print(c,'same dates',x.index.equals(b.index),len(x),'max abs diff',float((x-b).abs().max()),'diff at cents',int(((x.round(2)-b.round(2)).abs()>0).sum()),'final',x.iloc[-1])
