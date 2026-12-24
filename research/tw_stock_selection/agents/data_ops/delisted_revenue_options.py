#!/usr/bin/env python3
"""資料組 D-325 ①：盤點上游季報（data/mops/fin_hist、curated/fs_xbrl、data/mops/fs_hist）對
「後來下市的上市公司」月營收缺口能補多少。只算筆數與涵蓋，不算任何報酬；不連網。
上游檔只用 git cat-file 讀（GIT_NO_LAZY_FETCH=1；不用 ls-tree -l）。

母體與 37 個月齊全的定義照 build_rev_union.py 的 coverage()（DATAVER-REV-U1 第 10 條）：
  當月日 K 有上市列的四碼普通股、排除 KY／F-／存託憑證、官方終止日晚於該月最後一天。
用法：python3 -I -B delisted_revenue_options.py <research/tw_stock_selection> <上游 tsd clone> <輸出 json>
"""
import sys, os, re, io, json, glob, gzip, subprocess, collections
import numpy as np, pandas as pd

RS, TSD, OUTJ = sys.argv[1:4]
R_ = lambda *p: os.path.join(RS, 'raw', *p)
four = re.compile(r'^[1-9]\d{3}$')
ENV = dict(os.environ, GIT_NO_LAZY_FETCH='1', GIT_NO_REPLACE_OBJECTS='1')
def gshow(path):
    return subprocess.run(['git', '-C', TSD, '-c', 'gc.auto=0', 'cat-file', 'blob', 'HEAD:' + path],
                          capture_output=True, check=True, env=ENV).stdout
def glist(prefix):
    out = subprocess.run(['git', '-C', TSD, '-c', 'gc.auto=0', 'ls-tree', '-r', '--name-only', 'HEAD', prefix],
                         capture_output=True, check=True, env=ENV, text=True).stdout
    return [x for x in out.split('\n') if x]
def num(x):
    try:
        v = float(str(x).replace(',', '').strip()); return v if np.isfinite(v) else None
    except Exception:
        return None
info = {}

# ---------- U1 鍵
U1 = pd.read_csv(R_('..', 'agents', 'data_ops', 'dataver', 'REV-U1', 'tw_revenue_U1.csv.gz'), dtype=str)
U1['m'] = U1.month.str[:7]
uval = {(m, c): num(v) for m, c, v in zip(U1.m, U1.code, U1.revenue_k_twd)}
names = collections.defaultdict(set)
for c, nm in zip(U1.code, U1.name.fillna('')): names[c].add(nm)
LAST = U1.m.max()

# ---------- T 全版本（first、rev、inc）：是否還有沒併入的鍵
tkeys = collections.defaultdict(set)   # 版本類別 -> {(m,c)}
tval = {}
TPAT = [('first', R_('tsd_extra', 'revenue_raw', 'first', '**', '*.gz')),
        ('rev', R_('tsd_extra', 'revenue_raw', 'rev', '**', '*.gz')),
        ('inc', R_('tsd_extra_inc', '7e6e6ed4', 'revenue_raw', '**', '*.gz'))]
for kind, pat in TPAT:
    for f in sorted(glob.glob(pat, recursive=True)):
        mk = os.path.basename(f).split('_')[-1].split('.')[0]
        if 'esb' in os.path.basename(f):
            continue
        d = pd.read_csv(io.BytesIO(gzip.decompress(open(f, 'rb').read())), dtype=str)
        if 'stock_id' not in d.columns or '當月營收' not in d.columns or 'period' not in d.columns:
            continue
        for c, p, v, nm in zip(d.stock_id.astype(str).str.strip(), d.period.astype(str).str[:7], d['當月營收'], d['name'].astype(str)):
            tkeys[kind].add((p, c)); tval.setdefault((p, c), num(v)); names[c].add(nm)
info['T_files'] = {k: len(glob.glob(p, recursive=True)) for k, p in TPAT}
info['T_keys'] = {k: len(v) for k, v in tkeys.items()}
# 上游 HEAD 檔與本機首見／最新版是否相同
idx = pd.read_csv(R_('tsd_extra', 'revenue_raw', '_index.tsv'), sep='\t', dtype=str)
latest = dict(zip(idx['#source_path'], idx.latest_blob_sha))
out = subprocess.run(['git', '-C', TSD, '-c', 'gc.auto=0', 'ls-tree', '-r', 'HEAD', 'data/early/revenue', 'data/mops/revenue_hist'],
                     capture_output=True, check=True, env=ENV, text=True).stdout
