#!/usr/bin/env python3
"""verify_sha256sums_v2.py 的測試（只用暫存資料夾的合成檔）。用法：python3 -I -B test_verify_sha256sums_v2.py"""
import os, sys, json, hashlib, tempfile, subprocess
H = os.path.dirname(os.path.abspath(__file__)); V = os.path.join(H, 'verify_sha256sums_v2.py')
def run(d):
    o = os.path.join(d, '_out.json'); r = subprocess.run([sys.executable, '-I', '-B', V, d, o], capture_output=True, text=True)
    return r.returncode, json.load(open(o))
sha = lambda b: hashlib.sha256(b).hexdigest()
fails = 0
def chk(name, ok):
    global fails; print(('PASS ' if ok else 'FAIL ') + name); fails += (not ok)
with tempfile.TemporaryDirectory() as d:
    a = os.path.join(d, 'a'); os.makedirs(a)
    open(os.path.join(a, 'x.csv'), 'wb').write(b'abc'); open(os.path.join(a, 'y 12'), 'wb').write(b'q')
    open(os.path.join(a, 'SHA256SUMS'), 'w').write(f"{sha(b'abc')}  x.csv\n{sha(b'q')}  y 12\n")
    rc, r = run(a); chk('兩欄格式全對（含檔名帶空白數字）', rc == 0 and r['ok'] == 2 and not r['missing'])
    b = os.path.join(d, 'b'); os.makedirs(b)
    open(os.path.join(b, 'p.csv'), 'wb').write(b'hello')
    open(os.path.join(b, 'SHA256SUMS'), 'w').write(f"{sha(b'hello')}  p.csv  5\n")
    rc, r = run(b); chk('三欄格式（雜湊、路徑、位元組）讀得到並核大小', rc == 0 and r['ok'] == 1 and r.get('size_checked') == 1 and not r['missing'])
    open(os.path.join(b, 'SHA256SUMS'), 'w').write(f"{sha(b'hello')}  p.csv  6\n")
    rc, r = run(b); chk('三欄格式大小不符要報', rc == 1 and r.get('size_bad') == ['p.csv'])
    open(os.path.join(b, 'SHA256SUMS'), 'w').write(f"{sha(b'zzz')}  p.csv  5\n")
    rc, r = run(b); chk('三欄格式雜湊不符要報', rc == 1 and r['bad'] == ['p.csv'])
    open(os.path.join(b, 'SHA256SUMS'), 'w').write(f"{sha(b'hello')}  nope.csv  5\n")
    rc, r = run(b); chk('真的不存在的檔要報 missing', rc == 1 and r['missing'] == ['nope.csv  5'])
print('合計不通過', fails); sys.exit(1 if fails else 0)
