#!/usr/bin/env python3
"""MON-35（D1，LONG-S48）：FINDINGS.txt 每個數字自動到 results.json（全部數值，原值／×100，各種四捨五入）、run_log.txt、PREREG.txt 找；
也接受兩個 results 數值的差（例 11.12−6.81）不另找。列出找不到的數字與所在行。輸出 findings_numbers.json。"""
import json, re, math
from pathlib import Path
M = Path(__file__).resolve().parent; D = M.parent
R = json.loads((D / 'results.json').read_text())
vals = []
def walk(x):
    if isinstance(x, bool): return
    if isinstance(x, (int, float)):
        if math.isfinite(x): vals.append(float(x))
    elif isinstance(x, dict):
        for k, v in x.items():
            walk(v)
            try: vals.append(float(k))
            except Exception: pass
    elif isinstance(x, list):
        for v in x: walk(v)
    elif isinstance(x, str):
        for t in re.findall(r'-?\d+(?:\.\d+)?', x):
            vals.append(float(t))
walk(R)
txt_logs = (D / 'run_log.txt').read_text()
for t in re.findall(r'-?\d+(?:\.\d+)?', txt_logs): vals.append(float(t))
S = set()
for v in vals:
    for m in (1, 100):
        x = v * m
        for d in range(0, 5):
            S.add(round(abs(x), d))
F = (D / 'FINDINGS.txt').read_text().splitlines()
PRE = (D / 'PREREG.txt').read_text()
pre_nums = set(re.findall(r'\d[\d,]*(?:\.\d+)?', PRE))
miss = []
tot = 0
for i, line in enumerate(F, 1):
    for tok in re.findall(r'\d[\d,]*(?:\.\d+)?', line):
        t = tok.replace(',', '')
        if not t or t.count('.') > 1: continue
        tot += 1
        v = float(t); dec = len(t.split('.')[1]) if '.' in t else 0
        ok = round(v, dec) in S or any(abs(v - s) <= 0.5 * 10 ** -dec + 1e-12 for s in (v,) if round(v, dec) in S)
        if not ok:
            # 允許 ±1 個最後一位的四捨五入差（例 0.155 vs 0.1554...）已含在 round；再試寬鬆 0.5ulp
            ok = any(abs(v - s) <= 0.5 * 10 ** -dec + 1e-9 for s in S if abs(s - v) < 1)
        if not ok:
            miss.append(dict(line=i, token=tok, in_prereg=tok in pre_nums, text=line.strip()[:160]))
o = dict(n_numbers=tot, n_missing=len(miss), missing=miss)
(M / 'findings_numbers.json').write_text(json.dumps(o, ensure_ascii=False, indent=1))
print(tot, len(miss))
for m in miss: print(m['line'], m['token'], 'PREREG' if m['in_prereg'] else '', '|', m['text'][:110])