head = {l.split('\t')[1]: l.split()[2] for l in out.split('\n') if l}
info['upstream_head_revenue_files'] = len(head)
info['upstream_head_not_in_index'] = sorted(p for p in head if p not in latest)
info['upstream_head_blob_differs_from_index_latest'] = sorted(p for p in head if p in latest and latest[p] != head[p])

# ---------- 日 K 月母體（同 build_rev_union.py）
rows = []
a = pd.read_csv(R_('pre2015', 'asoul_twse_2007_2015H1.csv.gz'), usecols=['date', 'code'], dtype=str); a['market'] = 'sii'; rows.append(a)
for f in sorted(glob.glob(R_('ext_tpex_hist', 'tables', 'daily', '*', '*.parquet'))):
    d = pd.read_parquet(f, columns=['date', 'code']); d['market'] = 'otc'; rows.append(d)
for f in sorted(glob.glob(R_('tsd_extra', 'daily', '*', '*.parquet'))):
    d = pd.read_parquet(f, columns=['date', 'code', 'market', 'name']); d = d[d.market.isin(['twse', 'tpex'])]
    nd = d.drop_duplicates('code')
    for c, nm in zip(nd.code.astype(str), nd.name.astype(str)): names[c].add(nm)
    d['market'] = d.market.map({'twse': 'sii', 'tpex': 'otc'}); rows.append(d[['date', 'code', 'market']])
K = pd.concat(rows); K['date'] = K.date.astype(str).str[:10]; K['code'] = K.code.astype(str); K = K[K.code.str.match(four)]
KM = K.assign(m=K.date.str[:7]).drop_duplicates(['m', 'code'])[['m', 'code', 'market']]
del K, rows
for f, col in [(os.path.join(RS, 'agents', 'o_rev_survivorship', 'src_taiwanan.csv'), None),
               (R_('alt', 'upstream_revenue_delisted', '20261223', 'revenue_delisted.csv'), None)]:
    d = pd.read_csv(f, dtype=str)
    cc = 'code' if 'code' in d.columns else 'stock_id'
    for c, nm in zip(d[cc].str.strip(), d.name.fillna('')): names[c].add(nm)
dl = json.load(open(R_('official', 'twse_openapi_delist', '20261223', 'suspendListing.json'), encoding='utf-8'))
for x in dl: names[x['Code'].strip()].add(x['Company'].strip())
KY = {c for c, s in names.items() if any(('KY' in x.upper()) or x.strip().upper().startswith('F-') or x.strip().upper().startswith('F*') for x in s)}
DR = {c for c, s in names.items() if any(re.search(r'-?DR$|ＤＲ', x.upper()) for x in s)}
is_dr = lambda c: c.startswith('91') or c in DR
roc = lambda s: f'{int(s.split("/")[0]) + 1911}-{s.split("/")[1]}-{s.split("/")[2]}'
dmap = {x['Code'].strip(): roc(x['DelistingDate']) for x in dl if four.match(x['Code'].strip())}

KMx = KM[~KM.code.isin(KY) & ~KM.code.map(is_dr) & (KM.m >= '2007-01') & (KM.m <= LAST) & (KM.market == 'sii')]
P = [(m, c) for m, c in zip(KMx.m, KMx.code) if c in dmap and dmap[c] > m + '-31']
info['P_by_year'] = collections.Counter(m[:4] for m, c in P)
have = set(uval)
Pmiss = [(m, c) for m, c in P if (m, c) not in have and m >= '2013-01']
# 自檢：母體與 REV-U1 第 10 條相同
ui = json.load(open(os.path.join(RS, 'agents', 'data_ops', 'dataver', 'union_20261223', 'union_info.json')))['coverage_U1']
chk = {}
for y in range(2007, 2027):
    g = [(m, c) for m, c in P if m[:4] == str(y)]
    chk[y] = ([sum(k in have for k in g), len(g)] == ui[str(y)]['later_delisted_sii'])
info['selfcheck_population_equals_U1_table'] = chk

