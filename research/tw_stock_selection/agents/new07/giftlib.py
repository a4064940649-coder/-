#!/usr/bin/env python3
"""NEW-07 共用程式庫：內部人「贈與」事前申報後買進（事件型）。一律 python3 -I -B。
價格面板、引擎、成績單全部沿用 agents/new04/evlib.py（本資料夾 evlib_orig_copy.py 為原樣複本，sha256 4a00b18e…，dryrun_checks 核對；不改一字）。
本檔只新增：贈與事件解析 parse_gifts()／load_gifts()、股池 universe()（60 日均成交值 ≥ 3,000 萬）、訊號 sig_gift()（格條件、365 日去重、排序值）、
合成贈與事件 make_synth()（乾跑專用）。規則全文在 PREREG.txt。只讀既有檔；不寫檔；不連網；不呼叫 git。"""
import sys, glob
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import evlib_orig_copy as E  # noqa: E402

RAW = Path('/home/user/-/research/tw_stock_selection/raw')
META = RAW / 'ext_ownership/upstream_tsd/data/meta'
LIQ_MIN = 3e7          # 60 日均成交值 ≥ 3,000 萬
NBAR_MIN = 60
SLOTS = 20
CAPITAL = 1e7
BIG_PCT = 0.05         # 占股本 ≥ 0.05%
MULTI_N = 2            # 30 日內 ≥ 2 位不同申報人
MULTI_DAYS = 30
DEDUP_DAYS = 365
STOP_NONE = 1.0
MIN_TRAIN_TRADES = 40
CELLS = {'ALL_H60': ('ALL', 60), 'ALL_H120': ('ALL', 120), 'ALL_H250': ('ALL', 250),
         'BIG_H120': ('BIG', 120), 'BIG_H250': ('BIG', 250), 'MULTI_H120': ('MULTI', 120)}


# ================================================================ 贈與事件
def parse_gifts(P, FH):
    """P：事前申報原始列（欄 market、declare_date、stock_id、method、plan_own、plan_trust、holder_key）；FH：股本快照（date、code、issued_shares；上市）。
    回傳事件表 (stock_id, declare_date, q, n_holder, issued_shares, sh_date, pct, n30)。"""
    P = P[(P['market'] == 'sii') & P['stock_id'].astype(str).str.fullmatch(r'\d{4}', na=False)].copy()
    P = P[P['method'].fillna('') == 'gift'].copy()
    P['declare_date'] = pd.to_datetime(P['declare_date'])
    P['q'] = P['plan_own'].fillna(0).astype(float) + P['plan_trust'].fillna(0).astype(float)
    G = P.groupby(['stock_id', 'declare_date']).agg(q=('q', 'sum'), n_holder=('holder_key', 'nunique')).reset_index()
    # n30：[d−30, d] 內不同 holder_key（只用 d 以前已申報）
    rows = P[['stock_id', 'declare_date', 'holder_key']].drop_duplicates()
    n30 = {}
    for c, g in rows.groupby('stock_id'):
        dd = g['declare_date'].to_numpy(); hk = g['holder_key'].to_numpy()
        for d in np.unique(dd):
            m = (dd >= d - np.timedelta64(MULTI_DAYS, 'D')) & (dd <= d)
            n30[(c, pd.Timestamp(d))] = len(set(hk[m]))
    G['n30'] = [n30[(c, d)] for c, d in zip(G['stock_id'], G['declare_date'])]
    # pct：嚴格早於申報日的最近股本快照
    FH = FH.sort_values('date')
    G = G.sort_values('declare_date')
    G = pd.merge_asof(G, FH[['date', 'code', 'issued_shares']].rename(columns={'date': 'sh_date', 'code': 'stock_id'}),
                      left_on='declare_date', right_on='sh_date', by='stock_id', allow_exact_matches=False)
    G['pct'] = G['q'] / G['issued_shares'] * 100
    return G.sort_values(['stock_id', 'declare_date']).reset_index(drop=True)


def load_gifts():
    fs = sorted(glob.glob(str(META / 'insider_predeclare/insider_predeclare_*.csv.gz')))
    P = pd.concat([pd.read_csv(f, dtype={'stock_id': str, 'holder_key': str},
                               usecols=['market', 'declare_date', 'stock_id', 'method', 'plan_own', 'plan_trust', 'holder_key']) for f in fs], ignore_index=True)
    fh = []
    for f in sorted(glob.glob(str(META / 'foreign_holding/foreign_holding_*.csv.gz'))):
        d = pd.read_csv(f, dtype={'stock_id': str}, usecols=['date', 'market', 'stock_id', 'issued_shares'])
        fh.append(d[(d['market'] == 'twse') & (d['issued_shares'] > 0)])
    fh = pd.concat(fh, ignore_index=True).rename(columns={'stock_id': 'code'}); fh['date'] = pd.to_datetime(fh['date'])
    return parse_gifts(P, fh[['date', 'code', 'issued_shares']])


