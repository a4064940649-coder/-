#!/usr/bin/env python3
"""MON-55 紀律快照：forward/（遞迴）每個檔與 .git 的 HEAD、index、refs、packed-refs、shallow 的 sha256＋mtime_ns。
用法：python3 -I -B mon55_snapshot.py <輸出 csv>"""
import sys, os, csv, hashlib
from pathlib import Path
ROOT = Path('/home/user/-')
FWD = ROOT / 'research/tw_stock_selection/agents/mix05/forward'
rows = []
def add(p):
    st = os.lstat(p)
    h = hashlib.sha256(Path(p).read_bytes()).hexdigest() if os.path.isfile(p) and not os.path.islink(p) else ('LINK' if os.path.islink(p) else 'DIR')
    rows.append((str(p), h, st.st_mtime_ns, st.st_size))
for dp, dn, fn in os.walk(FWD):
    dn.sort()
    for f in sorted(fn):
        add(Path(dp) / f)
for rel in ('HEAD', 'index', 'packed-refs', 'shallow', 'ORIG_HEAD', 'FETCH_HEAD'):
    p = ROOT / '.git' / rel
    if p.exists():
        add(p)
for dp, dn, fn in os.walk(ROOT / '.git' / 'refs'):
    for f in sorted(fn):
        add(Path(dp) / f)
with open(sys.argv[1], 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f); w.writerow(['path', 'sha256', 'mtime_ns', 'size']); w.writerows(rows)
print(len(rows), 'entries')
