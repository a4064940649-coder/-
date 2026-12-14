#!/usr/bin/env python3
"""稽核第 1、4 項：2026-12 名單（訊號日 2026-12-11）獨立重算。不 import、不執行 make_list.py／monthly_rebalance.py。

沿用 audit_live_2026-11/audit_list.py 的獨立寫法，另依 make_list.py 檔頭與 state/README.md 的文字規則自寫三個修正（五個開關全開口徑）：
- 除權息參考價修正（規則 a／b）：上市、當天在除權息事件表、漲跌價差＝0（或缺值）→ 漲跌價差＝收盤 − 事件參考價；
  收盤 ÷ 參考價落在 [0.899, 1.101] 以外改用前一成交收盤。上市、不在事件表、漲跌價差＝0、收盤對前一成交收盤有變、前一日無成交、
  漲跌 ≤ 10.5% → 漲跌價差＝收盤 − 前一成交收盤。
  事件來源兩份都跑：(A) 研究中心 TWT49U 封存（和正式名單同來源）；(B) 官方日 K 倉庫自己的 data/universe/exright 事件檔（獨立來源）。
- 減資／面額變更恢復買賣日（規則 c，接在 a／b 之後）：上市、當天有成交、在事件表 → 漲跌價差＝收盤 − 事件參考價。
  來源 (A) raw/twse_reduce 封存；(B) 倉庫 data/universe/reduce＋parvalue 事件檔（獨立來源）。
- 營收期限例外表：2026-11 不在例外表（直接讀 csv 檢查），換股日照一般規則。
- SURGE：tw_revenue.csv（到 2026-09）＋倉庫 data/mops/revenue_hist 2026-10、2026-11 上市彙總表；補充月份只用
  data/meta/revenue_seen/<月>/ 檔名時間（當 UTC 字面比較，同產品擁有者 2026-12-05 決定）早於 2026-12-11T22:00:00Z 已出現的公司。
  D＝營收 − 去年同月；2013 年的 D 不用；SURGE＝(D(m) − 前 24 個月 D 平均) ÷ 前 24 個月 D 樣本標準差（> 0）。
- 名單：股池、L_MA、F1、E0 同 2026-11 稽核。另獨立重算 W10_70 配置（訊號日收盤估）：空倉 100 萬版與策略帳戶版。
讀：官方日 K 倉庫（唯讀；GIT_NO_LAZY_FETCH=1，名單當時的 commit a88e4b52 與 HEAD）。輸出：audit_list_1211.json。
用法：GIT_NO_LAZY_FETCH=1 python3 -I -B audit_list_1211.py"""
import io, json, re, subprocess, math, os
from pathlib import Path
import numpy as np, pandas as pd

os.environ['GIT_NO_LAZY_FETCH'] = '1'
HERE = Path(__file__).resolve().parent
AG = HERE.parent
TSD = '/tmp/claude-0/-home-user--/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/tsd'
LIST_COMMIT = 'a88e4b529b6a73daf41bf63b8e581e43ae3da72f'      # lists/2026-12_strategy.json meta.repos 的 tsd commit
REV = '/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv'
TWT49U = Path('/home/user/-/research/tw_stock_selection/raw/twt49u/twse-exright')
REDUCE = '/home/user/-/research/tw_stock_selection/raw/twse_reduce/twse_reduce_events.csv'
DEADLINE = Path('/home/user/-/research/tw_stock_selection/raw/rev_deadline_exceptions')
LISTS = AG / 's18_live_list' / 'lists'
STATE = Path('/home/user/-/xq_scripts/site/state')
MONTH = pd.Period('2026-12', 'M'); RM = MONTH - 1
CUTOFF = pd.Timestamp('2026-12-11T22:00:00Z')
WIN = 320
INNOV = re.compile(r'-(KY)?創$')
TOL3 = 5e-4


def git(*a, inp=None):
    return subprocess.run(['git', '-c', 'gc.auto=0', '-C', TSD, *a], input=inp, capture_output=True, check=True).stdout


def ls(rev, sub, rec=False):
    out = {}
    args = ['ls-tree'] + (['-r'] if rec else []) + [rev, sub.rstrip('/') + '/']
    for line in git(*args).decode().strip().split('\n'):
        if line:
            meta, path = line.split('\t', 1); out[path.rsplit('/', 1)[1]] = meta.split()[2]
    return out


def cat(shas):
    shas = list(dict.fromkeys(shas))
    if not shas:
        return {}
    data = git('cat-file', '--batch', inp=('\n'.join(shas) + '\n').encode())
    out = {}; i = 0
    while i < len(data):
        nl = data.index(b'\n', i); hdr = data[i:nl].split()
        if hdr[1] == b'missing':
            raise SystemExit(f'blob 不在本機：{hdr[0].decode()}')
        sha, size = hdr[0].decode(), int(hdr[2]); out[sha] = data[nl + 1:nl + 1 + size]; i = nl + 1 + size + 1
    return out


def r3(x):
    return None if x is None or (isinstance(x, float) and not math.isfinite(x)) else round(float(x), 3)


res = {'checks': []}


