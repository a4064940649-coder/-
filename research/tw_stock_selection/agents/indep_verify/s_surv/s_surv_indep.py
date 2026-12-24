"""S-SURV 獨立判定表（獨立複核研究員；MON_SSURV_CODE.txt A6）。只算鍵數與日期，不算任何報酬。
沒有看 agents/s_surv_bias/survlib.py、surv.py。規則：S-SURV PREREG（d43036929f05…）3.2～3.4、第四節 Sb1／Sb2、六 L1；
agents/indep_verify/SB2_RULE.txt r2（54ed96b885dd…）第一～五節；MON_SSURV_CODE_Q.txt ④（Sb1 往前 12 個月）。

用法：python3 -I -B s_surv_indep.py <research 目錄> <tw_revenue_ext.csv（V_N(B)）> <輸出目錄>
輸出：
  L1_summary.json                各版本鍵數、新增鍵（逐年、逐市場、新代號／既有代號補月、V_U-DEL／V_U-ALL）、A 與 B 補值鍵是否逐鍵相同、與 DATAVER 記載對照
  L1_added_A.csv.gz、L1_added_B.csv.gz   新增鍵清單：month,code,market,del,new_code
  SB_table_A.csv.gz              V_U-DEL(A) 每個補進鍵：month,code,y,q,D,U,L,sb2,sb2_delay,sb1_delay,sig_date,avail_sb1,avail_sb2
  SB_summary.json                Sb1、Sb2 各判定的鍵數與代號數（逐年）、延後鍵數等（SB2_RULE 5.2）
"""
import sys, os, glob, json, gzip, io, hashlib, bisect, resource
import numpy as np, pandas as pd

RS, EXT, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(OUT, exist_ok=True)
J = lambda *p: os.path.join(RS, *p)
sha = lambda b: hashlib.sha256(b).hexdigest()
CUT = '2026-10-22'
res = {'inputs': {}}

# ---------------- 讀檔 ----------------
def load_csv_bytes(b):
    return pd.read_csv(io.BytesIO(b), dtype=str, keep_default_na=False)
n0b = gzip.decompress(open(J('raw/revenue_strategy/tw_revenue_ae3126d.csv.gz'), 'rb').read())
u1b = gzip.decompress(open(J('agents/data_ops/dataver/REV-U1/tw_revenue_U1.csv.gz'), 'rb').read())
u2b = gzip.decompress(b''.join(open(f, 'rb').read() for f in sorted(glob.glob(J('agents/data_ops/dataver/REV-U2/tw_revenue_U2.csv.gz.part*')))))
extb = open(EXT, 'rb').read()
for k, b in (('N0', n0b), ('U1', u1b), ('U2', u2b), ('EXT', extb)):
    res['inputs'][k] = sha(b)
for d in ('REV-N0', 'REV-U1', 'REV-U2'):
    res['inputs'][d + '_DATAVER.txt'] = sha(open(J('agents/data_ops/dataver', d, 'DATAVER.txt'), 'rb').read())
assert res['inputs']['N0'] == '02657e7c415783020f16255d42f66b0d40d69823fa294113557be6f4584a3898'
assert res['inputs']['EXT'] == '7f6df7de1034c10e636f52c6d2182c210de22fa1f3581a68e8a368b13d6ebfb6'
N0, U1, U2, EX = (load_csv_bytes(b) for b in (n0b, u1b, u2b, extb))
for d in (N0, U1, U2, EX):
    d['m'] = d['month'].str[:7]

dl = json.load(open(J('raw/official/twse_openapi_delist/20261223/suspendListing.json'), encoding='utf-8'))
def roc(s):
    y, mo, dd = s.split('/'); return f'{int(y)+1911:04d}-{mo}-{dd}'
E = {e['Code']: roc(e['DelistingDate']) for e in dl}

