#!/usr/bin/env python3
"""資料組 D-477 ①（A8）：meta_lists（產業別歷史、停牌、上櫃終止原因）對帳。只核筆數，不算報酬、不連網、不改檔。
用法（研究中心根目錄）：python3 -I -B agents/data_ops/reconcile_meta_lists.py <輸出 json>"""
import collections, glob, json, re, sys
from pathlib import Path
import pandas as pd
R = Path(__file__).resolve().parents[2]; M = R / 'raw/tsd_extra_new/7e6e6ed4/meta_lists/first/meta'; rd = lambda f: pd.read_csv(M / f, dtype=str, keep_default_na=False); four = r'[1-9]\d{3}'; o = {}
fs = sorted(glob.glob(str(R / 'raw/ext_tpex_hist/tables/daily/*/*.parquet'))); A = []
for f in fs: d = pd.read_parquet(f, columns=['date', 'code', 'close']); d['market'] = 'tpex'; A.append(d)
for pat in ('raw/tsd_extra/daily/*/*.parquet', 'raw/tsd_extra_inc/7e6e6ed4/daily/*/*.parquet'):
    for f in sorted(glob.glob(str(R / pat))): d = pd.read_parquet(f, columns=['date', 'code', 'close', 'market']); A.append(d[d.market.isin(['twse', 'tpex'])])
K = pd.concat(A); K['date'] = K.date.astype(str).str[:10]; K['code'] = K.code.astype(str); K['close'] = pd.to_numeric(K.close, errors='coerce'); K = K[K.code.str.fullmatch(four)].drop_duplicates(['date', 'code'], keep='last'); days = sorted(K.date.unique()); di = {d: i for i, d in enumerate(days)}; last = days[-1]
O = K[K.market == 'tpex']; seen = O.groupby('code').date.agg(['min', 'max']); T = O[O.close > 0]; lt = T.groupby('code').date.max(); o['daily_range'] = [days[0], last]
# 1 上櫃終止原因
r = rd('otc_delist_reason/otc_delist_reason.csv.gz'); d = rd('delisted.csv.gz'); d = d[d.market == 'tpex']; t = rd('otc_to_twse.csv.gz'); kr = set(zip(r.delist_date, r.stock_id)); kd = set(zip(d.delist_date, d.stock_id)); kt = set(zip(t.transfer_date, t.stock_id)); tr = set(zip(r[r.reason_label == '轉上市'].delist_date, r[r.reason_label == '轉上市'].stock_id))
q = r[r.stock_id.str.fullmatch(four) & (r.delist_date >= '2007-07-03') & (r.delist_date <= last)]; miss, gap, late = [], collections.Counter(), []
for x in q.itertuples():
    if x.stock_id not in seen.index: miss.append([x.delist_date, x.stock_id, x.name, x.reason_label]); continue
    mx = O[(O.code == x.stock_id) & (O.date < x.delist_date)].date.max(); after = O[(O.code == x.stock_id) & (O.date >= x.delist_date)].date
    if len(after): late.append([x.delist_date, x.stock_id, x.name, x.reason_label, after.min()])
    n = sum(1 for z in days[di[mx] + 1:] if z < x.delist_date) if isinstance(mx, str) else None; gap['無資料' if n is None else '最後一筆日 K 就在終止前一交易日' if n == 0 else '差 1～20 個交易日' if n <= 20 else '差超過 20 個交易日'] += 1
gone = [c for c in seen.index if seen.loc[c, 'max'] < days[-30]]; rs = set(r.stock_id)
o['otc_delist'] = dict(rows=len(r), by_reason=r.reason_label.value_counts().to_dict(), delisted_csv_rows=len(kd), delisted_in_reason=len(kd & kr), transfer_rows=len(tr), otc_to_twse_rows=len(kt), transfer_match=len(tr & kt), transfer_only_reason=sorted(tr - kt), transfer_only_list=sorted(kt - tr), in_daily_range=len(q), no_daily_at_all=miss, last_row_vs_delist=dict(gap), rows_on_or_after_delist=late, daily_vanished_codes=len(gone), vanished_not_in_reason=[[c, seen.loc[c, 'max']] for c in gone if c not in rs], rule_text_empty=int((r.rule_text == '').sum()), rule_text_empty_by_reason=r[r.rule_text == ''].reason_label.value_counts().to_dict())
# 2 停牌區間（上櫃）對日 K
h = rd('halt_spans.csv.gz'); h4 = h[h.stock_id.str.fullmatch(four) & (h.start >= days[0])]; ok = part = none = nol = 0; ex = []; TK = set(zip(T.date, T.code))
for x in h4.itertuples():
    e = x.end if x.end else last; w = [z for z in days if x.start <= z <= e]; live = [z for z in w if x.stock_id in seen.index and z <= seen.loc[x.stock_id, 'max']]
    if x.stock_id not in seen.index or not w: nol += 1; continue
    n = sum((z, x.stock_id) in TK for z in w)
    if n == 0: ok += 1
    else: part += 1; ex.append([x.stock_id, x.start, x.end, x.days, len(w), n])