def chk(item, site, mine, ok, src='', note=''):
    d = None
    try:
        if not isinstance(site, (str, bool, type(None))) and not isinstance(mine, (str, bool, type(None))):
            d = float(mine) - float(site)
    except Exception:
        pass
    res['checks'].append(dict(item=item, site=site, recomputed=mine, diff=d, verdict='一致' if ok else '不一致', source=src, note=note))
    return ok


# ---------------------------------------------------------------- 日 K
dl = ls(LIST_COMMIT, 'data/universe/daily'); dh = ls('HEAD', 'data/universe/daily')
DAYS = sorted(k[:10] for k in dl if k.endswith('.csv'))
DAYS_H = sorted(k[:10] for k in dh if k.endswith('.csv'))
diff_blob = [d for d in DAYS if dh.get(d + '.csv') != dl[d + '.csv']]
res['data'] = dict(list_commit=LIST_COMMIT, head=git('rev-parse', 'HEAD').decode().strip(), list_last_day=DAYS[-1], head_last_day=DAYS_H[-1],
                   daily_blob_changed_since_list=diff_blob)
first10 = next(d for d in DAYS if d >= f'{MONTH}-10')
dex = pd.read_csv(DEADLINE / 'deadline_exceptions.csv', dtype=str)
res['deadline_table'] = dex.to_dict('records')
in_exc = dex[(dex.iloc[:, 0] == str(RM))]
i10 = DAYS.index(first10); SIG = DAYS[i10 + 1]
EXE = DAYS_H[DAYS_H.index(SIG) + 1]
res['signal'] = dict(first_day_on_after_10=first10, sig=SIG, exe=EXE, rev_month_in_deadline_table=len(in_exc) > 0)
iS = DAYS.index(SIG)
use = DAYS[max(0, iS - WIN + 1):iS + 1] + [EXE]
blobs = cat([dl.get(d + '.csv') or dh[d + '.csv'] for d in use])
frames = {}
for d in use:
    sha = dl.get(d + '.csv') or dh[d + '.csv']
    frames[d] = pd.read_csv(io.BytesIO(blobs[sha]), dtype={'stock_id': str, 'market': str, 'name': str})
recs = []
for t, d in enumerate(use):
    df = frames[d]
    df = df[df['stock_id'].str.fullmatch(r'[1-9]\d{3}') & df['market'].isin(['twse', 'tpex'])].drop_duplicates('stock_id', keep='last')
    recs.append(df.assign(t=t)[['t', 'stock_id', 'name', 'market', 'open', 'close', 'amount', 'change']])
L = pd.concat(recs)
for c in ('open', 'close', 'amount', 'change'):
    L[c] = pd.to_numeric(L[c], errors='coerce')
codes = np.array(sorted(L['stock_id'].unique())); ci = {c: j for j, c in enumerate(codes)}
T, N = len(use), len(codes)
ti = L['t'].to_numpy(); ji = L['stock_id'].map(ci).to_numpy()
def mat(col):
    A = np.full((T, N), np.nan); A[ti, ji] = L[col].to_numpy(); return A
O, C, AMT, CHG0 = mat('open'), mat('close'), mat('amount'), mat('change')
MK = np.zeros((T, N), np.int8); MK[ti, ji] = np.where(L['market'].to_numpy() == 'twse', 1, 2)
tS = use.index(SIG); tE = use.index(EXE)
names_sig = L[L['t'] == tS].set_index('stock_id')['name'].astype(str).str.strip().to_dict()
e50 = {}
for d in use[-40:]:
    z = frames[d][frames[d]['stock_id'] == '0050']
    e50[d] = dict(open=float(z['open'].iloc[0]), close=float(z['close'].iloc[0]), change=float(z['change'].iloc[0])) if len(z) else None
frames = None

has = np.isfinite(C) & (C > 0)
didx = {d: i for i, d in enumerate(use)}


# ---------------------------------------------------------------- 事件表（兩個來源）
def ev_twt49u():
    fr = [pd.read_csv(f, dtype={'code': str}) for f in sorted(TWT49U.glob('*/*.csv.gz'))]
    e = pd.concat(fr, ignore_index=True)
    e = e[e['code'].str.fullmatch(r'[1-9]\d{3}')].drop_duplicates(['date', 'code'], keep='last')
    return e[['date', 'code', 'ref_price']], str(e['date'].max())


def ev_repo(kinds, rev='HEAD'):
    out = []; miss = []; last = None
    for k in kinds:
        fl = ls(rev, f'data/universe/{k}')
        want = {f: s for f, s in fl.items() if f.endswith('.csv') and use[0] <= f[:10] <= use[-1]}
        ok = {}
        for f, s in want.items():
            try:
                ok[f] = cat([s])[s]
            except (SystemExit, subprocess.CalledProcessError):
                miss.append(f'{k}/{f}')
        for f, b in ok.items():
            e = pd.read_csv(io.BytesIO(b), dtype={'stock_id': str})
            e = e[e['stock_id'].str.fullmatch(r'[1-9]\d{3}')]
            out.append(pd.DataFrame(dict(date=e['date'].astype(str), code=e['stock_id'], ref_price=pd.to_numeric(e['ref_price'], errors='coerce'))))
            last = max(last or '', f[:10])
    e = pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=['date', 'code', 'ref_price'])
    return e.drop_duplicates(['date', 'code'], keep='last'), miss, last


