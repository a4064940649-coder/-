#!/usr/bin/env python3
"""資料組 D-313：上市除權息資料版本草稿 DATAVER-DIV-U1 與基準 DIV-N0 的實測（只算筆數與相符率，不算任何報酬；不連網）。
N0＝現用檔 raw/twt49u/twse-exright（TWT49U 格式：date,code,prev_close,ref_price,value,type；cslib.load_twt49u 讀 */*.csv.gz）。
U1＝N0 原檔逐位元照搬 ＋ 官方原檔 raw/tsd_extra_new/7e6e6ed4/events_raw/first/early/exright（2003-05～2014-12，上游轉存證交所 TWT49U）中 N0 沒有的鍵（日期, 代號），
    轉成同格式另存為新月檔（N0 沒有的月份）或「<月>_add.csv.gz」（N0 已有的月份），不改 N0 任何一列。
另做：重疊期相符、與官方早期日 K 的除權息缺口吻合、事件對帳（減資、面額變更、ETF 分割）。
用法：python3 -I -B build_div_u1.py <research 目錄> <輸出 DIV-U1 資料夾> <輸出 JSON>
"""
import sys, os, io, re, gzip, glob, json, hashlib, collections
import numpy as np, pandas as pd
import pyarrow.parquet as pq

RS, OUTD, OUTJ = sys.argv[1:4]
R_ = lambda *p: os.path.join(RS, 'raw', *p)
sha = lambda b: hashlib.sha256(b).hexdigest()
EV = R_('tsd_extra_new', '7e6e6ed4', 'events_raw', 'first')
info = {}
four = re.compile(r'^[1-9]\d{3}$')
r2 = lambda x: None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), 2)
r4 = lambda x: None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), 4)

def num(s):
    return pd.to_numeric(s.astype(str).str.replace(',', '').str.strip(), errors='coerce')

# ---------------- N0
N0D = R_('twt49u', 'twse-exright')
nfiles = sorted(glob.glob(os.path.join(N0D, '*', '*.csv.gz')))
fr = []
for f in nfiles:
    d = pd.read_csv(f, dtype={'code': str}); d['_file'] = os.path.relpath(f, N0D); fr.append(d)
N0 = pd.concat(fr, ignore_index=True)
info['N0'] = dict(dir='raw/twt49u/twse-exright', files=len(nfiles), rows=len(N0), first=N0.date.min(), last=N0.date.max(),
                  four_digit_rows=int(N0.code.str.match(four).sum()), dup_keys=int(N0.duplicated(['date', 'code']).sum()),
                  sha256sums_file_sha256=sha(open(R_('twt49u', 'SHA256SUMS'), 'rb').read()), type_counts=N0.type.value_counts().to_dict(),
                  rows_by_year=N0.groupby(N0.date.str[:4]).size().to_dict(), columns=[c for c in N0.columns if c != '_file'])
nk = set(zip(N0.date, N0.code))

# ---------------- 官方原檔（early 2003～2014、universe 2015～）
def load_ev(sub):
    out = []; files = []
    for f in sorted(glob.glob(os.path.join(EV, sub, '*.csv.gz'))):
        b = open(f, 'rb').read(); d = pd.read_csv(io.BytesIO(gzip.decompress(b)), dtype=str)
        files.append((os.path.relpath(f, RS), sha(b), len(d)))
        out.append(d)
    return (pd.concat(out, ignore_index=True) if out else pd.DataFrame()), files
E, ef = load_ev('early/exright')
E = E.rename(columns={'stock_id': 'code', 'pre_close': 'prev_close', 'kind': 'type'})
E['code'] = E.code.str.strip()
info['early_exright'] = dict(files=len(ef), rows=len(E), first=E.date.min(), last=E.date.max(), dup_keys=int(E.duplicated(['date', 'code']).sum()),
                             four_digit_rows=int(E.code.str.match(four).sum()), type_counts=E.type.value_counts().to_dict(),
                             rows_by_year=E.groupby(E.date.str[:4]).size().to_dict())
X, xf = load_ev('universe/exright')
X = X.rename(columns={'stock_id': 'code', 'pre_close': 'prev_close', 'kind': 'type'}); X['code'] = X.code.str.strip()

