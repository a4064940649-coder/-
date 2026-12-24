#!/usr/bin/env python3
"""資料組 D-363 ②：逐檔核對一個資料夾內各份 SHA256SUMS（SHA256SUMS、SHA256SUMS.txt、*.sha256）。只讀，不改任何檔，不連網。
- 每份清單的每一列「<sha256>  <相對路徑>」：路徑相對於清單所在資料夾（路徑開頭的 ./ 去掉；* 開頭的二進位標記去掉）。
- 一律串流讀；一次只處理命令列給的一個資料夾（夜間空檔用 nice 19 一個一個跑）。
用法：python3 -I -B verify_sha256sums.py <資料夾> <輸出 json>
結束碼：全部相符 0；有不符或缺檔 1；找不到任何清單 2。"""
import sys, os, re, json, hashlib, time
ROOT, OUT = sys.argv[1:3]
pat = re.compile(r'^([0-9a-f]{64})\s+\*?(.+?)\s*$')
def fsha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()
lists = []
for r, ds, fs in os.walk(ROOT):
    ds[:] = sorted(d for d in ds if d not in ('.git', '__pycache__'))
    for f in sorted(fs):
        if f in ('SHA256SUMS', 'SHA256SUMS.txt') or f.endswith('.sha256'):
            lists.append(os.path.join(r, f))
t0 = time.time(); res = {'root': ROOT, 'lists': [], 'ok': 0, 'bad': [], 'missing': [], 'unparsed': 0}
for L in lists:
    base = os.path.dirname(L); n = 0
    for line in open(L, encoding='utf-8', errors='replace'):
        m = pat.match(line.strip())
        if not m:
            if line.strip(): res['unparsed'] += 1
            continue
        h, rel = m.group(1), m.group(2)
        rel = rel[2:] if rel.startswith('./') else rel
        p = os.path.join(base, rel); n += 1
        if os.path.basename(p) == 'runs.jsonl':
            continue
        if not os.path.isfile(p):
            res['missing'].append(os.path.relpath(p, ROOT)); continue
        if fsha(p) == h: res['ok'] += 1
        else: res['bad'].append(os.path.relpath(p, ROOT))
    res['lists'].append({'list': os.path.relpath(L, ROOT), 'entries': n})
res['seconds'] = round(time.time() - t0, 1)
json.dump(res, open(OUT, 'w'), ensure_ascii=False, indent=1)
print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in res.items()}, ensure_ascii=False))
sys.exit(2 if not lists else (1 if res['bad'] or res['missing'] else 0))
