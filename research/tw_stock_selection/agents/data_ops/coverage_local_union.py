#!/usr/bin/env python3
"""資料組 D-293 ④：把本機已存、但現行營收檔沒用到的月營收來源併進來，重算「後來下市的上市公司」逐年涵蓋（只算筆數，不涉報酬；不連網）。
母體與判定同 coverage_calc.py（D-290；6.1／6.4 口徑）：公司月＝當月日 K 有列的四碼普通股；後來下市＝官方終止上市清單、終止日晚於該月最後一天（終止當月不算）。
用法：python3 -I -B coverage_local_union.py <research/tw_stock_selection 目錄> <輸出 JSON>
來源代號：
  N  raw/revenue_strategy/tw_revenue_ae3126d.csv.gz（NiklavsD，現行）
  T  raw/tsd_extra/revenue_raw/first/{early/revenue,mops/revenue_hist}（上游倉庫轉存的 MOPS 彙總表，twse／tpex，不含 esb）
  A  agents/o_rev_survivorship/src_taiwanan.csv（taiwanan 爬蟲，2015-01～2019-08）
  C  /home/user/chijiun/tuc-6274-financial-forecast/data/raw/mops_monthly（MOPS 上櫃彙總原始頁，274 頁）
  H  /home/user/stevenhsiehsheng-ctrl/tw-stock-screener/data/extras/rev_hist.csv.gz、rev_5y.csv.gz
  F  raw/alt/upstream_revenue_delisted/20261223/revenue_delisted.csv（D-298；上游 curated，第三方 FinMind，已下市公司 2013-01～2026-07）
  L  /home/user/leochen0727/tdcc-weekly-report/data/monthly_revenue_history/raw/mops_html（MOPS 上市、上櫃國內彙總頁，當月抓取，2024-05～2026-05）
"""
import sys, os, re, io, json, glob, gzip, collections
import pandas as pd

ROOT, OUT = sys.argv[1], sys.argv[2]
R = lambda *p: os.path.join(ROOT, 'raw', *p)
four = re.compile(r'^[1-9]\d{3}$')
roc = lambda s: f'{int(s.split("/")[0]) + 1911}-{s.split("/")[1]}-{s.split("/")[2]}'
res = {}

# ---- 日 K 母體（同 coverage_calc.py）
rows = []
a = pd.read_csv(R('pre2015', 'asoul_twse_2007_2015H1.csv.gz'), usecols=['date', 'code'], dtype=str); a['market'] = 'sii'; rows.append(a)
for f in sorted(glob.glob(R('ext_tpex_hist', 'tables', 'daily', '*', '*.parquet'))):
    d = pd.read_parquet(f, columns=['date', 'code']); d['market'] = 'otc'; rows.append(d)
for f in sorted(glob.glob(R('tsd_extra', 'daily', '*', '*.parquet'))):
    d = pd.read_parquet(f, columns=['date', 'code', 'market']); d = d[d.market.isin(['twse', 'tpex'])]; d['market'] = d.market.map({'twse': 'sii', 'tpex': 'otc'}); rows.append(d)
K = pd.concat(rows); K['date'] = K.date.astype(str).str[:10]; K['code'] = K.code.astype(str); K = K[K.code.str.match(four)]
K = K.drop_duplicates(['date', 'code'])
KM = K.assign(month=K.date.str[:7]).drop_duplicates(['month', 'code'])[['month', 'code', 'market']]
del K, rows
KM = KM[KM.month <= '2026-09']

dl = json.load(open(R('official', 'twse_openapi_delist', '20261223', 'suspendListing.json'), encoding='utf-8'))
dmap = {x['Code'].strip(): roc(x['DelistingDate']) for x in dl if four.match(x['Code'].strip())}

