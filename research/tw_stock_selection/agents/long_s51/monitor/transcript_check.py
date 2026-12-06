"""MON-15：從研究員 transcript 列出 LONG-S51 的所有工具呼叫（時間、指令前 300 字）與 Write 內容 sha256，核對 PREREG／程式只寫一次、乾跑與探查時點。"""
import json, hashlib
TX = '/root/.claude/projects/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/subagents/agent-a2d9a484886e5ec22.jsonl'
for l in open(TX):
    e = json.loads(l); m = e.get('message', {})
    if not isinstance(m.get('content'), list):
        continue
    for c in m['content']:
        if c.get('type') != 'tool_use':
            continue
        i = c['input']; ts = e.get('timestamp', '')[11:19]
        if c['name'] == 'Write':
            print(ts, 'Write', i['file_path'], hashlib.sha256(i['content'].encode()).hexdigest())
        elif c['name'] == 'Edit':
            print(ts, 'Edit', i['file_path'], repr(i['old_string'][:120]))
        else:
            print(ts, c['name'], str(i.get('command', i))[:300].replace('\n', ' | '))