def ev_reduce_csv():
    e = pd.read_csv(REDUCE, dtype={'code': str}); e['ref_price'] = pd.to_numeric(e['ref_price'], errors='coerce')
    e = e.drop_duplicates(['date', 'code'], keep='last'); e = e[e['ref_price'] > 0]
    return e[['date', 'code', 'ref_price']], str(e['date'].max())


def fix_chg(ev_x, ev_r):
    CHG = CHG0.copy()
    CF = pd.DataFrame(np.where(has, C, np.nan)).ffill().to_numpy()
    prevC = np.vstack([np.full((1, N), np.nan), CF[:-1]])
    zero = np.nan_to_num(CHG) == 0
    with np.errstate(invalid='ignore'):
        moved = has & np.isfinite(prevC) & zero & (np.abs(C - prevC) > 1e-9)
    X = np.full((T, N), np.nan)
    for d, c, r in zip(ev_x['date'], ev_x['code'], ev_x['ref_price']):
        if d in didx and c in ci:
            X[didx[d], ci[c]] = r
    inx = np.isfinite(X) & (MK == 1)
    prev_tr = np.vstack([np.zeros((1, N), bool), has[:-1]])
    a = has & inx & zero
    with np.errstate(invalid='ignore', divide='ignore'):
        q = C / X
    out = a & ~((q >= 0.899) & (q <= 1.101))
    X[out] = prevC[out]
    CHG[a] = C[a] - X[a]
    with np.errstate(invalid='ignore', divide='ignore'):
        b = moved & ~inx & ~prev_tr & (MK == 1) & (np.abs(C / prevC - 1) <= 0.105)
    CHG[b] = C[b] - prevC[b]
    nr = 0; rcells = []
    for d, c, r in zip(ev_r['date'], ev_r['code'], ev_r['ref_price']):
        if d in didx and c in ci:
            t_, j_ = didx[d], ci[c]
            if MK[t_, j_] == 1 and has[t_, j_]:
                CHG[t_, j_] = C[t_, j_] - r; nr += 1; rcells.append((d, c))
    return CHG, dict(n_a=int(a.sum()), n_a_out_of_band=int(out.sum()), n_b=int(b.sum()), n_reduce=nr), rcells, a


def panel(CHG):
    ref = C - CHG; ref[~(ref > 0)] = np.nan
    with np.errstate(invalid='ignore', divide='ignore'):
        R = C / ref - 1
    R[np.abs(R) > 0.5] = np.nan
    CF = pd.DataFrame(C).ffill().to_numpy(); prevC = np.vstack([np.full((1, N), np.nan), CF[:-1]])
    with np.errstate(invalid='ignore', divide='ignore'):
        R = np.where(np.isfinite(R), R, np.where(has, C / prevC - 1, 0.0))
    R = np.where(np.isfinite(R), R, 0.0)
    G = np.cumprod(1 + R, axis=0)
    MA60 = pd.DataFrame(G[:tS + 1]).rolling(60, min_periods=60).mean().to_numpy()[tS]
    RET20 = G[tS] / G[tS - 20] - 1
    REFx = np.where(np.isfinite(ref), ref, prevC)
    return dict(G=G, MA60=MA60, RET20=RET20, above=G[tS] > MA60, dist=G[tS] / MA60 - 1, CF=CF, REF=REFx)


amt = np.where(MK > 0, np.nan_to_num(AMT), np.nan)
V60 = pd.DataFrame(amt[:tS + 1]).rolling(60, min_periods=60).mean().to_numpy()[tS]
not91 = np.array([not c.startswith('91') for c in codes])
innov = np.array([bool(INNOV.search(names_sig.get(c, ''))) for c in codes])
with np.errstate(invalid='ignore'):
    univ = (MK[tS] == 1) & has[tS] & (C[tS] >= 10) & (V60 >= 1e7) & not91 & ~innov

# ---------------------------------------------------------------- 營收與 SURGE
rv = pd.read_csv(REV, dtype={'code': str}, parse_dates=['month'])
base_last = rv['month'].max()
sii_base = set(rv.loc[(rv['month'] == base_last) & (rv['market'] == 'sii'), 'code'])


def seen_before(rev, mon, cut):
    fl = ls(rev, f'data/meta/revenue_seen/{mon}', rec=True)
    bb = cat(list(fl.values()))
    first = {}
    for fn in sorted(fl):
        m = re.match(r'^(\d{4}-\d{2}-\d{2})T(\d{2})(\d{2})(\d{2})', fn)
        if not m:
            continue
        ts = pd.Timestamp(f'{m.group(1)} {m.group(2)}:{m.group(3)}:{m.group(4)}', tz='UTC')
        s = pd.read_csv(io.BytesIO(bb[fl[fn]]), dtype={'stock_id': str})
        if 'market' in s.columns:
            s = s[s['market'] == 'sii']
        for c in s['stock_id']:
            first[c] = min(first.get(c, ts), ts)
    return {c for c, ts in first.items() if ts < cut}, first