# ---------------- L1 ----------------
def l1(base, full, tag):
    kb = set(zip(base.m, base.code)); kf = set(zip(full.m, full.code))
    r = {'base_keys': len(kb), 'full_keys': len(kf), 'base_rows': len(base), 'full_rows': len(full),
         'dup_base': int(base.duplicated(['m', 'code']).sum()), 'dup_full': int(full.duplicated(['m', 'code']).sum()),
         'base_subset_full': kb <= kf}
    add = full[[(m, c) not in kb for m, c in zip(full.m, full.code)]].copy()
    basecodes = set(base.code)
    add['new_code'] = (~add.code.isin(basecodes)).astype(int)
    add['del'] = [int(c in E and m <= E[c][:7]) for m, c in zip(add.m, add.code)]   # V_U-DEL：按公司、營收月不晚於終止當月
    r['added'] = len(add)
    r['added_by_year'] = add.m.str[:4].value_counts().sort_index().to_dict()
    r['added_by_market'] = add.market.replace('', '(空白)').value_counts().to_dict()
    r['added_by_year_market'] = {f'{y}|{mk}': int(n) for (y, mk), n in add.groupby([add.m.str[:4], add.market.replace('', '(空白)')]).size().items()}
    r['added_new_code'] = {'rows': int(add.new_code.sum()), 'codes': int(add[add.new_code == 1].code.nunique())}
    r['added_existing_code_fill'] = {'rows': int((add.new_code == 0).sum()), 'codes': int(add[add.new_code == 0].code.nunique())}
    dd = add[add['del'] == 1]
    r['V_U_DEL'] = {'rows': len(dd), 'codes': int(dd.code.nunique()), 'by_year': dd.m.str[:4].value_counts().sort_index().to_dict(),
                    'by_market': dd.market.replace('', '(空白)').value_counts().to_dict(),
                    'new_code_rows': int(dd.new_code.sum()), 'existing_code_rows': int((dd.new_code == 0).sum())}
    r['V_U_ALL'] = {'rows': len(add), 'codes': int(add.code.nunique())}
    r['added_min_month'], r['added_max_month'] = add.m.min(), add.m.max()
    out = add[['m', 'code', 'market', 'del', 'new_code']].rename(columns={'m': 'month'}).sort_values(['month', 'code'])
    out.to_csv(os.path.join(OUT, f'L1_added_{tag}.csv.gz'), index=False, compression={'method': 'gzip', 'mtime': 0})
    return r, add
rA, addA = l1(N0, U1, 'A'); rB, addB = l1(EX, U2, 'B')
res['L1'] = {'A': rA, 'B': rB}
kA = set(zip(addA.m, addA.code)); kB = set(zip(addB.m, addB.code))
res['L1']['A_B_added_keys_equal'] = kA == kB
res['L1']['B_added_before_2005'] = int(sum(1 for m, c in kB if m < '2005-01'))
va = dict(zip(zip(addA.m, addA.code), addA.revenue_k_twd)); vb = dict(zip(zip(addB.m, addB.code), addB.revenue_k_twd))
res['L1']['A_B_added_values_equal'] = all(va[k] == vb.get(k) for k in va)
# 對照旁檔 fill_del（只對照，不採用）
pv = pd.read_csv(J('agents/data_ops/dataver/REV-U1/provenance_U1.csv.gz'), dtype=str, keep_default_na=False)
pv['m'] = pv.month.str[:7]
pdel = set(zip(pv[pv.fill_del == '1'].m, pv[pv.fill_del == '1'].code))
mydel = set(zip(addA[addA['del'] == 1].m, addA[addA['del'] == 1].code))
res['L1']['fill_del_vs_mine'] = {'provenance_fill_del': len(pdel), 'mine': len(mydel), 'equal': pdel == mydel,
                                 'only_provenance': sorted(pdel - mydel)[:10], 'only_mine': sorted(mydel - pdel)[:10]}
res['L1']['provenance_source_counts（只對照，非獨立）'] = pv.source.value_counts().to_dict()

# ---------------- 日曆、最後交易日 L(c) ----------------
dk = []
a = pd.read_csv(J('raw/pre2015/asoul_twse_2007_2015H1.csv.gz'), usecols=['date', 'code'], dtype={'code': str})
dk.append(a[a.date < '2015-01-01'])
for f in glob.glob(J('raw/ext_tpex_hist/tables/daily/*/*.parquet')):
    o = pd.read_parquet(f, columns=['date', 'code']); o['date'] = o['date'].astype(str); dk.append(o[o.date < '2015-01-01'])
for f in glob.glob(J('raw/tsd_extra/daily/*/*.parquet')):
    t = pd.read_parquet(f, columns=['date', 'code', 'market']); t = t[t.market != 'emerging']; t['date'] = t['date'].astype(str); dk.append(t[['date', 'code']])
dk = pd.concat(dk, ignore_index=True); dk = dk[dk.date <= CUT]
cal = sorted(dk.date.unique())
dk['E'] = dk.code.map(E)
dk2 = dk[dk.E.isna() | (dk.date <= dk.E)]
LT = dk2.groupby('code').date.max().to_dict()
del dk, dk2

# ---------------- 訊號日（A10，含期限例外） ----------------
dex = pd.read_csv(J('raw/rev_deadline_exceptions/deadline_exceptions.csv'), dtype=str)
DEX = {r: ad for r, ad, ap in zip(dex['rev_month'], dex['actual_deadline'], dex['apply']) if ap == '1'}
def sig_date(m):
    p = pd.Period(m, 'M') + 1
    dlv = f'{p.year:04d}-{p.month:02d}-10'
    if m in DEX: dlv = max(dlv, DEX[m])
    i = bisect.bisect_left(cal, dlv)
    return cal[i + 1] if i + 1 < len(cal) else None
nextm = lambda m: (pd.Period(m, 'M') + 1).strftime('%Y-%m')