def cmp(a, b, label, lo=None, hi=None):
    a = a if lo is None else a[(a.date >= lo) & (a.date <= hi)]
    b = b if lo is None else b[(b.date >= lo) & (b.date <= hi)]
    ka = {(r.date, r.code): r for r in a.itertuples()}; kb = {(r.date, r.code): r for r in b.itertuples()}
    both = set(ka) & set(kb); out = collections.defaultdict(lambda: [0, 0, 0, 0, 0])   # both, prev, ref, value, all
    ex = []
    for k in both:
        x, y = ka[k], kb[k]; e = out[k[0][:4]]; e[0] += 1
        p = r2(num(pd.Series([x.prev_close]))[0]) == r2(num(pd.Series([y.prev_close]))[0])
        rf = r2(num(pd.Series([x.ref_price]))[0]) == r2(num(pd.Series([y.ref_price]))[0])
        v = r4(num(pd.Series([x.value]))[0]) == r4(num(pd.Series([y.value]))[0])
        e[1] += p; e[2] += rf; e[3] += v; e[4] += (p and rf and v)
        if not (p and rf and v) and len(ex) < 10: ex.append([k[0], k[1], [x.prev_close, x.ref_price, x.value], [y.prev_close, y.ref_price, y.value]])
    return dict(a_only=len(set(ka) - set(kb)), b_only=len(set(kb) - set(ka)), both=len(both),
                by_year={y: dict(both=v[0], prev_close=v[1], ref_price=v[2], value=v[3], all_three=v[4]) for y, v in sorted(out.items())},
                examples=ex, a_only_examples=sorted(set(ka) - set(kb))[:10], b_only_examples=sorted(set(kb) - set(ka))[:10])
info['overlap_2014_early_vs_N0'] = cmp(E, N0, 'early-N0', '2014-01-16', '2014-12-31')
info['overlap_2015on_universe_vs_N0'] = cmp(X, N0, 'univ-N0', '2015-01-01', N0.date.max())

# ---------------- U1：N0 逐位元照搬＋早期鍵
add = E[[k not in nk for k in zip(E.date, E.code)]].copy()
add = add[['date', 'code', 'prev_close', 'ref_price', 'value', 'type']]
os.makedirs(OUTD, exist_ok=True)
written = []
for f in nfiles:
    rel = os.path.relpath(f, N0D); o = os.path.join(OUTD, 'twse-exright', rel); os.makedirs(os.path.dirname(o), exist_ok=True)
    b = open(f, 'rb').read(); open(o, 'wb').write(b); written.append((os.path.join('twse-exright', rel), sha(b), 'N0'))
nmonths = {os.path.basename(f)[:7] for f in nfiles}
for ym, g in add.groupby(add.date.str[:7]):
    name = f'{ym}_add.csv.gz' if ym in nmonths else f'{ym}.csv.gz'
    o = os.path.join(OUTD, 'twse-exright', ym[:4], name); os.makedirs(os.path.dirname(o), exist_ok=True)
    b = gzip.compress(g.sort_values(['date', 'code']).to_csv(index=False).encode('utf-8'), compresslevel=9, mtime=0)
    open(o, 'wb').write(b); written.append((os.path.join('twse-exright', ym[:4], name), sha(b), 'early'))
with open(os.path.join(OUTD, 'SHA256SUMS'), 'w') as f:
    for p, s, _ in sorted(written): f.write(f'{s}  {p}\n')
# 用引擎同一讀法讀回核對
sys.path.insert(0, os.path.join(RS, 'agents', 'o_ext_canslim_xs'))
import cslib
u = cslib.load_twt49u(os.path.join(OUTD, 'twse-exright')); n = cslib.load_twt49u(N0D)
uk = set(zip(u.date.dt.strftime('%Y-%m-%d'), u.code)); nk4 = set(zip(n.date.dt.strftime('%Y-%m-%d'), n.code))
mg = u.merge(n, on=['date', 'code'], suffixes=('', '_n'))
same = all((mg[c].astype(str) == mg[c + '_n'].astype(str)).all() for c in ('prev_close', 'ref_price', 'value', 'type'))
info['U1'] = dict(files=len(written), files_from_N0=sum(1 for w in written if w[2] == 'N0'), files_added=sum(1 for w in written if w[2] == 'early'),
                  rows_added=len(add), rows_added_four_digit=int(add.code.str.match(four).sum()), added_range=[add.date.min(), add.date.max()],
                  added_by_year=add.groupby(add.date.str[:4]).size().to_dict(), engine_read_rows=len(u), engine_read_N0_rows=len(n),
                  engine_N0_keys_subset=bool(nk4 <= uk), engine_N0_rows_identical=bool(same and len(mg) == len(n)),
                  sha256sums_sha256=sha(open(os.path.join(OUTD, 'SHA256SUMS'), 'rb').read()), early_files=ef)

# ---------------- 與官方早期日 K 的除權息缺口吻合（上市四碼，2004-02-11～2014-12-31）
fr = [pq.read_table(f, columns=['date', 'code', 'market', 'open', 'close', 'change']).to_pandas()
      for f in sorted(glob.glob(R_('tsd_extra_new', '7e6e6ed4', 'daily_early', '*', '*.parquet')))]
