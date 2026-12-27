#!/usr/bin/env python3
"""帳戶規模改變時，SURGE 每筆買單有多少能買整張（只算張數與金額，不算任何報酬；不跑引擎、不連網）。
輸入：agents/s155_intraday_oddlot/events.csv（現行 SURGE、100 萬固定規模、2020-10-26 起的歷史買賣；S155 由引擎取出）。
做法：引擎股數 sh × FIX 倍數 sf ＝ 100 萬帳戶的股數；乘上規模倍數後四捨五入，再拆成整張與零股。
驗證：100 萬和 S153 第 5.4 節已發表的數字相同（零股占比 62.0%、純零股每年 22.4 筆、中位數 7.3 萬）。
300 萬是按比例放大的近似，和 S153 由引擎重跑的結果略有差：零股占比 31.5% 對 29.5%、純零股每年 8.3 對 7.7 筆、中位數 22.0 對 22.4 萬。
近似：沒有重做 5% 成交值上限與「不到目標一半不買」；另列超過前 60 日均成交值 1%、5% 的筆數供判斷。
用法：python3 -I -B lot_mix.py"""
import csv, hashlib, statistics as st
from pathlib import Path
F = Path(__file__).resolve().parents[2] / 's155_intraday_oddlot' / 'events.csv'
print('events.csv sha256', hashlib.sha256(F.read_bytes()).hexdigest()[:12])
R = [r for r in csv.DictReader(open(F, encoding='utf-8')) if r['side'] == 'B']
YEARS = (__import__('datetime').date(2026, 10, 22) - __import__('datetime').date(2021, 1, 1)).days / 365.25
def mix(rows, k):
    a = []
    for r in rows:
        n = max(round(float(r['sh']) * float(r['sf']) * k), 1); p = float(r['whole_open'])
        a.append((n, p, n * p, n % 1000 * p, float(r['whole_v60'])))
    N = len(a); T = sum(x[2] for x in a)
    return dict(n=N, whole=sum(x[0] >= 1000 for x in a), pure_odd=sum(x[0] < 1000 for x in a),
                both=sum(x[0] >= 1000 and x[0] % 1000 > 0 for x in a), odd_amt=100 * sum(x[3] for x in a) / T,
                med=st.median(x[2] for x in a) / 1e4, odd_med=st.median(x[3] for x in a if x[0] % 1000) / 1e4,
                v1=sum(x[2] > .01 * x[4] for x in a), v5=sum(x[2] > .05 * x[4] for x in a))
def show(name, rows, years=None):
    print('\n' + name)
    for k in (1.0, 2.2, 3.0, 3.3):
        m = mix(rows, k)
        print('  %3.0f 萬：買單 %d｜能買到整張 %d（%.1f%%）｜純零股 %d（%.1f%%）｜整張加零股 %d｜零股占金額 %.1f%%｜每筆中位數 %.1f 萬、零股部分中位數 %.1f 萬｜超過均量 1%%：%d（%.1f%%）、5%%：%d'
              % (k * 100, m['n'], m['whole'], 100 * m['whole'] / m['n'], m['pure_odd'], 100 * m['pure_odd'] / m['n'], m['both'], m['odd_amt'], m['med'], m['odd_med'], m['v1'], 100 * m['v1'] / m['n'], m['v5'])
              + ('｜每年 純零股 %.1f、送單張數 %.1f' % (m['pure_odd'] / years, (m['n'] + m['both']) / years) if years else ''))
S0 = [r for r in R if r['shift'] == '0' and r['date'] >= '2021-01-01']
show('標準路徑，2021 年起', S0, YEARS)
for a, b in (('2021', '2022'), ('2023', '2024'), ('2025', '2026')):
    show('標準路徑，%s～%s' % (a, b), [r for r in S0 if a <= r['date'][:4] <= b])
for s in '123':
    show('晚 %s 天換股的路徑，2021 年起' % s, [r for r in R if r['shift'] == s and r['date'] >= '2021-01-01'])
print('\n買進股票的開盤價（元）：', {n: tuple(round(v, 1) for v in st.quantiles([float(r['whole_open']) for r in S0 if a <= r['date'][:4] <= b], n=4)) for n, a, b in (('2021～2022', '2021', '2022'), ('2023～2024', '2023', '2024'), ('2025～2026', '2025', '2026'))})