# ---------------- Sb2（SB2_RULE r2） ----------------
fd = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(J('raw/tsd_extra/filing_dates/*/*.parquet')))])
res['inputs']['filing_dates'] = {os.path.basename(f): sha(open(f, 'rb').read()) for f in sorted(glob.glob(J('raw/tsd_extra/filing_dates/*/*.parquet')))}
fd = fd[fd.code.str.fullmatch(r'[1-9]\d{3}')]
UP = fd[fd.doc_code.isin(['AI1', 'AI2'])].groupby(['code', 'year', 'season']).uploaded_at.min().astype(str).str[:10].to_dict()
YR = set(zip(fd.code, fd.year))
NOM = {1: (0, '05-15'), 2: (0, '08-31'), 3: (0, '11-14'), 4: (1, '03-31')}
def deadline(y, q):
    dy, md = NOM[q]; i = bisect.bisect_left(cal, f'{y+dy}-{md}')
    return cal[i] if i < len(cal) else None
def sb2(c, m):
    y = int(m[:4]); q = (int(m[5:7]) - 1) // 3 + 1
    D = deadline(y, q)
    L = LT.get(c); U = UP.get((c, y, q))
    if D is None: st = 'S1_NA_FUTURE'
    elif L is not None and D is not None and L < D: st = 'S2_NA_DELISTED'
    elif y < 2013: st = 'S3_NA_PRE2013'
    elif U is not None and U > D: st = 'S4_LATE'
    elif U is not None: st = 'S5_ONTIME'
    elif (c, y) in YR: st = 'S6_MISSING'
    else: st = 'S7_NA_NO_YEAR_PAGE'
    return y, q, D, U, L, st
rows = []
for m, c in sorted(mydel):
    y, q, D, U, L, st = sb2(c, m)
    d2 = int(st in ('S4_LATE', 'S6_MISSING'))
    # Sb1：營收月 m ≥ L(c) 所在月往前 12 個月（含 L 當月共 13 個月；晚於 L 當月者也延後）；L 不存在不延後
    if L is None: d1 = 0; s1 = 'L_MISSING'
    else:
        lo = (pd.Period(L[:7], 'M') - 12).strftime('%Y-%m')
        d1 = int(m >= lo); s1 = 'AFTER_L' if m > L[:7] else ('IN_13M' if d1 else 'BEFORE')
    sd = sig_date(m); sd1 = sig_date(nextm(m))
    rows.append((m, c, y, q, D or '', U or '', L or '', st, d2, s1, d1, sd or '', sd1 if d1 else (sd or ''), sd1 if d2 else (sd or '')))
T = pd.DataFrame(rows, columns=['month', 'code', 'y', 'q', 'D', 'U', 'L', 'sb2', 'sb2_delay', 'sb1_class', 'sb1_delay', 'sig_date', 'avail_sb1', 'avail_sb2'])
T.to_csv(os.path.join(OUT, 'SB_table_A.csv.gz'), index=False, compression={'method': 'gzip', 'mtime': 0})
S = {'keys': len(T), 'codes': int(T.code.nunique())}
S['sb2_by_status'] = {s: {'keys': int(len(g)), 'codes': int(g.code.nunique())} for s, g in T.groupby('sb2')}
S['sb2_by_year_status'] = {f'{y}|{s}': int(n) for (y, s), n in T.groupby(['y', 'sb2']).size().items()}
S['sb2_delayed'] = {'keys': int(T.sb2_delay.sum()), 'codes': int(T[T.sb2_delay == 1].code.nunique())}
inL12 = T.L.ne('') & (T.sb1_delay == 1)
S['sb2_delayed_within_L13m'] = int((T.sb2_delay == 1).where(inL12, False).sum())
S['sb1_by_class'] = {s: {'keys': int(len(g)), 'codes': int(g.code.nunique())} for s, g in T.groupby('sb1_class')}
S['sb1_delayed'] = {'keys': int(T.sb1_delay.sum()), 'codes': int(T[T.sb1_delay == 1].code.nunique())}
S['sig_date_missing'] = int((T.sig_date == '').sum())
S['note'] = 'L(c)：本機日 K 最後一天，只算到官方終止上市日、≤2026-10-22（SB2_RULE 1.3；PREREG 第四節）；Sb2 對象＝V_U-DEL(A) 補進鍵'
res['SB'] = S
res['peak_rss_mb'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
json.dump(res['L1'] | {'inputs': res['inputs']}, open(os.path.join(OUT, 'L1_summary.json'), 'w'), ensure_ascii=False, indent=1, default=str)
json.dump(S | {'peak_rss_mb': res['peak_rss_mb']}, open(os.path.join(OUT, 'SB_summary.json'), 'w'), ensure_ascii=False, indent=1, default=str)
print('ok', rA['added'], rB['added'], len(mydel), S['sb2_delayed'], S['sb1_delayed'])
