#!/usr/bin/env python3
"""獨立重算：2026-12 排名前 20 名到 12-30 的漲跌（未還原），與 0050 同期；並查有沒有除權息、減資。
純描述，不是策略績效（前 20 名不等於買進名單），試驗數 +0。用法：python3 -I -B recalc.py → recalc.json"""
import csv
import io
import json
import os
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
TSD = '/tmp/claude-0/s/487935851133/scratchpad/tsd'
LIST = HERE.parents[2] / 'agents/s18_live_list/lists/2026-12.csv'
ENV = {k: v for k, v in os.environ.items() if k != 'GIT_NO_LAZY_FETCH'}


def git(*a):
    return subprocess.run(['git', '-c', 'gc.auto=0', '-C', TSD, *a], capture_output=True, check=True, env=ENV).stdout.decode('utf-8-sig')


HEAD = git('rev-parse', 'HEAD').strip()
names = lambda d: [x.rsplit('/', 1)[1][:10] for x in git('ls-tree', '--name-only', HEAD, f'data/universe/{d}/').split()]
read = lambda p: list(csv.DictReader(io.StringIO(git('show', f'{HEAD}:data/universe/{p}.csv'))))
num = lambda x: float(str(x).replace(',', ''))

rows20 = [r for r in csv.DictReader(io.StringIO(LIST.read_text('utf-8-sig'))) if r['區塊'] == 'L_MA前20']
codes = [r['代號'] for r in rows20]
assert len(codes) == len(set(codes)) == 20
days = [d for d in sorted(names('daily')) if '2026-12-11' <= d <= '2026-12-30']
px = {}
for d in days:
    rows = {}
    for r in read(f'daily/{d}'):
        if r['stock_id'] in codes + ['0050']:
            assert r['stock_id'] not in rows and r['date'] == d
            rows[r['stock_id']] = r
    px[d] = rows
A, B, Z = '2026-12-11', '2026-12-14', '2026-12-30'
out = {}
for c in codes + ['0050']:
    a, b, z = num(px[A][c]['close']), num(px[B][c]['open']), num(px[Z][c]['close'])
    assert min(a, b, z) > 0, f'{c} 缺價或暫停交易，要照實標明再算'
    out[c] = dict(name=px[Z][c]['name'], close_1211=a, open_1214=b, close_1230=z, from_close=(z / a - 1) * 100, from_open=(z / b - 1) * 100)
mean = {k: sum(out[c][k] for c in codes) / 20 for k in ('from_close', 'from_open')}
# 失真檢查一：今收 − 漲跌價差 ≠ 前一日收盤
jumps = []
for p, d in zip(days, days[1:]):
    for c in codes + ['0050']:
        try:
            ref = num(px[d][c]['close']) - num(px[d][c]['change'])
            prev = num(px[p][c]['close'])
        except (KeyError, ValueError) as e:
            jumps.append((d, c, f'缺資料 {e!r}'))
            continue
        if abs(ref - prev) > 0.006:
            jumps.append((d, c, round(ref - prev, 2)))
# 失真檢查二：官方事件檔
events, ev_files = [], {}
for kind in ('exright', 'reduce', 'parvalue', 'etfsplit'):
    ev_files[kind] = [d for d in sorted(names(kind)) if A < d <= Z]
    for d in ev_files[kind]:
        for r in read(f'{kind}/{d}'):
            if r.get('stock_id') in codes + ['0050']:
                events.append(dict(kind=kind, file=d, **r))
res = dict(tsd_commit=HEAD, days=days, stocks=out, mean20=mean,
           note='前 20 名不等於買進名單，不是策略績效；只有一個月、未還原除權息', ref_mismatch=jumps, events=events, event_files=ev_files)
(HERE / 'recalc.json').write_text(json.dumps(res, ensure_ascii=False, indent=1) + '\n')
for c in codes + ['0050']:
    v = out[c]
    print(c, v['name'], v['close_1211'], v['open_1214'], v['close_1230'], f"{v['from_close']:+.2f} {v['from_open']:+.2f}")
print('20 檔平均', {k: round(v, 2) for k, v in mean.items()}, '日數', len(days))
print('參考價對不上', jumps)
print('事件', events, ev_files)
