#!/usr/bin/env python3
"""資料組 D-477 ①（A1）：已下市上市公司缺的月營收，用季營收「三等分」的估計檔 DATAVER-REV-E1。**只是估計值，不是申報值。**
只輸出估計列，不和任何營收檔合併、不改任何舊檔。不連網、不算報酬。
來源只用庫內 raw/tsd_extra/fs_xbrl（季報 revenue_ytd，元）；已知月份取 REV-U1。母體與 37 個月齊全口徑同 delisted_revenue_options.py（自檢須與 REV-U1 第 10 條相同）。
用法（研究中心根目錄）：python3 -I -B agents/data_ops/build_rev_e1.py <全新的輸出資料夾>"""
import collections, glob, gzip, hashlib, json, re, sys
from pathlib import Path
import numpy as np, pandas as pd
R = Path(__file__).resolve().parents[2]; OUT = Path(sys.argv[1]); OUT.mkdir(parents=True); raw = R / 'raw'; DV = R / 'agents/data_ops/dataver'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest(); four = re.compile(r'^[1-9]\d{3}$')
def num(x):
    try: v = float(str(x).replace(',', '').strip()); return v if np.isfinite(v) else None
    except ValueError: return None
U1F = DV / 'REV-U1/tw_revenue_U1.csv.gz'; U1 = pd.read_csv(U1F, dtype=str); U1['m'] = U1.month.str[:7]; uval = {(m, c): num(v) for m, c, v in zip(U1.m, U1.code, U1.revenue_k_twd)}; have = set(uval); LAST = U1.m.max()
names = collections.defaultdict(set); rows = []
for c, n in zip(U1.code, U1.name.fillna('')): names[c].add(n)
for f in sorted(raw.glob('tsd_extra/revenue_raw/**/*.gz')) + sorted(raw.glob('tsd_extra_inc/7e6e6ed4/revenue_raw/**/*.gz')):
    if 'esb' in f.name: continue
    d = pd.read_csv(f, dtype=str)
    if {'stock_id', 'name', '當月營收'} <= set(d.columns):
        for c, n in zip(d.stock_id.astype(str).str.strip(), d.name.astype(str)): names[c].add(n)
a = pd.read_csv(raw / 'pre2015/asoul_twse_2007_2015H1.csv.gz', usecols=['date', 'code'], dtype=str); a['market'] = 'sii'; rows.append(a)
for f in sorted(raw.glob('tsd_extra/daily/*/*.parquet')):
    d = pd.read_parquet(f, columns=['date', 'code', 'market', 'name']); d = d[d.market.isin(['twse', 'tpex'])]; nd = d.drop_duplicates('code')
    for c, n in zip(nd.code.astype(str), nd.name.astype(str)): names[c].add(n)
    d['market'] = d.market.map({'twse': 'sii', 'tpex': 'otc'}); rows.append(d[['date', 'code', 'market']])
for f in sorted(raw.glob('ext_tpex_hist/tables/daily/*/*.parquet')): d = pd.read_parquet(f, columns=['date', 'code']); d['market'] = 'otc'; rows.insert(1, d)
K = pd.concat(rows); K['date'] = K.date.astype(str).str[:10]; K['code'] = K.code.astype(str); K = K[K.code.str.match(four)]; KM = K.assign(m=K.date.str[:7]).drop_duplicates(['m', 'code']); del K, rows
for f in (R / 'agents/o_rev_survivorship/src_taiwanan.csv', raw / 'alt/upstream_revenue_delisted/20261223/revenue_delisted.csv'):
    d = pd.read_csv(f, dtype=str)
    for c, n in zip(d['code' if 'code' in d.columns else 'stock_id'].str.strip(), d.name.fillna('')): names[c].add(n)
dl = json.load(open(raw / 'official/twse_openapi_delist/20261223/suspendListing.json', encoding='utf-8'))
for x in dl: names[x['Code'].strip()].add(x['Company'].strip())
KY = {c for c, s in names.items() if any('KY' in x.upper() or x.strip().upper().startswith(('F-', 'F*')) for x in s)}; DR = {c for c, s in names.items() if any(re.search(r'-?DR$|ＤＲ', x.upper()) for x in s)}
roc = lambda s: f'{int(s.split("/")[0]) + 1911}-{s.split("/")[1]}-{s.split("/")[2]}'; dmap = {x['Code'].strip(): roc(x['DelistingDate']) for x in dl if four.match(x['Code'].strip())}
KX = KM[~KM.code.isin(KY | DR) & ~KM.code.str.startswith('91') & (KM.m >= '2007-01') & (KM.m <= LAST) & (KM.market == 'sii')]; P = [(m, c) for m, c in zip(KX.m, KX.code) if c in dmap and dmap[c] > m + '-31']
ui = json.load(open(DV / 'union_20261223/union_info.json'))['coverage_U1']; bad = [y for y in range(2007, 2027) if [sum(k in have for k in P if k[0][:4] == str(y)), sum(k[0][:4] == str(y) for k in P)] != ui[str(y)]['later_delisted_sii']]; assert not bad, f'母體自檢不符 {bad}'
# ---- 季營收（千元）
XF = sorted(raw.glob('tsd_extra/fs_xbrl/*/*.parquet')); X = pd.concat([pd.read_parquet(f, columns=['period', 'code', 'report', 'revenue_ytd', 'source_file']) for f in XF]); X = X[X.revenue_ytd.notna()]; assert not X.duplicated(['period', 'code']).any()
ytd = {(q, c): (v / 1000, r, s) for q, c, r, v, s in X.itertuples(index=False)}; Q = {}
for (q, c), (v, r, s) in ytd.items():
    if q[5] == '1': Q[q, c] = (v, r, s, '')
    elif (p := (f'{q[:5]}{int(q[5]) - 1}', c)) in ytd: Q[q, c] = (v - ytd[p][0], r, s, 'mixed_report' if ytd[p][1] != r else '')
