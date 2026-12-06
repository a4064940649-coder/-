#!/usr/bin/env python3
"""MON-50 請求間隔細查（監控員自寫）。python3 -I -B mon50_interval.py <raw/ext_macro_vintage>
紀錄時間 ts＝curl 完成後寫入、秒精度；用「完成時間差」近似「開始時間差」。小檔（<200KB）下載時間短，完成時間差≈開始時間差。"""
import sys, os, json, datetime, collections
B = sys.argv[1]; R = []
for lf in ('cbc/fetch_log.jsonl', 'ndc/fetch_log.jsonl', 'cbc/monthly_fetch_log.jsonl', 'ndc/monthly_fetch_log.jsonl'):
    for l in open(os.path.join(B, lf), encoding='utf-8'):
        r = json.loads(l); r['_l'] = lf; r['_t'] = datetime.datetime.fromisoformat(r['ts']); r['_h'] = r['url'].split('/')[2]; R.append(r)
R.sort(key=lambda r: r['_t'])
def stats(rs, name):
    g = [(b['_t'] - a['_t']).total_seconds() for a, b in zip(rs, rs[1:])]
    small = [(b['_t'] - a['_t']).total_seconds() for a, b in zip(rs, rs[1:]) if a['bytes'] < 200000 and b['bytes'] < 200000]
    c = collections.Counter(int(x) for x in g)
    print(f'{name}: n={len(rs)} 完成時間差分布（秒）', dict(sorted(c.items())[:8]), ' 小檔對小檔 <3 秒：', sum(x < 3 for x in small), '／', len(small), ' ≤1 秒：', sum(x <= 1 for x in small))
stats(R, '全部（跨主機）')
for h in sorted(set(r['_h'] for r in R)):
    stats([r for r in R if r['_h'] == h], h)
# 滑動 60 秒窗內最多請求數（3 秒間隔上限＝20）
mx = (0, None)
for i, r in enumerate(R):
    j = i
    while j < len(R) and (R[j]['_t'] - r['_t']).total_seconds() < 60: j += 1
    if j - i > mx[0]: mx = (j - i, r['ts'])
print('任一 60 秒窗最多請求數（全部）：', mx, '（間隔 ≥3 秒時上限 20）')
for h in sorted(set(r['_h'] for r in R)):
    Rh = [r for r in R if r['_h'] == h]; mx = (0, None)
    for i, r in enumerate(Rh):
        j = i
        while j < len(Rh) and (Rh[j]['_t'] - r['_t']).total_seconds() < 60: j += 1
        if j - i > mx[0]: mx = (j - i, r['ts'])
    print('  ', h, '60 秒窗最多：', mx)
# 小檔 cbc 相鄰 ≤1 秒的例子
ex = [(a['ts'][11:19], a['url'][-38:], b['ts'][11:19], b['url'][-38:]) for a, b in zip(R, R[1:])
      if a['_h'] == b['_h'] == 'www.cbc.gov.tw' and (b['_t'] - a['_t']).total_seconds() <= 1]
print('cbc 相鄰 ≤1 秒：', len(ex)); [print('  ', e) for e in ex[:10]]
