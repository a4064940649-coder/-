#!/usr/bin/env python3
"""MON-54：forward/ 頂層檔與 .git/index、HEAD 的 sha＋mtime_ns 快照（唯讀）。用法：python3 -I -B mon54_snapshot.py <輸出 csv>"""
import sys, csv, hashlib
from pathlib import Path
FWD = Path('/home/user/-/research/tw_stock_selection/agents/mix05/forward')
G = Path('/home/user/-/.git')
rows = []
for p in sorted(FWD.iterdir()):
    if p.is_file():
        rows.append(dict(path=str(p), sha256=hashlib.sha256(p.read_bytes()).hexdigest(), mtime_ns=p.stat().st_mtime_ns))
for p in (G / 'index', G / 'HEAD', G / 'ORIG_HEAD', G / 'FETCH_HEAD'):
    if p.exists():
        rows.append(dict(path=str(p), sha256=hashlib.sha256(p.read_bytes()).hexdigest(), mtime_ns=p.stat().st_mtime_ns))
for p in sorted((G / 'refs').rglob('*')):
    if p.is_file():
        rows.append(dict(path=str(p), sha256=hashlib.sha256(p.read_bytes()).hexdigest(), mtime_ns=p.stat().st_mtime_ns))
with open(sys.argv[1], 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=['path', 'sha256', 'mtime_ns']); w.writeheader(); w.writerows(rows)
print(len(rows), 'rows')