supp = {}; cover = {}
for rev_commit, tag in ((LIST_COMMIT, 'list'), ('HEAD', 'head')):
    sp = {}
    rh = ls(rev_commit, 'data/mops/revenue_hist')
    for mon in ('2026-10', '2026-11'):
        sha = rh[f'{mon}_twse.csv']
        o = pd.read_csv(io.BytesIO(cat([sha])[sha]), dtype={'stock_id': str})
        o = o[o['stock_id'].str.fullmatch(r'[1-9]\d{3}')].drop_duplicates('stock_id', keep='last')
        o['rev'] = pd.to_numeric(o['當月營收'], errors='coerce')
        ok, first = seen_before(rev_commit, mon, CUTOFF)
        used = o[o['stock_id'].isin(ok)]
        sp[mon] = used.set_index('stock_id')['rev']
        cover[f'{tag}:{mon}'] = dict(blob=sha, n_rows=int(len(o)), n_used=int(len(used)), excluded=sorted(set(o['stock_id']) - ok),
                                     coverage_vs_2026_09_sii=round(len(set(used['stock_id']) & sii_base) / len(sii_base), 4),
                                     n_2026_09_sii=len(sii_base))
    supp[tag] = sp
# 2026-11 對上一個月（2026-10 彙總表、截止版）的涵蓋率，以及股池的涵蓋率
p10 = set(supp['list']['2026-10'].index); p11 = set(supp['list']['2026-11'].index)
cover['2026-11_vs_2026-10_used'] = dict(n_10=len(p10), n_11_in_10=len(p10 & p11), coverage=round(len(p10 & p11) / len(p10), 4),
                                        missing_in_11=sorted(p10 - p11))
univ_codes = set(codes[univ])
cover['2026-11_universe'] = dict(n_univ=len(univ_codes), n_with_2026_11=len(univ_codes & p11), coverage=round(len(univ_codes & p11) / len(univ_codes), 4),
                                 missing=sorted(univ_codes - p11))
res['revenue'] = cover
v_same = {}
for mon in ('2026-10', '2026-11'):
    a, b = supp['list'][mon], supp['head'][mon]
    both = a.index.intersection(b.index)
    v_same[mon] = dict(n_list=len(a), n_head=len(b), n_value_diff=int((np.abs(a.loc[both] - b.loc[both]) > 0.5).sum()),
                       only_head=sorted(set(b.index) - set(a.index)))
res['revenue']['list_commit_vs_head'] = v_same


def surge(sp):
    r = rv.copy()
    add = [pd.DataFrame(dict(month=pd.Timestamp(m + '-01'), market='sii', code=s.index, revenue_k_twd=s.to_numpy())) for m, s in sp.items()]
    r = pd.concat([r] + add, ignore_index=True)
    r['pri'] = (r['market'] != 'sii').astype(int)
    r = r.sort_values(['month', 'code', 'pri']).drop_duplicates(['month', 'code'], keep='first')
    Rv = r.pivot(index='month', columns='code', values='revenue_k_twd').sort_index()
    Rv.index = pd.PeriodIndex(Rv.index, freq='M')
    Rv = Rv.reindex(pd.period_range(Rv.index.min(), Rv.index.max(), freq='M'))
    Rv = Rv.where(Rv > 0)
    D = (Rv - Rv.shift(12))
    D.loc[D.index.year == 2013] = np.nan
    W = D.loc[RM - 24:RM - 1].to_numpy(float); x = D.loc[RM].to_numpy(float)
    assert W.shape[0] == 24
    full = np.isfinite(W).all(axis=0)
    mu = W.mean(axis=0); sd = W.std(axis=0, ddof=1)
    z = np.where(full & (sd > 0) & np.isfinite(x), (x - mu) / np.where(sd > 0, sd, 1), np.nan)
    return pd.Series(z, index=D.columns)


def build(SU, P):
    s = np.array([SU.get(c, np.nan) for c in codes], float)
    fin = univ & np.isfinite(s)
    ma = fin & P['above']
    order = sorted(np.flatnonzero(ma), key=lambda j: (-s[j], codes[j]))
    rank = {codes[j]: i + 1 for i, j in enumerate(order)}
    return dict(s=s, n_univ=int(univ.sum()), n_univ_surge=int(fin.sum()), n_ma=int(ma.sum()), rank=rank, order=order,
                top20=[codes[j] for j in order[:20]], f1=[codes[j] for j in order[:10] if P['RET20'][j] > 0.10])


evA, twt_last = ev_twt49u(); evR_A, red_last = ev_reduce_csv()
evB, missB, lastB = ev_repo(['exright'])
evRB, missRB, lastRB = ev_repo(['reduce', 'parvalue'])
CHG_A, infoA, rcA, cellsA = fix_chg(evA, evR_A)
CHG_B, infoB, rcB, cellsB = fix_chg(evB, evRB)
res['exright'] = dict(twt49u_last=twt_last, reduce_csv_last=red_last, repo_exright_last=lastB, repo_reduce_last=lastRB,
                      repo_missing_blobs=missB + missRB, window=f'{use[0]}～{SIG}', info_A_twt49u=infoA, info_B_repo=infoB,
                      reduce_cells_A=[f'{d} {c}' for d, c in rcA], reduce_cells_B=[f'{d} {c}' for d, c in rcB])
