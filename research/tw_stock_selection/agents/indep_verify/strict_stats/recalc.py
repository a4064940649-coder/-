#!/usr/bin/env python3
"""獨立重算 agents/data_ops/strict_stats/SPEC.md（2df30ebf6a22）的 R1、R2、T1～T4。只讀 SPEC 列的兩個在庫檔，不重跑回測，試驗數 +0。
只用標準函式庫。三方都交件前，結果不入庫。用法：python3 -I -B recalc.py <結果檔路徑>"""
import csv
import gzip
import hashlib
import io
import json
import math
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / 'rep_s154c'


def rows(name, sha, n):
    raw = (SRC / name).read_bytes()
    assert hashlib.sha256(raw).hexdigest().startswith(sha), name + ' 雜湊不符'
    out = list(csv.DictReader(io.StringIO(gzip.decompress(raw).decode())))
    assert len(out) == n, (name, len(out))
    return out


nav = rows('nav_strict_2006_10_20.csv.gz', 'f072decfbf82', 4916)
trd = rows('trades_strict.csv.gz', '8642a19058ac', 697)
date = [r['date'] for r in nav]
assert date == sorted(set(date))
s, b = ([float(r[k]) for r in nav] for k in ('strict_nav', 'e50_per_1m'))
assert all(math.isfinite(x) and x > 0 for x in s + b)
gap = [((s[i] / s[i - 252]) - (b[i] / b[i - 252])) * 100 for i in range(252, len(nav))]      # 第 253 列起
low = min(gap)
assert gap.count(low) == 1
i = 252 + gap.index(low)


def trades(t):
    ret, pnl = [float(r['ret']) for r in t], [float(r['pnl']) for r in t]
    assert all(map(math.isfinite, ret + pnl))
    win, lose = [x for x in ret if x > 0], [x for x in ret if x <= 0]
    top = sorted(zip(pnl, (r['code'] for r in t), (r['ent_date'] for r in t)), reverse=True)
    assert top[4][0] > top[5][0]
    return dict(n=len(t), T1_pct=100 * len(win) / len(t), T2_pct=100 * math.fsum(win) / len(win), T3_pct=100 * math.fsum(lose) / len(lose),
                T4_pct=100 * math.fsum(x[0] for x in top[:5]) / math.fsum(pnl), top5=[x[1:] for x in top[:5]], zero_ret=ret.count(0.0))


closed = [r for r in trd if r['why'] != 'open_end']
# 檔案自己對得起來：ret＝收回÷成本−1、pnl＝收回−成本
worst = max(max(abs(float(r['proceeds']) / float(r['cost']) - 1 - float(r['ret'])), abs(float(r['proceeds']) - float(r['cost']) - float(r['pnl'])) / float(r['cost'])) for r in trd)
out = dict(R1_pp=low, R1_date=date[i], R1_from=date[i - 252], R2_pct=100 * sum(x < 0 for x in gap) / len(gap), days=len(gap), zero_days=gap.count(0.0),
           first=date[0], last=date[-1], closed=trades(closed), with_open=trades(trd), n_open=len(trd) - len(closed), trade_file_max_err=worst)
text = json.dumps(out, ensure_ascii=False, indent=1) + '\n'
Path(sys.argv[1]).write_text(text)
print(text, hashlib.sha256(text.encode()).hexdigest())
