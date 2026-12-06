# MON-28: 研究員 transcript 逐筆工具呼叫摘要（A2、A2b、A2c）
import json,sys
P='/root/.claude/projects/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/subagents/agent-ac2500cac8b70b6b2.jsonl'
res={}
rows=[json.loads(l) for l in open(P)]
for r in rows:
    m=r.get('message',{})
    if isinstance(m.get('content'),list):
        for c in m['content']:
            if c.get('type')=='tool_result':
                cc=c.get('content')
                if isinstance(cc,list): cc=' '.join(x.get('text','') for x in cc if isinstance(x,dict))
                res[c['tool_use_id']]=str(cc)
n=0
for r in rows:
    m=r.get('message',{})
    if r.get('type')=='assistant' and isinstance(m.get('content'),list):
        for c in m['content']:
            if c.get('type')=='tool_use':
                n+=1
                inp=c['input']
                s=inp.get('command') or inp.get('file_path') or json.dumps(inp,ensure_ascii=False)
                if c['name'] in('Write',): s='WRITE '+inp['file_path']+' len=%d'%len(inp.get('content',''))
                if c['name']=='Edit': s='EDIT '+inp['file_path']+' OLD:'+inp['old_string'][:300]+' NEW:'+inp['new_string'][:300]
                print('#%d %s %s\n  IN: %s'%(n,r.get('timestamp'),c['name'],s[:int(sys.argv[1]) if len(sys.argv)>1 else 600]))
                o=res.get(c['id'],'')
                print('  OUT(%d): %s'%(len(o),o[:int(sys.argv[2]) if len(sys.argv)>2 else 400].replace('\n',' | ')))
