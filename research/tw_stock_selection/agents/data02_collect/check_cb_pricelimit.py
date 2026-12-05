#!/usr/bin/env python3
# DATA-02：可轉債日行情與漲跌停價的核對 → cb_pl_check.json
#   1. 2026-12-04 可轉債行情代號 vs 櫃買 OpenAPI 發行資料 ISSBD5（兩個官方來源）
#   2. 可轉債：next_ref ±10% 是否等於 next_limit_up/down（容差＝升降單位）
#   3. 上市漲跌停價：2015-06-01 起 limit_up/open_base ≈ 1.10、limit_down ≈ 0.90（容差：最小跳動）
#   4. 上櫃：前一日 next_limit_up 與 open／收盤日的關係只抽檢合理範圍（next_limit_up/close 在 1.09～1.11）
import os, csv, gzip, json, glob
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
out = {}
cb = [r for r in csv.DictReader(gzip.open(os.path.join(ROOT, 'raw/ext_cb/cb_daily/cb_daily_2026.csv.gz'), 'rt', encoding='utf-8'))]
d = [r for r in cb if r['date'] == '2026-12-04' and r['trade_type'] == '等價']
iss = list(csv.DictReader(gzip.open(sorted(glob.glob(os.path.join(ROOT, 'raw/ext_cb/issue_terms/*.csv.gz')))[-1], 'rt', encoding='utf-8')))
codes = {r['BondCode'].strip() for r in iss if r['BondCode'].strip()}
ids = {r['cb_id'] for r in d}
out['cb_vs_issbd5_20261204'] = dict(cb_daily_ids=len(ids), issbd5_codes=len(codes), both=len(ids & codes), only_daily=sorted(ids - codes)[:15], only_issbd5_n=len(codes - ids))
ok = n = 0; bad = []
for r in cb:
    if r['trade_type'] != '等價' or not r['next_ref']: continue
    n += 1; ref = float(r['next_ref']); up = float(r['next_limit_up']); dn = float(r['next_limit_down'])
    ct = lambda x: 0.05 if x < 150 else 1.0 if x < 1000 else 5.0  # 可轉債升降單位（百元價）：150 以下 0.05、150～1000 為 1、1000 以上 5
    if abs(up - ref * 1.1) <= ct(ref * 1.1) + 1e-9 and abs(dn - ref * 0.9) <= ct(ref * 0.9) + 1e-9: ok += 1
    elif len(bad) < 5: bad.append(r)
out['cb_limit_rule_2026'] = dict(n=n, ok=ok, rate=round(ok / n, 4), bad_examples=[{k: b[k] for k in ('date', 'cb_id', 'next_ref', 'next_limit_up', 'next_limit_down')} for b in bad])
def tick(p):
    return 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1 if p < 1000 else 5
for mk, f, base, up, dn in [('twse', 'twse_pricelimit_2024.csv.gz', 'open_base', 'limit_up', 'limit_down'), ('tpex', 'tpex_pricelimit_2024.csv.gz', 'close', 'next_limit_up', 'next_limit_down')]:
    n = ok = 0; bad = []
    for r in csv.DictReader(gzip.open(os.path.join(ROOT, 'raw/ext_macro/pricelimit', f), 'rt', encoding='utf-8')):
        try:
            b, u, l = float(r[base]), float(r[up]), float(r[dn])
        except ValueError:
            continue
        if b <= 0 or u >= 9999: continue  # 無漲跌幅限制（如上市首五日）標 9999.95
        n += 1
        if abs(u - b * 1.1) <= tick(b * 1.1) + 1e-9 and abs(l - b * 0.9) <= tick(b * 0.9) + 1e-9: ok += 1
        elif len(bad) < 5: bad.append({k: r[k] for k in ('date', 'stock_id', base, up, dn)})
    out['pricelimit_rule_2024_' + mk] = dict(n=n, ok=ok, rate=round(ok / n, 4), bad_examples=bad)
json.dump(out, open(os.path.join(HERE, 'cb_pl_check.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
