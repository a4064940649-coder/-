#!/usr/bin/env python3
"""補 fetch_tpex_qfii.py 日曆漏掉的週六補班交易日（該程式 2015 年以前只走週一到週五）。
與 fetch_tpex_qfii.py 完全相同的端點、檢查與存檔格式，寫進 ../ext_ownership/tpex_qfii_daily/<年>/<YYYYMMDD>.json.gz。
用法：python3 -I -B fetch_qfii_dates.py <日期清單檔> [起日]   每發間隔 4 秒；非 200／非 JSON／stat 或日期不符 → 停（exit 3）。"""
import datetime as dt, gzip, json, sys, time, urllib.request, urllib.error
from pathlib import Path
HERE = Path(__file__).resolve().parent
OUT = HERE.parent / 'ext_ownership' / 'tpex_qfii_daily'
UA = 'research-data-fetch/1.0 (python-urllib)'
start = sys.argv[2] if len(sys.argv) > 2 else '2007-05-02'
ds = sorted(x for x in Path(sys.argv[1]).read_text().split() if x >= start)
ef = OUT / '_empty.txt'
empty = set(ef.read_text().split()) if ef.exists() else set()
for s in ds:
    d = dt.date.fromisoformat(s); key = d.strftime('%Y%m%d'); p = OUT / str(d.year) / f'{key}.json.gz'
    if p.exists() or key in empty:
        continue
    time.sleep(4)
    try:
        with urllib.request.urlopen(urllib.request.Request(f'https://www.tpex.org.tw/www/zh-tw/insti/qfii?date={d:%Y/%m/%d}&response=json', headers={'User-Agent': UA}), timeout=40) as r:
            st, body = r.status, r.read()
    except urllib.error.HTTPError as e:
        st, body = e.code, b''
    if st != 200:
        print('HTTP', st, key, '→ 停', flush=True); sys.exit(3)
    try:
        j = json.loads(body)
    except Exception:
        print('不是 JSON', key, body[:120], '→ 停', flush=True); sys.exit(3)
    if j.get('stat') != 'ok' or str(j.get('date')) != key:
        print('stat／日期不符', key, j.get('stat'), j.get('date'), '→ 停', flush=True); sys.exit(3)
    rows = j['tables'][0]['data'] if j.get('tables') else []
    if not rows:
        empty.add(key); ef.write_text('\n'.join(sorted(empty)) + '\n')
    else:
        p.parent.mkdir(exist_ok=True); tmp = p.with_suffix('.tmp'); tmp.write_bytes(gzip.compress(body, mtime=0)); tmp.rename(p)
    print(key, len(rows), flush=True)
print('done')
