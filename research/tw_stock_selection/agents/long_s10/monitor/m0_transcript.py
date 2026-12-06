# 監控員 MON-22：把研究員 transcript 轉成可讀時間軸（只讀）
import json,sys
p=sys.argv[1]
for i,l in enumerate(open(p)):
    d=json.loads(l); ts=d.get('timestamp','')[11:19]; m=d.get('message',{})
    c=m.get('content')
    if isinstance(c,str): print(f"[{i}] {ts} {d.get('type')} TEXT: {c[:3000]}"); continue
    for b in c or []:
        t=b.get('type')
        if t=='text': print(f"[{i}] {ts} TEXT: {b['text'][:3000]}")
        elif t=='tool_use': print(f"[{i}] {ts} TOOL {b['name']}: {json.dumps(b['input'],ensure_ascii=False)[:2500]}")
        elif t=='tool_result':
            cc=b.get('content'); s=cc if isinstance(cc,str) else ' '.join(x.get('text','') for x in cc if isinstance(x,dict))
            print(f"[{i}] {ts} RESULT: {s[:2500]}")
