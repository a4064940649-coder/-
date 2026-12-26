#!/usr/bin/env python3
"""基準營收檔（到 2026-12）留空的格會讓哪些上市公司算不出分數。只數格子，不算分數、不算報酬、不連網、不讀 forward。
規則照 s19lib.rev_std：營收 ≤0 當缺值；D(m)＝營收(m)−營收(m−12)；分數要 D(m) 與 D(m−1…m−24) 全部有值。所以 m 月的分數要 m−36…m 共 37 個月都有營收，缺任何一格，最多影響 37 個月。
股池：面板延伸檔最後一日上市（MK＝1）且不是創新板的代號（面板固定 1,222 檔之外的新上市另列）。
用法：python3 -I -B gap_scan.py --ledger <REV_VERSIONS.csv> --cache <延伸面板資料夾> [--last 2026-11] [--out x.csv]"""
import argparse, collections, csv, json
import numpy as np, pandas as pd
ap = argparse.ArgumentParser(); ap.add_argument('--base', default='/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv'); ap.add_argument('--ledger', required=True)
ap.add_argument('--cache', required=True); ap.add_argument('--last', default='2026-11'); ap.add_argument('--out'); a = ap.parse_args()
r = pd.read_csv(a.base, dtype={'code': str}); r['month'] = r['month'].astype(str).str[:7]; name = dict(zip(r['code'], r['name'].astype(str))); baselast = r['month'].max()
V = pd.read_csv(a.ledger, dtype=str, keep_default_na=False); V = V[V['kind'].eq('seen') & V['month'].gt(baselast) & V['month'].le(a.last)]
V = V.sort_values('upstream_utc', kind='stable').drop_duplicates(['month', 'market', 'code'], keep='first'); part1 = set(V.loc[V['part'].ne('0'), 'code']); V = V[V['part'].eq('0')]
q = pd.concat([r[['month', 'market', 'code', 'revenue_k_twd']], V[['month', 'market', 'code', 'revenue_k_twd']].assign(revenue_k_twd=lambda x: x['revenue_k_twd'].astype(float))])
q['pri'] = (q['market'] != 'sii').astype(int); q = q.sort_values(['month', 'code', 'pri']).drop_duplicates(['month', 'code'])
W = q.pivot(index='month', columns='code', values='revenue_k_twd'); months = [str(p) for p in pd.period_range('2024-01', a.last, freq='M')]; W = W.reindex(months)
z = np.load(a.cache + '/panel_cs.npz'); i = np.load(a.cache + '/innov.npz'); cols = z['COLS'].astype(str); inn = dict(zip(i['COLS'].astype(str), i['A'][-1])); pool = [c for c, m in zip(cols, z['MK'][-1]) if m == 1 and not inn.get(c, False)]
G = collections.defaultdict(list)
for c in pool:
    if c not in W.columns or W[c].isna().all(): G['外國公司（part＝1），規則本來就不收' if c in part1 else '整段沒有營收'].append((c, '', 0)); continue
    v = W[c]; miss = [m for m in months if not (v[m] > 0)]
    if not miss: G['齊全'].append((c, '', 0)); continue
    ok = [m for m in months if v[m] > 0]
    if not ok: G['營收都是 0 或負'].append((c, '', len(miss))); continue
    lead = [m for m in miss if m < ok[0]]; inner = [m for m in miss if ok[0] < m < ok[-1]]; tail = [m for m in miss if m > ok[-1]]; blank = [m for m in miss if pd.isna(v[m])]
    blankin = [m for m in tail + inner if m in blank]; k = '真的留空（中間或尾端沒有列）' if blankin else '營收 0 或負（最近月份）' if tail else '營收 0 或負（中間月份）' if inner else '開頭缺（營收紀錄較晚開始）'
    G[k].append((c, '缺：' + '、'.join(m + ('' if m in blank else '(≤0)') for m in (tail + inner or lead)[:14]) + (f'；另開頭缺 {len(lead)} 個月到 {lead[-1]}' if lead and (tail or inner) else '') + f'；最後一個缺月 {max(miss)}，分數最早 {pd.Period(max(miss), "M") + 37}', len(miss)))
print(json.dumps(dict(股池=len(pool), 月份=[months[0], months[-1]], 各類家數={k: len(v) for k, v in G.items()}), ensure_ascii=False))
for k, v in G.items():
    if k != '齊全': print(f'\n【{k}】{len(v)} 家'); print('\n'.join(f'{c} {name.get(c, "")} {t}' for c, t, _ in v) if '開頭' not in k and '外國' not in k else '、'.join(c + name.get(c, '') for c, _, _ in v))
if a.out:
    with open(a.out, 'w', encoding='utf-8', newline='') as f:
        w = csv.writer(f, lineterminator='\n'); w.writerow(['code', 'name', 'class', 'n_missing', 'detail']); [w.writerow([c, name.get(c, ''), k, n, t]) for k, v in G.items() if k != '齊全' for c, t, n in v]
