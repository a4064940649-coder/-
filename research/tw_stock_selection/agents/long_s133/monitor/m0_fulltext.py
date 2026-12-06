# MON-29: print full text of selected transcript entries (argv = entry numbers)
import json,sys
P='/root/.claude/projects/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/subagents/agent-a8bd6fc002c638842.jsonl'
want=set(int(x) for x in sys.argv[1:])
for n,line in enumerate(open(P),1):
    if n not in want: continue
    e=json.loads(line); print('=====',n,e.get('timestamp'))
    for b in e['message']['content'] if not isinstance(e['message']['content'],str) else [{'type':'text','text':e['message']['content']}]:
        if b['type']=='tool_use': print('USE',json.dumps(b['input'],ensure_ascii=False,indent=0)[:20000])
        elif b['type']=='tool_result':
            cc=b.get('content')
            if isinstance(cc,list): cc='\n'.join(x.get('text','') for x in cc if isinstance(x,dict))
            print('RES',cc)
        elif b['type']=='text': print('TXT',b['text'])
