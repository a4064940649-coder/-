# MON-29: transcript timeline for agent a8bd6fc002c638842 (read-only)
import json,sys
P='/root/.claude/projects/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/subagents/agent-a8bd6fc002c638842.jsonl'
n=0
for line in open(P):
    e=json.loads(line); n+=1
    ts=e.get('timestamp','')[11:19]
    m=e.get('message',{})
    c=m.get('content')
    if isinstance(c,str):
        print(n,ts,e.get('type'),'TEXT',c[:300].replace('\n',' | ')); continue
    for b in c or []:
        t=b.get('type')
        if t=='tool_use':
            inp=b['input']; s=inp.get('command') or inp.get('file_path') or json.dumps(inp,ensure_ascii=False)
            if b['name'] in('Write',): s='WRITE '+inp.get('file_path','')+' len=%d'%len(inp.get('content',''))
            if b['name']=='Edit': s='EDIT '+inp.get('file_path','')+' OLD='+inp.get('old_string','')[:150]+' NEW='+inp.get('new_string','')[:150]
            print(n,ts,'USE',b['name'],str(s)[:int(sys.argv[1]) if len(sys.argv)>1 else 400].replace('\n',' | '))
        elif t=='tool_result':
            cc=b.get('content'); 
            if isinstance(cc,list): cc=' '.join(x.get('text','') for x in cc if isinstance(x,dict))
            print(n,ts,'RES',str(cc)[:int(sys.argv[2]) if len(sys.argv)>2 else 200].replace('\n',' | '))
        elif t=='text':
            print(n,ts,'TXT',b['text'][:300].replace('\n',' | '))
