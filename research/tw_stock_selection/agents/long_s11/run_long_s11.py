#!/usr/bin/env python3
"""LONG-S11：S11 季報驚喜 SUE⊥ 單獨衛星 Q 與「SURGE 半＋季報半」C，原格原判定搬到 2008～2026 長期帳戶（long_base_v3 口徑），用最長可得資料重跑。
規格見 PREREG.txt（sha256 在 PREREG.sha256）。一律 python3 -I -B；不連網、不改任何既有檔。
正式：python3 -I -B run_long_s11.py        （results.json 已存在就拒跑；啟動時核對 PREREG.txt 與本檔 sha256）
乾跑：DRY=1 python3 -I -B run_long_s11.py  （真資料只做訊號結構檢查；引擎、0050、事件層報酬全部換成合成亂數；不算任何真實報酬）
"""
import sys, os, ast, json, time, hashlib, gc, glob, resource
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
ROOT = AG.parent
RAW = ROOT / 'raw' / 'tsd_extra'
DRY = os.environ.get('DRY') == '1'
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/long_s11')
OUT = (SCR / 'dry') if DRY else HERE
OUT.mkdir(parents=True, exist_ok=True)
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
if not DRY:
    assert not (HERE / 'results.json').exists(), 'results.json 已存在：正式跑只跑一次'
assert sha(HERE / 'PREREG.txt') == (HERE / 'PREREG.sha256').read_text().split()[0], 'PREREG.txt 與 PREREG.sha256 不符'
if (HERE / 'CODE.sha256').exists():
    for line in (HERE / 'CODE.sha256').read_text().strip().split('\n'):
        h, f = line.split(); assert sha(HERE / f) == h, f'{f} 與 CODE.sha256 不符'
else:
    assert DRY, '正式跑前要先寫 CODE.sha256'

LOG = open(OUT / ('run_log_dry.txt' if DRY else 'run_log.txt'), 'w', encoding='utf-8')
T0 = time.time()
rss_mb = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)


def log(*a):
    s = ' '.join(str(x) for x in a)
    line = f'[{time.time() - T0:7.1f}s {rss_mb()}MB] {s}'
    print(line, flush=True); LOG.write(line + '\n'); LOG.flush()


def stop(msg):
    log('STOP 驗收失敗：', msg)
    (SCR / ('formal_stopped_log.txt' if not DRY else 'dry_stopped_log.txt')).write_text(msg, encoding='utf-8')
    LOG.close(); sys.exit(3)


def need(cond, msg):
    if not cond:
        stop(msg)


