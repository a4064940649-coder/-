import json,sys
f=sys.argv[1]
out=[]
for line in open(f):
    try: d=json.loads(line)
    except: continue
    ts=d.get('timestamp','')
    m=d.get('message',{})
    c=m.get('content')
    if isinstance(c,str):
        out.append(f"{ts} [{d.get('type')}] TEXT {c[:300]!r}")
        continue
    for b in c or []:
        t=b.get('type')
        if t=='tool_use':
            out.append(f"{ts} USE {b['name']} {json.dumps(b['input'],ensure_ascii=False)[:400]}")
        elif t=='tool_result':
            cc=b.get('content')
            if isinstance(cc,list): cc=' '.join(x.get('text','') for x in cc if isinstance(x,dict))
            out.append(f"{ts} RES {str(cc)[:300]!r}")
        elif t=='text':
            out.append(f"{ts} TXT {b['text'][:300]!r}")
print('\n'.join(out))