# ---------- 季報三源
def qof(m):
    y, mo = int(m[:4]), int(m[5:7]); return f'{y}Q{(mo - 1) // 3 + 1}'
def qmonths(q):
    y, n = int(q[:4]), int(q[5]); return [f'{y}-{3 * (n - 1) + i:02d}' for i in (1, 2, 3)]
Q = {}          # 源 -> {(q, c): 單季營收（千元）}
Qrep = {}       # 源 -> {(q,c): cr/ir}
presence = {}   # 源 -> set(code)
# fin_hist：rev_q 為單季（元）
d = {}; rp = {}; pr = set(); files = [p for p in glist('data/mops/fin_hist') if p.endswith('.csv')]
for p in files:
    t = pd.read_csv(io.BytesIO(gshow(p)), dtype=str)
    for c, q, v, r in zip(t.stock_id.str.strip(), t.period, t.rev_q, t.report):
        pr.add(c); x = num(v)
        if x is not None: d[(q, c)] = x / 1000.0; rp[(q, c)] = r
Q['fin_hist'] = d; Qrep['fin_hist'] = rp; presence['fin_hist'] = pr; info['fin_hist_files'] = len(files)
# fs_xbrl：revenue_ytd 累計（元）→ 單季
d = {}; rp = {}; pr = set(); ytd = {}; files = [p for p in glist('curated/fs_xbrl') if p.endswith('.csv')]
for p in files:
    t = pd.read_csv(io.BytesIO(gshow(p)), dtype=str, usecols=['period', 'stock_id', 'report', 'revenue_ytd'])
    for c, q, v, r in zip(t.stock_id.str.strip(), t.period, t.revenue_ytd, t.report):
        pr.add(c); x = num(v)
        if x is not None: ytd[(q, c)] = x / 1000.0; rp[(q, c)] = r
for (q, c), v in ytd.items():
    n = int(q[5])
    if n == 1: d[(q, c)] = v
    elif (f'{q[:5]}{n - 1}', c) in ytd: d[(q, c)] = v - ytd[(f'{q[:5]}{n - 1}', c)]
Q['fs_xbrl'] = d; Qrep['fs_xbrl'] = rp; presence['fs_xbrl'] = pr; info['fs_xbrl_files'] = len(files)
# fs_hist：營業收入（簡明表，千元，累計）→ 單季；金融業各表欄名不同，只取含「營業收入」或「收益」欄者
d = {}; pr = set(); ytd = {}; files = [p for p in glist('data/mops/fs_hist') if p.endswith('.csv')]
cols_seen = collections.Counter()
for p in files:
    t = pd.read_csv(io.BytesIO(gshow(p)), dtype=str)
    col = next((x for x in ('營業收入', '收益', '收入', '淨收益') if x in t.columns), None)
    cols_seen[col] += 1
    for c in t.stock_id.astype(str).str.strip(): pr.add(c)
    if col is None:
        continue
    for c, q, v in zip(t.stock_id.astype(str).str.strip(), t.period, t[col]):
        x = num(v)
        if x is not None: ytd[(q, c)] = x
for (q, c), v in ytd.items():
    n = int(q[5])
    if n == 1: d[(q, c)] = v
    elif (f'{q[:5]}{n - 1}', c) in ytd: d[(q, c)] = v - ytd[(f'{q[:5]}{n - 1}', c)]
Q['fs_hist'] = d; presence['fs_hist'] = pr; info['fs_hist_files'] = len(files); info['fs_hist_rev_col'] = dict(cols_seen)

# 各源含不含後來下市的上市公司（2013 年以後終止）
del13 = {c for c, dd in dmap.items() if dd >= '2013-01-01' and c not in KY and not is_dr(c)}
info['delisted_2013plus_codes'] = len(del13)
info['presence_delisted_2013plus'] = {s: len(del13 & presence[s]) for s in presence}
info['source_quarter_range'] = {s: [min(q for q, c in v), max(q for q, c in v)] for s, v in Q.items()}

# 合併季營收：fin_hist ＞ fs_xbrl ＞ fs_hist
Qall = {}; Qsrc = {}
for s in ('fs_hist', 'fs_xbrl', 'fin_hist'):
    for k, v in Q[s].items(): Qall[k] = v; Qsrc[k] = s