# ================================================================ 股池
def universe(D):
    amt60 = E.roll_mean(D['AMT0'], 60)
    U = (D['MK'] == 1) & D['common'][None, :] & ~D['INNOV'] & D['has'] & (amt60 >= LIQ_MIN) & (D['nbar'] >= NBAR_MIN)
    U &= ~D['DISP_X'] & ~D['FD_X']
    return np.nan_to_num(U, nan=0).astype(bool)


# ================================================================ 訊號
def cond_mask(G, cond):
    if cond == 'ALL':
        return np.ones(len(G), bool)
    if cond == 'BIG':
        return (G['pct'] >= BIG_PCT).to_numpy()
    if cond == 'MULTI':
        return (G['n30'] >= MULTI_N).to_numpy()
    raise ValueError(cond)


def map_events(D, U, G):
    """每個事件：進場日索引 e（申報日之後第一個交易日）、訊號日 t＝e−1、欄 j、是否在股池。"""
    IDX, ci = D['IDX'], D['ci']
    e = np.searchsorted(IDX.values, G['declare_date'].values.astype('datetime64[ns]'), side='right')
    j = np.array([ci.get(c, -1) for c in G['stock_id']])
    ok = (j >= 0) & (e >= 1) & (e < len(IDX))
    t = np.where(ok, e - 1, -1)
    inu = np.zeros(len(G), bool)
    inu[ok] = U[t[ok], j[ok]]
    out = G.copy(); out['e'] = np.where(ok, e, -1); out['t'] = t; out['j'] = j; out['in_universe'] = inu
    out['entry_date'] = pd.NaT
    out.loc[ok, 'entry_date'] = IDX[e[ok]]
    return out


def sig_gift(D, U, G, cond):
    """回傳 sig、rank、明細（含 cond、kept）。去重：格條件＋股池內事件，同公司距上一保留事件 ≤ 365 日曆日者丟掉。"""
    T, N = len(D['IDX']), len(D['ci'])
    M = map_events(D, U, G)
    M['cond'] = cond_mask(M, cond)
    cand = M[M['cond'] & M['in_universe']].sort_values(['stock_id', 'declare_date'], kind='mergesort')
    keep, last = [], {}
    for i, c, d in zip(cand.index, cand['stock_id'], cand['declare_date']):
        p = last.get(c)
        if p is None or (d - p).days > DEDUP_DAYS:
            keep.append(i); last[c] = d
    M['kept'] = False; M.loc[keep, 'kept'] = True
    sig = np.zeros((T, N), bool); rank = np.full((T, N), np.nan)
    K = M[M['kept']]
    for t, j, p, d, e in zip(K['t'], K['j'], K['pct'], K['declare_date'], K['e']):
        assert D['IDX'][e] > d, '前視：進場日不晚於申報日'
        sig[t, j] = True
        rank[t, j] = p if np.isfinite(p) else -1e9
    return sig, rank, M


def load_real():
    D = E.load_real()
    D['GIFT'] = load_gifts()
    return D


# ================================================================ 合成資料（乾跑專用）
def make_synth(seed=17):
    """NEW-04 合成面板（E.make_synth：合成價格、減資、0050、處置）＋合成贈與申報原始列（含應排除的雜訊列）＋合成股本快照。"""
    D = E.make_synth(seed=7, N=60)
    rng = np.random.default_rng(seed)
    IDX = D['IDX']; COLS = [c for c in D['COLS'] if c[0] != '0' and not c.startswith('91')]
    rows = []
    for k in range(1800):
        c = str(rng.choice(COLS)); d = IDX[int(rng.integers(0, len(IDX)))] + pd.Timedelta(days=int(rng.integers(0, 3)))
        nh = int(rng.integers(1, 4))
        for h in range(nh):
            rows.append(('sii', str(d.date()), c, 'gift', float(rng.integers(1, 300)) * 1000, 0.0 if rng.random() < 0.8 else 5000.0, f'h{c}{int(rng.integers(0, 6))}'))
    # 雜訊列（應全部被排除）
    for k in range(300):
        c = str(rng.choice(COLS)); d = IDX[int(rng.integers(0, len(IDX)))]
        typ = rng.integers(0, 4)
        if typ == 0:
            rows.append(('otc', str(d.date()), c, 'gift', 1e6, 0.0, 'x1'))
        elif typ == 1:
            rows.append(('sii', str(d.date()), c, 'general', 1e6, 0.0, 'x2'))
        elif typ == 2:
            rows.append(('sii', str(d.date()), c, 'trust', 1e6, 0.0, 'x3'))
        else:
            rows.append(('sii', str(d.date()), '00' + c[:3], 'gift', 1e6, 0.0, 'x4'))
    P = pd.DataFrame(rows, columns=['market', 'declare_date', 'stock_id', 'method', 'plan_own', 'plan_trust', 'holder_key'])
    D['SYN_P'] = P
    D['GIFT'] = parse_gifts(P, D['SYN']['shares'].copy())
    return D