P = panel(CHG_A); PB = panel(CHG_B); P0 = panel(CHG0)
SU = surge(supp['list']); SU_head = surge(supp['head'])
B = build(SU, P); BB = build(SU, PB); B0 = build(SU, P0); BH = build(SU_head, P)
# 不截止版（2026-11 全部公司）
sp_all = {}
for mon in ('2026-10', '2026-11'):
    sha = ls(LIST_COMMIT, 'data/mops/revenue_hist')[f'{mon}_twse.csv']
    o = pd.read_csv(io.BytesIO(cat([sha])[sha]), dtype={'stock_id': str}); o = o[o['stock_id'].str.fullmatch(r'[1-9]\d{3}')].drop_duplicates('stock_id', keep='last')
    sp_all[mon] = pd.to_numeric(o.set_index('stock_id')['當月營收'], errors='coerce')
BA = build(surge(sp_all), P)
res['list'] = dict(n_univ=B['n_univ'], n_univ_surge=B['n_univ_surge'], n_ma=B['n_ma'], top20=B['top20'], f1=B['f1'],
                   repo_events_same_top20=BB['top20'] == B['top20'], repo_events_same_f1=BB['f1'] == B['f1'],
                   repo_events_max_dist_diff_top20=float(max(abs(PB['dist'][ci[c]] - P['dist'][ci[c]]) for c in B['top20'])),
                   no_fix_top20=B0['top20'], no_fix_f1=B0['f1'], no_fix_same=(B0['top20'] == B['top20'], B0['f1'] == B['f1']),
                   head_revenue_same=(BH['top20'] == B['top20'], BH['f1'] == B['f1']),
                   no_cutoff_same=(BA['top20'] == B['top20'], BA['f1'] == B['f1']))

# ---------------------------------------------------------------- 對名單檔
def rows_check(fn, LJ):
    chk(f'{fn} 訊號日', LJ['sig_date'], SIG, LJ['sig_date'] == SIG, fn)
    chk(f'{fn} 營收月份', LJ['rev_month'], str(RM), LJ['rev_month'] == str(RM), fn)
    for k in ('n_univ', 'n_univ_surge', 'n_ma'):
        chk(f'{fn} {k}', LJ[k], B[k], LJ[k] == B[k], fn)
    chk(f'{fn} 前 20 名代號與順序', ','.join(x['code'] for x in LJ['top20']), ','.join(B['top20']), [x['code'] for x in LJ['top20']] == B['top20'], fn)
    f1s = [x['code'] for x in LJ['f1']]
    chk(f'{fn} F1', ','.join(f1s), ','.join(B['f1']), f1s == B['f1'], fn)
    md = dict(surge=0.0, ret20=0.0, dist_ma60=0.0, v60_rel=0.0, close=0.0)
    for x in LJ['top20']:
        j = ci[x['code']]
        md['surge'] = max(md['surge'], abs(B['s'][j] - x['surge'])); md['ret20'] = max(md['ret20'], abs(P['RET20'][j] - x['ret20']))
        md['dist_ma60'] = max(md['dist_ma60'], abs(P['dist'][j] - x['dist_ma60'])); md['v60_rel'] = max(md['v60_rel'], abs(V60[j] / x['v60'] - 1))
        md['close'] = max(md['close'], abs(C[tS, j] - x['close']))
    for k, v in md.items():
        chk(f'{fn} 前 20 名 {k} 最大差', 0.0, float(v), v < (1e-6 if k == 'v60_rel' else TOL3), fn)
    chk(f'{fn} 狀態', LJ['status'], '有訊號' if B['n_univ_surge'] >= 50 else '無訊號', LJ['status'] == '有訊號' and B['n_univ_surge'] >= 50, fn)


LS = json.load(open(LISTS / '2026-12_strategy.json', encoding='utf-8'))
LN = json.load(open(LISTS / '2026-12.json', encoding='utf-8'))
rows_check('2026-12_strategy.json', LS)
rows_check('2026-12.json', LN)
res['top20_rows'] = [dict(rank=i + 1, code=c, name=names_sig.get(c), surge=r3(B['s'][ci[c]]), ret20_pct=round(P['RET20'][ci[c]] * 100, 2),
                          dist_pct=round(P['dist'][ci[c]] * 100, 2), v60_wan=round(V60[ci[c]] / 1e4), close=float(C[tS, ci[c]])) for i, c in enumerate(B['top20'])]
# csv 檔也逐列比（四捨五入位數）
for fn in ('2026-12_strategy.csv', '2026-12.csv'):
    df = pd.read_csv(LISTS / fn, dtype={'代號': str}, encoding='utf-8-sig')
    t20 = df[df['區塊'] == 'L_MA前20']
    ok = list(t20['代號']) == B['top20']
    for _, r in t20.iterrows():
        j = ci[r['代號']]
        ok &= abs(float(r['SURGE']) - round(B['s'][j], 3)) < 1e-9 and abs(float(r['RET20pct']) - round(P['RET20'][j] * 100, 1)) < 1e-9
        ok &= abs(float(r['距季線pct']) - round(P['dist'][j] * 100, 1)) < 1e-9 and abs(float(r['收盤']) - C[tS, j]) < 1e-9
        ok &= int(r['均成交值60日_萬']) == int(round(V60[j] / 1e4))
    chk(f'{fn} 前 20 名各欄（依檔案位數）', None, '逐列相同' if ok else '有不同', bool(ok), fn)