K = pd.concat(fr); K['date'] = K.date.astype(str); K['code'] = K.code.astype(str)
K = K[(K.market == 'twse') & K.code.str.match(four)].sort_values(['code', 'date'])
K['prev_close'] = K.groupby('code').close.transform(lambda s: s.ffill().shift(1))
kx = K.set_index(['date', 'code'])
ev = E[E.code.str.match(four)].copy()
for c in ('prev_close', 'ref_price', 'value'): ev[c] = num(ev[c])
j = ev.join(kx[['open', 'close', 'change', 'prev_close']], on=['date', 'code'], rsuffix='_k')
res = collections.defaultdict(lambda: collections.Counter())
for r in j.itertuples():
    y = r.date[:4]; e = res[y]; e['events'] += 1
    if pd.isna(r.close) and pd.isna(r.prev_close_k):
        e['no_daily_row'] += 1; continue
    e['has_daily'] += 1
    if pd.notna(r.prev_close_k):
        e['prev_close_checked'] += 1; e['prev_close_match'] += int(abs(r.prev_close_k - r.prev_close) < 0.005)
    if pd.notna(r.close) and r.close > 0 and pd.notna(r.change):
        e['traded'] += 1
        if abs(r.change) > 1e-9:
            e['change_nonzero'] += 1; e['close_minus_change_eq_ref'] += int(abs((r.close - r.change) - r.ref_price) < 0.005)
        else:
            e['change_zero'] += 1
    if pd.notna(r.open) and r.open > 0 and r.ref_price > 0:
        lim = 0.07 if r.date < '2015-06-01' else 0.10
        e['open_checked'] += 1; e['open_within_limit_of_ref'] += int(abs(r.open / r.ref_price - 1) <= lim + 0.005)
info['daily_gap_match'] = {y: dict(v) for y, v in sorted(res.items())}

# ---------------- 現行面板（Asoul 2007～2015-06）除權息日的漲跌價差：R2008 目前 2014-01-16 前記 0
a = pd.read_csv(R_('pre2015', 'asoul_twse_2007_2015H1.csv.gz'), usecols=['date', 'code', 'close', 'change'], dtype={'code': str})
ax = a.set_index(['date', 'code'])
ja = ev[(ev.date >= '2007-01-01')].join(ax, on=['date', 'code'], rsuffix='_a')
aa = collections.defaultdict(lambda: collections.Counter())
for r in ja.itertuples():
    e = aa[r.date[:4]]; e['events'] += 1
    if pd.isna(r.close): e['no_asoul_row'] += 1; continue
    if pd.isna(r.change): e['change_blank'] += 1; continue
    if abs(r.change) < 1e-9: e['change_zero'] += 1
    else: e['change_nonzero'] += 1; e['close_minus_change_eq_ref'] += int(abs((r.close - r.change) - r.ref_price) < 0.005)
info['asoul_change_on_exdate'] = {y: dict(v) for y, v in sorted(aa.items())}

# ---------------- 事件對帳
def evload(sub):
    d, f = load_ev(sub)
    if len(d): d = d.rename(columns={'stock_id': 'code', 'pre_close': 'prev_close'}); d['code'] = d.code.str.strip()
    return d, f
Rd, rf = evload('universe/reduce'); Re, ref_ = evload('early/reduce'); Pv, pf = evload('universe/parvalue'); Sp, sf = evload('universe/etfsplit')
tr = pd.read_csv(R_('twse_reduce', 'twse_reduce_events.csv'), dtype=str)
info['recon_reduce'] = dict(upstream_universe=len(Rd), upstream_early=len(Re), twse_reduce_file=len(tr),
                            twse_reduce_range=[tr.date.min(), tr.date.max()], twse_reduce_reasons=tr.reason.value_counts().to_dict(),
                            vs_twse_reduce_2015on=cmp(Rd.assign(value='0'), tr.assign(value='0'), 'reduce'),
                            parvalue_vs_twse_reduce=cmp(Pv.assign(value='0'), tr.assign(value='0'), 'parvalue'),
                            early_reduce_range=[Re.date.min(), Re.date.max()] if len(Re) else None,
                            files=dict(universe=len(rf), early=len(ref_), parvalue=len(pf), etfsplit=len(sf)),
                            twse_reduce_sha256=sha(open(R_('twse_reduce', 'twse_reduce_events.csv'), 'rb').read()))
e50 = pd.read_csv(R_('e50_tr_official', 'etf_0050_events.csv'), dtype=str)
sp50 = Sp[Sp.code == '0050']; e50s = e50[e50.kind != '息']
info['recon_etfsplit'] = dict(upstream_rows=len(Sp), upstream_codes=sorted(Sp.code.unique()), upstream_0050=sp50[['date', 'prev_close', 'ref_price', 'reason']].values.tolist(),
                              e50_events_non_dividend=e50s[['date', 'kind', 'prev_close', 'ref_price']].values.tolist())
json.dump(info, open(OUTJ, 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)
print(json.dumps({k: (v if k not in ('U1',) else {kk: vv for kk, vv in v.items() if kk != 'early_files'}) for k, v in info.items()
                  if k in ('N0', 'early_exright', 'U1')}, ensure_ascii=False, indent=1, default=str)[:6000])
