#!/usr/bin/env python3
"""P1（D-318；agents/s_core/SITE_LIMITATIONS_DRAFT.md 第五節，sha256 3ff2c314a17f…）：只換 longrun.json meta「資料限制（2006～2014）」那一條的 value。
用法：python3 -I -B patch_longrun_limit.py <輸入 longrun.json> <輸出檔>
  - 輸入 sha256 必須是 ddfb2c95e2ecee8ec0ffc551d62f9444e2f28f4ae74a8254700cce6ee1d9de5e，不符就停。
  - 先驗證序列化：未改前以相同緊湊格式（ensure_ascii=False、預設分隔符號、檔尾無換行）輸出，必須逐位元等於原檔。
  - 只動那一條 value：「約兩成下市公司缺營收」（恰 1 次）換成新句，句尾加增補段。label、其他 11 條 meta、42 列 rows、updated 都不動。
  - 不覆寫輸入檔；輸出檔已存在就停。不重跑 make_longrun.py。"""
import sys, json, hashlib, os
IN, OUT = sys.argv[1], sys.argv[2]
WANT = 'ddfb2c95e2ecee8ec0ffc551d62f9444e2f28f4ae74a8254700cce6ee1d9de5e'
LABEL = '資料限制（2006～2014）'
OLD = '約兩成下市公司缺營收'
NEW = '後來下市公司的月營收有缺漏（見本條最後的增補）'
ADD = ('【2026-12-24 增補，D-318】① 2013 年以前除權息日個股報酬記 0：除權息造成的跌價沒有計為虧損，所以配息大致沒有漏掉；漏掉的是當日真實漲跌，'
       '也影響均線與漲幅訊號；過去檢查判為略偏保守、平均接近 0，淨方向與幅度未量化。② 後來下市公司的月營收，2013～2023 年缺九成以上，2024 年以後仍缺約六到八成；'
       '偏誤方向與幅度未定，2011～2018 年的成績不能當作策略有效的證據（D-302 ②）。③ 2007～2014 年有 49 家公司一段時間沒有價格，合計 19,024 個「股票×交易日」，影響未量（D-309 ④）。')
dump = lambda o: json.dumps(o, ensure_ascii=False).encode('utf-8')
raw = open(IN, 'rb').read()
h = hashlib.sha256(raw).hexdigest()
if h != WANT: sys.exit(f'停：輸入 sha256 {h} 不是 {WANT}')
d = json.loads(raw)
if dump(d) != raw: sys.exit('停：緊湊格式序列化與原檔不同，不動手')
if os.path.exists(OUT): sys.exit(f'停：{OUT} 已存在')
assert set(d) == {'rows', 'meta', 'updated'} and len(d['rows']) == 42 and len(d['meta']) == 12
hits = [i for i, m in enumerate(d['meta']) if m.get('label') == LABEL]
assert len(hits) == 1, hits
i = hits[0]; v = d['meta'][i]['value']
assert v.count(OLD) == 1, v.count(OLD)
assert ADD not in v
new_v = v.replace(OLD, NEW) + ADD
e = json.loads(raw)
e['meta'][i]['value'] = new_v
out = dump(e)
# 斷言
f = json.loads(out)
assert dump(f['rows']) == dump(d['rows']), 'rows 有變'
assert [m['label'] for m in f['meta']] == [m['label'] for m in d['meta']], 'meta 條數、順序或 label 有變'
assert all(dump(f['meta'][k]) == dump(d['meta'][k]) for k in range(len(d['meta'])) if k != i), '其他 meta 有變'
assert f['updated'] == d['updated']
assert f['meta'][i]['value'].replace(NEW, OLD, 1)[:-len(ADD)] == v, 'value 有替換與增補以外的改動'
assert OLD not in f['meta'][i]['value']
# 前後只差這一條 value：把新 value 換回舊值，序列化必須逐位元等於原檔
g = json.loads(out); g['meta'][i]['value'] = v
assert dump(g) == raw
open(OUT, 'wb').write(out)
print('輸入', h); print('輸出', hashlib.sha256(out).hexdigest(), OUT)
print('改動：meta[%d]「%s」value：「%s」→「%s」＋句尾增補 %d 字' % (i, LABEL, OLD, NEW, len(ADD)))
