#!/usr/bin/env python3
"""稽核部建議稿（未生效）：算處置名單下一次補試要等幾秒。只讀 runs.jsonl，不連網。
用法：python3 -I -B c4d_retry_wait.py <08:15|18:30|23:30> <runs.jsonl> [現在時刻 ISO，測試用]；印「秒數 時刻」或 STOP。"""
import json,sys,datetime as d
LIM={'08:15':'08:48','18:30':'19:04','23:30':'23:55'};MAXR={'08:15':3,'18:30':3,'23:30':2}
slot,now=sys.argv[1],d.datetime.now(d.timezone.utc) if len(sys.argv)<4 else d.datetime.fromisoformat(sys.argv[3])
T=d.timezone(d.timedelta(hours=8));day=now.astimezone(T).date().isoformat();key=day+'|'+slot
v=[r for r in map(json.loads,open(sys.argv[2])) if r['market']=='twse' and r.get('slot_key')==key and r.get('requested')]
if not v or v[-1].get('http')!='307' or v[-1].get('status')!='blocked' or len(v)>MAXR[slot]: print('STOP');sys.exit()
t=d.datetime.fromisoformat(v[-1]['received_utc'].replace('Z','+00:00'))+d.timedelta(seconds=610)
print('STOP' if t.astimezone(T).strftime('%H:%M:%S')>LIM[slot]+':00' or t.astimezone(T).date().isoformat()!=day else max(0,int((t-now).total_seconds())+1), t.astimezone(T).strftime('%H:%M:%S'))
