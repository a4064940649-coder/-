#!/usr/bin/env python3
"""利率差對 B-VOL 與四個判定序列的影響：不用平均比重近似，直接用 benchlib_v14 把利率加 Δ 重算 B-VOL。只用 0050 與利率，不含任何策略報酬。
也核央行 EG2WM01 與 A13Rate 的臺灣銀行一年期機動是否相同。用法：python3 -I -B rate_gap_effect_check.py"""
import csv, gzip, io, sys
from pathlib import Path
import numpy as np
R = Path(__file__).resolve().parents[2]; sys.path[:0] = [str(R / 'benchmark'), str(R / 'governance')]
import benchlib_v14 as B
SIG, H0, HV = 0.2261807932679025, 1.0841173705851708, 1.2287
rd = lambda p: list(csv.reader(io.StringIO(gzip.decompress(next((R / 'raw/ext_macro/cbc').glob(p)).read_bytes()).decode('utf-8-sig'))))
a = rd('10359_*/A13Rate.csv.gz'); k = a[0].index('定存利率-一年期-機動'); A = {r[1]: float(r[k]) for r in a[1:] if r and r[0] == '臺灣銀行'}
e = rd('10847_*/EG2WM01.csv.gz'); j = e[0].index('台灣銀行-定期存款-一年-機動(%)')
E = {f"{int(r[0][:4]) - 1911:03d}{r[0][5:]}": float(r[j]) for r in e[1:] if len(r) > j}
c = sorted(set(A) & set(E)); print('重疊月數', len(c), '不同', sum(A[m] != E[m] for m in c)); print('A13Rate 之後', {m: E[m] for m in sorted(E) if m > max(A)})
for s in ('2008-01-02', '2016-01-04', '2021-01-04'):
    nav, rf = {}, {}
    for d in (0.0, 0.0001, 0.0025):
        D = B.Data(start=s); D.rm = D.rm + d; D.rf = B.rf_daily(D.IDX, D.rm)[0]; D = B._truncate_data(D, '2026-10-22')
        nav[d] = B.b_vol(D, SIG)['nav'].to_numpy(float); rf[d] = np.asarray(D.rf)[D.t0 + 1:]
    r = {d: nav[d][1:] / nav[d][:-1] - 1 for d in nav}; yr = len(r[0.0]) / 245.0
    for d in (0.0001, 0.0025):
        db = (r[d] - r[0.0]).sum() / yr * 100; dr = (rf[d] - rf[0.0]).sum() / yr * 100
        print(s, f'Δ {d * 100:.2f}：d_V {-db:+.4f}  d̃0 {(H0 - 1) * dr:+.4f}  d̃V {-dr - HV * (db - dr):+.4f}（每年百分點）')
