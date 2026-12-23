#!/usr/bin/env python3
"""資料組 D-308 ②：產生併檔 DATAVER-REV-U1（V_U(A)）與 DATAVER-REV-U2（V_U(B)）。只算筆數與涵蓋，不算任何報酬；不連網。
規則依 agents/s_surv_bias/PREREG_DRAFT.txt（v4，78e1c3461c46…）第三節 3.2、3.3 與 agents/mon_gov07c/MON_COVERAGE_UNION.txt 必改 E1～E5、第六節：
  - 來源 {N,T,R,A,L,F}，優先序 N＞T＞R＞A＞L＞F；只補基底檔沒有的鍵（營收月, 代號），不改任何既有值。
  - 候選值 ≤ 0、不是數字、或「明顯異常」（＜ 同代號 ±12 個月其他來源值中位數的 1%）視為沒有，往下一個來源找（E3）。
  - R＝由 T 推回的 2011～2012 值：先用 m＋1 月檔的「上月營收」欄；沒有才用 1 月＝2 月檔「當月累計 − 當月」（E4）。標為推算值。
  - 市場別兩件事：選股當天能不能進股池看當天日 K（本檔不管）；補進列的 market 欄取該月日 K 的市場別，日 K 沒有就取來源標記並註記「市場不明」。
  - 代號重用：官方終止上市清單中，終止日後同代號仍出現在日 K 或基底檔、且不是轉上櫃者，視為重用，終止日前的月份不補（不讓前後兩家接成一段）；清單另列。
  - 排除：興櫃（T 的 esb 檔、F 的 emerging）、KY（任一來源名稱含 KY）、存託憑證（名稱含 DR 或代號 91 開頭）。
  - 補值月份：U1 2005-01～基底最後一月；U2 基底為 S154 延伸檔（2003-01 起），2003～2004 不補，2005-01 以後補的鍵與 U1 逐鍵相同。
  - 逐列記來源代號、來源檔、來源檔 sha256、是否推算值、市場是否已知（旁檔 provenance）。
用法：python3 -I -B build_rev_union.py <research/tw_stock_selection> <N 檔> <U2 基底檔（tw_revenue_ext.csv）> <輸出資料夾>
"""
import sys, os, re, io, json, glob, gzip, hashlib, collections
import numpy as np, pandas as pd

RS, NFILE, EXTFILE, OUT = sys.argv[1:5]
R_ = lambda *p: os.path.join(RS, 'raw', *p)
os.makedirs(OUT, exist_ok=True)
sha = lambda b: hashlib.sha256(b).hexdigest()
fsha = lambda p: sha(open(p, 'rb').read())
four = re.compile(r'^[1-9]\d{3}$')
LAST = None
src_files = {}          # 來源代號 -> [(path, sha256, rows)]

def num(x):
    try:
        v = float(str(x).replace(',', '').strip())
        return v if np.isfinite(v) else None
    except Exception:
        return None

# ---------------- N（基底 A）
N = pd.read_csv(NFILE, dtype=str)
N['m'] = N.month.str[:7]
LAST = N.m.max(); FIRST = N.m.min()
nkeys = set(zip(N.m, N.code))
ncodes = set(N.code)
src_files['N'] = [(NFILE, fsha(NFILE), len(N))]
names = collections.defaultdict(set)
for c, nm in zip(N.code, N.name.fillna('')): names[c].add(nm)

# ---------------- T（上游轉存 MOPS 彙總表，first/ 首見版；不含 esb）
T = {}; Tprev = {}; Tcum = {}; Tcur = {}; tsrc = {}
tf = sorted(glob.glob(R_('tsd_extra', 'revenue_raw', 'first', 'early', 'revenue', '*.csv.gz')) +
            glob.glob(R_('tsd_extra', 'revenue_raw', 'first', 'mops', 'revenue_hist', '*.csv.gz')))
