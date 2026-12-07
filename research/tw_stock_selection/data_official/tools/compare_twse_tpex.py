#!/usr/bin/env python3
"""DATA-09: compare TWSE holidaySchedule JSON (raw, untrusted; only years obtained) with the TPEx-derived closed-weekday table.
Usage: python3 -I -B compare_twse_tpex.py <twse_raw_dir> <tpex_closed_csv> <out_csv>"""
import sys, json, glob, os, re, csv, datetime
twse_dir, tpex_csv, out = sys.argv[1:4]
tp = {r['date']: r['reason'] for r in csv.DictReader(open(tpex_csv, encoding='utf-8'))}
rows = []
for f in sorted(glob.glob(os.path.join(twse_dir, 'twse_holidaySchedule_*.json'))):
    y = int(re.search(r'(\d{4})\.json$', f).group(1))
    d = json.load(open(f, encoding='utf-8'))
    if not d.get('data'):
        rows.append([y, '', '', 'twse_returned_no_rows', d.get('title', '')]); continue
    tw_closed = {}
    for dt, name, desc in d['data']:
        x = datetime.date.fromisoformat(dt)
        if x.year != y or x.weekday() >= 5:
            continue
        if '開始交易' in name or '最後交易' in name:
            continue
        tw_closed[dt] = name
    tp_y = {k: v for k, v in tp.items() if k.startswith(str(y))}
    for k in sorted(set(tw_closed) | set(tp_y)):
        if k in tw_closed and k in tp_y:
            continue
        rows.append([y, k, datetime.date.fromisoformat(k).strftime('%a'),
                     'twse_closed_only' if k in tw_closed else 'tpex_closed_only', tw_closed.get(k) or tp_y.get(k)])
    rows.append([y, '', '', f'summary twse_closed_weekdays={len(tw_closed)} tpex_closed_weekdays={len(tp_y)}', ''])
with open(out, 'w', newline='', encoding='utf-8') as fo:
    w = csv.writer(fo); w.writerow(['year', 'date', 'dow', 'status', 'name']); w.writerows(rows)
for r in rows: print(*r)
