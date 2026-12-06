# MON-28: 重建研究員 run_long_s11.py／PREREG.txt 的寫入史，與現檔比對（A2、A2c）
import json,re,hashlib,subprocess,sys
P='/root/.claude/projects/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/subagents/agent-ac2500cac8b70b6b2.jsonl'
D='/home/user/-/research/tw_stock_selection/agents/long_s11/'
uses=[]
for l in open(P):
    r=json.loads(l); m=r.get('message',{})
    if r.get('type')=='assistant' and isinstance(m.get('content'),list):
        for c in m['content']:
            if c.get('type')=='tool_use': uses.append((r['timestamp'],c))
code=None; prereg=None; versions=[]
for ts,c in uses:
    i=c['input']
    if c['name']=='Write' and i['file_path'].endswith('run_long_s11.py'): code=i['content']; versions.append((ts,'write',hashlib.sha256(code.encode()).hexdigest()))
    if c['name']=='Write' and i['file_path'].endswith('PREREG.txt'): prereg=i['content']
    if c['name']=='Bash' and "p='run_long_s11.py'" in i.get('command',''):
        cmd=i['command']
        py=cmd.split("<<'EOF'\n",1)[1].split('\nEOF',1)[0]
        # 用研究員的替換腳本在記憶體字串上執行（只做字串替換，不碰檔案）
        g={'__builtins__':__builtins__}
        src=py.replace("s=open(p,encoding='utf-8').read()","s=CODE").replace("open(p,'w',encoding='utf-8').write(s)","OUT.append(s)")
        OUT=[]; exec(src,{'CODE':code,'OUT':OUT})
        code=OUT[-1]; versions.append((ts,'edit',hashlib.sha256(code.encode()).hexdigest()))
for v in versions: print(v)
cur=open(D+'run_long_s11.py',encoding='utf-8').read()
print('final reconstructed == current file:', code==cur, hashlib.sha256(cur.encode()).hexdigest())
for n in ('run_long_s11_dry1.py','run_long_s11_dry2.py'):
    s=open('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/long_s11/'+n,encoding='utf-8').read()
    print(n, hashlib.sha256(s.encode()).hexdigest(), 'in versions:', any(hashlib.sha256(s.encode()).hexdigest()==v[2] for v in versions))
# PREREG: Write 內容 + sed 補 probe_log sha
pre=prereg.replace('ref  probe_log.txt（＝scratchpad/long_s11/probe3.txt）','ref  probe_log.txt f324233ae25353f400058449432286e1a22abc43732da62cbe211dc9385c50e5（＝scratchpad/long_s11/probe3.txt）')
curp=open(D+'PREREG.txt',encoding='utf-8').read()
print('PREREG write+sed == current:', pre==curp)
