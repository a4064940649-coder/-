import json,sys
f=sys.argv[1]; want=sys.argv[2:]
for line in open(f):
    try: d=json.loads(line)
    except: continue
    ts=d.get('timestamp','')
    if not any(ts.startswith(w) for w in want): continue
    c=d.get('message',{}).get('content')
    if isinstance(c,str): print(ts,'TEXT',c); continue
    for b in c or []:
        if b.get('type')=='tool_use': print(ts,'USE',json.dumps(b['input'],ensure_ascii=False))
        elif b.get('type')=='tool_result':
            cc=b.get('content')
            if isinstance(cc,list): cc=' '.join(x.get('text','') for x in cc if isinstance(x,dict))
            print(ts,'RES',cc)
        elif b.get('type')=='text': print(ts,'TXT',b['text'])