src_files['T'] = []
for f in tf:
    mk = os.path.basename(f).split('_')[1].split('.')[0]
    if mk == 'esb':
        continue
    b = open(f, 'rb').read(); d = pd.read_csv(io.BytesIO(gzip.decompress(b)), dtype=str)
    src_files['T'].append((os.path.relpath(f, RS), sha(b), len(d)))
    for r in d.itertuples(index=False):
        c = str(r.stock_id).strip(); m = str(r.period)[:7]; k = (m, c)
        T[k] = (num(r.當月營收), {'twse': 'sii', 'tpex': 'otc'}[mk]); tsrc[k] = (os.path.relpath(f, RS), sha(b))
        Tprev[k] = num(r.上月營收); Tcum[k] = num(r.當月累計營收); Tcur[k] = num(r.當月營收)
        names[c].add(str(r.name))

# ---------------- R（由 T 推回，限 2011～2012）
def prevm(m):
    p = pd.Period(m, 'M') - 1; return p.strftime('%Y-%m')
def nextm(m):
    p = pd.Period(m, 'M') + 1; return p.strftime('%Y-%m')
Rv = {}
for (m1, c), v in Tprev.items():
    m = prevm(m1)
    if not ('2011-01' <= m <= '2012-12') or v is None:
        continue
    Rv[(m, c)] = (v, 'R1', tsrc[(m1, c)], T[(m1, c)][1])
for (m1, c), cum in Tcum.items():
    m = prevm(m1)
    if not ('2011-01' <= m <= '2012-12') or m[5:] != '01' or (m, c) in Rv or cum is None or Tcur.get((m1, c)) is None:
        continue
    Rv[(m, c)] = (cum - Tcur[(m1, c)], 'R2', tsrc[(m1, c)], T[(m1, c)][1])
for (m2, c), cum in Tcum.items():           # 1 月：用 3 月檔「當月累計 − 當月 − 上月」（後兩個月才出現的公司，MON 第四節 4）
    m = prevm(prevm(m2))
    if not ('2011-01' <= m <= '2012-12') or m[5:] != '01' or (m, c) in Rv or cum is None or Tcur.get((m2, c)) is None or Tprev.get((m2, c)) is None:
        continue
    Rv[(m, c)] = (cum - Tcur[(m2, c)] - Tprev[(m2, c)], 'R3', tsrc[(m2, c)], T[(m2, c)][1])
src_files['R'] = [('由 T 推算：R1＝m＋1 月檔上月營收欄；R2＝1 月用 2 月檔累計 − 當月；R3＝1 月用 3 月檔累計 − 當月 − 上月', '同 T 各檔', len(Rv))]

# ---------------- A（taiwanan）
Af = os.path.join(RS, 'agents', 'o_rev_survivorship', 'src_taiwanan.csv')
Ad = pd.read_csv(Af, dtype=str)
A = {(m[:7], c): num(v) for m, c, v in zip(Ad.ym, Ad.code, Ad.rev)}
for c, nm in zip(Ad.code, Ad.name.fillna('')): names[c].add(nm)
src_files['A'] = [(os.path.relpath(Af, RS), fsha(Af), len(Ad))]

# ---------------- L（leochen 當月抓取 MOPS 國內彙總頁，上市＋上櫃）
L = {}; lsrc = {}; src_files['L'] = []
numre = r'<t[dD] nowrap>\s*([-\d,\.]+)\s*</t[dD]>'
pat = re.compile(r'<tr align=right><td align=center>(\d{4})</td><td align=left>([^<]*)</td>' + numre)
ld = '/home/user/leochen0727/tdcc-weekly-report/data/monthly_revenue_history/raw/mops_html'
for f in sorted(glob.glob(os.path.join(ld, 'monthly_revenue_html_*_0_*.html'))):
    ym = re.search(r'_(\d{6})\.html$', f).group(1); ym = ym[:4] + '-' + ym[4:]
    mk = 'sii' if '_listed_' in f else 'otc'
    b = open(f, 'rb').read(); rows = pat.findall(b.decode('cp950', errors='replace'))
    src_files['L'].append((f, sha(b), len(rows)))
    for c, nm, v in rows:
        L.setdefault((ym, c), (num(v), mk)); lsrc.setdefault((ym, c), (f, sha(b))); names[c].add(nm.strip())

