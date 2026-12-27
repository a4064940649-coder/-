#!/usr/bin/env python3
"""每檔買單湊成 100 股的倍數，差多少股、多少錢（只算股數與金額，不算任何報酬；不跑引擎、不連網、不讀帳戶）。
輸入與 lot_mix.py 相同：agents/s155_intraday_oddlot/events.csv（現行 SURGE、100 萬固定規模的歷史買賣；S155 由引擎取出）。
三種湊法：無條件進位、四捨五入（剛好 50 股進位）、無條件捨去。占帳戶的比例一律除以 100 萬。
「同時持有」：依同一路徑的買進、賣出日配對，累加還沒賣掉那幾檔的多買金額（以買進價計，不隨股價變動）。
用法：python3 -I -B round100.py"""
import csv, hashlib, statistics as st
from collections import defaultdict
from pathlib import Path
F = Path(__file__).resolve().parents[2] / 's155_intraday_oddlot' / 'events.csv'
CAP = 1e6
print('events.csv sha256', hashlib.sha256(F.read_bytes()).hexdigest()[:12])
ALL = list(csv.DictReader(open(F, encoding='utf-8')))
f = {'進位': lambda n: -(-n // 100) * 100, '四捨五入': lambda n: (n + 50) // 100 * 100, '捨去': lambda n: n // 100 * 100}
shares = lambda r: max(round(float(r['sh']) * float(r['sf'])), 1)
px = lambda r: float(r['whole_open'])
def p95(v): v = sorted(v); return v[min(len(v) - 1, int(.95 * len(v)))]
def show(name, rows):
    print('\n%s：%d 筆買單、%d 個換股日' % (name, len(rows), len({r['date'] for r in rows})))
    base = sum(shares(r) * px(r) for r in rows)
    print('  原本：送出含零股的買單 %d 筆' % sum(shares(r) % 1000 > 0 for r in rows))
    for k, g in f.items():
        d = [(g(shares(r)) - shares(r), px(r), shares(r), r) for r in rows]
        amt = [x[0] * x[1] for x in d]; rel = [x[0] / x[2] * 100 for x in d]
        day = defaultdict(float)
        for x, a in zip(d, amt): day[x[3]['date']] += a
        dv = list(day.values()); w = max if k != '捨去' else min
        big = w(range(len(d)), key=lambda i: amt[i])
        print('  %s：股數差 平均 %.0f、最大 %.0f｜每筆金額差 平均 %.0f、中位數 %.0f、第95百分位(絕對值) %.0f、最大 %.0f（股價 %.0f、原 %d 股）｜占該檔 平均 %.1f%%、中位數 %.1f%%、最大 %.0f%%｜占帳戶 平均 %.2f%%、最大 %.1f%%'
              % (k, st.mean(x[0] for x in d), w(x[0] for x in d), st.mean(amt), st.median(amt), p95([abs(a) for a in amt]), amt[big], d[big][1], d[big][2], st.mean(rel), st.median(rel), w(rel), st.mean(amt) / CAP * 100, amt[big] / CAP * 100))
        print('     一次換股合計 平均 %.0f、中位數 %.0f、第95百分位(絕對值) %.0f、最大 %.0f；最小 %.0f｜總買進金額變動 %.1f%%｜變成 0 股 %d 筆｜還要送零股單 %d 筆'
              % (st.mean(dv), st.median(dv), p95([abs(v) for v in dv]), max(dv), min(dv), 100 * sum(amt) / base, sum(x[0] + x[2] == 0 for x in d), sum((x[0] + x[2]) % 1000 > 0 for x in d)))
S = [r for r in ALL if r['side'] == 'B' and r['shift'] == '0']
Y = [r for r in S if r['date'] >= '2021-01-01']
show('標準路徑，2021 年起', Y); show('標準路徑，2025～2026', [r for r in Y if r['date'] >= '2025-01-01'])
for s in '123': show('晚 %s 天的路徑，2021 年起' % s, [r for r in ALL if r['side'] == 'B' and r['shift'] == s and r['date'] >= '2021-01-01'])
print('\n依股價分（標準路徑，2021 年起；進位）')
for a, b in ((0, 50), (50, 100), (100, 200), (200, 500), (500, 1000), (1000, 1e9)):
    v = [(f['進位'](shares(r)) - shares(r), px(r), shares(r)) for r in Y if a <= px(r) < b]
    if v:
        m = max(v, key=lambda x: x[0] * x[1])
        print('  %d～%s 元：%d 筆｜多花 平均 %.0f、最大 %.0f（股價 %.0f、%d→%d 股、%.0f→%.0f 元）｜占該檔 平均 %.0f%%、最大 %.0f%%'
              % (a, '' if b == 1e9 else int(b), len(v), st.mean(x[0] * x[1] for x in v), m[0] * m[1], m[1], m[2], m[0] + m[2], m[1] * m[2], m[1] * (m[0] + m[2]), 100 * st.mean(x[0] / x[2] for x in v), 100 * max(x[0] / x[2] for x in v)))
print('\n算術例（目標 7 萬元）')
for p in (50, 100, 200, 500, 700, 1000, 2000, 5000):
    n = int(7e4 // p); print('  股價 %d：%d 股 → 進位 %d 股，%.0f 元，多 %.0f 元，占帳戶 %.1f%%' % (p, n, f['進位'](n), f['進位'](n) * p, (f['進位'](n) - n) * p, f['進位'](n) * p / CAP * 100))
print('\n同時持有的各檔，多買金額合計（占帳戶 %；換股日收盤後）')
for s in '0123':
    for k, g in f.items():
        held, out, miss = {}, [], 0
        ev = defaultdict(list)
        for r in ALL:
            if r['shift'] == s: ev[r['date']].append(r)
        for d in sorted(ev):
            for r in ev[d]:
                if r['side'] == 'S': miss += held.pop(r['code'], None) is None
            for r in ev[d]:
                if r['side'] == 'B': held[r['code']] = (g(shares(r)) - shares(r)) * px(r)
            if d >= '2021-01-01': out.append((sum(held.values()) / CAP * 100, len(held)))
        print('  路徑 %s %s：平均 %.2f%%、最大 %.1f%%、最小 %.1f%%（檔數最多 %d；找不到買進的賣出 %d 筆）' % (s, k, st.mean(x[0] for x in out), max(x[0] for x in out), min(x[0] for x in out), max(x[1] for x in out), miss))
print('\n只對股價低於 X 元的進位，其餘照原股數（標準路徑，2021 年起，%d 個換股日）' % len({r['date'] for r in Y}))
for X in (100, 200, 500, 1e9):
    g = lambda r: f['進位'](shares(r)) - shares(r) if px(r) < X else 0
    day = defaultdict(float)
    for r in Y: day[r['date']] += g(r) * px(r)
    held, out, ev = {}, [], defaultdict(list)
    for r in ALL:
        if r['shift'] == '0': ev[r['date']].append(r)
    for d in sorted(ev):
        for r in ev[d]:
            if r['side'] == 'S': held.pop(r['code'], None)
        for r in ev[d]:
            if r['side'] == 'B': held[r['code']] = g(r) * px(r)
        if d >= '2021-01-01': out.append(sum(held.values()) / CAP * 100)
    v = list(day.values())
    print('  X=%s：適用 %d 筆｜每筆最多多花 %.0f｜一次換股合計 中位數 %.0f、最大 %.0f、超過 3 萬的 %d 次｜同時持有合計占帳戶 中位數 %.1f%%、平均 %.1f%%、最大 %.1f%%'
          % ('不限' if X == 1e9 else X, sum(px(r) < X for r in Y), max(g(r) * px(r) for r in Y), st.median(v), max(v), sum(x > 3e4 for x in v), st.median(out), st.mean(out), max(out)))
v = [r for r in Y if px(r) >= 1000]; print('  1,000 元以上原股數：', sorted((round(px(r)), shares(r), r['date'][:7]) for r in v))
