# MON-27 m0：抽研究員 transcript（agent ae5433f108faa95dc）的工具呼叫時間與指令（A2b）。輸出 m0_out.txt。
import json
f = '/root/.claude/projects/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/subagents/agent-ae5433f108faa95dc.jsonl'
out = open('/home/user/-/research/tw_stock_selection/agents/long_s14/monitor/m0_out.txt', 'w')
for line in open(f):
    d = json.loads(line); ts = d.get('timestamp', ''); c = d.get('message', {}).get('content')
    if isinstance(c, list):
        for x in c:
            if x.get('type') == 'tool_use':
                inp = x['input']
                s = (x['name'] + ' ' + inp.get('file_path', '')) if x['name'] in ('Write', 'Edit') else (inp.get('command') or json.dumps(inp, ensure_ascii=False))
                out.write(f"{ts} {x['name']}: {s[:300]!r}\n")
