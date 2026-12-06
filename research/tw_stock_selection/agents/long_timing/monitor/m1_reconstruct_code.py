# MON-24：從研究員 transcript 重建程式各版本，核對 CODE sha（1fc83f31 乾跑1版、a95d0a13 正式版）
import json, hashlib, subprocess, sys, os, re
J = '/root/.claude/projects/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/subagents/agent-a31eee56874f9ac7a.jsonl'
W = '/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon24/recon'
os.makedirs(W, exist_ok=True)
calls = []
for l in open(J):
    d = json.loads(l)
    if d.get('type') != 'assistant': continue
    for c in d['message'].get('content', []):
        if c.get('type') == 'tool_use':
            calls.append((d['timestamp'][11:19], c['name'], c['input']))
fn = os.path.join(W, 'run_long_timing.py')
for ts, nm, inp in calls:
    if nm == 'Write' and inp['file_path'].endswith('run_long_timing.py'):
        open(fn, 'w').write(inp['content']); print(ts, 'Write', hashlib.sha256(open(fn,'rb').read()).hexdigest()[:8])
    if nm == 'Edit' and inp.get('file_path','').endswith('run_long_timing.py'):
        s = open(fn).read(); assert s.count(inp['old_string']) == 1; open(fn,'w').write(s.replace(inp['old_string'], inp['new_string']))
        print(ts, 'Edit', hashlib.sha256(open(fn,'rb').read()).hexdigest()[:8])
    if nm == 'Bash' and "Path('run_long_timing.py')" in inp['command'] and 'write_text' in inp['command']:
        cmd = inp['command']
        m = re.search(r"python3 -I -B - <<'EOF'\n(.*?)\nEOF", cmd, re.S)
        subprocess.run([sys.executable, '-I', '-B', '-'], input=m.group(1), text=True, cwd=W, check=True)
        h = hashlib.sha256(open(fn,'rb').read()).hexdigest(); print(ts, 'patch', h)
        import shutil; shutil.copy(fn, os.path.join(W, f'v_{h[:8]}.py'))
final = hashlib.sha256(open(fn,'rb').read()).hexdigest()
real = hashlib.sha256(open('/home/user/-/research/tw_stock_selection/agents/long_timing/run_long_timing.py','rb').read()).hexdigest()
print('final recon', final, 'equals current file', final == real)
