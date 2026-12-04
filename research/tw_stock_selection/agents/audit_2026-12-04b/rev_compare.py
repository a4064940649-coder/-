#!/usr/bin/env python3
"""任務 2(1)：tw_revenue.csv（基底檔）2026-09 上市 vs 倉庫彙總表各版本。只讀。用法：python3 -I -B rev_compare.py"""
import json, gzip, io, hashlib, re
from pathlib import Path
import pandas as pd
RS = Path('/home/user/-/research/tw_stock_selection')
RR = RS / 'raw/tsd_extra/revenue_raw'
BASE = '/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv'
HERE = Path(__file__).resolve().parent
def rd(p):
    d = pd.read_csv(p, dtype={'stock_id': str}); return d[d['stock_id'].str.fullmatch(r'[1-9]\d{3}')].set_index('stock_id')
def blob_sha(p):
    b = gzip.open(p).read(); return hashlib.sha1(b'blob %d\0' % len(b) + b).hexdigest()
idx = pd.read_csv(RR / '_index.tsv', sep='\t').set_index('#source_path')
base = pd.read_csv(BASE, dtype={'code': str}, parse_dates=['month'])
out = dict(base=dict(path=BASE, sha256=hashlib.sha256(open(BASE, 'rb').read()).hexdigest(), last_month=str(base['month'].max().date()),
                     n_sii_2026_09=int(((base['month'] == '2026-09-01') & (base['market'] == 'sii')).sum())))
b9 = base[(base['month'] == '2026-09-01') & (base['market'] == 'sii')].set_index('code')['revenue_k_twd']
vers = [('first', RR / 'first/mops/revenue_hist/2026-09_twse.csv.gz')] + [(p.name.split('.')[-2], p) for p in sorted((RR / 'rev/mops/revenue_hist').glob('2026-09_twse.csv.*.gz'), key=lambda p: p.stat().st_mtime)]
V = {}
for name, p in vers:
    V[name] = rd(p); print('版本', name, blob_sha(p)[:12], len(V[name]), pd.Timestamp(p.stat().st_mtime, unit='s'))
out['repo_2026_09_versions'] = [dict(name=n, blob=blob_sha(p), n=int(len(V[n])), file_mtime_utc=str(pd.Timestamp(p.stat().st_mtime, unit='s'))) for n, p in vers]
out['index_row'] = idx.loc['data/mops/revenue_hist/2026-09_twse.csv'].to_dict()
latest = V[vers[-1][0]]
oct_ = rd(sorted((RR / 'rev/mops/revenue_hist').glob('2026-10_twse.csv.*.gz'), key=lambda p: p.stat().st_mtime)[-1])
aug = rd(sorted((RR / 'rev/mops/revenue_hist').glob('2026-08_twse.csv.*.gz'), key=lambda p: p.stat().st_mtime)[-1])
common = b9.index.intersection(latest.index)
diff = [c for c in common if abs(b9[c] - latest.loc[c, '當月營收']) > 0.5]
out['n_common'] = int(len(common)); out['only_base'] = sorted(set(b9.index) - set(latest.index)); out['only_repo'] = sorted(set(latest.index) - set(b9.index))
print('共同', len(common), '不同', diff, '只基底', out['only_base'], '只倉庫', len(out['only_repo']))
rows = []
for c in diff:
    r = dict(code=c, name=latest.loc[c, 'name'], base=float(b9[c]))
    for n in V: r['repo_' + n] = float(V[n].loc[c, '當月營收']) if c in V[n].index else None
    r['diff'] = r['repo_' + vers[-1][0]] - r['base']; r['diff_pct'] = round(r['diff'] / r['base'] * 100, 2)
    # 三項算術：10 月表的「上月營收」、10 月累計 − 10 月當月 − 8 月累計、去年同月（9 月表）
    r['oct_table_prev_month'] = float(oct_.loc[c, '上月營收']) if c in oct_.index else None
    if c in oct_.index and c in aug.index:
        r['sep_from_cumulative'] = float(oct_.loc[c, '當月累計營收'] - oct_.loc[c, '當月營收'] - aug.loc[c, '當月累計營收'])
    r['sep_cum_latest_minus_aug_cum'] = float(latest.loc[c, '當月累計營收'] - aug.loc[c, '當月累計營收']) if c in aug.index else None
    r['first_changed_in'] = next((n for n in V if c in V[n].index and abs(V[n].loc[c, '當月營收'] - b9[c]) > 0.5), None)
    r['who_matches_oct_prev'] = ('repo' if abs(r['oct_table_prev_month'] - r['repo_' + vers[-1][0]]) < 0.5 else 'base' if abs(r['oct_table_prev_month'] - r['base']) < 0.5 else 'neither') if r['oct_table_prev_month'] is not None else None
    rows.append(r)
pd.set_option('display.width', 250)
print(pd.DataFrame(rows).to_string())
out['diff_2026_09'] = rows
# 其他月份：基底檔 vs 倉庫最新版（本機有封存的月份），看 9 月是不是特例
other = {}
for p in sorted((RR / 'first/mops/revenue_hist').glob('*_twse.csv.gz')):
    mon = p.name[:7]
    if mon < '2024-09' or mon > '2026-09': continue
    cand = sorted((RR / 'rev/mops/revenue_hist').glob(f'{mon}_twse.csv.*.gz'), key=lambda q: q.stat().st_mtime)
    L = rd(cand[-1] if cand else p)
    bm = base[(base['month'] == mon + '-01') & (base['market'] == 'sii')].set_index('code')['revenue_k_twd']
    cm = bm.index.intersection(L.index)
    d = [c for c in cm if abs(bm[c] - L.loc[c, '當月營收']) > 0.5]
    other[mon] = dict(n_common=int(len(cm)), n_diff=len(d), codes=d[:30], n_versions=1 + len(cand))
    print(mon, other[mon])
out['base_vs_repo_latest_by_month'] = other
# revenue_seen 2026-09：上游記錄各公司首次出現的時點
seen = sorted((RR / 'first/meta/revenue_seen/2026-09').glob('*.csv.gz'))
out['revenue_seen_2026_09_files'] = [p.name for p in seen]
ss = {}
for p in seen:
    for c in pd.read_csv(p, dtype={'stock_id': str})['stock_id']:
        ss.setdefault(c, p.name[:17])
out['revenue_seen_first_for_diff_codes'] = {c: ss.get(c) for c in diff}
print(out['revenue_seen_first_for_diff_codes'])
json.dump(out, open(HERE / 'rev_compare.json', 'w'), ensure_ascii=False, indent=1, default=str)
