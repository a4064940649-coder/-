#!/usr/bin/env python3
"""單發抓取（探測／小量用）：python3 -I -B fetch_once.py <URL> <輸出檔.gz>
先等 ≥3.5 秒（避免緊接其他請求），HTTP 200 就把回應逐位元 gzip 存檔，印出狀態、大小、前 300 字。不重試。"""
import gzip, sys, time, urllib.request, urllib.error
from pathlib import Path
UA = 'research-data-fetch/1.0 (python-urllib)'
url, out = sys.argv[1], Path(sys.argv[2])
time.sleep(3.5)
try:
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=60) as r:
        st, body = r.status, r.read()
except urllib.error.HTTPError as e:
    st, body = e.code, b''
print(time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'HTTP', st, len(body), url, flush=True)
if st == 200:
    out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(gzip.compress(body, mtime=0))
    print(body[:300].decode('utf-8', 'replace'), flush=True)
    sys.exit(0)
sys.exit(3)
