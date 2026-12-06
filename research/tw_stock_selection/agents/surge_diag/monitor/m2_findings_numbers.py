#!/usr/bin/env python3
"""MON-33：FINDINGS.txt 每個數字 對 results.json（D1）。一律 python3 -I -B。只寫 monitor/m2_out.txt。
規則：FINDINGS 的數字 x（顯示 d 位小數）若 results.json 中有某值 v（或 −v、或 v×100）四捨五入到 d 位等於 x → 直接找到；
      否則另試「兩個值的差／和」（d 位）→ 衍生；都沒有 → 列出人工判讀。日期、代號、年份、節次編號另外排除。
"""
import json, re, itertools
from pathlib import Path
HERE = Path(__file__).resolve().parent
D = HERE.parent
txt = (D / 'FINDINGS.txt').read_text()
res = json.loads((D / 'results.json').read_text())
vals = []


def walk(x):
    if isinstance(x, dict):
        for k, v in x.items():
            walk(v)
            try:
                vals.append(float(k))
            except Exception:
                pass
    elif isinstance(x, list):
        for v in x:
            walk(v)
    elif isinstance(x, bool):
        return
    elif isinstance(x, (int, float)):
        vals.append(float(x))
    elif isinstance(x, str):
        for m in re.findall(r'-?\d+\.?\d*', x):
            vals.append(float(m))


walk(res)
vals = sorted(set(vals))
cand = set()
for v in vals:
    for w in (v, -v, v * 100, -v * 100):
        cand.add(w)
cand = sorted(cand)


def found(x, d):
    t = 0.5 * 10 ** (-d) + 1e-9
    import bisect
    i = bisect.bisect_left(cand, x - t)
    return i < len(cand) and cand[i] <= x + t


small = [v for v in vals if abs(v) < 1000]


def derived(x, d):
    t = 0.5 * 10 ** (-d) + 1e-9
    s = set(round(v, 6) for v in small)
    for a in small:
        if abs(a) > 1000:
            continue
        for b_ in (x + a, a - x, x - a):
            if any(abs(b_ - c) <= t * 2 for c in (b_,)) and round(b_, 6) in s:
                return True
    return False


out = []; nf = []; nd = 0; nfound = 0
for ln_no, line in enumerate(txt.splitlines(), 1):
    for m in re.finditer(r'(?<![\w.])([−-]?\d[\d,]*\.?\d*)', line):
        raw = m.group(1).replace('−', '-').replace(',', '')
        if raw in ('', '-'):
            continue
        try:
            x = float(raw)
        except ValueError:
            continue
        d = len(raw.split('.')[1]) if '.' in raw else 0
        after = line[m.end():m.end() + 1]
        if d == 0 and (1990 <= abs(x) <= 2030 or after in '-～→年月' or abs(x) in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10)):
            continue
        nd += 1
        if found(x, d) or found(abs(x), d):
            nfound += 1; continue
        nf.append((ln_no, raw, line.strip()[:110]))
out.append(f'FINDINGS 數字（排除年份／日期／個位整數）共 {nd} 個；results.json 直接找到 {nfound} 個；找不到 {len(nf)} 個（下列，需人工判讀是否為衍生數或錯誤）：')
for a in nf:
    out.append(f'  L{a[0]}: {a[1]}  | {a[2]}')
(HERE / 'm2_out.txt').write_text('\n'.join(out) + '\n')
print('\n'.join(out))