# E0：2026-11 持股
H11 = pd.read_csv(STATE / 'holdings_after_2026-11.csv', dtype={'代號': str}).set_index('代號')['股數'].astype(float).to_dict()
e0 = []
for c in [k for k in H11 if k != '0050']:
    j = ci.get(c); rk = B['rank'].get(c)
    if j is None or not univ[j]:
        why = '不在股池'
    elif not np.isfinite(B['s'][j]):
        why = '沒有 SURGE'
    elif not P['above'][j]:
        why = '跌破季線'
    elif rk is None or rk > 20:
        why = f'掉出前 20 名（第 {rk} 名）'
    else:
        why = f'續抱（第 {rk} 名）'
    mine = '續抱' if why.startswith('續抱') else '賣出'
    site = next((x for x in LS['plan']['sells'] + LS['plan']['keeps'] if x['code'] == c), None)
    e0.append(dict(code=c, mine=mine, why=why, rank=rk, surge=r3(B['s'][j]), dist_pct=round(P['dist'][j] * 100, 2), close=float(C[tS, j]),
                   site_action=site and site['action'], site_reason=site and site['reason'], site_surge=site and r3(site['surge'])))
    chk(f'E0 {c} 動作', site and site['action'], mine, site is not None and site['action'] == mine, '2026-12_strategy.json plan', why)
res['e0'] = e0

# ---------------------------------------------------------------- W10_70 配置（訊號日收盤估）
FEE, TAXS, TAXE, SLIP, MINF = 0.001425 * 0.28, 0.003, 0.001, 0.003, 20.0


def tk(p):
    return 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1.0 if p < 1000 else 5.0


def etk(p):
    return 0.01 if p < 50 else 0.05


def alloc_w1070(px, p50, hold, cash, base, buys):
    """px：代號→成交價（估價用收盤、結算用開盤）；hold：個股持股；cash；base：底倉股數或 None（新開始）；buys：F1 代號（依序）。"""
    e50sh = hold.get('0050', 0.0)
    sells = {c: s for c, s in hold.items() if c != '0050'}            # 本月持股全部賣出（E0 已確認）
    proceeds = {}
    for c, s in sells.items():
        p = px[c]; g = s * p * (1 - (0.5 * tk(p) / p + SLIP))
        proceeds[c] = g - max(MINF, g * FEE) - g * TAXS
    cash1 = cash + sum(proceeds.values())
    eq = cash1 + e50sh * p50
    if base is None:
        base = 0.3 * eq / p50
    sat = eq - base * p50; frac = sat / eq
    if abs(frac - 0.7) > 0.1 + 1e-12:
        base = 0.3 * eq / p50; sat = eq - base * p50
    unit = sat / 10
    e50liq = max(e50sh * p50 * (1 - 0.5 * etk(p50) / p50) * (1 - FEE - TAXE) - (MINF if e50sh > 0 else 0), 0.0)
    av = cash1; bought = {}
    for c in buys:
        o = px[c]; pp = o * (1 + 0.5 * tk(o) / o + SLIP)
        lim = max(av, 0) + e50liq
        sh = int(min(unit, lim) / (pp * (1 + FEE)))
        fee = max(MINF, sh * pp * FEE) if sh else 0
        while sh > 0 and sh * pp + fee > lim + 1e-6:
            sh -= 1; fee = max(MINF, sh * pp * FEE) if sh else 0
        if sh <= 0 or sh * o < 0.5 * unit:
            bought[c] = dict(shares=0); continue
        cost = sh * pp + fee
        if av < cost:
            e50liq -= cost - max(av, 0)
        av -= cost
        bought[c] = dict(shares=sh, cost=cost, value=sh * o)
    if av < -1e-6:
        q = p50 * (1 - 0.5 * etk(p50) / p50) * (1 - FEE - TAXE)
        n = math.ceil(-av / q); e50new = e50sh - n; left = av + n * q; add = -n
    elif av >= 20000:
        add = int((av - max(MINF, av * FEE)) / (p50 * (1 + 0.5 * etk(p50) / p50) * (1 + FEE)))
        e50new = e50sh + add; left = av - add * p50 * (1 + 0.5 * etk(p50) / p50) - max(MINF, add * p50 * FEE)
    else:
        add = 0; e50new = e50sh; left = av
    return dict(proceeds=proceeds, eq=eq, base=base, sat_frac=frac, unit=unit, buys=bought, cash_before_e50=av, e50_add=add,
                e50_after=e50new, cash_left=left, total_in=cash + sum(s * px[c] for c, s in sells.items()) + e50sh * p50)