# ---- 各來源的（月, 代號）集合
S = {}
n = pd.read_csv(R('revenue_strategy', 'tw_revenue_ae3126d.csv.gz'), usecols=['month', 'code'], dtype=str)
S['N'] = set(zip(n.month.str[:7], n.code))
t = set(); tval = {}
for f in sorted(glob.glob(R('tsd_extra', 'revenue_raw', 'first', 'early', 'revenue', '*.csv.gz')) +
                glob.glob(R('tsd_extra', 'revenue_raw', 'first', 'mops', 'revenue_hist', '*.csv.gz'))):
    if f.endswith('_esb.csv.gz'):
        continue
    d = pd.read_csv(f, dtype=str, usecols=['stock_id', 'period', '當月營收'])
    for c, p, v in zip(d.stock_id.str.strip(), d.period.str[:7], d['當月營收']):
        t.add((p, c)); tval[(p, c)] = v
S['T'] = t
A = pd.read_csv(os.path.join(ROOT, 'agents', 'o_rev_survivorship', 'src_taiwanan.csv'), usecols=['code', 'ym'], dtype=str)
S['A'] = set(zip(A.ym.str[:7], A.code))
cset = set(); num = r'<t[dD] nowrap>\s*([-\d,\.]+)\s*</t[dD]>'
pat = re.compile(r'<tr align=right><td align=center>(\d{4})</td><td align=left>([^<]*)</td>' + num)
cdir = '/home/user/chijiun/tuc-6274-financial-forecast/data/raw/mops_monthly'
for f in sorted(glob.glob(os.path.join(cdir, 't21sc03_*_0.html'))):
    y, m = re.search(r't21sc03_(\d+)_(\d+)_0', f).groups(); ym = f'{int(y) + 1911}-{int(m):02d}'
    for c, _, _ in pat.findall(open(f, 'rb').read().decode('cp950', errors='replace')):
        cset.add((ym, c))
S['C'] = cset
h = set()
for fn in ('rev_hist.csv.gz', 'rev_5y.csv.gz'):
    d = pd.read_csv(os.path.join('/home/user/stevenhsiehsheng-ctrl/tw-stock-screener/data/extras', fn), usecols=['code', 'ym'], dtype=str)
    h |= set(zip(d.ym.str[:7], d.code))
S['H'] = h
lset = set()
ldir = '/home/user/leochen0727/tdcc-weekly-report/data/monthly_revenue_history/raw/mops_html'
for f in sorted(glob.glob(os.path.join(ldir, 'monthly_revenue_html_*_0_*.html'))):
    ym = re.search(r'_(\d{6})\.html$', f).group(1); ym = ym[:4] + '-' + ym[4:]
    for c, _, _ in pat.findall(open(f, 'rb').read().decode('cp950', errors='replace')):
        lset.add((ym, c))
S['L'] = lset
F = pd.read_csv(R('alt', 'upstream_revenue_delisted', '20261223', 'revenue_delisted.csv'), dtype=str)
F['period'] = F.period.str[:7]; F['stock_id'] = F.stock_id.str.strip()
S['F'] = set(zip(F.period, F.stock_id))
fval = dict(zip(zip(F.period, F.stock_id), F.revenue_k))
res['F_info'] = dict(rows=len(F), codes=int(F.stock_id.nunique()), span=[F.period.min(), F.period.max()], market=F.drop_duplicates('stock_id').market.value_counts().to_dict(),
                     last_seen=dict(zip(F.drop_duplicates('stock_id').stock_id, F.drop_duplicates('stock_id').last_seen)))
res['source_units'] = {k: len(v) for k, v in S.items()}
res['source_month_span'] = {k: [min(x[0] for x in v), max(x[0] for x in v)] for k, v in S.items()}

# ---- N 與 T 的重疊相符（月營收千元整數）
nv = pd.read_csv(R('revenue_strategy', 'tw_revenue_ae3126d.csv.gz'), usecols=['month', 'code', 'revenue_k_twd'], dtype=str)
mt = collections.defaultdict(lambda: [0, 0])
for m, c, v in zip(nv.month.str[:7], nv.code, nv.revenue_k_twd):
    k = (m, c)
    if k in tval:
        e = mt[m[:4]]; e[1] += 1
        try:
            e[0] += round(float(v)) == round(float(str(tval[k]).replace(',', '')))
        except Exception:
            pass