log('LONG-S11 start', 'DRY' if DRY else 'FORMAL', time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                            # noqa: E402
import longlib as LB                                            # noqa: E402
K = T.K
S71 = K.S71
P, U = T.panel()
RT = T.surge_rt('B2')
IDX = P.IDX
iv = IDX.values
log('panel', P.T, 'rows x', len(P.COLS), 'cols; t0', P.t0, str(IDX[P.t0].date()), '->', str(IDX[-1].date()))
N_TRIALS = 4404
SHIFTS, CAPS = K.SHIFTS, K.CAPS
COST = {'strict': T.COSTS['strict'], 'x125': dict(cmult=1.25, xslip=0.003, oddx=0.0), 'x2': T.COSTS['strict_x2']}
ACC = {}

# ================================================================ 原 S11 函式（逐字複製自 s11_pead_second_signal/s11lib.py；啟動時 ast 比對）
PEAD = AG / 'o_pead_margin_surprise_low_attention' / 'data'
FIN_IND = {'bd', 'basi', 'ins', 'fh', 'mim'}               # MOPS 金融保險業財報格式（同 o_pead pcore.FIN_IND）
SUE_WIN, SUE_MIN = 8, 6                                    # 同 o_pead PREDEF：前 8 季（至少 6 季）季差標準差，ddof=1


def deadline(y, q):
    """證券交易法第 36 條（2013 年 IFRS 起）一般公司：Q1 5/15、Q2 8/14、Q3 11/14、年報（Q4）次年 3/31。"""
    return {1: pd.Timestamp(y, 5, 15), 2: pd.Timestamp(y, 8, 14), 3: pd.Timestamp(y, 11, 14), 4: pd.Timestamp(y + 1, 3, 31)}[q]


def fin_tables():
    """回傳 dict：SUE、RSUE（index＝code，columns＝季序號 kq＝4y＋q−1）、ind（code→財報格式產業）、A（(code, kq)→市場可得日）、A_method。
    SUE＝(EPS_q − EPS_{q−4}) ÷ std(前 8 季的 EPS 季差，至少 6 季，ddof=1)；RSUE 同法用單季營收（同 o_pead s1_events.sue_of）。"""
    f = pd.read_parquet(PEAD / 'fin_long.parquet', columns=['code', 'y', 'q', 'industry', 'eps_s', 'rev_s'])
    f = f[f['code'].str.fullmatch(r'[1-9]\d{3}') & ~f['code'].str.startswith('91')].copy()
    assert not f.duplicated(['code', 'y', 'q']).any()
    f['kq'] = f['y'] * 4 + f['q'] - 1
    ind = f.sort_values('kq').groupby('code')['industry'].last()

    def sue_of(col):
        W = f.pivot(index='code', columns='kq', values=col)
        ks = np.arange(W.columns.min(), W.columns.max() + 1); W = W.reindex(columns=ks)
        D = W - W.shift(4, axis=1)
        sd = D.T.shift(1).rolling(SUE_WIN, min_periods=SUE_MIN).std(ddof=1).T
        return (D / sd.where(sd > 0)).replace([np.inf, -np.inf], np.nan)

    SUE = sue_of('eps_s'); RSUE = sue_of('rev_s').reindex(index=SUE.index, columns=SUE.columns)
    a = pd.read_parquet(PEAD / 'avail_dates.parquet', columns=['code', 'y', 'q', 'A', 'A_method', 'mkt'])
    a['kq'] = a['y'] * 4 + a['q'] - 1
    A = {(c, k): d for c, k, d in zip(a['code'], a['kq'], a['A'])}
    AM = {(c, k): m for c, k, m in zip(a['code'], a['kq'], a['A_method'])}
    return dict(SUE=SUE, RSUE=RSUE, ind=ind, A=A, A_method=AM, fin=f)


def quarter_rows(P, kq_list):
    """季序號 → 訊號列（未位移）：k＝第一個 ≥ 法定期限的交易日（期限遇假日順延），訊號列＝k＋1（同 SURGE A10 的 rev_avail_days 寫法）。"""
    out = {}
    for kq in kq_list:
        y, q = kq // 4, kq % 4 + 1
        d = deadline(y, q)
        k = int(np.searchsorted(P.IDX.values, np.datetime64(d), side='left'))
        if k + 1 < P.T:
            out[kq] = k + 1
    return out


def q_scores(P, FT, univ, kq, k, kind):
    """季序號 kq、訊號列 k（含位移）：可選股票與分數。
    可選＝univ[k]（只上市、流動性、非創新板）且非金融保險財報格式、SUE 有值、A ≤ 訊號日（A 缺→視為法定期限）；kind='perp' 另要 RSUE 有值。
    kind='perp'：SUE⊥＝pct(SUE) −（a＋b·pct(RSUE)），pct 與 OLS 都在同一季可選股票內算（訊號日時這些財報已全部公布，所以是 PIT）。
    kind='raw'：分數＝pct(SUE)。回傳 (可選欄位 index 陣列, 分數向量 N 長 NaN 補)。"""
    SUE, RSUE = FT['SUE'], FT['RSUE']
    if kq not in SUE.columns:
        return np.array([], int), np.full(P.N, np.nan), {}
    s = SUE[kq].reindex(P.COLS).to_numpy(float)
    r = RSUE[kq].reindex(P.COLS).to_numpy(float)
    ind = FT['ind'].reindex(P.COLS).to_numpy(object)
    nonfin = np.array([not (isinstance(x, str) and x in FIN_IND) for x in ind])
    y, q = kq // 4, kq % 4 + 1
    dl = deadline(y, q); dk = P.IDX[k]
    Aok = np.array([(FT['A'].get((c, kq), dl) if pd.notna(FT['A'].get((c, kq), dl)) else dl) <= dk for c in P.COLS])
    ok = univ[k] & nonfin & np.isfinite(s) & Aok
    if kind == 'perp':
        ok &= np.isfinite(r)
    w = np.flatnonzero(ok)
    sc = np.full(P.N, np.nan)
    diag = dict(n_univ=int(univ[k].sum()), n_nonfin=int((univ[k] & nonfin).sum()), n_sue=int((univ[k] & nonfin & np.isfinite(s)).sum()),
                n_late_excluded=int((univ[k] & nonfin & np.isfinite(s) & ~Aok).sum()), n_elig=int(len(w)))
    if len(w) < 50:
        return w, sc, diag
    ps = pd.Series(s[w]).rank(pct=True).to_numpy()
    if kind == 'perp':
        pr = pd.Series(r[w]).rank(pct=True).to_numpy()
        Xm = np.column_stack([np.ones(len(w)), pr])
        b = np.linalg.lstsq(Xm, ps, rcond=None)[0]
        sc[w] = ps - Xm @ b
        diag['ols_a'], diag['ols_b'] = float(b[0]), float(b[1])
        diag['corr_pct_sue_rsue'] = float(np.corrcoef(ps, pr)[0, 1])
    else:
        sc[w] = ps
    return w, sc, diag


def make_signal_q(P, univ, FT, shift=0, kind='perp', filt=None, nsel=10, mom_lo=0.10, keep_info=True):
    """季換股訊號（格式同 s4lib.make_signal，給 s10lib.simulate_s10 用）。
    每季訊號列 k＝quarter_rows（＋shift，用位移後那天的股池、價格、可得日重算）。
    filt=None（Q）：可選股票依分數由大到小（stable）取前 nsel 名＝買進名單＝續抱名單。
    filt='F1'（QF）：只看還原收盤 > 60 日均線的可選股票，依分數取前 10 名＝續抱名單；其中 RET20 > mom_lo 的＝買進名單（不遞補）。
    出場：下一個季訊號列不在續抱名單就標記，次日開盤賣（X 只在季訊號列有值；季中不出場）。
    有訊號的季：未位移訊號列可選股票 ≥ 50 檔。"""
    SUE = FT['SUE']
    kqs = [kq for kq in SUE.columns if kq >= 2015 * 4]
    rows = quarter_rows(P, kqs)
    sig = np.zeros((P.T, P.N), bool); X = np.zeros((P.T, P.N), bool); rank = np.full((P.T, P.N), np.nan)
    info = []
    for kq, k0 in sorted(rows.items()):
        if k0 < 61:
            continue
        w0, _, _ = q_scores(P, FT, univ, kq, k0, kind)
        if len(w0) < 50:
            continue
        k = k0 + shift
        if k >= P.T:
            continue
        w, sc, diag = q_scores(P, FT, univ, kq, k, kind)
        if len(w) < 50:
            continue
        if filt is None:
            cand = w
        elif filt == 'F1':
            cand = w[P.F_MA60[k, w]]
        else:
            raise ValueError(filt)
        o = cand[np.argsort(-sc[cand], kind='stable')]
        pool = o[:nsel]
        tgt = pool if filt is None else pool[P.RET20[k, pool] > mom_lo]
        sig[k, tgt] = True; rank[k, tgt] = sc[tgt]
        X[k, :] = True; X[k, pool] = False
        d = dict(kq=int(kq), fq=f'{kq // 4}Q{kq % 4 + 1}', k=int(k), sig_date=str(P.IDX[k].date()), n_tgt=int(len(tgt)), **diag)
        if keep_info:
            d['targets'] = [str(P.COLS[j]) for j in tgt]; d['keep'] = [str(P.COLS[j]) for j in pool]
        info.append(d)
    sigrows = np.zeros(P.T, bool); sigrows[[x['k'] for x in info]] = True
    return dict(sig=sig, rank=rank, X=X, SD=None, max_hold=None, info=info, sigrows=sigrows, RQ={})


def block_from(lg, n):
    """基準跑已平倉交易中損益金額最大的 n 筆 → {j: [(進場列號, 出場列號)]}（整段持有期禁買）。"""
    x = lg[lg['why'] != 'open_end'].sort_values('pnl', ascending=False).head(n)
    out = {}
    for r in x.itertuples():
        out.setdefault(int(r.j), []).append((int(r.ent_t), int(r.exit_t)))
    return out, x


# ================================================================ 本題唯一改寫：起始季改成參數（其餘逐行同 make_signal_q）
def make_signal_q_long(P, univ, FT, shift=0, kind='perp', filt=None, nsel=10, mom_lo=0.10, keep_info=True, kq_start=2015 * 4):
    SUE = FT['SUE']
    kqs = [kq for kq in SUE.columns if kq >= kq_start]
    rows = quarter_rows(P, kqs)
    sig = np.zeros((P.T, P.N), bool); X = np.zeros((P.T, P.N), bool); rank = np.full((P.T, P.N), np.nan)
    info = []
    for kq, k0 in sorted(rows.items()):
        if k0 < 61:
            continue
        w0, _, _ = q_scores(P, FT, univ, kq, k0, kind)
        if len(w0) < 50:
            continue
        k = k0 + shift
        if k >= P.T:
            continue
        w, sc, diag = q_scores(P, FT, univ, kq, k, kind)
        if len(w) < 50:
            continue
        if filt is None:
            cand = w
        elif filt == 'F1':
            cand = w[P.F_MA60[k, w]]
        else:
            raise ValueError(filt)
        o = cand[np.argsort(-sc[cand], kind='stable')]
        pool = o[:nsel]
        tgt = pool if filt is None else pool[P.RET20[k, pool] > mom_lo]
        sig[k, tgt] = True; rank[k, tgt] = sc[tgt]
        X[k, :] = True; X[k, pool] = False
        d = dict(kq=int(kq), fq=f'{kq // 4}Q{kq % 4 + 1}', k=int(k), sig_date=str(P.IDX[k].date()), n_tgt=int(len(tgt)), **diag)
        if keep_info:
            d['targets'] = [str(P.COLS[j]) for j in tgt]; d['keep'] = [str(P.COLS[j]) for j in pool]
        info.append(d)
    sigrows = np.zeros(P.T, bool); sigrows[[x['k'] for x in info]] = True
    return dict(sig=sig, rank=rank, X=X, SD=None, max_hold=None, info=info, sigrows=sigrows, RQ={})


# ---------------------------------------------------------------- A1 副本逐字比對
def _segs(path, names):
    src = Path(path).read_text(encoding='utf-8'); tree = ast.parse(src)
    return {n.name: ast.get_source_segment(src, n) for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names}


NAMES11 = ('deadline', 'fin_tables', 'quarter_rows', 'q_scores', 'make_signal_q')
o11 = _segs(AG / 's11_pead_second_signal' / 's11lib.py', NAMES11)
o2 = _segs(AG / 's2_surge_strict_details' / 's2lib.py', ('block_from',))
me = _segs(Path(__file__), NAMES11 + ('block_from', 'make_signal_q_long'))
ACC['A1_copy'] = {n: o11[n] == me[n] for n in NAMES11}
ACC['A1_copy']['block_from'] = o2['block_from'] == me['block_from']
ml = me['make_signal_q_long'].split('\n'); mo = me['make_signal_q'].split('\n')
dif = [(a, b) for a, b in zip(ml, mo) if a != b]
ACC['A1_copy']['long_diff_lines'] = [list(x) for x in dif]
okc = all(ACC['A1_copy'][n] for n in NAMES11 + ('block_from',))
ACC['A1_copy']['ok'] = bool(okc)
log('A1 copy', {k: v for k, v in ACC['A1_copy'].items() if k != 'long_diff_lines'})
need(okc, '原 S11 函式副本與原檔不同')

# ================================================================ 資料
FT0 = fin_tables()
log('fin_tables', FT0['SUE'].shape, 'kq', int(FT0['SUE'].columns.min()), '->', int(FT0['SUE'].columns.max()))


def check_sums(folder, files):
    m = {}
    for line in (folder / 'SHA256SUMS').read_text().strip().split('\n'):
        h, f = line.split(); m[f] = h
    bad = [fp.name for fp in files if m.get(fp.name) != sha(fp)]
    return bad


# 上傳日
fd = []; badsum = []
for ydir in sorted((RAW / 'filing_dates').iterdir()):
    if not ydir.is_dir():
        continue
    fs = sorted(ydir.glob('*.parquet')); badsum += check_sums(ydir, fs)
    for fp in fs:
        fd.append(pd.read_parquet(fp, columns=['code', 'year', 'season', 'uploaded_at']))
need(not badsum, f'filing_dates SHA256SUMS 不符 {badsum}')
fd = pd.concat(fd, ignore_index=True)
fd['uploaded_at'] = pd.to_datetime(fd['uploaded_at'])
fd['kq'] = fd['year'] * 4 + fd['season'] - 1
UP = fd.groupby(['code', 'kq'])['uploaded_at'].min().dt.normalize()
UPD = {(c, int(k)): d for (c, k), d in UP.items()}
del fd
A_eff = dict(FT0['A'])
n_up_change = 0
for (c, k), u in UPD.items():
    y, q = k // 4, k % 4 + 1
    dl = deadline(y, q)
    a0 = FT0['A'].get((c, k), pd.NaT)
    base = pd.Timestamp(a0) if pd.notna(a0) else dl
    v = max(base, pd.Timestamp(u))
    if v != base:
        n_up_change += 1
    A_eff[(c, k)] = v
log('upload dates', len(UPD), 'A changed by upload rule', n_up_change)

# PER 反推 TTM
per = []; badsum = []
for ydir in sorted((RAW / 'per_twse_early').iterdir()):
    if not ydir.is_dir():
        continue
    fs = sorted(ydir.glob('*.parquet')); badsum += check_sums(ydir, fs)
    for fp in fs:
        per.append(pd.read_parquet(fp, columns=['date', 'code', 'per']))
need(not badsum, f'per_twse_early SHA256SUMS 不符 {badsum}')
per = pd.concat(per, ignore_index=True)
per['date'] = pd.to_datetime(per['date']); per['per'] = per['per'].astype(float).round(2)
per = per.drop_duplicates(['date', 'code'])
PER_FIRST = per['date'].min()
need(str(PER_FIRST.date()) == '2012-01-02', 'PER 第一天不是 2012-01-02')
pmap = {d: g.set_index('code')['per'] for d, g in per.groupby('date')}
del per
CS = pd.DataFrame(P.C, index=IDX, columns=P.COLS)


PDATES = np.array(sorted(pmap), dtype='datetime64[ns]')
PER_FALLBACK = []


def ttm_at(row):
    d = IDX[row]
    if d not in pmap:
        d2 = pd.Timestamp(PDATES[np.searchsorted(PDATES, np.datetime64(d), side='right') - 1])
        PER_FALLBACK.append((str(d.date()), str(d2.date())))
        pe = pmap[d2].reindex(P.COLS); d = d2
    else:
        pe = pmap[d].reindex(P.COLS)
    t = CS.loc[d] / pe
    return t.where(pe > 0)


QROW = quarter_rows(P, list(range(2011 * 4, 2027 * 4)))
SNAP = {}
r_first = int(np.searchsorted(iv, np.datetime64(PER_FIRST), side='left'))
SNAP[2011 * 4 + 2] = r_first
for kq in range(2011 * 4 + 3, 2014 * 4):
    SNAP[kq] = QROW[kq] + (15 if kq == 2012 * 4 + 1 else 10)
need(all(IDX[r] <= pd.Timestamp('2014-04-30') for r in SNAP.values()), 'PER 快照晚於 2014-04-30')
TTM = {kq: ttm_at(r) for kq, r in SNAP.items()}
DPE = {kq: (TTM[kq] - TTM[kq - 1]) for kq in range(2011 * 4 + 3, 2014 * 4)}
DPE_SIG = {}
for kq in (2013 * 4 + 1, 2013 * 4 + 2, 2013 * 4 + 3):
    need(SNAP[kq - 1] < QROW[kq], f'PX13 分母快照不早於訊號列 {kq}')
    DPE_SIG[kq] = ttm_at(QROW[kq]) - TTM[kq - 1]
ACC['PER_fallback_dates'] = PER_FALLBACK
log('PER fallback (snapshot day missing in PER file -> previous PER day)', PER_FALLBACK)
log('PER snapshots', {f'{k // 4}Q{k % 4 + 1}': str(IDX[r].date()) for k, r in SNAP.items()})

# 月營收（B2）按季加總
Rv = S71.rev_table(P.COLS)
k3, _ = S71.scope_ratio(Rv, 3)
Dm = S71._d_b2(Rv, k3)
DREV_M = {}
for kq in range(2010 * 4, 2016 * 4):
    y, q = kq // 4, kq % 4 + 1
    ms = [pd.Period(f'{y}-{3 * q - 2 + i:02d}', 'M') for i in range(3)]
    if all(m in Dm.index for m in ms):
        DREV_M[kq] = Dm.loc[ms].sum(min_count=3)
# 單位核對：XBRL 單季營收 ÷ 月營收季合計（2014Q1～2015Q4）
fin = FT0['fin']
ratios = []
for kq in range(2014 * 4, 2016 * 4):
    y, q = kq // 4, kq % 4 + 1
    ms = [pd.Period(f'{y}-{3 * q - 2 + i:02d}', 'M') for i in range(3)]
    rs = Rv.loc[ms].sum(min_count=3)
    xb = fin[fin['kq'] == kq].set_index('code')['rev_s']
    z = pd.concat([xb, rs], axis=1).dropna()
    z = z[(z.iloc[:, 0] > 0) & (z.iloc[:, 1] > 0)]
    ratios.append(float(np.median(z.iloc[:, 0] / z.iloc[:, 1])))
med_ratio = float(np.median(ratios))
UNIT = 1000.0 if 900 < med_ratio < 1100 else (1.0 if 0.9 < med_ratio < 1.1 else None)
need(UNIT is not None and abs(med_ratio / UNIT - 1) < 0.02, f'營收單位核對失敗 {med_ratio}')
ACC['rev_unit'] = dict(median_ratio_xbrl_over_monthly=med_ratio, per_quarter=ratios, unit=UNIT)
log('rev unit', ACC['rev_unit'])
del Rv, Dm
gc.collect()


def hybrid():
    """混合 D 矩陣：kq ≥ 2014Q1 用 fin_long（原寫法），kq ≤ 2013Q4 用 PER 反推（EPS）／月營收 B2 季合計（營收）。"""
    out = {}
    for col, pre in (('eps_s', DPE), ('rev_s', {k: v * UNIT for k, v in DREV_M.items() if k < 2014 * 4})):
        W = fin.pivot(index='code', columns='kq', values=col)
        ks = np.arange(W.columns.min(), W.columns.max() + 1); W = W.reindex(columns=ks)
        Dx = W - W.shift(4, axis=1)
        codes = sorted(set(Dx.index) | set(str(c) for c in P.COLS))
        allk = np.arange(2010 * 4, int(ks.max()) + 1)
        D = Dx.reindex(index=codes, columns=allk)
        for kq, s in pre.items():
            if kq < 2014 * 4:
                D[kq] = s.reindex(codes).to_numpy(float)
        sd = D.T.shift(1).rolling(SUE_WIN, min_periods=SUE_MIN).std(ddof=1).T
        out[col] = dict(D=D, sd=sd, Dx=Dx, S=(D / sd.where(sd > 0)).replace([np.inf, -np.inf], np.nan))
    return out


HY = hybrid()
# A1z：kq ≥ 2014Q1 的 D 與原寫法逐格相同；SUE 在 kq ≥ 2016Q1 與原 fin_tables 相同
a1z = {}
for col in ('eps_s', 'rev_s'):
    Dh = HY[col]['D']; Dx = HY[col]['Dx']
    kk = [k for k in Dx.columns if k >= 2014 * 4]
    A_ = Dh.reindex(index=Dx.index, columns=kk).to_numpy(float); B_ = Dx[kk].to_numpy(float)
    a1z[f'{col}_D_same_2014Q1+'] = bool(np.array_equal(A_, B_, equal_nan=True))
    ref = FT0['SUE'] if col == 'eps_s' else FT0['RSUE']
    k16 = [k for k in ref.columns if k >= 2016 * 4]
    A_ = HY[col]['S'].reindex(index=ref.index, columns=k16).to_numpy(float); B_ = ref[k16].to_numpy(float)
    same_nan = bool(np.array_equal(np.isnan(A_), np.isnan(B_)))
    rel = float(np.nanmax(np.abs(A_ - B_) / np.maximum(np.abs(B_), 1e-12))) if np.isfinite(B_).any() else 0.0
    a1z[f'{col}_SUE_2016Q1+_maxrel'] = rel
    a1z[f'{col}_SUE_close_2016Q1+'] = bool(same_nan and rel < 1e-6)
    # pandas rolling std 用累加和，起點不同會有浮點誤差（營收金額大）：kq ≥ 2016Q1 的窗只含 XBRL，直接用原 fin_tables 的值（逐位＝原定義）
    S_ = HY[col]['S']
    S_.loc[:, [k for k in S_.columns if k >= 2016 * 4]] = np.nan
    S_.update(ref[k16].reindex(index=S_.index), overwrite=True)
    A2_ = S_.reindex(index=ref.index, columns=k16).to_numpy(float)
    a1z[f'{col}_SUE_same_2016Q1+'] = bool(np.array_equal(A2_, B_, equal_nan=True))
a1z['snap_dates'] = {f'{k // 4}Q{k % 4 + 1}': str(IDX[r].date()) for k, r in SNAP.items()}
a1z['snap_max_date'] = str(max(IDX[r] for r in SNAP.values()).date())
a1z['ok'] = all(v for k, v in a1z.items() if k.endswith('+'))
ACC['A1z'] = a1z
log('A1z', {k: v for k, v in a1z.items() if k != 'snap_dates'})
need(a1z['ok'], 'A1z 混合 D 與原寫法不同')


def mkFT(kind_):
    SUE = HY['eps_s']['S'].copy(); RSUE = HY['rev_s']['S'].reindex(index=SUE.index, columns=SUE.columns).copy()
    if kind_ == 'PX':
        SUE.loc[:, SUE.columns < 2014 * 4] = np.nan
    elif kind_ == 'PX13':
        sd = HY['eps_s']['sd']
        SUE.loc[:, SUE.columns < 2014 * 4] = np.nan
        for kq, d in DPE_SIG.items():
            num = d.reindex(SUE.index).to_numpy(float); den = sd[kq].reindex(SUE.index).to_numpy(float)
            v = np.where(den > 0, num / den, np.nan); v[~np.isfinite(v)] = np.nan
            SUE[kq] = v
        SUE.loc[:, SUE.columns < 2013 * 4 + 1] = np.nan
    return dict(SUE=SUE, RSUE=RSUE, ind=FT0['ind'], A=A_eff, A_method=FT0['A_method'])


FTS = {'PX': mkFT('PX'), 'PX13': mkFT('PX13'), 'XB': dict(SUE=FT0['SUE'], RSUE=FT0['RSUE'], ind=FT0['ind'], A=A_eff, A_method=FT0['A_method'])}
KQS = {'PX': 2014 * 4, 'PX13': 2013 * 4 + 1, 'XB': 2015 * 4}
FIRST = {'PX': '2014-05-16', 'PX13': '2013-08-15', 'XB': '2015-11-17'}
LEGS = {'Q': dict(kind='perp', filt=None), 'QF': dict(kind='perp', filt='F1'), 'QR': dict(kind='raw', filt=None)}

# ---------------------------------------------------------------- A1x：改寫版＝原 make_signal_q
a1x = {}
for s in SHIFTS:
    for x, kw in LEGS.items():
        A_ = make_signal_q(P, U, FT0, shift=s, **kw); B_ = make_signal_q_long(P, U, FT0, shift=s, kq_start=2015 * 4, **kw)
        a1x[f'{x}|+{s}'] = bool(np.array_equal(A_['sig'], B_['sig']) and np.array_equal(A_['X'], B_['X']) and np.array_equal(A_['rank'], B_['rank'], equal_nan=True)
                                and np.array_equal(A_['sigrows'], B_['sigrows']) and json.dumps(A_['info']) == json.dumps(B_['info']))
        del A_, B_
ACC['A1x'] = dict(**a1x, ok=bool(all(a1x.values())))
log('A1x', ACC['A1x']); need(ACC['A1x']['ok'], 'A1x 改寫版與原 make_signal_q 不同')
gc.collect()

# ---------------------------------------------------------------- 訊號（資料集 × 位移，快取）
SIGC = {}


def qsig(ds, s):
    key = (ds, s)
    if key not in SIGC:
        SIGC[key] = {x: make_signal_q_long(P, U, FTS[ds], shift=s, kq_start=KQS[ds], **kw) for x, kw in LEGS.items()}
    return SIGC[key]


def a1y(ds, s):
    S = qsig(ds, s); FT = FTS[ds]; bad = 0; n = 0
    for x, kw in LEGS.items():
        for d in S[x]['info']:
            n += 1
            tg, kp = set(d['targets']), set(d['keep'])
            if not tg <= kp:
                bad += 1
            if x in ('Q', 'QR') and tg != kp:
                bad += 1
            w, _, _ = q_scores(P, FT, U, d['kq'], d['k'], kw['kind'])
            ws = set(str(P.COLS[j]) for j in w)
            if not tg <= ws:
                bad += 1
            y, q = d['kq'] // 4, d['kq'] % 4 + 1
            if not IDX[d['k']] > deadline(y, q):
                bad += 1
            for c in tg:
                u = UPD.get((c, d['kq']))
                if u is not None and u > IDX[d['k']]:
                    bad += 1
    first = min(d['sig_date'] for d in S['Q']['info'])
    return bad, n, first


def drop_sig(ds, s):
    SIGC.pop((ds, s), None); gc.collect()


A1Y = {}
same16 = {}
for s in SHIFTS:
    for ds in ('PX', 'XB', 'PX13'):
        bad, n, first = a1y(ds, s)
        A1Y[f'{ds}|+{s}'] = dict(bad=bad, n_rows=n, first_sig=first)
    r16 = QROW[2016 * 4] + s
    for x in LEGS:
        a, b_ = qsig('PX', s)[x], qsig('XB', s)[x]
        same16[f'{x}|+{s}'] = bool(np.array_equal(a['sig'][r16:], b_['sig'][r16:]) and np.array_equal(a['X'][r16:], b_['X'][r16:]))
    drop_sig('PX13', s)
    if s != 0:
        drop_sig('PX', s); drop_sig('XB', s)
ok1y = all(v['bad'] == 0 for v in A1Y.values()) and all(same16.values()) and all(A1Y[f'{ds}|+0']['first_sig'] == FIRST[ds] for ds in FIRST)
ACC['A1y'] = dict(rows=A1Y, PX_eq_XB_from_2016Q1=same16, ok=bool(ok1y))
log('A1y', {k: (v['bad'], v['first_sig']) for k, v in A1Y.items()}, 'same16', all(same16.values()))
need(ok1y, 'A1y 季訊號結構不符')
QINFO = {ds: [{k: v for k, v in d.items()} for d in qsig(ds, 0)['Q']['info']] for ds in ('PX', 'XB', 'PX13')}
drop_sig('PX13', 0)
log('quarters with signal', {ds: len(v) for ds, v in QINFO.items()}, 'PX n_elig min/median', min(d['n_elig'] for d in QINFO['PX']), int(np.median([d['n_elig'] for d in QINFO['PX']])))
up_excl = {}
for d in QINFO['PX']:
    w_new, _, _ = q_scores(P, FTS['PX'], U, d['kq'], d['k'], 'perp')
    FTo = dict(FTS['PX']); FTo['A'] = FT0['A']
    w_old, _, _ = q_scores(P, FTo, U, d['kq'], d['k'], 'perp')
    up_excl[d['fq']] = int(len(set(w_old) - set(w_new)))
ACC['upload_rule_extra_exclusions_PX'] = up_excl
log('upload rule extra exclusions (PX, shift 0)', {k: v for k, v in up_excl.items() if v})

# ================================================================ 引擎（DRY＝合成）
RNG = np.random.default_rng(20261206)


def fake_sim(S, cap, ver='v3', cost='strict', block=None):
    idx = IDX[P.t0:]
    r = RNG.normal(0.0004, 0.012, len(idx)); r[0] = 0.0
    nav = pd.Series(cap * np.cumprod(1 + r), index=idx)
    rr, cc = np.nonzero(S['sig'])
    rows = []
    for t, j in zip(rr, cc):
        e = int(t) + 1; x = min(e + 60, P.T - 1)
        if e >= P.T:
            continue
        ret = float(RNG.normal(0.02, 0.15))
        rows.append(dict(sig_t=int(t), ent_t=e, exit_t=x, cost=cap * 0.07, proceeds=cap * 0.07 * (1 + ret), why='X' if x < P.T - 1 else 'open_end', shares=1000, code=str(P.COLS[j]),
                         ret=ret, pnl=cap * 0.07 * ret, hold_days=x - e, sig_date=IDX[t], ent_date=IDX[e], exit_date=IDX[x], market='twse', score=0.0, j=int(j)))
    lg = pd.DataFrame(rows, columns=['sig_t', 'ent_t', 'exit_t', 'cost', 'proceeds', 'why', 'shares', 'code', 'ret', 'pnl', 'hold_days', 'sig_date', 'ent_date', 'exit_date', 'market', 'score', 'j'])
    st = dict(n_buy=len(lg), blk_limup=0, blk_cap=0, blk_lot=0, blk_min=0, blk_nocash=0, noslot=0, sell_defer_limdn=0, sell_defer_noopen=0, sell_partial_cap=0, avg_npos=5.0,
              stockfrac=pd.Series(0.6, index=idx))
    return nav, lg, st


def sim(S, cap, ver='v3', cost='strict', block=None):
    if DRY:
        return fake_sim(S, cap, ver, cost, block)
    T._set_version(ver)
    return T.simulate_lt(P, S, U, cost=COST[cost], capital=cap, cap_pct=0.05, sat_w=0.7, sizing='W10', lock=False, band=0.10, slots=10, ndiv=None, idle='e50',
                         H=None, block=block)


SG = {s: T._signal(P, U, RT, s, None)[0] for s in SHIFTS}

# ---------------------------------------------------------------- 區間
if DRY:
    _r = RNG.normal(0.0004, 0.012, P.T - P.t0); _r[0] = 0
    bench = pd.Series(1e6 * np.cumprod(1 + _r), index=IDX[P.t0:])
else:
    bench = T.bench_nav()
BI = bench.index


def _b(a, b_):
    d0, w0, w1 = LB._bounds(BI, a, b_)
    return (d0, w1)


WD = {'TR': _b('2014-05', '2018-12'), 'VA': _b('2019-01', '2026-10'), 'FULL': _b('2014-05', '2026-10'), 'VA1': _b('2019-01', '2023-12'), 'VA2': _b('2024-01', '2026-10'),
      'EXT': _b('2014-05', '2015-10'), 'B1518': _b('2015-07', '2018-12'), 'O1526': _b('2015-07', '2026-10'),
      'TR_XB': _b('2015-11', '2018-12'), 'FULL_XB': _b('2015-11', '2026-10'), 'TR13': _b('2013-08', '2018-12'), 'FULL13': _b('2013-08', '2026-10')}
i0 = BI.get_loc(WD['FULL'][0]); iE = len(BI) - 1; im = (i0 + iE) // 2
WD['H1'] = (BI[i0], BI[im]); WD['H2'] = (BI[im], BI[iE])
TRK = {'PX': 'TR', 'XB': 'TR_XB', 'PX13': 'TR13'}
FUK = {'PX': 'FULL', 'XB': 'FULL_XB', 'PX13': 'FULL13'}
BEARS5 = ['2015', '2018', '2020上半', '2022', '2024-07～2025-04']
ORIG4 = BEARS5[1:]


def win(nav, d0, d1):
    s = nav.loc[d0:d1]; r = s.pct_change().iloc[1:]
    n = len(r); g = float((1 + r).prod())
    yrs = (s.index[-1] - s.index[0]).days / 365.25
    return dict(CAGR=g ** (245 / n) - 1, CAGR_cal=float((s.iloc[-1] / s.iloc[0]) ** (1 / yrs) - 1), maxDD=float((s / s.cummax() - 1).min()))


def full_underwater(nav, a, b_):
    seg = nav.loc[a:b_]; dd = seg / seg.cummax() - 1; tr_ = dd.idxmin()
    pk_val = nav.loc[:tr_].max(); pk = nav.loc[:tr_].idxmax()
    after = nav.loc[pk:]; rec = after[after >= pk_val]; rec = rec[rec.index > pk]
    end = rec.index[0] if len(rec) else nav.index[-1]
    w = nav.loc[pk:end]; trough = w.idxmin()
    return dict(peak=str(pk.date()), trough=str(trough.date()), recovered=(str(rec.index[0].date()) if len(rec) else None), depth=float(w.min() / pk_val - 1))


def metrics(nav, uw=False):
    o = {w: win(nav, a, b_) for w, (a, b_) in WD.items()}
    o['bears'] = {k: float(v['mdd']) for k, v in LB.bears(nav).items()}
    if uw:
        o['uw'] = {k: full_underwater(nav, a, b_) for k, (a, b_) in LB.BEARS.items() if k in BEARS5}
    o['final'] = float(nav.iloc[-1])
    return o


BM = metrics(bench, uw=True)


def mexc(n, d0, d1):
    s = n.loc[d0:d1]; q = bench.loc[d0:d1]
    m1 = s.groupby(s.index.to_period('M')).last(); m2 = q.groupby(q.index.to_period('M')).last()
    b0 = pd.Series([s.iloc[0]], index=[pd.Period(s.index[0], 'M') - 1]); c0 = pd.Series([q.iloc[0]], index=[pd.Period(q.index[0], 'M') - 1])
    m1 = pd.concat([b0, m1]); m2 = pd.concat([c0, m2])
    return m1.pct_change().dropna(), m2.pct_change().dropna()


def corr_ex(a, b_, w):
    d0, d1 = WD[w]
    x1, bb = mexc(a, d0, d1); x2, _ = mexc(b_, d0, d1)
    return float(np.corrcoef((x1 - bb).values, (x2 - bb).values)[0, 1])


def corr_raw(a, b_, w):
    d0, d1 = WD[w]
    x1, _ = mexc(a, d0, d1); x2, _ = mexc(b_, d0, d1)
    return float(np.corrcoef(x1.values, x2.values)[0, 1])


# ---------------------------------------------------------------- A0／A0b／A0c／A1b
r2 = lambda x: np.round(np.asarray(x, float), 2)
if not DRY:
    A0 = {}; BASE_MAIN = {}
    R14 = int(np.searchsorted(iv, np.datetime64('2014-05-01'), side='left'))
    for ver, cst in (('v3', 'strict'), ('v3', 'x2'), ('v2', 'strict')):
        nav, lg, st = sim(SG[0], 1e6, ver, cst)
        bb = LB.load_base(ver, cst)
        same_idx = bool(nav.index.equals(bb.index))
        d = float(np.abs(r2(nav.values) - r2(bb['navC'].values)).max()) if same_idx else float('nan')
        m = nav.index >= IDX[R14]
        d14 = float(np.abs(r2(nav.values[m]) - r2(bb['navC'].values[m])).max()) if same_idx else float('nan')
        A0[f'{ver}_{cst}'] = dict(same_dates=same_idx, n=len(nav), max_abs_cents=d, max_abs_cents_from_2014_05=d14, n_from_2014_05=int(m.sum()), final=float(nav.iloc[-1]))
        del nav, lg, st
    tr = T.run()
    nb0 = sim(SG[0], 1e6)[0]
    A0['v3_strict']['bitwise_vs_longtool_run'] = bool(np.array_equal(tr.nav.values, nb0.values))
    A0['v3_strict']['final_rounded'] = round(A0['v3_strict']['final'], 2)
    del tr; gc.collect()
    ok0 = all(v['same_dates'] and v['max_abs_cents'] == 0 and v['max_abs_cents_from_2014_05'] == 0 for v in A0.values()) and A0['v3_strict']['bitwise_vs_longtool_run'] \
        and A0['v3_strict']['final_rounded'] == 52939143.42
    ACC['A0'] = dict(**A0, ok=bool(ok0))
    log('A0 ok', ok0, {k: (v['same_dates'], v['max_abs_cents'], v['max_abs_cents_from_2014_05']) for k, v in A0.items() if isinstance(v, dict)})
    need(ok0, 'A0 原版≠基底')
    a0c = {}
    for w, (a, b_) in (('TR', ('2014-05', '2018-12')), ('VA', ('2019-01', '2026-10')), ('FULL', ('2014-05', '2026-10'))):
        x = LB.window(nb0, a, b_); y = win(nb0, *WD[w])
        a0c[w] = dict(dCAGR=abs(x['CAGR'] - y['CAGR']), dMDD=abs(x['maxDD'] - y['maxDD']))
    ACC['A0c'] = dict(**a0c, ok=bool(all(v['dCAGR'] < 1e-12 and v['dMDD'] < 1e-12 for v in a0c.values())))
    log('A0c', ACC['A0c']); need(ACC['A0c']['ok'], 'A0c 區間函式不符')
    S_empty = dict(qsig('PX', 0)['Q']); S_empty['sig'] = np.zeros_like(S_empty['sig']); S_empty['X'] = np.zeros_like(S_empty['X']); S_empty['info'] = []
    S_empty['sigrows'] = np.zeros(P.T, bool)
    ne, le, _ = sim(S_empty, 1e6)
    rr = ne.pct_change().to_numpy(); rb = bench.pct_change().to_numpy()
    ACC['A1b'] = dict(n_trades=int(len(le)), max_abs_ret_diff_from_day3=float(np.nanmax(np.abs(rr[2:] - rb[2:]))))
    ACC['A1b']['ok'] = bool(ACC['A1b']['n_trades'] == 0 and ACC['A1b']['max_abs_ret_diff_from_day3'] < 1e-12)
    log('A1b', ACC['A1b']); need(ACC['A1b']['ok'], 'A1b 空季報腿≠0050')
    del ne, le, S_empty, nb0
else:
    log('DRY：A0／A0b／A0c／A1b 不做（要算真實淨值）')

# ================================================================ 路徑
half0050 = lambda cap: cap / 2 * bench / bench.iloc[0]
CELLS = ['E0', 'Q', 'QF', 'QR', 'C', 'CF', 'C0']
XS = ('Q', 'QF', 'QR')
CM = {'Q': 'C', 'QF': 'CF'}
E0C = {}
KEEP = {}
NAVP = {}


def e0run(s, cap, ver, cst):
    key = (s, cap, ver, cst)
    if key not in E0C:
        E0C[key] = sim(SG[s], cap, ver, cst)
    return E0C[key]


def run_config(ds, ver, cst, keep=False):
    out = {c: {} for c in CELLS}
    for s in SHIFTS:
        SX = qsig(ds, s)
        for cap in CAPS:
            key = f'{int(cap / 1e4)}萬|+{s}'
            e_f = e0run(s, cap, ver, cst); e_h = e0run(s, cap / 2, ver, cst)
            nv = {'E0': e_f[0], 'C0': e_h[0] + half0050(cap)}
            runs = {'E0': e_f, 'E0h': e_h}
            for x in XS:
                f_ = sim(SX[x], cap, ver, cst); nv[x] = f_[0]; runs[x] = f_
                if x in CM:
                    h_ = sim(SX[x], cap / 2, ver, cst); nv[CM[x]] = e_h[0] + h_[0]; runs[x + 'h'] = h_
            main = keep and key == '100萬|+0'
            for c in CELLS:
                out[c][key] = metrics(nv[c], uw=main)
                out[c][key]['n_trades'] = int(len(runs[c][1])) if c in runs else None
            for x in XS:
                out[x][key]['engine'] = {k: int(runs[x][2].get(k, 0)) for k in ('n_buy', 'blk_limup', 'blk_cap', 'blk_lot', 'blk_min', 'blk_nocash', 'noslot', 'sell_defer_limdn',
                                                                              'sell_defer_noopen', 'sell_partial_cap')}
                out[x][key]['avg_npos'] = float(runs[x][2].get('avg_npos', float('nan')))
                for w in (FUK[ds], 'VA'):
                    out[x][key][f'corr_ex_E0_{w}'] = corr_ex(nv[x], nv['E0'], w)
                out[x][key][f'corr_raw_E0_{FUK[ds]}'] = corr_raw(nv[x], nv['E0'], FUK[ds])
            if keep:
                for c in CELLS:
                    NAVP[f'{c}|{key}'] = nv[c]
                if key in ('100萬|+0',):
                    KEEP[key] = runs
            del nv, runs
        if s != 0:
            drop_sig(ds, s)
        gc.collect()
        log(ds, ver, cst, 'shift', s, 'done')
    return out


def paired(out, a, b_, w):
    keys = list(out['E0'])
    A = np.array([out[a][k][w]['CAGR'] for k in keys])
    Bv = np.array([BM[w]['CAGR']] * len(keys)) if b_ == '0050' else np.array([out[b_][k][w]['CAGR'] for k in keys])
    d = (A - Bv) * 100
    return dict(npos=int((d > 1e-9).sum()), med=float(np.median(d)), min=float(d.min()), max=float(d.max()),
                medA=float(np.median(A) * 100), medB=float(np.median(Bv) * 100), med_minus_med=float((np.median(A) - np.median(Bv)) * 100))


def paired_mdd(out, a, b_, w):
    keys = list(out['E0'])
    A = np.array([out[a][k][w]['maxDD'] for k in keys])
    Bv = np.array([BM[w]['maxDD']] * len(keys)) if b_ == '0050' else np.array([out[b_][k][w]['maxDD'] for k in keys])
    d = (A - Bv) * 100
    return dict(n_shallower=int((d > 1e-9).sum()), med=float(np.median(d)), medA=float(np.median(A) * 100), medB=float(np.median(Bv) * 100))


def paired_bear(out, a, b_, seg):
    keys = list(out['E0'])
    A = np.array([out[a][k]['bears'][seg] for k in keys])
    Bv = np.array([BM['bears'][seg]] * len(keys)) if b_ == '0050' else np.array([out[b_][k]['bears'][seg] for k in keys])
    d = (A - Bv) * 100
    ns = int((d > 1e-9).sum()); md = float(np.median(d))
    return dict(n_shallower=ns, med=md, medA=float(np.median(A) * 100), medB=float(np.median(Bv) * 100), pass_=bool(ns >= 15 and md >= 1.0))


def corr_cls(x):
    return '低相關' if x < 0.3 else ('中度相關' if x < 0.6 else '高相關')


def judge(out, ds):
    TRk, FUk = TRK[ds], FUK[ds]
    J = dict(beat={}, div={}, pairs={}, bears={}, corr={})
    bva = BM['VA']['CAGR']
    for x in XS:
        keys = list(out[x]); a = np.array([out[x][k]['VA']['CAGR'] for k in keys])
        med = float(np.median(a)); nab = int((a > bva + 1e-11).sum())
        fd = out[x]['100萬|+0'][FUk]['CAGR'] - BM[FUk]['CAGR']
        v = '贏 0050' if (med > bva and nab >= 15 and fd > 0) else ('輸 0050' if (med < bva and nab <= 5) else '不確定')
        cm = out[x]['100萬|+0'][f'corr_ex_E0_{FUk}']
        J['beat'][x] = dict(verdict=v, VA_median=med, VA_min=float(a.min()), VA_max=float(a.max()), n_above=nab, bench_VA=bva, main_full_diff_pp=fd * 100,
                            mdd_FULL_median=float(np.median([out[x][k][FUk]['maxDD'] for k in keys])))
        J['corr'][x] = dict(main_FULL=cm, cls=corr_cls(cm), main_VA=out[x]['100萬|+0']['corr_ex_E0_VA'],
                            paths_median_FULL=float(np.median([out[x][k][f'corr_ex_E0_{FUk}'] for k in keys])), raw_main_FULL=out[x]['100萬|+0'][f'corr_raw_E0_{FUk}'])
    for c in ('C', 'CF'):
        pr = paired(out, c, 'E0', 'VA'); pm = paired_mdd(out, c, 'E0', FUk)
        c_ok = pm['n_shallower'] >= 15 and pr['med'] >= -2.0
        segs = {sg: paired_bear(out, c, 'E0', sg) for sg in BEARS5}
        nseg = sum(1 for v in segs.values() if v['pass_']); n4 = sum(1 for sg in ORIG4 if segs[sg]['pass_'])
        d_ok = nseg >= 4
        att = paired(out, c, 'C0', 'VA'); q_ok = att['npos'] >= 15
        if c_ok and d_ok:
            v = '有分散效果' if q_ok else '回撤變淺，但來自少押 SURGE，不是 Q'
        elif c_ok or d_ok:
            v = '部分'
        else:
            v = '沒有分散效果'
        J['div'][c] = dict(verdict=v, c_pass=bool(c_ok), d_pass=bool(d_ok), d_segments_passed=nseg, orig4_segments_passed=n4, orig4_rule_pass=bool(n4 >= 3),
                           attribution_Q_contributes=bool(q_ok), VA_vs_E0=pr, FULL_mdd_vs_E0=pm, segs=segs, VA_vs_C0=att,
                           edge=[nm for nm, val in (('c_ret', pr['med'] + 2.0),) if abs(val) < 0.005])
    pl = (('C', 'E0'), ('CF', 'E0'), ('C0', 'E0'), ('C', 'C0'), ('CF', 'C0'), ('Q', 'E0'), ('QF', 'Q'), ('QR', 'Q'), ('Q', '0050'), ('QF', '0050'), ('QR', '0050'),
          ('E0', '0050'), ('C', '0050'), ('C0', '0050'))
    for a, b_ in pl:
        J['pairs'][f'{a}-{b_}'] = {w: paired(out, a, b_, w) for w in (TRk, 'VA', FUk, 'VA1', 'VA2', 'EXT', 'B1518', 'O1526')}
        J['pairs'][f'{a}-{b_}']['mdd'] = {w: paired_mdd(out, a, b_, w) for w in (TRk, 'VA', FUk)}
    for a, b_ in (('C', 'E0'), ('CF', 'E0'), ('C', 'C0'), ('Q', '0050'), ('Q', 'E0'), ('C0', 'E0')):
        J['bears'][f'{a}-{b_}'] = {sg: paired_bear(out, a, b_, sg) for sg in BEARS5}
    # 訓練選格
    trc = {c: paired(out, c, 'C0', TRk) for c in ('C', 'CF')}
    el = [c for c in ('C', 'CF') if trc[c]['npos'] >= 15 and trc[c]['med'] > 1e-9]
    if el:
        sel = max(el, key=lambda c: (trc[c]['med'], -('C', 'CF').index(c)))
        J['select_combo'] = dict(eligible=el, selected=sel, valid_verdict=J['div'][sel]['verdict'], TR={c: dict(npos=v['npos'], med=v['med']) for c, v in trc.items()})
    else:
        J['select_combo'] = dict(eligible=[], selected=None, valid_verdict='訓練段無合格格', TR={c: dict(npos=v['npos'], med=v['med']) for c, v in trc.items()})
    trs = {x: paired(out, x, '0050', TRk) for x in XS}
    el = [x for x in XS if trs[x]['npos'] >= 15 and trs[x]['med'] > 1e-9]
    if el:
        sel = max(el, key=lambda x: (trs[x]['med'], -XS.index(x)))
        J['select_single'] = dict(eligible=el, selected=sel, valid_verdict=J['beat'][sel]['verdict'], valid_corr_cls=J['corr'][sel]['cls'],
                                  TR={x: dict(npos=v['npos'], med=v['med']) for x, v in trs.items()})
    else:
        J['select_single'] = dict(eligible=[], selected=None, valid_verdict='訓練段無合格格', TR={x: dict(npos=v['npos'], med=v['med']) for x, v in trs.items()})
    frozen_c = J['div']['C']['verdict'] == '有分散效果'
    frozen_q = J['beat']['Q']['verdict'] == '贏 0050' and J['corr']['Q']['cls'] != '高相關'
    sel_c = J['select_combo']['valid_verdict'] == '有分散效果'
    sel_q = J['select_single']['valid_verdict'] == '贏 0050' and J['select_single'].get('valid_corr_cls') != '高相關'
    J['xq'] = '可以加（紙上追蹤＋XQ 測；不直接改現行預設）' if (frozen_c or frozen_q) else '不建議加進現行策略'
    J['overall'] = '長期通過：值得獨立複製（不改預設）' if ((frozen_c and sel_c) or (frozen_q and sel_q)) else '不通過：長期維持原結論，不加進現行策略'
    return J


RES = dict(task='LONG-S11', dry=DRY, n_trials=N_TRIALS,
           n_trials_note='4,398（ledger 最新 LONG-S14，07:47:21 UTC 重讀）＋6（Q、QF、QR、C、CF、C0，照原 S11 計法）；E0 逐位等於基底屬驗收格',
           sha=dict(PREREG=sha(HERE / 'PREREG.txt'), code=sha(Path(__file__)), longtool=sha(AG / 'long_tool' / 'longtool.py'), longlib=sha(AG / 'long_base_v3' / 'longlib.py'),
                    s11lib=sha(AG / 's11_pead_second_signal' / 's11lib.py'), fin_long=sha(PEAD / 'fin_long.parquet'), avail=sha(PEAD / 'avail_dates.parquet'), engine=T.SRC_SHA),
           windows={k: [str(a.date()), str(b_.date())] for k, (a, b_) in WD.items()}, bears_def={k: LB.BEARS[k] for k in BEARS5}, bench_0050=BM,
           q_info={ds: [{k: v for k, v in d.items() if k not in ('targets', 'keep')} | dict(targets=' '.join(d['targets'])) for d in QINFO[ds]] for ds in QINFO})
OUTS = {}; JUDGE = {}
for ds, ver, cst in (('PX', 'v3', 'strict'), ('PX', 'v3', 'x125'), ('PX', 'v3', 'x2'), ('PX', 'v2', 'strict'), ('XB', 'v3', 'strict'), ('PX13', 'v3', 'strict')):
    key = f'{ds}_{ver}_{cst}'
    out = run_config(ds, ver, cst, keep=(key == 'PX_v3_strict'))
    if key == 'PX_v3_strict' and not DRY:
        rv = json.loads((AG / 's75_continuous_2008_2026' / 'v3_2026-11-25_limit7' / 'results_v3.json').read_text())['versions']['V_BRIDGE']['paths']
        rel = max(abs(out['E0'][k]['final'] / rv[k]['final_nav'] - 1) for k in out['E0'])
        ACC['A0b'] = dict(max_rel=float(rel), ok=bool(rel < 1e-9)); log('A0b', ACC['A0b']); need(ACC['A0b']['ok'], 'A0b 20 條路徑≠s75')
    J = judge(out, ds)
    OUTS[key] = out; JUDGE[key] = J
    log(key, 'beat', {x: (v['verdict'], round(v['VA_median'] * 100, 2), v['n_above']) for x, v in J['beat'].items()},
        'corr', {x: round(v['main_FULL'], 3) for x, v in J['corr'].items()},
        'div', {c: (v['verdict'], v['c_pass'], v['d_segments_passed'], round(v['VA_vs_E0']['med'], 2), v['VA_vs_C0']['npos']) for c, v in J['div'].items()},
        'sel', J['select_combo']['selected'], J['select_combo']['valid_verdict'], J['select_single']['selected'], J['select_single']['valid_verdict'], '|', J['overall'])
    if key != 'PX_v3_strict':
        for k in [k for k in E0C if k[2:] == (ver, cst) and (ver, cst) != ('v3', 'strict')]:
            del E0C[k]
    gc.collect()
RES['judge'] = JUDGE
J0 = JUDGE['PX_v3_strict']
RES['verdict'] = dict(correlation=J0['corr']['Q'], Q_vs_0050=J0['beat']['Q']['verdict'], QF_vs_0050=J0['beat']['QF']['verdict'], QR_vs_0050=J0['beat']['QR']['verdict'],
                      C=J0['div']['C']['verdict'], CF=J0['div']['CF']['verdict'], select_combo=J0['select_combo'], select_single=J0['select_single'], xq=J0['xq'], overall=J0['overall'],
                      sensitivities={k: dict(Q=v['beat']['Q']['verdict'], C=v['div']['C']['verdict'], corr=round(v['corr']['Q']['main_FULL'], 3), overall=v['overall'],
                                             sel_combo=v['select_combo']['selected'], sel_single=v['select_single']['selected']) for k, v in JUDGE.items()})
log('VERDICT', RES['verdict'])

# ================================================================ 主路徑詳細（PX v3 嚴、100 萬、位移 0）
R1 = KEEP['100萬|+0']
NV = {'E0': R1['E0'][0], 'C0': R1['E0h'][0] + half0050(1e6)}
for x in XS:
    NV[x] = R1[x][0]
for x, c in CM.items():
    NV[c] = R1['E0h'][0] + R1[x + 'h'][0]
need(np.allclose(NV['C'].to_numpy(), (R1['E0h'][0] + R1['Qh'][0]).to_numpy(), atol=1.0), 'A2 C≠兩半相加')
need(np.allclose((NV['C0'] - R1['E0h'][0]).to_numpy(), (5e5 * bench / bench.iloc[0]).to_numpy(), atol=1e-6), 'A2 C0 半邊≠0050')
ACC['A2'] = dict(ok=True)
for c in CELLS:
    need(np.array_equal(NV[c].values, NAVP[f'{c}|100萬|+0'].values), f'主路徑淨值不一致 {c}')
LGS = {'E0': R1['E0'][1], 'C0': R1['E0h'][1].assign(sleeve='E0')}
for x in XS:
    LGS[x] = R1[x][1]
for x, c in CM.items():
    LGS[c] = pd.concat([R1['E0h'][1].assign(sleeve='E0'), R1[x + 'h'][1].assign(sleeve=x)], ignore_index=True)
FS = WD['FULL'][0]
MAIN = {}
X2 = OUTS['PX_v3_x2']
for c in CELLS:
    n = NV[c]; m = OUTS['PX_v3_strict'][c]['100萬|+0']
    blk, top = block_from(LGS[c], 5)
    if c in ('E0',) + XS:
        S = SG[0] if c == 'E0' else qsig('PX', 0)[c]
        nbk = sim(S, 1e6, block=blk)[0]
    elif c == 'C0':
        nbk = sim(SG[0], 5e5, block=blk)[0] + half0050(1e6)
    else:
        x = [k for k, v in CM.items() if v == c][0]
        nbk = sim(SG[0], 5e5, block=blk)[0] + sim(qsig('PX', 0)[x], 5e5, block=blk)[0]
    mb = {w: win(nbk, *WD[w]) for w in ('VA', 'FULL')}
    mx = X2[c]['100萬|+0']
    chk = dict(VA=m['VA']['CAGR'] > BM['VA']['CAGR'], FULL=m['FULL']['CAGR'] > BM['FULL']['CAGR'],
               x2_VA=mx['VA']['CAGR'] > BM['VA']['CAGR'], x2_FULL=mx['FULL']['CAGR'] > BM['FULL']['CAGR'],
               blk5_VA=mb['VA']['CAGR'] > BM['VA']['CAGR'], blk5_FULL=mb['FULL']['CAGR'] > BM['FULL']['CAGR'],
               H1=m['H1']['CAGR'] > BM['H1']['CAGR'], H2=m['H2']['CAGR'] > BM['H2']['CAGR'])
    chk = {k: bool(v) for k, v in chk.items()}
    cls = '值得上XQ測' if all(chk.values()) else ('不值得' if not (chk['VA'] or chk['FULL']) else '有條件')
    rep = {w: LB.window(n, *(('2014-05', '2018-12') if w == 'TR' else ('2019-01', '2026-10') if w == 'VA' else ('2014-05', '2026-10')), N_TRIALS) for w in ('TR', 'VA', 'FULL')}
    lgF = LGS[c][(pd.to_datetime(LGS[c]['ent_date']) > FS)]
    clF = lgF[lgF['why'] != 'open_end'].sort_values('pnl', ascending=False)
    gain = float(n.iloc[-1] - n.loc[FS])
    MAIN[c] = dict(metrics=m, costx2={w: mx[w] for w in ('VA', 'FULL')}, block5=mb,
                   block5_loss_VA_pp=(m['VA']['CAGR'] - mb['VA']['CAGR']) * 100, block5_loss_FULL_pp=(m['FULL']['CAGR'] - mb['FULL']['CAGR']) * 100,
                   block5_top=[dict(code=y.code, sleeve=getattr(y, 'sleeve', c), ent=str(pd.Timestamp(y.ent_date).date()), exit=str(pd.Timestamp(y.exit_date).date()),
                                    ret=float(y.ret), pnl=float(y.pnl)) for y in top.itertuples()],
                   top5_FULL=[dict(code=y.code, sleeve=getattr(y, 'sleeve', c), ent=str(pd.Timestamp(y.ent_date).date()), exit=str(pd.Timestamp(y.exit_date).date()),
                                   ret=float(y.ret), pnl=float(y.pnl)) for y in clF.head(5).itertuples()],
                   top5_share_FULL_gain=float(clF.head(5)['pnl'].sum() / gain) if gain else None, top10_share_FULL_gain=float(clF.head(10)['pnl'].sum() / gain) if gain else None,
                   checks=chk, cls=cls, fails=[k for k, v in chk.items() if not v],
                   dsr_sharpe={w: dict(sharpe=rep[w]['sharpe'], dsr=rep[w]['dsr'], calmar=rep[w]['calmar'], CAGR=rep[w]['CAGR'], maxDD=rep[w]['maxDD'],
                                       dd_peak=rep[w]['dd_peak'], dd_trough=rep[w]['dd_trough'], dd_recovered=rep[w]['dd_recovered']) for w in rep},
                   yearly=LB.yearly(n.loc[FS:]))
    del nbk
RES['main'] = MAIN
RES['main_bench'] = dict(yearly=LB.yearly(bench.loc[FS:]), dsr_sharpe={w: LB.window(bench, *ab, N_TRIALS) for w, ab in
                                                                       (('TR', ('2014-05', '2018-12')), ('VA', ('2019-01', '2026-10')), ('FULL', ('2014-05', '2026-10')))})
win5 = MAIN['C']['top5_share_FULL_gain'] < MAIN['E0']['top5_share_FULL_gain'] and MAIN['C']['block5_loss_VA_pp'] < MAIN['E0']['block5_loss_VA_pp']
RES['verdict']['winners_C'] = '較不依賴大贏家' if win5 else '沒有降低'
RES['verdict']['winners_detail'] = {c: dict(top5_share=MAIN[c]['top5_share_FULL_gain'], block5_loss_VA_pp=MAIN[c]['block5_loss_VA_pp']) for c in ('C', 'E0', 'C0', 'Q')}
RES['verdict']['eight_checks'] = {c: dict(cls=MAIN[c]['cls'], fails=MAIN[c]['fails']) for c in CELLS}
log('main 8 checks', {c: (MAIN[c]['cls'], MAIN[c]['fails']) for c in CELLS}, 'winners', RES['verdict']['winners_C'])

# 逐年（Q 贏 0050 年數）、對數差逐年
yb = RES['main_bench']['yearly']
RES['yearly_Q_vs_0050'] = dict(years_win=[y for y, v in MAIN['Q']['yearly'].items() if v > yb[y]], years_lose=[y for y, v in MAIN['Q']['yearly'].items() if v <= yb[y]])


def logdiff_years(a, b_):
    x = (np.log(a) - np.log(b_)).diff().loc[FS:].iloc[1:]
    y = x.groupby(x.index.year).sum() * 100
    return y


ld = {}
for a, b_ in (('C', 'C0'), ('C', 'E0'), ('Q', '0050'), ('CF', 'C0')):
    y = logdiff_years(NV[a], bench if b_ == '0050' else NV[b_])
    ld[f'{a}-{b_}'] = dict(by_year_pp={int(k): float(v) for k, v in y.items()}, n_years_pos=int((y > 0).sum()), n_years_neg=int((y < 0).sum()),
                          years_pos=[int(k) for k in y.index[y > 0]], best_year=int(y.idxmax()), best_year_pp=float(y.max()), total_pp=float(y.sum()))
x = (np.log(NV['C']) - np.log(NV['C0'])).diff().loc[FS:].iloc[1:]
best = ld['C-C0']['best_year']; x2 = x.copy(); x2[x2.index.year == best] = 0.0
alt = NV['C0'].loc[FS:] * np.exp(np.r_[0.0, x2.cumsum().values])
ld['C-C0']['drop_best_FULL_diff_pp'] = (win(alt, *WD['FULL'])['CAGR'] - win(NV['C0'], *WD['FULL'])['CAGR']) * 100
ld['C-C0']['drop_best_VA_diff_pp'] = (win(alt, *WD['VA'])['CAGR'] - win(NV['C0'], *WD['VA'])['CAGR']) * 100
CONC = dict(logdiff=ld)
# 兩半持股重疊、Q 與 E0 最賺 10 筆
def hold_mat(lg):
    H = {}
    for r in lg.itertuples():
        e = int(r.ent_t); x_ = int(r.exit_t) + (1 if r.why == 'open_end' else 0)
        H.setdefault(int(r.j), []).append((e, x_))
    return H


def held_sets(lg, rows):
    H = hold_mat(lg); out = []
    for t in rows:
        out.append({j for j, iv_ in H.items() if any(a <= t < b_ for a, b_ in iv_)})
    return out


rows = list(range(int(np.searchsorted(iv, np.datetime64(FS), side='right')), P.T, 5))
hE = held_sets(R1['E0h'][1], rows); hQ = held_sets(R1['Qh'][1], rows)
ov = [len(a & b_) / len(b_) for a, b_ in zip(hE, hQ) if len(b_)]
ov2 = [len(a & b_) / len(a) for a, b_ in zip(hE, hQ) if len(a)]
CONC['overlap_C_main'] = dict(q_half_also_in_surge=float(np.mean(ov)) if ov else None, surge_half_also_in_q=float(np.mean(ov2)) if ov2 else None, sample_every_5_days=True)
tE = R1['E0'][1]; tQ = R1['Q'][1]
tE = tE[(tE['why'] != 'open_end') & (pd.to_datetime(tE['ent_date']) > FS)].sort_values('pnl', ascending=False).head(10)
tQ = tQ[(tQ['why'] != 'open_end') & (pd.to_datetime(tQ['ent_date']) > FS)].sort_values('pnl', ascending=False).head(10)
HQall = hold_mat(R1['Q'][1]); HEall = hold_mat(R1['E0'][1])
olap = lambda H, j, a, b_: any(not (b2 <= a or a2 >= b_) for a2, b2 in H.get(j, []))
CONC['top10'] = dict(E0=[dict(code=r.code, ent=str(pd.Timestamp(r.ent_date).date()), ret=float(r.ret), in_Q_overlap=bool(olap(HQall, int(r.j), int(r.ent_t), int(r.exit_t)))) for r in tE.itertuples()],
                     Q=[dict(code=r.code, ent=str(pd.Timestamp(r.ent_date).date()), ret=float(r.ret), in_E0_overlap=bool(olap(HEall, int(r.j), int(r.ent_t), int(r.exit_t)))) for r in tQ.itertuples()])
w_ = (R1['E0h'][0] / NV['C'])
CONC['C_surge_half_weight'] = {d: float(w_.loc[:d].iloc[-1]) for d in ('2014-05-16', '2019-01-02', str(IDX[-1].date()))}


def tstats(lg, a, b_):
    x = lg[(lg['why'] != 'open_end') & (pd.to_datetime(lg['ent_date']) > pd.Timestamp(a)) & (pd.to_datetime(lg['ent_date']) <= pd.Timestamp(b_))]
    if not len(x):
        return dict(n=0)
    w = x[x['ret'] > 0]['ret']; l_ = x[x['ret'] <= 0]['ret']
    return dict(n=int(len(x)), win=float((x['ret'] > 0).mean()), avg_win=float(w.mean()) if len(w) else None, avg_loss=float(l_.mean()) if len(l_) else None,
                mean=float(x['ret'].mean()), median=float(x['ret'].median()), hold=float(x['hold_days'].mean()))


SEGT = {'FULL': (FS, IDX[-1]), '2014-05~2015-10': (FS, pd.Timestamp('2015-10-31')), '2015-11~2018': (pd.Timestamp('2015-10-31'), pd.Timestamp('2018-12-31')),
        '2019~2023': (pd.Timestamp('2018-12-31'), pd.Timestamp('2023-12-31')), '2024~': (pd.Timestamp('2023-12-31'), IDX[-1])}
CONC['trade_stats'] = {c: {k: tstats(R1[c][1], a, b_) for k, (a, b_) in SEGT.items()} for c in ('E0', 'Q', 'QF', 'QR')}
RES['concentration'] = CONC
log('concentration', {k: (v['n_years_pos'], v['n_years_neg'], v['best_year']) for k, v in ld.items()}, CONC['overlap_C_main'], CONC['C_surge_half_weight'])

# ================================================================ 選股本身（事件層 f；PX 與 XB，位移 0；扣成本前）
AO = None if DRY else (P.O * P.G / P.C)


def event_level(ds):
    S = qsig(ds, 0)['Q']; FT = FTS[ds]
    rows_ = [x['k'] for x in S['info']]
    out = []
    for i, x in enumerate(S['info']):
        k = x['k']; kq = x['kq']
        e0 = k + 1; e1 = min(rows_[i + 1] + 1, P.T - 1) if i + 1 < len(rows_) else P.T - 1
        if e0 >= P.T - 1:
            continue
        w, sc, _ = q_scores(P, FT, U, kq, k, 'perp')
        if DRY:
            r = RNG.normal(0.02, 0.15, len(w)); b50 = float(RNG.normal(0.02, 0.08))
        else:
            r = AO[e1, w] / AO[e0, w] - 1; b50 = float(P.E50O[e1] / P.E50O[e0] - 1)
        ok = np.isfinite(r)
        w, r = w[ok], r[ok]
        s = sc[w]
        o = np.argsort(-s, kind='stable')
        top10 = r[o[:10]].mean(); q5 = r[o[:max(1, len(o) // 5)]].mean(); allm = r.mean()
        ic = pd.Series(s).rank().corr(pd.Series(r).rank())
        out.append(dict(fq=x['fq'], sig_date=x['sig_date'], n=int(len(w)), top10=float(top10), top20pct=float(q5), all=float(allm), e0050=b50,
                        top10_minus_all=float(top10 - allm), top20pct_minus_all=float(q5 - allm), top10_minus_0050=float(top10 - b50), top20pct_minus_0050=float(q5 - b50),
                        all_minus_0050=float(allm - b50), ic=float(ic)))
    df = pd.DataFrame(out)
    tt = lambda v: float(v.mean() / (v.std(ddof=1) / np.sqrt(len(v)))) if len(v) > 2 else float('nan')
    cols = ('top10_minus_all', 'top20pct_minus_all', 'ic', 'top10_minus_0050', 'top20pct_minus_0050', 'all_minus_0050')
    summ = {'all': {c: dict(mean=float(df[c].mean()), t=tt(df[c]), n=int(len(df))) for c in cols}}
    for nm, m in (('2014-05~2015-10', df['sig_date'] < '2015-11-01'), ('2015-11~2018', (df['sig_date'] >= '2015-11-01') & (df['sig_date'] < '2019-01-01')),
                  ('2019~2023', (df['sig_date'] >= '2019-01-01') & (df['sig_date'] < '2024-01-01')), ('2024~', df['sig_date'] >= '2024-01-01')):
        summ[nm] = {c: dict(mean=float(df.loc[m, c].mean()) if m.any() else None, t=tt(df.loc[m, c]), n=int(m.sum())) for c in cols}
    return dict(summary=summ, per_quarter=out)


RES['stock_selection'] = {ds: event_level(ds) for ds in ('PX', 'XB')}
del AO; gc.collect()
log('stock selection PX', {k: {c: (round(v[c]['mean'] * 100, 2) if v[c]['mean'] is not None and c != 'ic' else (round(v[c]['mean'], 3) if v[c]['mean'] is not None else None),
                                  round(v[c]['t'], 2) if v[c]['t'] == v[c]['t'] else None) for c in ('top20pct_minus_all', 'top10_minus_0050', 'ic')}
                           for k, v in RES['stock_selection']['PX']['summary'].items()})

# ---------------------------------------------------------------- 存檔
RES['acceptance'] = ACC
RES['paths'] = OUTS
RES['hook_warnings'] = '不適用（本題沒有掛勾）'
RES['meta'] = dict(runtime_s=round(time.time() - T0, 1), maxrss_mb=rss_mb(), finished=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
(OUT / 'results.json').write_text(json.dumps(RES, ensure_ascii=False, indent=1, default=str))
nm = pd.DataFrame({**{c: NV[c] for c in CELLS}, 'E0_half': R1['E0h'][0], 'Q_half': R1['Qh'][0], 'QF_half': R1['QFh'][0], '0050': bench})
nm.round(2).to_csv(OUT / 'nav_main.csv.gz', index_label='date')
pd.DataFrame(NAVP).round(2).to_csv(OUT / 'nav_paths_v3.csv.gz', index_label='date')
trs = []
for c in ('E0', 'Q', 'QF', 'QR', 'C', 'CF'):
    x = LGS[c].copy(); x['run'] = c
    if 'sleeve' not in x:
        x['sleeve'] = c
    trs.append(x[['run', 'sleeve', 'code', 'sig_date', 'ent_date', 'exit_date', 'hold_days', 'shares', 'cost', 'proceeds', 'pnl', 'ret', 'why']])
tr_ = pd.concat(trs, ignore_index=True)
for c in ('sig_date', 'ent_date', 'exit_date'):
    tr_[c] = pd.to_datetime(tr_[c]).dt.strftime('%Y-%m-%d')
num = tr_.select_dtypes('number').columns; tr_[num] = tr_[num].round(4)
tr_.to_csv(OUT / 'trades_main.csv.gz', index=False)
log('done', RES['meta'])
LOG.close()
