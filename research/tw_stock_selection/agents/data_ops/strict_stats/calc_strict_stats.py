#!/usr/bin/env python3
"""python3 -I -B calc_strict_stats.py <輸出.json>　照 SPEC.md 算；只讀 agents/rep_s154c 的兩個檔。"""
import csv, gzip, hashlib, json, sys
D = '/home/user/-/research/tw_stock_selection/agents/rep_s154c/'
def rd(f, h):
    b = open(D + f, 'rb').read(); assert hashlib.sha256(b).hexdigest().startswith(h), f
    return list(csv.DictReader(gzip.decompress(b).decode().splitlines()))
n = rd('nav_strict_2006_10_20.csv.gz', 'f072decfbf82'); t = rd('trades_strict.csv.gz', '8642a19058ac'); assert (len(n), len(t)) == (4916, 697)
s = [float(x['strict_nav']) for x in n]; e = [float(x['e50_per_1m']) for x in n]
r = [((s[i] / s[i - 252] - 1) - (e[i] / e[i - 252] - 1), n[i]['date']) for i in range(252, len(n))]
def tr(x):
    a = [float(y['ret']) for y in x]; p = [float(y['pnl']) for y in x]; w = [y for y in a if y > 0]; l = [y for y in a if y <= 0]
    top = sorted(x, key=lambda y: -float(y['pnl']))[:5]
    return {'筆數': len(x), 'T1勝率%': len(w) / len(a) * 100, 'T2賺的平均%': sum(w) / len(w) * 100, 'T3賠的平均%': sum(l) / len(l) * 100, 'T4最賺5筆占比%': sum(sorted(p)[-5:]) / sum(p) * 100, '最賺5筆': [(y['code'], y['ent_date'], y['exit_date']) for y in top]}
o = {'R1最多落後_百分點': min(r)[0] * 100, 'R1日期': min(r)[1], 'R1天數': len(r), 'R2落後比例%': sum(x < 0 for x, _ in r) / len(r) * 100, '已出場': tr([x for x in t if x['why'] != 'open_end']), '含期末持有（參考）': tr(t)}
json.dump(o, open(sys.argv[1], 'w', encoding='utf-8'), ensure_ascii=False, indent=1); print(json.dumps(o, ensure_ascii=False, indent=1))
