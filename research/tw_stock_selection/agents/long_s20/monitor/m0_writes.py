import json,sys
f=sys.argv[1]
for line in open(f):
    try: d=json.loads(line)
    except: continue
    for b in (d.get('message',{}).get('content') or []):
        if isinstance(b,dict) and b.get('type')=='tool_use' and b['name']=='Write':
            p=b['input']['file_path']; 
            open('w_'+d['timestamp'][11:19].replace(':','')+'_'+p.split('/')[-1],'w').write(b['input']['content'])
