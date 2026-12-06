#!/usr/bin/env python3
"""MON-20：抽研究員 transcript 的工具呼叫（時間、工具、指令前 300 字）。python3 -I -B m0_transcript.py <jsonl>"""
import sys, json
p = sys.argv[1]
for ln in open(p, encoding='utf-8'):
    try: o = json.loads(ln)
    except Exception: continue
    ts = o.get('timestamp', '')
    msg = o.get('message') or {}
    c = msg.get('content')
    if not isinstance(c, list): continue
    for b in c:
        if b.get('type') == 'tool_use':
            inp = b.get('input', {})
            s = inp.get('command') or inp.get('file_path') or inp.get('pattern') or json.dumps(inp, ensure_ascii=False)
            extra = ''
            if b['name'] in ('Write', 'Edit'): extra = ' [' + str(len(json.dumps(inp, ensure_ascii=False))) + ' chars]'
            print(ts[11:19], b['name'], s.replace('\n', ' ⏎ ')[:300] + extra)
