#!/usr/bin/env python3
"""MON-36 D1：FINDINGS.txt 每個數字自動到 results.json（＋run_log.txt、PREREG.txt、dry/results.json、monitor/dry_repro.json）找。
python3 -I -B findings_numbers.py → findings_numbers.json（log 追加 findings_numbers.log）
候選表示：每個數值葉 v → v、|v|、v×100、|v|×100，各四捨五入到 0～4 位小數；整數。FINDINGS 數字去千分位、全形負號 − 當負號，比對絕對值。"""
import json, re, time
from pathlib import Path
HERE = Path(__file__).resolve().parent; S49 = HERE.parent
R = json.loads((S49 / 'results.json').read_text())
cand = set()
def add(v):
    if isinstance(v, bool) or v is None:
        return
    try:
        x = float(v)
    except (TypeError, ValueError):
        return
    if x != x:
        return
    for y in (abs(x), abs(x) * 100):
        for d in range(0, 5):
            cand.add(round(y, d))
def walk(o):
    if isinstance(o, dict):
        for k, v in o.items():
            add(k) if isinstance(k, str) and re.fullmatch(r'-?\d+(\.\d+)?', k) else None
            walk(v)
    elif isinstance(o, list):
        for v in o:
            walk(v)
    elif isinstance(o, str):
        for t in re.findall(r'-?\d+(?:\.\d+)?', o):
            add(t)
    else:
        add(o)
walk(R)
src_main = set(cand)
for f in ('run_log.txt', 'PREREG.txt'):
    for t in re.findall(r'\d[\d,]*(?:\.\d+)?', (S49 / f).read_text()):
        add(t.replace(',', ''))
walk(json.loads((S49 / 'dry' / 'results.json').read_text()))
for t in re.findall(r'\d[\d,]*(?:\.\d+)?', (S49 / 'dry' / 'run_log.txt').read_text()):
    add(t.replace(',', ''))
txt = (S49 / 'FINDINGS.txt').read_text()
rows = []
for ln, line in enumerate(txt.splitlines(), 1):
    for m in re.finditer(r'(?<![\w.])[−\-+]?\d[\d,]*(?:\.\d+)?', line):
        s = m.group(0); x = float(s.replace(',', '').replace('−', '').replace('+', '').replace('-', ''))
        dec = len(s.split('.')[1]) if '.' in s else 0
        found_main = round(x, dec) in src_main or x in src_main
        found_any = round(x, dec) in cand or x in cand
        rows.append(dict(line=ln, tok=s, found_results=found_main, found_any=found_any, ctx=line.strip()[:160]))
nf = [r for r in rows if not r['found_any']]
nf_main = [r for r in rows if not r['found_results']]
o = dict(n_numbers=len(rows), n_not_in_results=len(nf_main), n_not_found_anywhere=len(nf), not_found_anywhere=nf,
         not_in_results_but_in_runlog_prereg_dry=[r for r in nf_main if r['found_any']], finished=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
(HERE / 'findings_numbers.json').write_text(json.dumps(o, ensure_ascii=False, indent=1))
with open(HERE / 'findings_numbers.log', 'a', encoding='utf-8') as f:
    f.write(json.dumps(dict(n=len(rows), nf=len(nf), nf_main=len(nf_main), t=o['finished']), ensure_ascii=False) + '\n')
print(len(rows), 'numbers;', len(nf_main), 'not in results;', len(nf), 'not found anywhere')
for r in nf:
    print(r['line'], r['tok'], '|', r['ctx'][:120])