# ---------------- F（上游 curated FinMind 已下市公司）
Ff = R_('alt', 'upstream_revenue_delisted', '20261223', 'revenue_delisted.csv')
Fd = pd.read_csv(Ff, dtype=str)
F = {}; femerg = set(Fd[Fd.market == 'emerging'].stock_id.str.strip())
for c, mk, m, v, nm in zip(Fd.stock_id.str.strip(), Fd.market, Fd.period.str[:7], Fd.revenue_k, Fd.name.fillna('')):
    if mk == 'emerging':
        continue
    F[(m, c)] = (num(v), {'twse': 'sii', 'tpex': 'otc'}.get(mk, mk)); names[c].add(nm)
src_files['F'] = [(os.path.relpath(Ff, RS), fsha(Ff), len(Fd))]

# ---------------- 日 K 母體（市場別、覆蓋用；同 coverage_calc.py）
rows = []
a = pd.read_csv(R_('pre2015', 'asoul_twse_2007_2015H1.csv.gz'), usecols=['date', 'code'], dtype=str); a['market'] = 'sii'; rows.append(a)
for f in sorted(glob.glob(R_('ext_tpex_hist', 'tables', 'daily', '*', '*.parquet'))):
    d = pd.read_parquet(f, columns=['date', 'code']); d['market'] = 'otc'; rows.append(d)
for f in sorted(glob.glob(R_('tsd_extra', 'daily', '*', '*.parquet'))):
    d = pd.read_parquet(f, columns=['date', 'code', 'market', 'name']); d = d[d.market.isin(['twse', 'tpex'])]
    for c, nm in zip(d.code.astype(str), d.name.astype(str)): pass
    d['market'] = d.market.map({'twse': 'sii', 'tpex': 'otc'}); rows.append(d[['date', 'code', 'market']])
    nd = d.drop_duplicates('code')
    for c, nm in zip(nd.code.astype(str), nd.name.astype(str)): names[c].add(nm)
K = pd.concat(rows); K['date'] = K.date.astype(str).str[:10]; K['code'] = K.code.astype(str); K = K[K.code.str.match(four)]
K = K.drop_duplicates(['date', 'code'])
KM = K.assign(m=K.date.str[:7]).drop_duplicates(['m', 'code'])[['m', 'code', 'market']]
kmk = dict(zip(zip(KM.m, KM.code), KM.market))
klast = K.groupby('code').date.max().to_dict(); kfirst_after = None
del K

# ---------------- 排除名單與代號重用
xnames = collections.defaultdict(set, {c: set(v) for c, v in names.items()})     # 排除判定用的名稱（補值列的 name 欄仍只取來源名稱，不受影響）
for x in json.load(open(R_('official', 'twse_openapi_delist', '20261223', 'suspendListing.json'), encoding='utf-8')):   # 官方終止清單的公司名也納入（例 5280 F-敦泰）
    xnames[x['Code'].strip()].add(x['Company'].strip())
KY = {c for c, s in xnames.items() if any(('KY' in x.upper()) or x.strip().upper().startswith('F-') or x.strip().upper().startswith('F*') for x in s)}   # D1：外國公司含改名前的「F-」
DR = {c for c, s in xnames.items() if any(re.search(r'-?DR$|ＤＲ', x.upper()) for x in s)}
is_dr = lambda c: c.startswith('91') or c in DR                                            # D3：代號 91 開頭一律視為存託憑證，不看名稱
dl = json.load(open(R_('official', 'twse_openapi_delist', '20261223', 'suspendListing.json'), encoding='utf-8'))
roc = lambda s: f'{int(s.split("/")[0]) + 1911}-{s.split("/")[1]}-{s.split("/")[2]}'
dmap = {x['Code'].strip(): roc(x['DelistingDate']) for x in dl if four.match(x['Code'].strip())}
reuse = {}; transfer = {}
kby = collections.defaultdict(list)
for (m, cc) in kmk: kby[cc].append(m)
nby = collections.defaultdict(list)
for (m, cc) in nkeys: nby[cc].append(m)
# D4：上游官方終止上櫃清單（raw/tsd_extra_new/…/meta_lists 的 delisted.csv）有「上市終止後才終止上櫃」者＝轉上櫃的同一家
_dlf = R_('tsd_extra_new', '7e6e6ed4', 'meta_lists', 'first', 'meta', 'delisted.csv.gz')
_dl2 = pd.read_csv(io.BytesIO(gzip.decompress(open(_dlf, 'rb').read())), dtype=str)
otc_delist = dict(zip(_dl2[_dl2.market == 'tpex'].stock_id.str.strip(), _dl2[_dl2.market == 'tpex'].delist_date))
src_files['UNIV'] = [(os.path.relpath(_dlf, RS), fsha(_dlf), len(_dl2))]
carry = {}
for c, dd in dmap.items():
    after_k = [m for m in kby.get(c, []) if m > dd[:7]]
    after_n = [m for m in nby.get(c, []) if m > dd[:7]]
    if not after_k and not after_n:
        continue
    mks = {kmk[(m, c)] for m in after_k}
    if (c in otc_delist and otc_delist[c] > dd) or (after_k and mks == {'otc'} and min(after_k) <= nextm(dd[:7])):
        transfer[c] = dict(delist=dd, after_first=min(after_k + after_n), otc_delist=otc_delist.get(c))
    elif dd[:7] < FIRST:
        carry[c] = dict(delist=dd, after_first=min(after_k + after_n), note='終止日早於資料範圍（2005-01）；之後是同一代號沿用（例 2301 合併後存續公司），不切')
    else:
        reuse[c] = dict(delist=dd, after_first=min(after_k + after_n), daily_after=bool(after_k), base_after=bool(after_n))

