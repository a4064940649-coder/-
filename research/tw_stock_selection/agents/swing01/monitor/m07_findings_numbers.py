#!/usr/bin/env python3
"""MON-34：FINDINGS.txt 每個數字是否能在 results.json（或其直接換算：×100、÷1萬、兩數差、run_log／data_check）找到。python3 -I -B m07_findings_numbers.py"""
import json, re
from pathlib import Path
HERE = Path(__file__).resolve().parent
res = json.load(open(HERE.parent / 'results.json'))
leaves = []
def walk(o):
    if isinstance(o, dict):
        for k, v in o.items():
            try: leaves.append(float(k))
            except Exception: pass
            walk(v)
    elif isinstance(o, list):
        for v in o: walk(v)
    elif isinstance(o, (int, float)) and not isinstance(o, bool):
        leaves.append(float(o))
walk(res)
cand = set()
def add(x):
    for m in (1, 100, 1e-4, 0.01):
        y = x * m
        for d in (0, 1, 2, 3):
            cand.add(round(abs(y), d))
for x in leaves: add(x)
# 兩數差（年化、回撤差 pp）：選中格與 0050、逐年
pp = []
for grp in ('cells', 'cells_x2'):
    for c, r in res[grp].items():
        for per in ('train', 'valid', 'full'):
            for k in ('CAGR', 'maxDD'):
                pp.append((r[per][k] - res['e0050'][per][k]) * 100)
sc = res['surge_combo']; pp += [(sc['combo']['valid']['maxDD'] - sc['surge']['valid']['maxDD']) * 100]
for x in pp:
    for d in (0, 1, 2): cand.add(round(abs(x), d))
txt = open(HERE.parent / 'FINDINGS.txt').read()
body = txt.split('七、檔案')[0]
nums = re.findall(r'(?<![\w.])[−-]?\d[\d,]*\.?\d*', body)
miss = []
for s in nums:
    v = float(s.replace(',', '').replace('−', '-'))
    if abs(v) in cand: continue
    if 1990 <= abs(v) <= 2030 or abs(v) in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 13, 15, 20, 40, 41, 50, 60, 100, 120, 245, 1000, 3000):
        continue   # 年份、規則常數
    miss.append(s)
from collections import Counter
print('FINDINGS 數字', len(nums), '個；找不到（排除年份與規則常數）', len(miss))
print(Counter(miss))
json.dump(dict(n=len(nums), missing=miss), open(HERE / 'out_m07_findings_numbers.json', 'w'), ensure_ascii=False, indent=1)
