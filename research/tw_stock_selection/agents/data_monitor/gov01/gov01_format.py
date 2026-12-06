# -*- coding: utf-8 -*-
"""GOV-01 任務 A4：raw/ 內 csv／csv.gz 的編碼、BOM、分隔、日期格式抽樣（唯讀，只讀每檔前 64KB）。
執行：cd /home/user/- && python3 -I -B research/tw_stock_selection/agents/data_monitor/gov01/gov01_format.py
輸出 A4_csv_encoding_dateformat.csv 與 A4_format_summary.txt。
"""
import os, re, gzip, csv, subprocess, collections

ROOT = '/home/user/-'
OUT = ROOT + '/research/tw_stock_selection/agents/data_monitor/gov01'
files = subprocess.run(['git', '-C', ROOT, '-c', 'core.quotepath=off', 'ls-files', '-z', 'research/tw_stock_selection/raw', 'research/tw_stock_selection/data_panel'],
                       capture_output=True).stdout.decode().split('\0')
files = [f for f in files if f.endswith(('.csv', '.csv.gz'))]
PAT = [('YYYY-MM-DD', r'^\d{4}-\d{2}-\d{2}$'), ('YYYY/M/D', r'^\d{4}/\d{1,2}/\d{1,2}$'), ('YYYYMMDD', r'^(19|20)\d{6}$'),
       ('民國 YYY/MM/DD', r'^\d{2,3}/\d{1,2}/\d{1,2}$'), ('民國 YYYMM', r'^\d{4,5}$'), ('YYYYMm', r'^\d{4}M\d{2}$'), ('YYYY-MM', r'^\d{4}-\d{2}$'),
       ('datetime', r'^\d{4}-\d{2}-\d{2}[ T]\d')]
rows = []
for f in files:
    p = os.path.join(ROOT, f)
    try:
        raw = (gzip.open(p).read(65536) if f.endswith('.gz') else open(p, 'rb').read(65536))
    except Exception as e:
        rows.append([f, 'read_error', '', '', '', str(e)[:60]])
        continue
    bom = raw.startswith(b'\xef\xbb\xbf')
    enc = 'utf-8'
    try:
        txt = raw.decode('utf-8')
    except UnicodeDecodeError as e:
        if e.start > len(raw) - 4:
            txt = raw[:e.start].decode('utf-8')
        else:
            try:
                txt = raw.decode('cp950')
                enc = 'big5/cp950'
            except UnicodeDecodeError:
                txt = raw.decode('latin-1')
                enc = 'unknown'
    lines = txt.lstrip('﻿').splitlines()[:6]
    if not lines:
        rows.append([f, enc, bom, '', '', 'empty'])
        continue
    delim = '\t' if lines[0].count('\t') > lines[0].count(',') else ','
    hdr = next(csv.reader([lines[0]], delimiter=delim))
    dcol = next((i for i, h in enumerate(hdr) if re.search(r'date|日期|年月|^日$|^d$|month|period|tw_date', h, re.I)), None)
    fmt = ''
    if dcol is not None and len(lines) > 1:
        v = next(csv.reader([lines[1]], delimiter=delim))
        v = v[dcol].strip() if dcol < len(v) else ''
        fmt = next((n for n, rx in PAT if re.match(rx, v)), f'其他:{v[:12]}')
    rows.append([f, enc, bom, 'tab' if delim == '\t' else 'comma', hdr[dcol] if dcol is not None else '', fmt])
with open(OUT + '/A4_csv_encoding_dateformat.csv', 'w', newline='', encoding='utf-8') as fo:
    w = csv.writer(fo)
    w.writerow(['path', 'encoding', 'utf8_bom', 'delimiter', 'date_col', 'date_format'])
    w.writerows(rows)
S = [f'raw/ 與 data_panel 追蹤 csv／csv.gz：{len(rows)} 檔']
for i, n in [(1, '編碼'), (2, 'UTF-8 BOM'), (3, '分隔'), (5, '日期格式')]:
    c = collections.Counter(str(r[i]) for r in rows)
    S.append(f'{n}：' + '，'.join(f'{k or "(無日期欄)"} {v}' for k, v in c.most_common(12)))
for r in rows:
    if r[1] != 'utf-8' or (r[5] and r[5] != 'YYYY-MM-DD'):
        pass
nonstd = collections.Counter('/'.join(r[0].split('/')[:5]) + ' → ' + r[1] + ' ' + r[5] for r in rows if r[1] != 'utf-8' or (r[5] and r[5] not in ('YYYY-MM-DD',)))
S.append('非 UTF-8 或非 YYYY-MM-DD 的資料夾：')
S += [f'  {v:5d} {k}' for k, v in nonstd.most_common(40)]
open(OUT + '/A4_format_summary.txt', 'w', encoding='utf-8').write('\n'.join(S) + '\n')
print('\n'.join(S))