# ---------------- 補值
def candidates(k):
    out = []
    if k in T: out.append(('T', T[k][0], T[k][1], tsrc[k], 0))
    if k in Rv: out.append(('R', Rv[k][0], Rv[k][3], Rv[k][2], 1))   # R 的市場標記取所用 T 檔的市場別
    if k in A: out.append(('A', A[k], None, (os.path.relpath(Af, RS), src_files['A'][0][1]), 0))
    if k in L: out.append(('L', L[k][0], L[k][1], lsrc[k], 0))
    if k in F: out.append(('F', F[k][0], F[k][1], (os.path.relpath(Ff, RS), src_files['F'][0][1]), 0))
    return out
# 異常值判準用的同代號參考值（各來源、基底，±12 個月）
ref = collections.defaultdict(dict)
for (m, c) in nkeys: pass
nval = {(m, c): num(v) for m, c, v in zip(N.m, N.code, N.revenue_k_twd)}
def refvals(m, c):
    p = pd.Period(m, 'M'); vs = []
    for i in range(-12, 13):
        if i == 0: continue
        kk = ((p + i).strftime('%Y-%m'), c)
        for dct in (nval,):
            v = dct.get(kk)
            if v and v > 0: vs.append(v)
        for dct in (T,):
            v = dct.get(kk)
            if v and v[0] and v[0] > 0: vs.append(v[0])
        for dct in (A,):
            v = dct.get(kk)
            if v and v > 0: vs.append(v)
        for dct in (L, F):
            v = dct.get(kk)
            if v and v[0] and v[0] > 0: vs.append(v[0])
    return vs
allkeys = (set(T) | set(Rv) | set(A) | set(L) | set(F)) - nkeys
fills = []; rejected = []; skipped = collections.Counter()
for k in sorted(allkeys):
    m, c = k
    if not four.match(c) or not (FIRST <= m <= LAST):
        skipped['範圍外（非四碼或不在基底月份內）'] += 1; continue
    if c in KY: skipped['KY'] += 1; continue
    if is_dr(c): skipped['DR'] += 1; continue
    if c in femerg: skipped['興櫃'] += 1; continue
    if c in reuse and m <= reuse[c]['delist'][:7]:
        skipped['代號重用：終止日前不補'] += 1; continue
    got = None
    for s, v, mk, (sf, ss), est in candidates(k):
        if v is None or v <= 0:
            rejected.append([m, c, s, v, '≤0 或非數字']); continue
        rv = refvals(m, c)
        if len(rv) >= 3 and v < 0.01 * float(np.median(rv)):
            rejected.append([m, c, s, v, '明顯異常：＜同代號 ±12 月中位數的百分之一（中位數 %.0f）' % float(np.median(rv))]); continue
        got = (s, v, mk, sf, ss, est); break
    if got is None:
        skipped['候選值全部不採'] += 1; continue
    s, v, mk, sf, ss, est = got
    kmkt = kmk.get(k)
    market = kmkt or mk or ''
    later_dl = int(kmkt == 'sii' and c in dmap and dmap[c] > m + '-31')
    fill_del = int(c in dmap and m <= dmap[c][:7])                                    # D2：按公司標：官方終止上市清單內、營收月不晚於終止當月
    nm = sorted(x for x in names.get(c, {''}) if x)[0] if names.get(c) else ''
    fills.append(dict(month=m + '-01', market=market, code=c, name=nm, revenue_k_twd=float(round(v)), source=s, source_file=sf, source_sha256=ss,
                      estimated=est, market_known=int(kmkt is not None), later_delisted_twse=later_dl, fill_del=fill_del, new_code=int(c not in ncodes)))
