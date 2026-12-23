#!/usr/bin/env python3
"""資料組 D-290 ②：資料評等的逐年相符率、涵蓋率（只算筆數比率，不涉任何報酬）。口徑＝DATA_GAP_PLAN.md 6.1。
用法：python3 -I -B coverage_calc.py <research/tw_stock_selection 目錄> <官方日 K 倉庫 clone（讀 data/universe/exright，用 git cat-file）> <輸出 JSON>
只讀：raw/tsd_extra、raw/pre2015、raw/ext_tpex_hist、raw/official、raw/twt49u、raw/revenue_strategy、raw/e50_tr_official。
"""
import sys, os, re, io, csv, json, glob, gzip, subprocess, collections
import pandas as pd

ROOT, TSD, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
R = lambda *p: os.path.join(ROOT, 'raw', *p)
res = {}
four = re.compile(r'^[1-9]\d{3}$')
roc = lambda s: f'{int(s.split("/")[0]) + 1911}-{s.split("/")[1]}-{s.split("/")[2]}'


def r2(x):
    try:
        return round(float(str(x).replace(',', '')), 2)
    except Exception:
        return None


def r4(x):
    try:
        return round(float(str(x).replace(',', '')), 4)
    except Exception:
        return None


# ---------- 1. 上櫃除權息 2008～2014：tsd_extra/otc_exright（上游倉庫轉存）vs 官方 exDailyQ（2026-12-23 直接抓）
A = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(R('tsd_extra', 'otc_exright', '20[01][0-9]', '*.parquet')))])
A['date'] = A.date.astype(str).str[:10]; A['code'] = A.code.astype(str).str.strip()
A = A[(A.date >= '2008-01-01') & (A.date <= '2014-12-31')]
B = []
for f in sorted(glob.glob(R('official', 'tpex_exdailyq', '20261223', 'exDailyQ_*.json'))):
    t = json.load(open(f, encoding='utf-8'))['tables'][0]; fl = t['fields']
    for row in t['data']:
        d = dict(zip(fl, row))
        B.append(dict(date=roc(d['除權息日期']), code=d['代號'].strip(), prev_close=r2(d['除權息前收盤價']), ref_price=r2(d['除權息參考價']),
                      value=r4(d['權值+息值']), kind=d['權/息'].strip()))
B = pd.DataFrame(B)
yr = {}
for y in range(2008, 2015):
    a = A[A.date.str[:4] == str(y)]; b = B[B.date.str[:4] == str(y)]
    ka = {(r.date, r.code): r for r in a.itertuples()}; kb = {(r.date, r.code): r for r in b.itertuples()}
    both = set(ka) & set(kb); m = 0; mism = []
    for k in sorted(both):
        x, z = ka[k], kb[k]
        ok = r2(x.prev_close) == z.prev_close and r2(x.ref_price) == z.ref_price and r4(x.value) == z.value
        m += ok
        if not ok and len(mism) < 5:
            mism.append(dict(key=k, a=[r2(x.prev_close), r2(x.ref_price), r4(x.value)], b=[z.prev_close, z.ref_price, z.value]))
    union = set(ka) | set(kb)
    yr[y] = dict(n_a=len(ka), n_b=len(kb), both=len(both), a_only=len(set(ka) - set(kb)), b_only=len(set(kb) - set(ka)),
                 match=m, match_rate=m / len(both) if both else None, cover_a_vs_union=len(ka) / len(union), cover_b_vs_union=len(kb) / len(union),
                 a_source_counts=a.source.value_counts().to_dict(), mismatch_examples=mism)
res['tpex_exright_2008_2014'] = yr

# ---------- 2. 上市除權息（含 0050）：raw/twt49u 鏡像 vs 上游倉庫 data/universe/exright（git cat-file）
mir = []
for f in sorted(glob.glob(R('twt49u', 'twse-exright', '*', '*.csv.gz'))):
    for r in csv.DictReader(io.StringIO(gzip.open(f).read().decode('utf-8-sig'))):
        mir.append(dict(date=r['date'], code=r['code'].strip(), prev_close=r2(r['prev_close']), ref_price=r2(r['ref_price']), value=r4(r['value'])))