# ---------- 驗證：三個月都有月營收時，月合計 ÷ 季營收
val = collections.defaultdict(lambda: collections.Counter())
for (q, c), qv in Qall.items():
    if not four.match(c) or qv is None or qv <= 0:
        continue
    ms = qmonths(q)
    if all((m, c) in uval and uval[(m, c)] is not None for m in ms):
        r = sum(uval[(m, c)] for m in ms) / qv; y = q[:4]
        e = val[y]; e['n'] += 1
        e['within_0.1pct'] += abs(r - 1) <= 0.001; e['within_1pct'] += abs(r - 1) <= 0.01; e['within_5pct'] += abs(r - 1) <= 0.05
        e['cr_n'] += Qrep.get(Qsrc[(q, c)], {}).get((q, c)) == 'cr'
info['validation_month_sum_vs_quarter'] = {y: dict(v) for y, v in sorted(val.items())}
# 只看後來下市的上市公司
valD = collections.Counter()
for (q, c), qv in Qall.items():
    if c in del13 and qv and qv > 0:
        ms = qmonths(q)
        if all((m, c) in uval and uval[(m, c)] is not None for m in ms):
            r = sum(uval[(m, c)] for m in ms) / qv
            valD['n'] += 1; valD['within_1pct'] += abs(r - 1) <= 0.01; valD['within_5pct'] += abs(r - 1) <= 0.05
info['validation_delisted_only'] = dict(valD)

# ---------- 缺月（母體內、2013 起）對季報
Pset = set(P)
miss_codes = sorted({c for m, c in Pmiss})
info['missing_codes'] = len(miss_codes); info['missing_company_months_by_year'] = collections.Counter(m[:4] for m, c in Pmiss)
cq = collections.defaultdict(list)
for m, c in Pmiss: cq[(qof(m), c)].append(m)
tab = collections.defaultdict(lambda: collections.Counter())
fill = {'S1': {}, 'S2': {}, 'S3': {}}
for (q, c), ms in cq.items():
    allm = qmonths(q)
    unk = [m for m in allm if (m, c) not in have]          # 季內所有沒有月營收的月份（含不在母體的月份）
    k = len(unk); y = q[:4]; qv = Qall.get((q, c))
    e = tab[y]; e['company_quarters'] += 1; e[f'k{k}'] += 1; e['missing_months'] += len(ms)
    if qv is None:
        e[f'k{k}_no_quarter'] += 1; continue
    e[f'k{k}_with_quarter'] += 1; e[f'k{k}_with_quarter_src_{Qsrc[(q, c)]}'] += 1
    known = sum(uval[(m, c)] or 0 for m in allm if m not in unk)
    rest = qv - known
    if rest <= 0:
        e[f'k{k}_rest_nonpositive'] += 1; continue
    for m in unk:
        val_ = rest / k
        if k == 1: fill['S1'][(m, c)] = val_
        if k <= 2: fill['S2'][(m, c)] = val_
        fill['S3'][(m, c)] = val_
    e[f'k{k}_fillable_months_in_P'] += len(ms)
info['missing_by_quarter'] = {y: dict(v) for y, v in sorted(tab.items())}
# 季報有沒有缺月的公司：沒有任何季報的家數
info['missing_codes_without_any_quarter'] = sorted(c for c in miss_codes if not any(k[1] == c for k in Qall if k[0] >= '2013'))
info['missing_codes_list'] = [(c, dmap[c], sum(1 for m, cc in Pmiss if cc == c)) for c in miss_codes]

# ---------- 涵蓋與 37 個月齊全（補後）
def cover(hs):
    res = {}
    for y in range(2013, 2027):
        g = [(m, c) for m, c in P if m[:4] == str(y)]
        hv = sum(k in hs for k in g)
        full = sum(all(((pd.Period(m, 'M') - i).strftime('%Y-%m'), c) in hs for i in range(37)) for m, c in g)
        res[y] = [hv, full, len(g)]
    return res
info['coverage'] = {'U1': cover(have)}
for s in ('S1', 'S2', 'S3'):
    info['coverage'][s] = cover(have | set(fill[s]))
    info[f'{s}_filled_months'] = len(fill[s]); info[f'{s}_filled_by_year'] = collections.Counter(m[:4] for m, c in fill[s])