Fl = pd.DataFrame(fills)

def write_version(base_path, tag, fill_from):
    B = pd.read_csv(base_path, dtype=str)
    add = Fl[Fl.month.str[:7] >= fill_from].copy()
    bk = set(zip(B.month.str[:7], B.code))
    assert not any((m[:7], c) in bk for m, c in zip(add.month, add.code)), '補值鍵與基底重複'
    add = add.sort_values(['month', 'market', 'code'], kind='stable')
    out = pd.concat([B, add[list(B.columns)].astype({'revenue_k_twd': str})], ignore_index=True)   # 基底各列原順序在前、補值列在後
    # 與基底逐列比對：基底每一列原樣保留
    assert out.iloc[:len(B)].equals(B), '基底各列必須原樣保留'
    d = os.path.join(OUT, tag); os.makedirs(d, exist_ok=True)
    csvb = out.to_csv(index=False).encode('utf-8')
    gzb = gzip.compress(csvb, compresslevel=9, mtime=0)
    open(os.path.join(d, f'tw_revenue_{tag}.csv.gz'), 'wb').write(gzb)
    pv = add.drop(columns=['revenue_k_twd', 'name'])
    pvb = pv.to_csv(index=False).encode('utf-8')
    open(os.path.join(d, f'provenance_{tag}.csv.gz'), 'wb').write(gzip.compress(pvb, compresslevel=9, mtime=0))
    return dict(rows=len(out), base_rows=len(B), added=len(add), csv_sha256=sha(csvb), csv_bytes=len(csvb), gz_sha256=sha(gzb), gz_bytes=len(gzb),
                provenance_sha256=sha(pvb), base_sha256=fsha(base_path), dup_keys=int(out.duplicated(['month', 'code']).sum()),
                month_range=[out.month.min()[:7], out.month.max()[:7]]), out

info = {}
info['U1'], U1 = write_version(NFILE, 'U1', '2005-01')
info['U2'], U2 = write_version(EXTFILE, 'U2', '2005-01')
f1 = set(zip(U1.month, U1.code)) - nkeys
# U2 補值鍵與 U1 逐鍵相同（2005-01 以後）
e = pd.read_csv(EXTFILE, dtype=str); ek = set(zip(e.month.str[:7], e.code))
k1 = set(zip(Fl.month.str[:7], Fl.code)); info['U2_fill_keys_equal_U1'] = bool(k1 == {k for k in set(zip(U2.month.str[:7], U2.code)) - ek})

# ---------------- 涵蓋（排除 KY／DR；後來下市上市；37 個月齊全）
def coverage(keys):
    has = set(keys)
    res = {}
    KMx = KM[~KM.code.isin(KY) & ~KM.code.map(is_dr)]
    KMx = KMx[(KMx.m >= '2007-01') & (KMx.m <= LAST)].reset_index(drop=True)
    for y, g in KMx.groupby(KMx.m.str[:4]):
        e = {}
        for mk in ('sii', 'otc'):
            h = g[g.market == mk]
            e[mk] = [int(sum((m, c) in has for m, c in zip(h.m, h.code))), int(len(h))]
        h = g[[ (mk == 'sii' and c in dmap and dmap[c] > m + '-31') for m, c, mk in zip(g.m, g.code, g.market)]]
        hv = [(m, c) in has for m, c in zip(h.m, h.code)]
        full = []
        for m, c in zip(h.m, h.code):
            p = pd.Period(m, 'M'); full.append(all(((p - i).strftime('%Y-%m'), c) in has for i in range(37)))
        e['later_delisted_sii'] = [int(sum(hv)), int(len(h))]; e['later_delisted_sii_37m_complete'] = [int(sum(full)), int(len(h))]
        res[y] = e
    return res
