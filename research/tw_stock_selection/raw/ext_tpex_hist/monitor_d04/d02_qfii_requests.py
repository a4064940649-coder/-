# MON-D04: 重建 fetch_tpex_qfii.py 第1/2輪實際請求清單（依程式日曆＋已存在檔），比對 log 筆數
import datetime as dt, json
from pathlib import Path
R = Path('/home/user/-/research/tw_stock_selection/raw/ext_ownership')
OUT = R/'tpex_qfii_daily'
cal = [l.strip() for l in (R/'trading_days.txt').read_text().split() if l.strip()]
c0 = dt.date.fromisoformat(cal[0])
def days(a,b):
    out=[dt.date.fromisoformat(x) for x in cal]; d=a
    while d<c0:
        if d.weekday()<5: out.append(d)
        d+=dt.timedelta(1)
    return sorted(x for x in set(out) if a<=x<=b)
empty=set((OUT/'_empty.txt').read_text().split())
T=lambda p: p.stat().st_mtime
r2a=dt.datetime(2026,12,6,3,0).timestamp(); r2b=dt.datetime(2026,12,6,5,0).timestamp()
r3a=dt.datetime(2026,12,6,5,30).timestamp()
res={'trading_days_first':cal[0]}
ds=days(dt.date(2007,5,2),dt.date(2017,10,5))[::-1]
run2=[];run3=[];pre=[];missing=[]
for d in ds:
    k=d.strftime('%Y%m%d'); p=OUT/str(d.year)/f'{k}.json.gz'
    if p.exists():
        t=T(p)
        (run2 if r2a<=t<=r2b else run3 if t>=r3a else pre).append((k,'file'))
    elif k in empty:
        run2.append((k,'empty?')) if k>='20121004' else run3.append((k,'empty?'))
    else:
        missing.append(k)
res['run2_files']=sum(1 for x in run2 if x[1]=='file'); res['run2_empty_inrange']=[x[0] for x in run2 if x[1]!='file']
res['run3_files']=sum(1 for x in run3 if x[1]=='file'); res['run3_empty']=[x[0] for x in run3 if x[1]!='file']
res['pre_existing_files_in_range']=len(pre)
res['first_missing_desc']=missing[:3]; res['n_missing']=len(missing)
f1=OUT/'2012/20120803.json.gz'; f0=OUT/'2012/20120801.json.gz'
res['gap_20120803_to_20120801_s']=round(T(f1)-T(f0),2) if f1.exists() and f0.exists() else None
res['gap_note']='fetch order desc: 0803 then 0802(empty) then 0801'
print(json.dumps(res,ensure_ascii=False,indent=1))
json.dump(res,open(Path(__file__).with_name('out_d02.json'),'w'),ensure_ascii=False,indent=1)
