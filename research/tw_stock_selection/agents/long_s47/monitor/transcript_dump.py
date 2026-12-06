#!/usr/bin/env python3
"""MON-32：把研究員 transcript（agent-a0eab9c5994b27217.jsonl）整理成時間軸：每個工具呼叫的時間、輸入（截斷）、結果（截斷）。只讀。"""
import json, sys
from pathlib import Path
F = Path('/root/.claude/projects/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/subagents/agent-a0eab9c5994b27217.jsonl')
OUT = Path(__file__).resolve().parent / 'transcript_timeline.txt'
L = [json.loads(x) for x in F.open()]
res = {}
for e in L:
    c = e.get('message', {}).get('content')
    if isinstance(c, list):
        for b in c:
            if b.get('type') == 'tool_result':
                cc = b.get('content')
                if isinstance(cc, list):
                    cc = '\n'.join(x.get('text', '') for x in cc if isinstance(x, dict))
                res[b['tool_use_id']] = (e.get('timestamp'), str(cc))
lines = []
first = L[0]['message']['content']
lines.append('PROMPT ' + str(L[0].get('timestamp')) + '\n' + (first if isinstance(first, str) else json.dumps(first, ensure_ascii=False)))
NIN = int(sys.argv[1]) if len(sys.argv) > 1 else 600
NOUT = int(sys.argv[2]) if len(sys.argv) > 2 else 600
for e in L:
    c = e.get('message', {}).get('content')
    if e.get('type') == 'assistant' and isinstance(c, list):
        for b in c:
            if b.get('type') == 'tool_use':
                inp = b['input']
                s = inp.get('command') or inp.get('file_path') or json.dumps(inp, ensure_ascii=False)
                if b['name'] in ('Write', 'Edit'):
                    s = f"{inp.get('file_path')} | " + json.dumps({k: v for k, v in inp.items() if k != 'file_path'}, ensure_ascii=False)
                r = res.get(b['id'], ('?', ''))
                lines.append(f"\n### {e.get('timestamp')} {b['name']}  (result {r[0]})\nIN: {s[:NIN]}\nOUT: {r[1][:NOUT]}")
            elif b.get('type') == 'text' and b.get('text', '').strip():
                lines.append(f"\n--- {e.get('timestamp')} TEXT: {b['text'][:NOUT]}")
OUT.write_text('\n'.join(lines))
print(OUT, len(lines))