mir = pd.DataFrame(mir)
env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}; env['GIT_NO_LAZY_FETCH'] = '1'
ls = subprocess.run(['git', '--no-optional-locks', '-C', TSD, 'ls-tree', '-r', 'HEAD', 'data/universe/exright'], capture_output=True, env=env, check=True).stdout.decode().split('\n')
ents = [(l.split()[2], l.split('\t')[1]) for l in ls if l.strip()]
up = []; missing = []
for s_, p_ in ents:                                          # 逐檔讀；本機沒有內容的 blob（partial clone）記下、不連網補抓
    r_ = subprocess.run(['git', '--no-optional-locks', '-C', TSD, 'cat-file', '-p', s_], capture_output=True, env=env)
    if r_.returncode != 0:
        missing.append(p_); continue
    for r in csv.DictReader(io.StringIO(r_.stdout.decode('utf-8-sig'))):
        up.append(r)
res['twse_exright_upstream_files'] = dict(listed=len(ents), unreadable=len(missing), unreadable_list=missing)
up = pd.DataFrame(up)
res['twse_exright_upstream_columns'] = list(up.columns)
cc = {c.lower(): c for c in up.columns}
def pick(*names):
    for n in names:
        if n in cc: return cc[n]
    return None
cd, cc_, cp, cr, cv = pick('date'), pick('code', 'stock_id'), pick('prev_close', 'pre_close'), pick('ref_price', 'reference_price'), pick('value', 'dividend_value')
up = pd.DataFrame(dict(date=up[cd], code=up[cc_].str.strip(), prev_close=up[cp].map(r2), ref_price=up[cr].map(r2), value=up[cv].map(r4)))
def cmp(a, b, years, label):
    out = {}
    for y in years:
        aa = a[a.date.str[:4] == str(y)]; bb = b[b.date.str[:4] == str(y)]
        ka = {(r.date, r.code): r for r in aa.itertuples()}; kb = {(r.date, r.code): r for r in bb.itertuples()}
        both = set(ka) & set(kb); m = sum(1 for k in both if (ka[k].prev_close, ka[k].ref_price, ka[k].value) == (kb[k].prev_close, kb[k].ref_price, kb[k].value))
        m_px = sum(1 for k in both if (ka[k].prev_close, ka[k].ref_price) == (kb[k].prev_close, kb[k].ref_price))
        union = set(ka) | set(kb)
        out[y] = dict(n_mirror=len(ka), n_upstream=len(kb), both=len(both), mirror_only=len(set(ka) - set(kb)), upstream_only=len(set(kb) - set(ka)),
                      match_all=m, match_rate=m / len(both) if both else None, match_rate_price_only=m_px / len(both) if both else None,
                      cover_mirror=len(ka) / len(union) if union else None, cover_upstream=len(kb) / len(union) if union else None)
    return out
yrs = sorted({int(x[:4]) for x in set(mir.date) | set(up.date)})
res['twse_exright_mirror_vs_upstream'] = cmp(mir, up, yrs, 'all')
res['e50_exright_mirror_vs_upstream'] = cmp(mir[mir.code == '0050'], up[up.code == '0050'], [y for y in yrs if y >= 2015], '0050')

# ---------- 3. 日 K 母體（四碼普通股）：每月有沒有掛牌（該月至少一列）
rows = []
a = pd.read_csv(R('pre2015', 'asoul_twse_2007_2015H1.csv.gz'), usecols=['date', 'code'], dtype=str); a['market'] = 'sii'; rows.append(a)
for f in sorted(glob.glob(R('ext_tpex_hist', 'tables', 'daily', '*', '*.parquet'))):
    d = pd.read_parquet(f, columns=['date', 'code']); d['market'] = 'otc'; rows.append(d)
for f in sorted(glob.glob(R('tsd_extra', 'daily', '*', '*.parquet'))):
    d = pd.read_parquet(f, columns=['date', 'code', 'market']); d = d[d.market.isin(['twse', 'tpex'])]; d['market'] = d.market.map({'twse': 'sii', 'tpex': 'otc'}); rows.append(d)