nk_all = set(zip(N.m, N.code)); u1k = set(zip(U1.month.str[:7], U1.code))
udel = nk_all | set(zip(Fl[Fl.fill_del == 1].month.str[:7], Fl[Fl.fill_del == 1].code))
info['coverage_N'] = coverage(nk_all); info['coverage_U1'] = coverage(u1k); info['coverage_U1_DEL'] = coverage(udel)
info['sources'] = src_files
info['fill_by_source'] = Fl.source.value_counts().to_dict()
info['fill_estimated'] = int(Fl.estimated.sum()); info['fill_market_unknown'] = int((Fl.market_known == 0).sum())
info['fill_later_delisted_twse'] = int(Fl.later_delisted_twse.sum()); info['fill_del'] = int(Fl.fill_del.sum()); info['fill_new_code_rows'] = int(Fl.new_code.sum())
info['fill_new_codes'] = int(Fl[Fl.new_code == 1].code.nunique()); info['fill_existing_code_rows'] = int((Fl.new_code == 0).sum())
info['fill_by_year_source'] = {y: g.source.value_counts().to_dict() for y, g in Fl.groupby(Fl.month.str[:4])}
info['skipped'] = dict(skipped); info['rejected_n'] = len(rejected)
info['excluded_KY_codes'] = len(KY); info['excluded_DR_codes'] = len({c for c in set(names) | set(KM.code) if is_dr(c)}); info['excluded_emerging_codes'] = sorted(femerg)
info['code_reuse'] = reuse; info['code_transfer_to_otc'] = transfer; info['code_carry_pre_range'] = carry
info['R_values'] = dict(collections.Counter(v[1] for v in Rv.values()))
info['fill_R_kinds'] = dict(collections.Counter(Rv[(r['month'][:7], r['code'])][1] for r in fills if r['source'] == 'R'))
# 推算值 R 對基底檔（同鍵都有時）的相符率；補值列與其他來源的不一致（> 1 千元）
rv_cmp = collections.defaultdict(lambda: [0, 0])
for k, (v, kind, _, _m) in Rv.items():
    b = nval.get(k)
    if b is None or v is None: continue
    e = rv_cmp[k[0][:4] + '_' + kind]; e[1] += 1; e[0] += abs(round(v) - round(b)) <= 1
info['R_vs_base_match'] = {k: v for k, v in sorted(rv_cmp.items())}
dis = collections.Counter(); dis_ex = []
for r in fills:
    k = (r['month'][:7], r['code'])
    for s_, v, mk, _, _ in candidates(k):
        if s_ == r['source'] or v is None or v <= 0: continue
        dis[s_ + '_both'] += 1
        if abs(round(v) - r['revenue_k_twd']) > 1:
            dis[s_ + '_differ'] += 1
            if len(dis_ex) < 30: dis_ex.append([k[0], k[1], r['source'], r['revenue_k_twd'], s_, v])
info['fill_vs_other_sources'] = dict(dis); info['fill_vs_other_examples'] = dis_ex
pd.DataFrame(rejected, columns=['month', 'code', 'source', 'value', 'reason']).to_csv(os.path.join(OUT, 'rejected_values.csv'), index=False)
json.dump(info, open(os.path.join(OUT, 'union_info.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)
print(json.dumps({k: info[k] for k in ('U1', 'U2', 'U2_fill_keys_equal_U1', 'fill_by_source', 'fill_estimated', 'fill_market_unknown', 'fill_later_delisted_twse',
                                        'fill_new_codes', 'skipped', 'rejected_n', 'excluded_KY_codes', 'excluded_DR_codes', 'R_values')}, ensure_ascii=False, indent=1, default=str))
print('reuse', json.dumps(reuse, ensure_ascii=False)); print('transfer', len(transfer))
