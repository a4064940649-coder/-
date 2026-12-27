#!/usr/bin/env python3
"""S-ROUND100 輸入核對：載入 S108 引擎、跑一次既有對照（100 萬、位移 0），列出實際開過的輸入檔與雜湊。不跑任何湊法、不寫正式快取。用法：python3 -I -B check_s108_inputs.py <全新的暫存資料夾>"""
import sys,os,json,time,hashlib,resource
R='/home/user/-/research/tw_stock_selection'; T=sys.argv[1]; os.makedirs(T); from pathlib import Path
op=set(); sys.addaudithook(lambda e,a: op.add(str(a[0])) if e=='open' and isinstance(a[0],(str,Path)) else None)
t=time.time(); sys.path.insert(0,R+'/agents/s108_whole_lot_flex'); import s108lib as L, numpy as np, pandas as pd
for m,a in ((L.s19lib,'S19'),(L.s10lib,'S10'),(L.s9lib,'S9'),(L.s8lib,'S8'),(L.s7lib,'S7'),(L.s6lib,'S6'),(L.s5lib,'S5'),(L.s4lib,'S4'),(L.s3lib,'S3'),(L.s2lib,'S2'),(L.stlib,'S1'),(L.cslib,'TMP')): setattr(m,a,Path(T))
P,U,RT=L.load(); S=L.signal(P,U,RT,0); nav,lg,st=L.sim_official(P,S,U)
D0,DE=P.IDX[P.t0],P.IDX[-1]; D19=P.IDX[P.IDX<pd.Timestamp('2019-01-01')][-1]
ref=pd.read_csv('/home/user/-/xq_scripts/site/navs_official.csv.gz',index_col=0,parse_dates=True)['E0|W10_70']
n=int((lg['why']!='open_end').sum()); a=L.stlib.cagr(nav,D19,DE); b=L.stlib.cagr(nav,D0,DE)
print('對照驗收', abs(a-L.TARGET['since2019'])<1e-9, abs(b-L.TARGET['full'])<1e-9, n==L.TARGET['n_closed'], '淨值最大差', float((nav.round(2)-ref).abs().max()), '止日',DE.date(), round(time.time()-t,1),'秒', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024,'MB')
f=[p for p in sorted(op) if os.path.isfile(p) and not p.endswith(('.py','.pyc','.so','.pth')) and not p.startswith(('/usr','/proc','/etc','/sys','/root','/opt',T))]
g={}
for p in f: g.setdefault(os.path.dirname(p) if 'twt49u' not in p else R+'/raw/twt49u/twse-exright/*',[]).append(p)
for d,v in g.items(): print(d,len(v),[(os.path.basename(x),hashlib.sha256(open(x,'rb').read()).hexdigest()[:12]) for x in v[:4]])
