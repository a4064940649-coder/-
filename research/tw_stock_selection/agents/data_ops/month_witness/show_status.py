#!/usr/bin/env python3
"""python3 -I -B show_status.py <試跑輸出檔>　只印起算月、有沒有異常記號、各月狀態；不印任何成績數值、整體判定、標籤以外的文字。"""
import json, re, sys
ST = {'valid', 'void', 'open'}; code = lambda x: (re.match(r'[A-Z0-9_]+', str(x)) or ['其他'])[0]
mon = lambda x: x if x is None or re.fullmatch(r'\d{4}-\d{2}', str(x)) else '格式不對'
try:
    o = json.load(open(sys.argv[1], encoding='utf-8')); marks = sorted({code(x) for x in o['problems'] + o['flags']})
    a, b = mon(o['effective_first_anchor_v2a']), mon(o['effective_first_anchor_v2'])
    m = {mon(r['anchor']): r['state'] if r['state'] in ST else '格式不對' for r in ((o.get('by_mode') or {}).get('retro') or {}).get('rows', [])}
except Exception: print('讀不到或格式不對'); sys.exit(1)
print('起算月（新版、前一版）', a, b); print('異常記號', '、'.join(marks) or '無'); print('各月狀態', ' '.join(f'{k}={v}' for k, v in m.items()) or '無')
ok = a == b == '2026-11' and not marks and m.get('2026-11') in ('valid', 'void')
print('起算月與記號都正常' if ok else '不正常：不准正式跑'); sys.exit(0 if ok else 10)
