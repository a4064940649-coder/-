# MON-17: list every tool call of the LONG-S67 researcher transcript with timestamps, and sha256 of Write contents
import json, sys, hashlib
p = sys.argv[1]
out = []
res = {}
calls = []
for line in open(p, encoding='utf-8'):
    d = json.loads(line)
    ts = d.get('timestamp', '')
    m = d.get('message', {})
    c = m.get('content')
    if not isinstance(c, list):
        continue
    for b in c:
        if b.get('type') == 'tool_use':
            calls.append((ts, b['id'], b['name'], b['input']))
        elif b.get('type') == 'tool_result':
            cc = b.get('content')
            if isinstance(cc, list):
                cc = '\n'.join(x.get('text', '') for x in cc if isinstance(x, dict))
            res[b['tool_use_id']] = (ts, str(cc))
for ts, i, name, inp in calls:
    rts, r = res.get(i, ('', ''))
    if name == 'Write':
        h = hashlib.sha256(inp.get('content', '').encode('utf-8')).hexdigest()
        desc = f"WRITE {inp.get('file_path')} sha={h} len={len(inp.get('content',''))}"
    elif name == 'Edit':
        desc = f"EDIT {inp.get('file_path')} old={inp.get('old_string','')[:200]!r} new={inp.get('new_string','')[:200]!r}"
    elif name == 'Bash':
        desc = 'BASH ' + inp.get('command', '')
    else:
        desc = name + ' ' + json.dumps(inp, ensure_ascii=False)[:400]
    print('=' * 100)
    print(ts, '->', rts, desc[:3000])
    print('--- RESULT:', r[:2500])
