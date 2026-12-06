# MON-D04: 由原檔 mtime 重建請求時間線（不連網、只讀）
import os, sys, json, datetime as dt
from pathlib import Path
R = Path('/home/user/-/research/tw_stock_selection/raw')
T0 = dt.datetime(2026,12,6,2,44).timestamp()
ev = []
for base in [R/'ext_tpex_hist/raw_dl', R/'ext_ownership/tpex_qfii_daily', R/'ext_tpex_hist/logs', R/'ext_ownership']:
    for p in base.rglob('*') if base.name!='ext_ownership' else base.glob('*'):
        if p.is_file() and p.stat().st_mtime >= T0:
            ev.append((p.stat().st_mtime, str(p.relative_to(R))))
ev = sorted(set(ev))
def win(a,b,sub):
    return [(t,p) for t,p in ev if a<=t<=b and sub in p]
out = {}
fmt = lambda t: dt.datetime.utcfromtimestamp(t).strftime('%H:%M:%S.%f')[:-3]
# qfii runs
for name,a,b in [('dl03_2017',dt.datetime(2026,12,6,2,46),dt.datetime(2026,12,6,2,52)),('run2',dt.datetime(2026,12,6,3,0),dt.datetime(2026,12,6,5,0)),('run3',dt.datetime(2026,12,6,5,30),dt.datetime(2026,12,6,6,30))]:
    w = [x for x in win(a.timestamp(),b.timestamp(),'tpex_qfii_daily/') ]
    files = [x for x in w if x[1].endswith('.json.gz')]
    ts = [t for t,_ in files]
    gaps = [ts[i+1]-ts[i] for i in range(len(ts)-1)]
    big = [(fmt(ts[i]),files[i][1].split('/')[-1],fmt(ts[i+1]),files[i+1][1].split('/')[-1],round(gaps[i],1)) for i in range(len(gaps)) if gaps[i]>12]
    out[name] = dict(n_files=len(files), first=fmt(ts[0]) if ts else None, last=fmt(ts[-1]) if ts else None,
        first_file=files[0][1] if files else None, last_file=files[-1][1] if files else None,
        min_gap=round(min(gaps),2) if gaps else None, p01_gap=round(sorted(gaps)[len(gaps)//100],2) if gaps else None,
        n_gap_lt4=sum(g<4 for g in gaps), big_gaps=big[:40], n_big=len(big),
        other=[(fmt(t),p) for t,p in w if not p.endswith('.json.gz')])
# inst / exright
for name,sub in [('inst_probe','raw_dl/inst_probe'),('inst','raw_dl/inst/'),('exright','raw_dl/exright')]:
    w=[x for x in ev if sub in x[1]]
    ts=[t for t,_ in w]; gaps=[round(ts[i+1]-ts[i],2) for i in range(len(ts)-1)]
    out[name]=dict(n=len(w), items=[(fmt(t),p.split('/')[-1]) for t,p in w], gaps=gaps)
# anything after run3 log mtime
l3 = (R/'ext_tpex_hist/logs/qfii_run3.log').stat().st_mtime
out['run3_log_mtime']=fmt(l3)
out['after_run3_log']=[(fmt(t),p) for t,p in ev if t>l3]
# all files touched in data dirs after 05:39:07 anywhere under raw (data only)
late=[]
for p in R.rglob('*'):
    try:
        if p.is_file() and p.stat().st_mtime>l3 and ('raw_dl' in str(p) or 'tpex_qfii_daily' in str(p)):
            late.append(str(p.relative_to(R)))
    except Exception: pass
out['late_raw_files']=late
json.dump(out, open(Path(__file__).with_name('out_d01.json'),'w'), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1)[:9000])
