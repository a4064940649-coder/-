# MON-25：抽出研究員 transcript 的工具呼叫（時間、工具、指令／檔案前 N 字）與工具結果前 300 字（沿用 MON-23 寫法）
import json, sys
p = sys.argv[1]
for ln in open(p, encoding='utf-8'):
    try: o = json.loads(ln)
    except Exception: continue
    ts = o.get('timestamp', '')[11:19]
    m = o.get('message') or {}
    c = m.get('content')
    if not isinstance(c, list): continue
    for x in c:
        if x.get('type') == 'tool_use':
            inp = x.get('input', {})
            s = inp.get('command') or inp.get('file_path') or json.dumps(inp, ensure_ascii=False)
            if x['name'] in ('Write', 'Edit'):
                s = f"{inp.get('file_path')} len={len(inp.get('content', '') or inp.get('new_string', ''))}"
            print(f'{ts} USE {x["name"]}: {s[:int(sys.argv[2]) if len(sys.argv)>2 else 400]}')
        elif x.get('type') == 'tool_result':
            cc = x.get('content')
            if isinstance(cc, list): cc = ' '.join(y.get('text', '') for y in cc if isinstance(y, dict))
            print(f'{ts} RES: {str(cc)[:300]!r}')