qof = lambda m: f'{m[:4]}Q{(int(m[5:7]) - 1) // 3 + 1}'; qm = lambda q: [f'{q[:4]}-{3 * (int(q[5]) - 1) + i:02d}' for i in (1, 2, 3)]
FIN = {'2833', '2856'}  # 金融業期限未查證，保守用較晚日（稽核部 MON_D477_DATAVER_CHECK）
dead = lambda q, c: {'1': f'{q[:4]}-05-' + ('31' if c in FIN else '15'), '2': f'{q[:4]}-08-' + ('31' if c in FIN else '14'), '3': f'{q[:4]}-11-' + ('30' if c in FIN else '14'), '4': f'{int(q[:4]) + 1}-03-31'}[q[5]]
miss = {(m, c) for m, c in P if (m, c) not in have and m >= '2013-01'}; cq = sorted({(qof(m), c) for m, c in miss}); est, no_q, nonpos = [], [], []
for q, c in cq:
    unk = [m for m in qm(q) if (m, c) not in have]
    if (q, c) not in Q: no_q.append((q, c, sum((m, c) in miss for m in unk))); continue
    v, r, s, fl = Q[q, c]; rest = v - sum(uval[m, c] or 0 for m in qm(q) if m not in unk)
    if rest <= 0: nonpos.append((q, c, sum((m, c) in miss for m in unk))); continue
    for m in unk: est.append(dict(month=m + '-01', market='sii', code=c, revenue_k_twd_est=round(rest / len(unk), 1), method='exact_remainder' if len(unk) == 1 else f'equal_split_{len(unk)}', quarter=q, quarter_revenue_k_twd=round(v, 1), usable_not_before=dead(q, c), in_population=int((m, c) in miss), report=r, flag=fl, source_file=s))
F = pd.DataFrame(est).sort_values(['month', 'code']); b = F.to_csv(index=False, lineterminator='\n').encode(); (OUT / 'revenue_estimates_E1.csv.gz').write_bytes(gzip.compress(b, 9, mtime=0)); assert not F.duplicated(['month', 'code']).any() and not set(zip(F.month.str[:7], F.code)) & have
# ---- 涵蓋（37 個月齊全；估計月只有季報法定期限 ≤ 訊號日約 m+1 月 12 日才算）
E = {(m[:7], c): d for m, c, d in zip(F.month, F.code, F.usable_not_before)}; ago = lambda m, i: (lambda n: f'{n // 12:04d}-{n % 12 + 1:02d}')(int(m[:4]) * 12 + int(m[5:7]) - 1 - i); cov = {}
for y in range(2013, 2021):
    g = [k for k in P if k[0][:4] == str(y)]; f1 = f2 = 0
    for m, c in g:
        w = [(ago(m, i), c) for i in range(37)]; sig = ago(m, -1) + '-12'; f1 += all(k in have for k in w); f2 += all(k in have or (k in E and E[k] <= sig) for k in w)
    cov[y] = dict(company_months=len(g), have_U1=sum(k in have for k in g), have_with_est=sum(k in have or k in E for k in g), full37_U1=f1, full37_with_est_usable=f2)
# ---- 三等分的誤差：已下市上市公司中三個月都有真值的公司季
er = []; tot = []
for (q, c), (v, *_ ) in Q.items():
    if c in dmap and dmap[c] >= '2013' and c not in KY | DR and v > 0 and all(uval.get((m, c)) for m in qm(q)): tot.append(abs(sum(uval[m, c] for m in qm(q)) / v - 1)); er += [abs(v / 3 / uval[m, c] - 1) for m in qm(q)]
er, tot = np.array(er), np.array(tot)
info = dict(estimate_only=True, rows=len(F), rows_in_population=int(F.in_population.sum()), codes=int(F.code.nunique()), missing_months=len(miss), missing_codes=len({c for _, c in miss}), not_filled_no_quarter=sum(x[2] for x in no_q), not_filled_nonpositive=sum(x[2] for x in nonpos), nonpositive_quarters=[list(x[:2]) for x in nonpos], codes_never_filled=sorted({c for _, c in miss} - set(F.code)),
            by_method=F.method.value_counts().to_dict(), by_year=F[F.in_population == 1].month.str[:4].value_counts().sort_index().to_dict(), missing_by_year=dict(sorted(collections.Counter(m[:4] for m, _ in miss).items())), mixed_report_rows=int((F.flag != '').sum()), coverage=cov,
            split_error_delisted=dict(company_months=len(er), median=float(np.median(er)), within_10pct=float((er <= .1).mean()), within_25pct=float((er <= .25).mean()), over_50pct=float((er > .5).mean()), quarter_total_within_1pct=float((tot <= .01).mean()), company_quarters=len(tot)),
            csv_sha256=hashlib.sha256(b).hexdigest(), gz_sha256=sha(OUT / 'revenue_estimates_E1.csv.gz'), base_U1_sha256=sha(U1F), fs_xbrl={str(f.relative_to(R)): sha(f) for f in XF}, program_sha256=sha(__file__))
(OUT / 'rev_e1_info.json').write_text(json.dumps(info, ensure_ascii=False, indent=1)); print(json.dumps({k: v for k, v in info.items() if k != 'fs_xbrl'}, ensure_ascii=False)); print(F.head(3).to_string())