CH = T.sort_values(['code', 'date']); CH['i'] = CH.date.map(di); CH['g'] = CH.i - CH.groupby('code').i.shift(1) - 1; big = CH[(CH.g >= 5) & (CH.date >= h.start.min())]; cov = 0; sp = collections.defaultdict(list)
for x in h4.itertuples(): sp[x.stock_id].append((x.start, x.end or last))
unc = []
for x in big.itertuples():
    a, b = days[int(x.i - x.g)], days[x.i - 1]
    if any(s <= b and e >= a for s, e in sp[x.code]): cov += 1
    else: unc.append([x.code, a, b, int(x.g)])
o['halt_spans'] = dict(rows=len(h), markets=h.market.value_counts().to_dict(), range=[h.start.min(), h.start.max()], open_ended=int((h.open_ended == '1').sum()), four_digit=len(h4), no_trade_in_span=ok, traded_in_span=part, not_comparable=nol, traded_examples=ex[:12], daily_gaps_5plus=len(big), gaps_covered=cov, gaps_not_covered=len(unc), gaps_not_covered_by_year=dict(sorted(collections.Counter(u[1][:4] for u in unc).items())), gaps_not_covered_examples=unc[:10])
l = rd('longhalt.csv.gz'); o['longhalt'] = dict(rows=len(l), markets=l.market.value_counts().to_dict(), first_asof=[l.first_asof.min(), l.first_asof.max()], src=l.src.value_counts().to_dict(), codes=int(l.stock_id.nunique()))
# 3 產業別：現值段對官方月營收彙總（上市）、第三方 stock_list；歷史段對已下市公司
p = rd('industry_hist/industry_pit.csv.gz'); cur = p[(p.end == '')]; nz = lambda s: re.sub(r'(工業|事業|業|類)$', '', s.replace('（', '').strip()); off = pd.read_csv(sorted(glob.glob(str(R / 'raw/official/openapi_daily/2026-12-24/*mops_rev_twse.csv')))[-1], dtype=str, encoding='utf-8-sig')
def cmp(mk, codes, inds):
    a = dict(zip(cur[cur.market == mk].stock_id, cur[cur.market == mk].industry)); allb = {c: i for c, i in zip(codes, inds) if isinstance(c, str) and re.fullmatch(four, c)}; b = {c: i for c, i in allb.items() if isinstance(i, str) and i.strip()}; k = sorted(set(a) & set(b)); df = [[c, a[c], b[c]] for c in k if nz(a[c]) != nz(b[c])]
    return dict(other_blank_industry=len(allb) - len(b), both=len(k), same=len(k) - len(df), different=len(df), diff_pairs=collections.Counter(f'{x[1]}→{x[2]}' for x in df).most_common(12), only_pit=len(set(a) - set(b)), only_other=sorted(set(b) - set(a))[:20], n_only_other=len(set(b) - set(a)))
s = pd.read_csv(R / 'raw/ext_vendor/stevenhsiehsheng-ctrl/tw-stock-screener/data/stock_list.csv', dtype=str); TW = K[K.market == 'twse'].groupby('code').date.max()
dl = json.load(open(R / 'raw/official/twse_openapi_delist/20261223/suspendListing.json', encoding='utf-8')); td = {x['Code'].strip() for x in dl if re.fullmatch(four, x['Code'].strip()) and int(x['DelistingDate'].split('/')[0]) >= 104}
od = {c for c, dd, lb in zip(r.stock_id, r.delist_date, r.reason_label) if re.fullmatch(four, c) and dd >= '2015' and lb != '轉上市'}; have = lambda mk: set(p[p.market == mk].stock_id)
ch = pd.concat([rd('industry_hist/twse_changes.csv.gz').assign(mk='twse'), rd('industry_hist/tpex_changes.csv.gz').assign(mk='tpex')]); starts = set(zip(p.market, p.stock_id, p.start)); norm = ch[ch.stock_id.str.fullmatch(four)]
ov = 0
for (_, _), g in p[(p.start != '')].groupby(['market', 'stock_id']):
    g = g.sort_values('start'); ov += sum(1 for a, b in zip(g.end[:-1], g.start[1:]) if a == '' or a >= b)
o['industry'] = dict(rows=len(p), codes=int(p.stock_id.nunique()), basis=p.basis.value_counts().to_dict(), overlap_segments=ov, twse_vs_official_mops_202611=cmp('twse', off['公司代號'], off['產業別']), twse_vs_stock_list=cmp('twse', s[s.market == 'TWSE'].code, s[s.market == 'TWSE'].industry), tpex_vs_stock_list=cmp('tpex', s[s.market != 'TWSE'].code, s[s.market != 'TWSE'].industry), stock_list_markets=s.market.value_counts().to_dict(), changes=len(norm), changes_in_pit=sum((a, b, c) in starts for a, b, c in zip(norm.mk, norm.stock_id, norm.effective_date)), twse_delisted_2015on=len(td), twse_delisted_with_any=len(td & have('twse')), tpex_delisted_2015on=len(od), tpex_delisted_with_any=len(od & have('tpex')))
json.dump(o, open(sys.argv[1], 'w'), ensure_ascii=False, indent=1, default=str); print(json.dumps(o, ensure_ascii=False, default=str))
