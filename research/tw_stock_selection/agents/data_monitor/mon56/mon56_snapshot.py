#!/usr/bin/env python3
"""MON-56 紀律核對：forward/ 遞迴每檔 sha256＋mtime_ns。python3 -I -B mon56_snapshot.py <輸出 csv>"""
import csv, hashlib, os, sys
from pathlib import Path
FWD = Path('/home/user/-/research/tw_stock_selection/agents/mix05/forward')
rows = []
for p in sorted(FWD.rglob('*')):
    if p.is_file() and not p.is_symlink():
        rows.append(dict(path=p.relative_to(FWD).as_posix(), sha256=hashlib.sha256(p.read_bytes()).hexdigest(), mtime_ns=p.stat().st_mtime_ns))
with open(sys.argv[1], 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=['path', 'sha256', 'mtime_ns']); w.writeheader(); w.writerows(rows)
print(len(rows), 'files')
