# 稽核部黑箱測試：v7 遇到前月留白。只看結束碼、寫出的列、v7 自己印的訊息；不讀 v7 原始碼。資料為合成延伸。
import csv,glob,gzip,shutil,subprocess,sys,json
from pathlib import Path
import numpy as np,pandas as pd
RS=Path('/home/user/-/research/tw_stock_selection');MIX=RS/'agents/mix05';W=Path(sys.argv[1])
ROOT=RS/'raw/tsd_extra/daily';TS=W/'tsd';CUT=pd.Timestamp('2026-12-04')
for y in('2025','2026'):shutil.copytree(ROOT/y,TS/y,ignore=shutil.ignore_patterns('*.tsv','SHA256SUMS'))
(TS/'2027').mkdir()
dt=lambda x:pd.to_datetime(x['date'].astype(str).str[:10])
x12=pd.read_parquet(TS/'2026/2026-12.parquet');x12=x12[dt(x12)<=CUT].copy();tmpl=x12[dt(x12)==CUT]
off27=[l.strip() for l in open(RS/'agents/c4b/calendar/trading_days_2027_v20261226.txt') if l.strip()[:4]=='2027']
syn=[d for d in pd.bdate_range('2026-12-07','2026-12-31') if str(d.date())!='2026-12-25']+[pd.Timestamp(d) for d in off27 if d<='2027-03-03']
FZ=RS/'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv';raw=FZ.read_bytes();fz=pd.read_csv(FZ,parse_dates=['date']).set_index('date')['adj']
off=pd.read_csv(RS/'raw/e50_tr_official/etf_0050_tr.csv',parse_dates=['date']).set_index('date')['adj']
e=off[(off.index>fz.index[-1])&(off.index<=CUT)].copy();assert e.index[-1]==CUT
c0=float(tmpl[tmpl.code.astype(str)=='0050'].close.iloc[0]);EX,DIV=pd.Timestamp('2027-01-21'),1.2;g=np.random.default_rng(460);add=[];pc=None
for d in syn:
    y=tmpl.copy();y['date']=d.date();b=c0-DIV if d==EX else c0
    if d==EX:pc=c0
    c=round(b*(1+g.normal(.001,.012)),2);o=round(b*(1+g.normal(0,.004)),2);m=y.code.astype(str)=='0050'
    y.loc[m,['open','high','low','close','change']]=[o,max(o,c),min(o,c),c,0. if d==EX else round(c-c0,2)]
    e.loc[d]=float(e.iloc[-1])*c/b;c0=c;add.append(y)
A=pd.concat([x12]+add,ignore_index=True);A['_d']=dt(A)
td=[l.strip() for l in open(RS/'raw/ext_ownership/trading_days.txt') if l.strip()];alls=['2026-12-04']+[str(d.date()) for d in syn]
TW=W/'twt';(TW/'2026').mkdir(parents=True);(TW/'2027').mkdir()
for m in('2026-11','2026-12'):shutil.copy(RS/f'raw/twt49u/twse-exright/2026/{m}.csv.gz',TW/'2026')
for m in('2027-01','2027-02','2027-03'):
    L=['date,code,prev_close,ref_price,value,type',f'{m}-05,1101,24.05,23.25,0.8,息']
    if m=='2027-01':L.append(f'2027-01-21,0050,{pc!r},{round(pc-DIV,2)!r},{DIV},息')
    (TW/'2027'/f'{m}.csv.gz').write_bytes(gzip.compress(('\n'.join(L)+'\n').encode()))
