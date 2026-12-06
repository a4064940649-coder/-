#!/usr/bin/env python3
"""MON-31 D1：把 FINDINGS.txt 每個數字拿去 results.json（及 run_log.txt）找。python3 -I -B findings_numbers.py → findings_numbers.json
比對法：results.json 所有數值 v（含 dict 鍵中的數字）展開成 v、v×100 在 0～4 位小數四捨五入的字串；整數另加千分位；數字取絕對值比對（FINDINGS 用 −）。"""
import json, re
from pathlib import Path
HERE = Path(__file__).resolve().parent; S45 = HERE.parent
R = json.loads((S45 / 'results.json').read_text())
txt = (S45 / 'FINDINGS.txt').read_text()
logtxt = (S45 / 'run_log.txt').read_text()
cand = set()
def add(v):
    for x in (v, v * 100):
        for d in range(0, 5):
            s = f'{abs(x):.{d}f}'; cand.add(s)
            if d == 0:
                cand.add(f'{abs(round(x)):,}')
        cand.add(f'{abs(x):,.2f}')
def walk(o):
    if isinstance(o, dict):
        for k, v in o.items():
            for m in re.findall(r'\d+(?:\.\d+)?', str(k)):
                add(float(m))
            walk(v)
    elif isinstance(o, list):
        for v in o: walk(v)
    elif isinstance(o, bool):
        pass
    elif isinstance(o, (int, float)):
        add(float(o))
    elif isinstance(o, str):
        for m in re.findall(r'\d+(?:\.\d+)?', o):
            add(float(m))
walk(R)
for m in re.findall(r'\d[\d,]*(?:\.\d+)?', logtxt):
    cand.add(m)
miss = []
for ln, line in enumerate(txt.splitlines(), 1):
    for m in re.finditer(r'\d[\d,]*(?:\.\d+)?', line):
        s = m.group(0).rstrip(',')
        if s in cand or s.replace(',', '') in cand:
            continue
        miss.append(dict(line=ln, num=s, ctx=line.strip()[:160]))
(HERE / 'findings_numbers.json').write_text(json.dumps(dict(n_missing=len(miss), missing=miss), ensure_ascii=False, indent=1))
print(len(miss))
for x in miss:
    print(x['line'], x['num'], '|', x['ctx'][:110])
