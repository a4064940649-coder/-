#!/usr/bin/env python3
"""MON-20：印 transcript 指定時間的工具呼叫全文與其結果（前 N 字）。python3 -I -B m0b_detail.py <jsonl> HH:MM:SS[,..] [N]"""
import sys, json
p, want = sys.argv[1], set(sys.argv[2].split(',')); N = int(sys.argv[3]) if len(sys.argv) > 3 else 3000
ids = {}
for ln in open(p, encoding='utf-8'):
    try: o = json.loads(ln)
    except Exception: continue
    ts = o.get('timestamp', '')[11:19]
    c = (o.get('message') or {}).get('content')
    if not isinstance(c, list): continue
    for b in c:
        if b.get('type') == 'tool_use' and ts in want:
            ids[b['id']] = ts
            print('=== CALL', ts, b['name']); print(json.dumps(b['input'], ensure_ascii=False)[:N])
        if b.get('type') == 'tool_result' and b.get('tool_use_id') in ids:
            cc = b.get('content'); s = cc if isinstance(cc, str) else ' '.join(x.get('text', '') for x in cc if isinstance(x, dict))
            print('=== RESULT of', ids[b['tool_use_id']]); print(s[:N])