K = pd.concat(rows); K['date'] = K.date.astype(str).str[:10]; K = K[K.code.astype(str).str.match(four)]; K['code'] = K.code.astype(str)
K = K.drop_duplicates(['date', 'code'])
days = sorted(K.date.unique())
res['dailyk_span'] = [days[0], days[-1]]
# 日 K 涵蓋：每個代號在自己首末日之間（以全市場出現過的日子當日曆、分市場）缺幾天
cov = collections.defaultdict(lambda: [0, 0])
for mk, g in K.groupby('market'):
    cal = sorted(g.date.unique()); idx = {d: i for i, d in enumerate(cal)}
    for code, h in g.groupby('code'):
        ds = sorted(h.date); i0, i1 = idx[ds[0]], idx[ds[-1]]
        have = set(ds)
        for d in cal[i0:i1 + 1]:
            c = cov[(mk, d[:4])]; c[1] += 1; c[0] += d in have
res['dailyk_within_span_cover'] = {f'{mk}|{y}': dict(have=v[0], expect=v[1], rate=v[0] / v[1]) for (mk, y), v in sorted(cov.items())}
KM = K.assign(month=K.date.str[:7]).drop_duplicates(['month', 'code'])[['month', 'code', 'market']]

# ---------- 4. 官方終止上市清單（上市；2001 起）
dl = json.load(open(R('official', 'twse_openapi_delist', '20261223', 'suspendListing.json'), encoding='utf-8'))
dl = pd.DataFrame([dict(code=x['Code'].strip(), ddate=roc(x['DelistingDate'])) for x in dl])
dl = dl[dl.code.str.match(four)]
# 日 K 對官方下市公司的涵蓋：下市日 2008 起者，日 K 最後一日距下市日幾個交易日
last = K[K.market == 'sii'].groupby('code').date.max()
dk = []
for r in dl[dl.ddate >= '2008-01-01'].itertuples():
    lt = last.get(r.code)
    prior = [d for d in days if d < r.ddate]
    gap = None if lt is None or not prior else len([d for d in days if lt < d < r.ddate])
    dk.append(dict(code=r.code, ddate=r.ddate, last_k=lt, gap_days=gap))
dk = pd.DataFrame(dk)
res['dailyk_delisted_twse'] = dict(n_delisted_2008on=len(dk), in_panel=int(dk.last_k.notna().sum()),
                                   last_within_5_trading_days=int((dk.gap_days.fillna(1e9) <= 5).sum()),
                                   by_year={y: dict(n=int(len(g)), in_panel=int(g.last_k.notna().sum()), within5=int((g.gap_days.fillna(1e9) <= 5).sum()))
                                            for y, g in dk.groupby(dk.ddate.str[:4])})

# ---------- 5. 月營收涵蓋（2005～2026-09 第三方檔）
rv = pd.read_csv(R('revenue_strategy', 'tw_revenue_ae3126d.csv.gz'), usecols=['month', 'market', 'code'], dtype=str)
rv['month'] = rv.month.str[:7]; rv = rv[rv.code.str.match(four)]
RV = set(zip(rv.month, rv.code))
res['revenue_span'] = [rv.month.min(), rv.month.max()]
KM = KM[KM.month <= rv.month.max()]
KM['has_rev'] = [(m, c) in RV for m, c in zip(KM.month, KM.code)]
dmap = dict(zip(dl.code, dl.ddate))
KM['later_delisted_twse'] = [(mk == 'sii' and c in dmap and dmap[c] > m + '-31') for m, c, mk in zip(KM.month, KM.code, KM.market)]
lastk = K.groupby('code').date.max()
KM['last_k'] = KM.code.map(lastk)
KM['gone_before_panel_end'] = KM.last_k < '2026-10-01'          # 日 K 最後一日早於 2026-10 → 之後不再交易（下市、轉市場或改代號的近似）
out = {}
for y, g in KM.groupby(KM.month.str[:4]):
    e = {}
    for mk in ('sii', 'otc', 'all'):
        h = g if mk == 'all' else g[g.market == mk]
        if not len(h): continue
        e[mk] = dict(company_months=int(len(h)), with_rev=int(h.has_rev.sum()), rate=float(h.has_rev.mean()))
        dd = h[h.later_delisted_twse]
        if len(dd): e[mk]['later_delisted_official'] = dict(company_months=int(len(dd)), with_rev=int(dd.has_rev.sum()), rate=float(dd.has_rev.mean()))
        gg = h[h.gone_before_panel_end]
        if len(gg): e[mk]['gone_before_panel_end_approx'] = dict(company_months=int(len(gg)), with_rev=int(gg.has_rev.sum()), rate=float(gg.has_rev.mean()))
    out[y] = e