# ---------- 可用日限制：用季報推回的月份 f，只有在其季報法定期限 ≤ 營收月 m 的訊號日（約 m＋1 月 12 日）時才可進 m 的 37 個月視窗
def qdeadline(m):
    y, n = int(m[:4]), (int(m[5:7]) - 1) // 3 + 1
    return {1: f'{y}-05-15', 2: f'{y}-08-14', 3: f'{y}-11-14', 4: f'{y + 1}-03-31'}[n]
def sigday(m):
    return (pd.Period(m, 'M') + 1).strftime('%Y-%m') + '-12'
def cover_avail(fl):
    res = {}
    for y in range(2013, 2027):
        g = [(m, c) for m, c in P if m[:4] == str(y)]
        full = 0
        for m, c in g:
            ok = True; sd = sigday(m)
            for i in range(37):
                k = ((pd.Period(m, 'M') - i).strftime('%Y-%m'), c)
                if k in have:
                    continue
                if k in fl and qdeadline(k[0]) <= sd:
                    continue
                ok = False; break
            full += ok
        res[y] = [full, len(g)]
    return res
for s in ('S1', 'S3'):
    info['coverage'][s + '_avail'] = cover_avail(fill[s])

# ---------- 全體（上市＋上櫃、排除 KY／DR，不限後來下市）：缺月營收但有季營收的公司季數
KMa = KM[~KM.code.isin(KY) & ~KM.code.map(is_dr) & (KM.m >= '2013-01') & (KM.m <= LAST)]
allmiss = collections.defaultdict(set)
for m, c, mk in zip(KMa.m, KMa.code, KMa.market):
    if (m, c) not in have: allmiss[(qof(m), c)].add((m, mk))
tb = collections.defaultdict(lambda: collections.Counter())
for (q, c), ms in allmiss.items():
    e = tb[q[:4]]; mk = 'sii' if any(x[1] == 'sii' for x in ms) else 'otc'
    later_dl = c in dmap and dmap[c] > min(x[0] for x in ms) + '-31'
    grp = 'later_delisted_sii' if (mk == 'sii' and later_dl) else mk
    e[grp + '_cq'] += 1; e[grp + '_months'] += len(ms)
    if (q, c) in Qall: e[grp + '_cq_with_quarter'] += 1
info['all_population_missing_by_year'] = {y: dict(v) for y, v in sorted(tb.items())}

# ---------- T（上游月營收彙總）還有沒有沒併入的鍵
tall = set().union(*tkeys.values())
info['T_keys_in_missing_P'] = {k: len(set(Pmiss) & v) for k, v in tkeys.items()}
FIRST = U1.m.min()
notin = [(m, c) for m, c in tall if four.match(c) and FIRST <= m <= LAST and (m, c) not in have]
info['T_keys_not_in_U1'] = {'total': len(notin), 'KY': sum(c in KY for m, c in notin), 'DR': sum(is_dr(c) and c not in KY for m, c in notin),
                            'other': sum(c not in KY and not is_dr(c) for m, c in notin),
                            'other_examples': sorted((m, c, tval.get((m, c))) for m, c in notin if c not in KY and not is_dr(c))[:20]}
# ---------- 季內三個月的分布（三等分的誤差有多大）：各月 ÷ 三個月合計，與 1/3 的相對差
sh = collections.Counter()
for (q, c), qv in Qall.items():
    if not four.match(c) or q < '2013' or q > '2014Q4':
        continue
    ms = qmonths(q); vs = [uval.get((m, c)) for m in ms]
    if all(v is not None and v > 0 for v in vs):
        s = sum(vs)
        for v in vs:
            r = abs(v / s * 3 - 1); sh['n'] += 1; sh['within_10pct'] += r <= 0.10; sh['within_25pct'] += r <= 0.25; sh['over_50pct'] += r > 0.5
info['thirds_error_2013_2014'] = dict(sh)
json.dump(info, open(OUTJ, 'w'), ensure_ascii=False, indent=1, default=lambda o: dict(o) if isinstance(o, collections.Counter) else str(o))
print(json.dumps({k: info[k] for k in ('selfcheck_population_equals_U1_table', 'presence_delisted_2013plus', 'source_quarter_range', 'missing_codes',
                  'S1_filled_months', 'S2_filled_months', 'S3_filled_months')}, ensure_ascii=False, default=str))
