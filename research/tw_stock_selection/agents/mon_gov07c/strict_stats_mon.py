#!/usr/bin/env python3
"""稽核部獨立算 20 年主要帳戶的 R1、R2、T1～T4（定義：agents/data_ops/strict_stats/SPEC.md 2df30ebf6a22）。
python3 -I -B strict_stats_mon.py　只讀兩個在庫檔、只印，不寫檔、不跑回測、不用 pandas。"""
import csv, gzip, hashlib
from fractions import Fraction as F
from pathlib import Path
D = Path(__file__).resolve().parents[1] / 'rep_s154c'
def rd(n, h):
    b = (D / n).read_bytes(); assert hashlib.sha256(b).hexdigest().startswith(h), n
    return list(csv.DictReader(gzip.decompress(b).decode('utf-8-sig').splitlines()))
N = rd('nav_strict_2006_10_20.csv.gz', 'f072decfbf82'); T = rd('trades_strict.csv.gz', '8642a19058ac')
assert len(N) == 4916 and len(T) == 697 and [r['date'] for r in N] == sorted({r['date'] for r in N})
s = [F(r['strict_nav']) for r in N]; b = [F(r['e50_per_1m']) for r in N]
g = [((s[i] / s[i - 252] - b[i] / b[i - 252]) * 100, N[i]['date'], N[i - 252]['date']) for i in range(252, len(N))]
w = min(g); neg = sum(x[0] < 0 for x in g)
print(f'R1 {float(w[0]):.6f} 個百分點，{w[2]} → {w[1]}；R2 {neg}／{len(g)} = {neg / len(g) * 100:.6f}%；最多領先 {float(max(g)[0]):.4f}')
def tr(X, t):
    r = [F(x['ret']) for x in X]; p = [F(x['pnl']) for x in X]; W = [x for x in r if x > 0]; L = [x for x in r if x <= 0]
    top = sorted(X, key=lambda x: F(x['pnl']), reverse=True)[:5]
    print(f"{t}：{len(X)} 筆，賺 {len(W)}；T1 {len(W) / len(X) * 100:.6f}%；T2 {float(sum(W) / len(W)) * 100:.6f}%；T3 {float(sum(L) / len(L)) * 100:.6f}%；"
          f"T4 {float(sum(F(x['pnl']) for x in top) / sum(p)) * 100:.6f}%；最賺 5 筆 " + '、'.join(f"{x['code']}({x['ent_date'][:7]})" for x in top))
C = [x for x in T if x['why'] != 'open_end']
tr(C, '已出場'); tr(T, '含期末還抱著')
bad = [x['code'] for x in T if abs((float(x['proceeds']) / float(x['cost']) - 1) - float(x['ret'])) > 1e-9 or abs(float(x['proceeds']) - float(x['cost']) - float(x['pnl'])) > 1e-6]
print('ret、pnl 與成本收入對不上的', len(bad), '；why', {k: sum(x['why'] == k for x in T) for k in {x['why'] for x in T}}, '；出場日最晚', max(x['exit_date'] for x in C), '；進場最早', min(x['ent_date'] for x in T))