EV=W/'ev.csv';EV.write_bytes((RS/'raw/e50_tr_official/etf_0050_events.csv').read_bytes()+f'2027-01-21,息,{pc!r},{round(pc-DIV,2)!r},{DIV},{pc/(pc-DIV)!r},兩者相同,1\n'.encode())
def mc(v,month,upto,trk):
    u=pd.Timestamp(upto);x=A[A._d<=u]
    for f in TS.glob('2027/*'):f.unlink()
    for m,q in x.groupby(x._d.dt.strftime('%Y-%m')):q.drop(columns='_d').reset_index(drop=True).to_parquet(TS/m[:4]/f'{m}.parquet',index=False)
    E=W/f'e50_{upto}.csv';E.write_bytes(raw+''.join(f'{d.date()},{float(z)!r}\n' for d,z in e[e.index<=u].items()).encode())
    X=W/f'cross_{upto}.txt';X.write_text(''.join(d+'\n' for d in sorted(set(td)|{z for z in alls if z<=upto})))
    ps=[]
    for f in sorted(TS.glob('*/*.parquet')):
        if f.stem>='2026-10':q=pd.read_parquet(f);ps.append(q[(q.code.astype(str)=='0050')&(q.market=='twse')])
    q=pd.concat(ps);O=W/f'ohlc_{upto}.csv'
    O.write_text('date,open,high,low,close\n'+''.join(f'{str(r.date)[:10]},{float(r.open)!r},{float(r.high)!r},{float(r.low)!r},{float(r.close)!r}\n' for r in q.itertuples() if str(r.date)[:10]>='2026-10-23'))
    a=['python3','-I','-B','-W','ignore',f'forward/{v}/monthly_check_{v}.py','--month',month,'--e50',E,'--tracker',trk,'--calendar',TS,'--cross-calendar',X,'--tsd-daily',TS,'--now-utc',upto+'T12:00:00Z']
    if upto!='2026-12-31':a+=['--ohlc',O]
    a+=['--twt-dir',TW] if v=='v7' else []
    p=subprocess.run([str(i) for i in a],cwd=MIX,capture_output=True,text=True,timeout=1800);return p.returncode,(p.stdout+p.stderr).strip()
rows=lambda p:list(csv.DictReader(open(p,encoding='utf-8'))) if Path(p).exists() else []
sh=lambda p:[(r['row_type'],r['decision_date'],r['prev_decision_date'],r['tool_version']) for r in rows(p)]
def go(tag,v,m,up,t):
    b=t.read_bytes() if t.exists() else b'';rc,o=mc(v,m,up,t);a=t.read_bytes() if t.exists() else b''
    print(f'\n[{tag}] {v} --month {m}（{up} 晚） rc={rc} 舊列不變={a.startswith(b)} 新增位元組={len(a)-len(b)}\n   帳本：{sh(t)}\n   訊息：'+'\n        '.join(x[:330] for x in o.splitlines()[-6:]),flush=True);return rc
C,E0,G,G5=[W/f'{n}.csv' for n in('control','empty','gap','gap_v5')]
go('對照','v7','2026-12','2027-01-04',C);shutil.copy(C,G);go('對照','v7','2027-01','2027-02-01',C);go('對照','v7','2027-02','2027-03-02',C)
go('情形一 帳本空白','v7','2027-02','2027-03-02',E0)
go('情形二 缺2027-01（v7列）','v7','2027-02','2027-03-02',G)
go('情形二 前置 v5 寫12月','v5','2026-12','2026-12-31',G5);go('情形二 缺2027-01（v5列、無執行列）','v7','2027-02','2027-03-02',G5)
pick=lambda p:[r for r in rows(p) if r['decision_date']=='2027-02-26']
for n,p in(('空白',E0),('缺月v7',G),('缺月v5',G5)):
    d=[(a['row_type'],k) for a,b in zip(pick(C),pick(p)) for k in a if a[k]!=b[k]];print(n,'與對照 2 月列',len(pick(C)),len(pick(p)),'不同欄',d)
go('重跑 空白','v7','2027-02','2027-03-02',E0);go('重跑 缺月','v7','2027-02','2027-03-02',G)
go('事後手動補 缺月','v7','2027-01','2027-03-02',G);go('事後手動補 空白','v7','2026-12','2027-03-02',E0)