res['revenue_cover_by_year'] = out
# 5b. 2005～2006 沒有日 K：代理母體＝2007-01 上市日 K 有成交的四碼代號（2007-01 前已掛牌的近似）；下市＝其中官方終止日晚於該年者
u07 = set(K[(K.market == 'sii') & (K.date < '2007-02')].code)
for y in ('2005', '2006'):
    ms = [f'{y}-{m:02d}' for m in range(1, 13)]
    cm = [(m, c) for c in u07 for m in ms]
    lat = [c for c in u07 if c in dmap and dmap[c] > y + '-12-31']
    lcm = [(m, c) for c in lat for m in ms]
    res.setdefault('revenue_cover_pre2007_proxy', {})[y] = dict(
        universe_codes=len(u07), company_months=len(cm), with_rev=sum(x in RV for x in cm), rate=sum(x in RV for x in cm) / len(cm),
        later_delisted_codes=len(lat), later_delisted_codes_with_any_rev=sum(any((m, c) in RV for m in ms) for c in lat),
        later_delisted_company_months=len(lcm), later_delisted_with_rev=sum(x in RV for x in lcm), later_delisted_rate=sum(x in RV for x in lcm) / len(lcm))
# 5c. 月營收檔逐月筆數斷點（少於前後 5 個月中位數的 95%）
nm = rv.groupby('month').size(); md = nm.rolling(5, center=True, min_periods=1).median()
res['revenue_short_months'] = {m: [int(nm[m]), int(md[m])] for m in nm.index if nm[m] < 0.95 * md[m]}
# 5d. 官方下市公司（2012 年後下市）在月營收檔的最後月份
lastrev = rv.groupby('code').month.max()
res['revenue_last_month_of_twse_delisted_after_2012'] = {c: [d, lastrev.get(c)] for c, d in sorted(dmap.items(), key=lambda x: x[1]) if d >= '2013-01-01'}
res['dailyk_delisted_twse']['gap_days_quantiles'] = dk.gap_days.dropna().quantile([.25, .5, .75, .9]).to_dict()
# 1b. 上櫃除權息的下市涵蓋近似（6.1：代號日 K 最後一日早於 2026-10-22，上限有保留）：官方 exDailyQ 這些事件有幾筆在上游檔
lastall = K.groupby('code').date.max()
sa = set(zip(A.date, A.code))
for y in range(2008, 2015):
    g = [(r.date, r.code) for r in B[B.date.str[:4] == str(y)].itertuples() if str(lastall.get(r.code, '')) < '2026-10-22']
    res['tpex_exright_2008_2014'][y]['gone_codes_events_official'] = len(g)
    res['tpex_exright_2008_2014'][y]['gone_codes_events_in_upstream'] = sum(k in sa for k in g)
res['tpex_exright_official_only_non4digit'] = int(sum(1 for r in B.itertuples() if (r.date, r.code) not in sa and not four.match(r.code)))
res['note'] = ('母體＝日 K 中當月至少一列的四碼代號（上市 2007-01 起、上櫃 2007-07 起）；2005～2006 本機沒有日 K，無法算。'
               'later_delisted_official＝官方終止上市清單中、終止日晚於該月的上市代號；gone_before_panel_end_approx＝日 K 最後一日早於 2026-10 的代號（含轉上市、改代號，近似）。'
               '代號重複使用未處理。')
json.dump(res, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)
print('ok', OUT)