pxS = {c: float(C[tS, ci[c]]) for c in set(B['f1']) | set(H11) - {'0050'}}
p50S = e50[SIG]['close']
estS = alloc_w1070(pxS, p50S, H11, 12126.0, 1995.0, B['f1'])
estN = alloc_w1070(pxS, p50S, {}, 1000000.0, None, B['f1'])
res['plan_est_strategy'] = estS; res['plan_est_new1m'] = estN
pl = LS['plan']
chk('策略版 每檔目標（訊號日收盤估）', round(pl['unit']), round(estS['unit']), abs(pl['unit'] - estS['unit']) < 1, '2026-12_strategy.json plan.unit')
chk('策略版 6614 建議股數', pl['buys'][0]['shares'], estS['buys']['6614']['shares'], pl['buys'][0]['shares'] == estS['buys']['6614']['shares'], '2026-12_strategy.json')
chk('策略版 0050 換股後股數', pl['e50']['shares_after'], estS['e50_after'], pl['e50']['shares_after'] == estS['e50_after'], '2026-12_strategy.json')
chk('策略版 衛星占比 %', round(pl['band']['satellite_frac'] * 100, 2), round(estS['sat_frac'] * 100, 2), abs(pl['band']['satellite_frac'] - estS['sat_frac']) < 1e-6, '2026-12_strategy.json')
pn = LN['plan']
chk('空倉 100 萬版 6614 股數', pn['buys'][0]['shares'], estN['buys']['6614']['shares'], pn['buys'][0]['shares'] == estN['buys']['6614']['shares'], '2026-12.json')
chk('空倉 100 萬版 底倉股數', round(pn['band']['base_shares_new']), round(estN['base']), abs(pn['band']['base_shares_new'] - estN['base']) < 1e-6, '2026-12.json')
chk('空倉 100 萬版 0050 股數', pn['e50']['shares_after'], estN['e50_after'], pn['e50']['shares_after'] == estN['e50_after'], '2026-12.json')

for fn, est in (('2026-12_strategy.csv', estS), ('2026-12.csv', estN)):
    df = pd.read_csv(LISTS / fn, dtype={'代號': str}, encoding='utf-8-sig')
    b = df[df['區塊'] == 'F1_買進名單'].iloc[0]; e = df[df['區塊'] == '0050'].iloc[0]
    chk(f'{fn} 買進列（代號／目標／股數）', f"{b['代號']}／{int(b['目標金額'])}／{int(b['建議股數'])}", f"6614／{round(est['unit'])}／{est['buys']['6614']['shares']}",
        b['代號'] == '6614' and int(b['目標金額']) == round(est['unit']) and int(b['建議股數']) == est['buys']['6614']['shares'], fn)
    chk(f'{fn} 0050 列（換股後股數）', int(e['建議股數']), int(est['e50_after']), int(e['建議股數']) == int(est['e50_after']), fn, str(e['說明']))
    if fn == '2026-12_strategy.csv':
        s = df[df['區塊'] == '持股_賣出']
        chk(f'{fn} 賣出列（代號:股數）', ','.join(f"{c}:{int(x)}" for c, x in zip(s['代號'], s['建議股數'])), ','.join(f'{c}:{int(H11[c])}' for c in ['3311', '4938', '2480', '1802']),
            list(s['代號']) == ['3311', '4938', '2480', '1802'] and all(int(x) == int(H11[c]) for c, x in zip(s['代號'], s['建議股數'])), fn)

# ---------------------------------------------------------------- 第 4 項：除權息涵蓋
focus = sorted(set(B['top20']) | set(H11) - {'0050'} | {'6614'})
ex_cells = []
for c in focus:
    j = ci[c]
    for t in range(tS - 79, tE + 1):
        if cellsA[t, j] or (use[t], c) in set(rcA):
            ex_cells.append(dict(code=c, date=use[t], chg_raw=float(CHG0[t, j]), chg_fixed=float(CHG_A[t, j]), close=float(C[t, j])))
res['exright']['focus_cells_last80'] = ex_cells
# 可疑格：漲跌價差＝0、收盤有變、修正後仍是 0
CFh = pd.DataFrame(np.where(has, C, np.nan)).ffill().to_numpy(); prevh = np.vstack([np.full((1, N), np.nan), CFh[:-1]])
susp = []
for c in focus:
    j = ci[c]
    for t in range(tS - 59, tE + 1):
        if has[t, j] and np.isfinite(prevh[t, j]) and np.nan_to_num(CHG_A[t, j]) == 0 and abs(C[t, j] - prevh[t, j]) > 1e-9:
            susp.append(dict(code=c, date=use[t], prev=float(prevh[t, j]), close=float(C[t, j])))
res['exright']['unverified_focus'] = susp
chk('前 20 名／F1／持股 近 60 日未驗證的漲跌價差＝0 格', 0, len(susp), not susp, '自算')
# 名單股與 0050 在持有期間（11/12～12/14）與執行日的事件（兩個來源）
period = [d for d in use if '2026-11-12' <= d <= EXE]
hit = []
for src, ev in (('TWT49U', evA), ('倉庫 exright', evB), ('reduce 封存', evR_A), ('倉庫 reduce/parvalue', evRB)):
    z = ev[ev['code'].isin(['3311', '4938', '2480', '1802', '6614']) & ev['date'].isin(period)]
    hit += [dict(src=src, date=d, code=c) for d, c in zip(z['date'], z['code'])]
