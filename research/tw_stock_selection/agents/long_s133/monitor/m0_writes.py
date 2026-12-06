# MON-29: rebuild run_long_s133.py / s133long.py / probe_signal.py / PREREG.txt from transcript Write + edits, compare sha with current
import json,hashlib
P='/root/.claude/projects/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/subagents/agent-a8bd6fc002c638842.jsonl'
W={}
for n,line in enumerate(open(P),1):
    e=json.loads(line); c=e.get('message',{}).get('content')
    if not isinstance(c,list): continue
    for b in c:
        if b.get('type')=='tool_use' and b['name']=='Write':
            W.setdefault(b['input']['file_path'].split('/')[-1],[]).append((n,b['input']['content']))
D='/home/user/-/research/tw_stock_selection/agents/long_s133/'
h=lambda s: hashlib.sha256(s.encode()).hexdigest()
for f in ['s133long.py','probe_signal.py','PREREG.txt','run_long_s133.py','FINDINGS.txt']:
    print(f,[(n,len(s),h(s)[:8]) for n,s in W.get(f,[])], 'current', hashlib.sha256(open(D+f,'rb').read()).hexdigest()[:8])
# PREREG sed
s=W['PREREG.txt'][-1][1].replace('立刻停、檔案不刪、在 PREREG 第十三節與 FINDINGS 逐字揭露。','立刻停、檔案不刪、在 PREREG 第十四節（修正紀錄）與 FINDINGS 逐字揭露。')
print('PREREG after sed',h(s)[:8])
r=W['run_long_s133.py'][-1][1]
v0=r
a="""                if not DRY or True:
                    NFLAG0 = dict(fl) if c == 'excl|FH|FH<=-0.5' else None
"""
b="""for c in CIDS[1:]:
    DESC[c].pop('_nflag', None) if c not in [x for x in JUD['v3_strict']['select']['picked'] if x.startswith('excl')] else None
"""
v1=v0.replace(a,'').replace(b,'')
print('v0 (08:01:57 write)',h(v0)[:8],' v1 (08:02:13, dry1)',h(v1)[:8])
v2=v1.replace("""        if r['signal'] in {p_['signal'] for p_ in picked}:""","""        if r['signal'] in {p_.split('|')[1] for p_ in picked}:""")
print('v2 (08:03:56, dry2+formal)',h(v2)[:8])
open('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon29_run_v1.py','w').write(v1)
open('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon29_run_v0.py','w').write(v0)
# NFLAG0 usages
import re
print('NFLAG0 occurrences in v0:',[m.start() for m in re.finditer('NFLAG0',v0)])