res['N_vs_T_match_by_year'] = {y: dict(match=v[0], both=v[1], rate=v[0] / v[1]) for y, v in sorted(mt.items())}

# ---- 逐年涵蓋：後來下市（官方，上市）與全部
KM['dl'] = [(mk == 'sii' and c in dmap and dmap[c] > m + '-31') for m, c, mk in zip(KM.month, KM.code, KM.market)]
combos = {'N': ['N'], 'N+T': ['N', 'T'], 'N+T+A': ['N', 'T', 'A'], 'N+T+A+C+H': ['N', 'T', 'A', 'C', 'H'], 'N+T+A+C+H+L': ['N', 'T', 'A', 'C', 'H', 'L'], 'ALL+F': ['N', 'T', 'A', 'C', 'H', 'L', 'F'], 'T': ['T']}
U = {k: set().union(*[S[s] for s in v]) for k, v in combos.items()}
out = {}
keys = list(zip(KM.month, KM.code))
for name, us in U.items():
    KM['h_' + name] = [k in us for k in keys]
for y, g in KM.groupby(KM.month.str[:4]):
    e = {}
    d = g[g.dl]
    for name in U:
        e[name] = dict(all=[int(g['h_' + name].sum()), len(g)], all_otc=[int(g[g.market == 'otc']['h_' + name].sum()), int((g.market == 'otc').sum())],
                       later_delisted=[int(d['h_' + name].sum()), len(d)])
    out[y] = e
res['by_year'] = out
# 2018-10 上櫃
g = KM[(KM.month == '2018-10') & (KM.market == 'otc')]
res['otc_2018_10'] = {name: [int(g['h_' + name].sum()), len(g)] for name in U}
# ---- D-298：F 與 N、A、T 的數值相符（千元；容許 ±1 千元與完全相等兩種）
def fnum(x):
    try: return float(str(x).replace(',', ''))
    except Exception: return None
nvals = dict(zip(zip(nv.month.str[:7], nv.code), nv.revenue_k_twd))
Av = pd.read_csv(os.path.join(ROOT, 'agents', 'o_rev_survivorship', 'src_taiwanan.csv'), usecols=['code', 'ym', 'rev'], dtype=str)
avals = dict(zip(zip(Av.ym.str[:7], Av.code), Av.rev))
def cmpv(other, unit_div=1.0):
    out = collections.defaultdict(lambda: [0, 0, 0]); ex = []
    for k, v in fval.items():
        if k not in other: continue
        a, b = fnum(v), fnum(other[k])
        if a is None or b is None: continue
        b = b / unit_div; e = out[k[0][:4]]; e[2] += 1; e[0] += round(a) == round(b); e[1] += abs(a - b) <= 1
        if abs(a - b) > 1 and len(ex) < 8: ex.append([k[0], k[1], a, b])
    tot = [sum(v[i] for v in out.values()) for i in range(3)]
    return dict(by_year={y: v for y, v in sorted(out.items())}, total=dict(exact=tot[0], within1=tot[1], both=tot[2]), examples=ex)
res['F_vs_N'] = cmpv(nvals); res['F_vs_T'] = cmpv(tval); res['F_vs_A'] = cmpv(avals)
res['A_unit_check'] = cmpv(avals, 1000.0)['total']
# ---- 仍缺的後來下市上市公司（ALL+F 之後）
d = KM[KM.dl]
miss = d[~d['h_ALL+F']]
fl = res['F_info']['last_seen']
rows = []
for c, g in miss.groupby('code'):
    allg = d[d.code == c]
    rows.append(dict(code=c, delist=dmap[c], miss_months=len(g), first_miss=g.month.min(), last_miss=g.month.max(),
                     have_months=int(allg['h_ALL+F'].sum()), in_F=c in fl, F_last_seen=fl.get(c)))
res['still_missing_companies'] = rows
json.dump(res, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('ok')