res['exright']['holding_events_1112_1214'] = hit
# 0050：TWT49U 與倉庫 exright／etfsplit（0050 不是四碼普通股，另讀）
e50ev = []
for f in sorted(TWT49U.glob('2026/*.csv.gz')):
    z = pd.read_csv(f, dtype={'code': str}); z = z[(z['code'] == '0050') & (z['date'] >= '2026-11-12')]
    e50ev += [dict(src='TWT49U', **r) for r in z.to_dict('records')]
for k in ('exright', 'etfsplit'):
    fl = ls('HEAD', f'data/universe/{k}')
    for f, s in fl.items():
        if f.endswith('.csv') and '2026-11-12' <= f[:10] <= EXE:
            z = pd.read_csv(io.BytesIO(cat([s])[s]), dtype={'stock_id': str})
            z = z[z['stock_id'] == '0050']
            e50ev += [dict(src=f'倉庫 {k}', date=f[:10], ref_price=float(v)) for v in z['ref_price']]
res['exright']['e50_events_1112_1214'] = e50ev
chk('持股（3311、4938、2480、1802）、6614、0050 在 11/12～12/14 的除權息／減資事件', 0, len(hit) + len(e50ev), not hit and not e50ev,
    'TWT49U＋倉庫 exright／etfsplit／reduce／parvalue')
# 0050 日 K 漲跌價差＝收盤 − 前收（沒有隱藏的除息）
ex50 = []
ds = [d for d in use if d >= '2026-11-12']
for a, b in zip(ds[:-1], ds[1:]):
    if e50[a] and e50[b] and abs(e50[b]['close'] - e50[b]['change'] - e50[a]['close']) > 1e-6:
        ex50.append(dict(date=b, prev_close=e50[a]['close'], ref=e50[b]['close'] - e50[b]['change']))
res['exright']['e50_ref_ne_prev_close'] = ex50
res['e50_prices'] = {d: e50[d] for d in ds}
chk('0050 11/12～12/14 每日參考價＝前一日收盤', 0, len(ex50), not ex50, '官方日 K')
chk('2026-11 營收期限例外', '不在例外表', '在例外表' if len(in_exc) else '不在例外表', len(in_exc) == 0, 'raw/rev_deadline_exceptions')
m = LS['meta']['rev']['supplement']
chk('2026-11 營收涵蓋率（名單定義：∩ 2026-09 上市營收公司）', m['2026-11']['coverage'], cover['list:2026-11']['coverage_vs_2026_09_sii'],
    abs(m['2026-11']['coverage'] - cover['list:2026-11']['coverage_vs_2026_09_sii']) < 0.003 and cover['list:2026-11']['coverage_vs_2026_09_sii'] >= 0.95, 'meta.rev')
chk('2026-10 營收涵蓋率', m['2026-10']['coverage'], cover['list:2026-10']['coverage_vs_2026_09_sii'],
    abs(m['2026-10']['coverage'] - cover['list:2026-10']['coverage_vs_2026_09_sii']) < 0.003, 'meta.rev')
chk('2026-11 營收使用筆數（截止版）', m['2026-11']['n_used'], cover['list:2026-11']['n_used'], m['2026-11']['n_used'] == cover['list:2026-11']['n_used'], 'meta.rev')
chk('除權息修正格數（TWT49U）', LS['meta']['exright']['n_twt49u'], infoA['n_a'], LS['meta']['exright']['n_twt49u'] == infoA['n_a'], 'meta.exright')
chk('前一日無成交修正格數', LS['meta']['exright']['n_prev_untraded'], infoA['n_b'], LS['meta']['exright']['n_prev_untraded'] == infoA['n_b'], 'meta.exright')
chk('現增改用前收格數', LS['meta']['exright']['n_rights_issue_fallback'], infoA['n_a_out_of_band'], LS['meta']['exright']['n_rights_issue_fallback'] == infoA['n_a_out_of_band'], 'meta.exright')
chk('減資修正格數', LS['meta']['reduce']['n_reduce_parvalue'], infoA['n_reduce'], LS['meta']['reduce']['n_reduce_parvalue'] == infoA['n_reduce'], 'meta.reduce')

# 2886：revenue_seen 在截止前（12-11T160224）已出現，但名單當時的彙總表 blob 沒有這列；用 HEAD 彙總表時的名次
res['list']['head_only_codes'] = {c: dict(surge_head=r3(BH['s'][ci[c]]) if c in ci else None, rank_head=BH['rank'].get(c),
                                          in_univ=bool(univ[ci[c]]) if c in ci else None, above=bool(P['above'][ci[c]]) if c in ci else None)
                                  for c in res['revenue']['list_commit_vs_head']['2026-11']['only_head']}
json.dump(res, open(HERE / 'audit_list_1211.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1,
          default=lambda o: o.item() if hasattr(o, 'item') else (sorted(o) if isinstance(o, set) else str(o)))
bad = [c for c in res['checks'] if c['verdict'] != '一致']
print('檢查', len(res['checks']), '不一致', len(bad))
for c in bad:
    print(' ✗', c['item'], '| 名單', c['site'], '| 重算', c['recomputed'], '|', c['note'])
print(json.dumps(res['list'], ensure_ascii=False, default=str)[:1500])
