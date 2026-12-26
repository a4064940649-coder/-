#!/usr/bin/env python3
"""現用營收檔和上游彙總表（raw/tsd_extra/revenue_raw 保存的最新一版）逐格比對，只數格子。不連網。用法：python3 -I -B diff_hist.py"""
import collections, csv, gzip, io, hashlib
from pathlib import Path
RS = Path(__file__).resolve().parents[3]; RR = RS / 'raw/tsd_extra/revenue_raw'; F = Path('/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv')
assert hashlib.sha256(F.read_bytes()).hexdigest().startswith('02657e7c4157'); base = collections.defaultdict(dict)
for r in csv.DictReader(open(F, encoding='utf-8')): base[r['month'][:7]][(r['market'], r['code'])] = float(r['revenue_k_twd']) if r['revenue_k_twd'] else None
ix = {l.split('\t')[0]: l.rstrip('\n').split('\t') for l in open(RR / '_index.tsv') if not l.startswith('#')}
gz = lambda p: list(csv.DictReader(io.StringIO(gzip.open(p, 'rb').read().decode('utf-8-sig'))))
tot = same = 0; per = {}; only = collections.Counter(); no = []
for m in sorted(base):
    d = []; n = 0
    for t, b in (('twse', 'sii'), ('tpex', 'otc')):
        p = f'data/mops/revenue_hist/{m}_{t}.csv'; x = ix.get(p)
        if not x: no.append(m + t); continue
        c = [RR / 'rev/mops/revenue_hist' / f'{m}_{t}.csv.{x[4][:12]}.gz', RR / 'first/mops/revenue_hist' / f'{m}_{t}.csv.gz']
        f = next((q for q in (c if x[1] != x[4] else c[1:]) if q.exists()), None)
        if f is None or (x[1] != x[4] and f != c[0]): no.append(m + t + '（缺最新版）'); continue
        for r in gz(f):
            k = (b, r['stock_id'].strip()); v = r['當月營收'].strip()
            if k not in base[m]: only[m] += 1; continue
            if v: n += 1; d += [(k[1], base[m][k], float(v))] if base[m][k] != float(v) else []
    tot += n
    if n: per[m] = (n, d)
print('比得到的月份', len(per), min(per), max(per), '格數', tot, '不同', sum(len(d) for _, d in per.values()), '缺檔', len(no), no[:2], no[-3:])
print({m: len(d) for m, (n, d) in per.items() if d}); print('上游有、現用檔沒有的格', sum(only.values()), dict(list(only.items())[-3:])); print(per['2026-09'][1] if '2026-09' in per else '')
