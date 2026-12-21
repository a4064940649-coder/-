#!/usr/bin/env python3
"""N06 可行性補充：PCR 檔未平倉量 vs TXO 一般時段逐契約未沖銷量加總，不相等日的原因（只看口數加總，不讀價格、不印水位）。
規則假設：到期日當天，PCR 未平倉量＝全部契約加總 − 當日到期那一組（到期月份(週別)代碼）的未沖銷量。輸出 FEASIBILITY_OI.json。python3 -I -B"""
import csv, gzip, io, json, datetime
from collections import Counter, defaultdict
from pathlib import Path
HERE = Path(__file__).resolve().parent
TD = HERE.parent.parent / 'raw' / 'official' / 'taifex' / '20261221'
pcr = {}
for p in sorted(TD.glob('PCR_2*.csv')):
    if len(p.stem) != 10:
        continue
    for r in list(csv.reader(io.StringIO(p.read_bytes().decode('big5', 'replace'))))[1:]:
        if r and r[0].strip():
            pcr[r[0].strip().replace('/', '-')] = (float(r[4]), float(r[5]))
by = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0]))
for p in sorted(TD.glob('TXO_daily_*.csv.gz')):
    rd = csv.reader(io.StringIO(gzip.open(p).read().decode('big5', 'replace')))
    h = next(rd); ix = {k: i for i, k in enumerate(h)}
    for r in rd:
        if len(r) < 18 or r[ix['交易時段']].strip() != '一般':
            continue
        oi = r[ix['未沖銷契約數']].strip().replace(',', '')
        if oi in ('', '-'):
            continue
        d = r[0].strip().replace('/', '-')
        by[d][r[ix['到期月份(週別)']].strip()][0 if r[ix['買賣權']].strip() == '賣權' else 1] += float(oi)
res = Counter(); wd_mis = Counter(); wd_all = Counter(); unexplained = []
for d, g in by.items():
    tot = [sum(v[0] for v in g.values()), sum(v[1] for v in g.values())]
    wd = datetime.date.fromisoformat(d).weekday(); wd_all[wd] += 1
    if tuple(tot) == pcr[d]:
        res['equal_total'] += 1; continue
    wd_mis[wd] += 1
    hit = [e for e, v in g.items() if (tot[0] - v[0], tot[1] - v[1]) == pcr[d]]
    if len(hit) == 1:
        res['equal_total_minus_one_expiry'] += 1
    elif len(hit) > 1:
        res['ambiguous'] += 1
    else:
        res['unexplained'] += 1
        if len(unexplained) < 30:
            unexplained.append(d)
out = {'n_dates': len(by), 'result': dict(res), 'mismatch_by_weekday(0=Mon)': dict(wd_mis), 'all_by_weekday': dict(wd_all), 'unexplained_dates': unexplained}
(HERE / 'FEASIBILITY_OI.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps(out, ensure_ascii=False))
