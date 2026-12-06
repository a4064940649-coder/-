#!/usr/bin/env python3
"""MIX-02 共用程式庫：因子／訊號層級混合策略（多因子交叉＋市場環境適應）。一律 python3 -I -B。
只讀既有檔；本檔不寫任何檔（寫檔由 run.py／dryrun_checks.py 決定）。不連網、不呼叫 git。
引用（只 import、不改）：agents/swing02/swinglib.py（load_prices、load_e50、load_per、load_lists、finish_prices、tick、roll_mean 等）、
agents/long_base_v3/longlib.py（dsr）。規格全部寫在 PREREG.txt；本檔是其程式實作。"""
import sys, math, glob, itertools
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
RS = Path('/home/user/-/research/tw_stock_selection')
RAW = RS / 'raw'
sys.path.insert(0, str(AG / 'swing02'))
import swinglib as SL  # noqa: E402
sys.path.insert(0, str(AG / 'long_base_v3'))
import longlib as LB  # noqa: E402

REV_CSV = Path('/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv')
FIN_LONG = AG / 'o_pead_margin_surprise_low_attention/data/fin_long.parquet'
RATE_FILE = RAW / 'ext_macro' / 'cbc' / '10359_五大銀行存放款利率歷史月資料' / 'A13Rate.csv.gz'

END = pd.Timestamp('2026-10-22')
T0 = pd.Timestamp('2007-12-31')            # 帳戶起始日收盤＝本金；第一個訊號日；2008-01-02 開盤第一次交易
ODD_DATE = pd.Timestamp('2020-10-26')
ANN = 245
CAPITAL = 1e7
FEE, TAX, MINFEE, XSLIP = 0.001425 * 0.28, 0.003, 20.0, 0.003
LIQ_MIN, PX_MIN, NBAR_MIN, CAP_PCT, BAND = 3e7, 10.0, 240, 0.05, 0.25
TRAIN = ('2008-01', '2016-12'); TUNE = ('2017-01', '2019-03'); OOS = ('2019-04', '2026-10'); FULL = ('2008-01', '2026-10')
WF_YEARS = list(range(2012, 2027))
SWITCH_COST = 0.012                       # walk-forward 換格當日一次扣（約全部位來回嚴成本）
REG_NAMES = ('bull', 'range', 'bear')
EXPO = {'E1': (1.0, 1.0, 1.0), 'E2': (1.0, 1.0, 0.5), 'E3': (1.0, 0.5, 0.0), 'E4': (1.0, 1.0, 0.0)}   # 多頭、盤整、空頭的股票曝險

FACTORS = ('T', 'M', 'V', 'G', 'X')       # 趨勢、動能、價值、成長、技術（短期反轉）


# ================================================================ 小工具
def roll_mean(a, n, minp=None):
    return pd.DataFrame(a).rolling(n, min_periods=minp or n).mean().to_numpy()


def roll_max(a, n, minp=None):
    return pd.DataFrame(a).rolling(n, min_periods=minp or n).max().to_numpy()


def pct_rank_rows(X, U):
    """每列（訊號日）在股池 U 內的百分位（0～1，大＝好，平手取平均）；股池外 NaN；股池內缺值 NaN（之後補中性 0.5）。"""
    A = np.where(U, X, np.nan)
    return pd.DataFrame(A).rank(axis=1, pct=True).to_numpy()


# ================================================================ 載入（真實）
def load_rate(IDX):
    a = pd.read_csv(RATE_FILE)
    a = a[a['銀行'] == '第一銀行'][['年月', '定存利率-一年期-機動']].dropna()
    ym = a['年月'].astype(int)
    per = pd.PeriodIndex([pd.Period(year=int(x // 100) + 1911, month=int(x % 100), freq='M') for x in ym])
    s = pd.Series(a['定存利率-一年期-機動'].to_numpy(dtype=float), index=per).sort_index()
    mp = pd.PeriodIndex(IDX, freq='M')
    r = s.reindex(s.index.union(mp.unique())).sort_index().ffill().reindex(mp).to_numpy() / 100.0
    return (1 + r) ** (1 / ANN) - 1, str(s.index.max())


def load_revenue(cols):
    """月營收矩陣（千元），讀法同 s17lib／s71lib.rev_table：同代號同月優先上市（sii）、營收 ≤0 視為缺。index＝Period[M]。"""
    r = pd.read_csv(REV_CSV, dtype={'code': str}, parse_dates=['month'])
    r['pri'] = (r['market'] != 'sii').astype(int)
    r = r.sort_values(['month', 'code', 'pri']).drop_duplicates(['month', 'code'], keep='first')
    Rv = r.pivot(index='month', columns='code', values='revenue_k_twd').sort_index()
    Rv.index = pd.PeriodIndex(Rv.index, freq='M')
    Rv = Rv.reindex(pd.period_range(Rv.index.min(), Rv.index.max(), freq='M')).reindex(columns=list(cols))
    return Rv.where(Rv > 0)


def load_fin(IDX, ci):
    """財報替代成長：fin_long 單季營業利益 opi_s、去年同季 opi_q4、總資產 assets；可得＝filing_dates 中文財報最早上傳日之後（嚴格）的第一個交易日。"""
    f = pd.read_parquet(FIN_LONG, columns=['code', 'y', 'q', 'opi_s', 'assets'])
    f['code'] = f['code'].astype(str); f = f[f['code'].isin(ci)]
    fd = SL._read_parquets([RAW / 'tsd_extra/filing_dates/*/*.parquet'], ['code', 'year', 'season', 'doc_type', 'uploaded_at'])
    fd['code'] = fd['code'].astype(str)
    fd = fd[~fd['doc_type'].astype(str).str.contains('英文')]
    up = fd.groupby(['code', 'year', 'season'], as_index=False)['uploaded_at'].min().rename(columns={'year': 'y', 'season': 'q'})
    pv = f[['code', 'y', 'q', 'opi_s']].copy(); pv['y'] += 1; pv = pv.rename(columns={'opi_s': 'opi_q4'})
    ev = f.merge(pv, on=['code', 'y', 'q'], how='left').merge(up, on=['code', 'y', 'q'], how='inner')
    return finish_fin(ev, IDX, ci)


def finish_fin(ev, IDX, ci):
    ev = ev.dropna(subset=['opi_s', 'opi_q4', 'assets', 'uploaded_at']).copy()
    ev = ev[ev['assets'] > 0]
    ud = pd.to_datetime(ev['uploaded_at']).dt.normalize().values
    s = np.searchsorted(IDX.values, ud, side='right')          # 上傳日之後（嚴格）的第一個交易日
    ok = s < len(IDX)
    ev = ev[ok].copy(); ev['avail'] = s[ok]; ev['j'] = ev['code'].map(ci).astype(int)
    ev['g'] = (ev['opi_s'] - ev['opi_q4']) / ev['assets']
    return ev[['j', 'y', 'q', 'avail', 'g']].reset_index(drop=True)


def load_real():
    D = SL.load_prices()
    IDX, ci = D['IDX'], D['ci']
    D['E50C'], _, _ = SL.load_e50(IDX)
    D['PER'], D['PBR'], D['YLD'], D['per_first'] = SL.load_per(IDX, ci)
    D['DISP_X'], D['FD_X'], D['fd_first'] = SL.load_lists(IDX, ci)
    codes = pd.Series(D['COLS'])
    D['common'] = (codes.str.fullmatch(r'[1-9]\d{3}') & ~codes.str.startswith('91')).to_numpy()
    D['REV'] = load_revenue(D['COLS'])
    D['FIN'] = load_fin(IDX, ci)
    D['RATE'], D['rate_last'] = load_rate(IDX)
    for k in ('VOL', 'VOL0', 'CF', 'CHG', 'AMT'):
        D.pop(k, None)
    return D


# ================================================================ 合成資料（乾跑專用；結構同真實）
def make_synth(seed=5, N=90):
    rng = np.random.default_rng(seed)
    IDX = pd.bdate_range('2007-01-02', END)
    T = len(IDX)
    COLS = np.array([str(1101 + k) for k in range(N - 2)] + ['0050', '9101'])
    mu = rng.normal(0.0002, 0.0004, N); sg = rng.uniform(0.01, 0.03, N)
    r = rng.normal(mu, sg, (T, N))
    C = np.round(20 * np.exp(np.cumsum(r, 0)) * rng.uniform(0.6, 4, N), 2)
    C = np.maximum(C, 1.0)
    O = np.round(np.vstack([C[:1], C[:-1]]) * (1 + rng.normal(0, 0.006, (T, N))), 2)
    MK = np.ones((T, N), np.int8)
    MK[:400, 5] = 0; MK[3000:, 7] = 0; MK[:2000, 9] = 0
    halt = rng.random((T, N)) < 0.003
    C[halt] = np.nan; O[halt] = np.nan
    C[MK == 0] = np.nan; O[MK == 0] = np.nan
    CF = pd.DataFrame(C).ffill().to_numpy()
    prevC = np.vstack([np.full((1, N), np.nan), CF[:-1]])
    CHG = C - prevC
    exd = rng.random((T, N)) < 0.002
    CHG[exd] = C[exd] - prevC[exd] * 0.95
    VOL = rng.uniform(5e5, 8e6, (T, N)); VOL[~np.isfinite(C)] = np.nan
    AMT = VOL * C
    D = dict(IDX=IDX, COLS=COLS, O=O, C=C, VOL=VOL, AMT=AMT, CHG=CHG, MK=MK, INNOV=np.zeros((T, N), bool), info={})
    D = SL.finish_prices(D)
    ci = D['ci']
    D['E50C'] = 50 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, T)))
    pf = np.asarray(IDX >= pd.Timestamp('2012-01-02'))
    PER = rng.uniform(-5, 40, (T, N)); PER[rng.random((T, N)) < 0.1] = np.nan; PER[~pf] = np.nan
    PBR = rng.uniform(0.4, 5, (T, N)); PBR[~pf] = np.nan
    YLD = rng.uniform(0, 8, (T, N)); YLD[~pf] = np.nan
    D.update(PER=PER, PBR=PBR, YLD=YLD, per_first='2012-01-02')
    D['DISP_X'] = rng.random((T, N)) < 0.002; D['FD_X'] = rng.random((T, N)) < 0.001; D['fd_first'] = '2015-01-05'
    D['common'] = np.array([c[0] != '0' and not c.startswith('91') for c in COLS])
    mp = pd.period_range('2005-01', '2026-09', freq='M')
    lr = np.cumsum(rng.normal(0.005, 0.08, (len(mp), N)), 0) + 10
    REV = pd.DataFrame(np.exp(lr), index=mp, columns=list(COLS))
    REV.iloc[rng.random(REV.shape) < 0.02] = np.nan
    D['REV'] = REV
    rows = []
    for j in range(N - 2):
        for y in range(2013, 2027):
            for q in (1, 2, 3, 4):
                dl = pd.Timestamp(y + (q == 4), {1: 5, 2: 8, 3: 11, 4: 3}[q], {1: 15, 2: 14, 3: 14, 4: 31}[q])
                if dl > END:
                    continue
                rows.append((COLS[j], y, q, rng.normal(1e8, 5e7), 1e10, dl - pd.Timedelta(days=int(rng.integers(0, 40)))))
    ev = pd.DataFrame(rows, columns=['code', 'y', 'q', 'opi_s', 'assets', 'uploaded_at'])
    pv = ev[['code', 'y', 'q', 'opi_s']].copy(); pv['y'] += 1; pv = pv.rename(columns={'opi_s': 'opi_q4'})
    D['FIN'] = finish_fin(ev.merge(pv, on=['code', 'y', 'q'], how='left'), IDX, ci)
    D['RATE'] = np.full(T, (1.01) ** (1 / ANN) - 1); D['rate_last'] = 'synthetic'
    for k in ('VOL', 'VOL0', 'CF', 'CHG', 'AMT'):
        D.pop(k, None)
    return D


# ================================================================ 訊號日、股池、因子、環境
def signal_days(IDX):
    """每月最後一個交易日（含 2007-12-31；不含資料最後一個月 2026-10，因其月底不在資料內）。回傳 int 陣列。"""
    s = pd.Series(np.arange(len(IDX)), index=IDX)
    s = s[(IDX >= T0)]
    last = s.groupby(IDX[IDX >= T0].to_period('M')).max()
    last = last[last.index < pd.Period(END, 'M')]
    return last.to_numpy()


def prepare(D):
    """在每個月底訊號日算出：股池、各因子定義的股池內百分位、環境、20 日均成交值。回傳 P（dict）。"""
    IDX, G = D['IDX'], D['G']
    S = signal_days(IDX)
    amt60 = roll_mean(D['AMT0'], 60)
    U = (D['MK'] == 1) & D['common'][None, :] & ~D['INNOV'] & D['has'] & (D['C'] >= PX_MIN) & (amt60 >= LIQ_MIN) & (D['nbar'] >= NBAR_MIN)
    U &= ~D['DISP_X'] & ~D['FD_X']
    U = np.nan_to_num(U, nan=0).astype(bool)[S]
    adv20 = roll_mean(D['AMT0'], 20)[S]
    Gs = G[S]
    raw = {}
    for L in (60, 120, 200):
        raw[f'T{L}'] = Gs / roll_mean(G, L)[S] - 1
    raw['M52'] = Gs / roll_max(G, 250, 240)[S]
    Gsh = lambda k: np.vstack([np.full((k, G.shape[1]), np.nan), G[:-k]])[S]
    raw['M61'] = Gsh(21) / Gsh(126) - 1
    raw['X20'] = -(Gs / Gsh(20) - 1)
    # 價值：E/P、B/P、殖利率百分位平均（三者都缺＝不可得）
    PER, PBR, YLD = D['PER'][S], D['PBR'][S], D['YLD'][S]
    have = np.isfinite(PER) | np.isfinite(PBR) | np.isfinite(YLD)
    EP = np.where(np.isfinite(PER), np.where(PER > 0, 1 / np.where(PER > 0, PER, 1), 0.0), np.where(have, 0.0, np.nan))
    BP = np.where(np.isfinite(PBR) & (PBR > 0), 1 / np.where(PBR > 0, PBR, 1), np.where(have, 0.0, np.nan))
    DY = np.where(np.isfinite(YLD), YLD, np.where(have, 0.0, np.nan))
    Uv = U & have
    v = (pct_rank_rows(EP, Uv) + pct_rank_rows(BP, Uv) + pct_rank_rows(DY, Uv)) / 3
    # 成長（營收）：訊號月 P 用 P−1、P−2、P−3 三個月合計 ÷ 去年同三個月合計（取 log）；分子月份在 2013 年記缺（IFRS 斷點，同 SURGE MASK 慣例）
    Rv = D['REV']; months = pd.PeriodIndex(IDX[S], freq='M')
    A = Rv.to_numpy(float); pidx = {p: i for i, p in enumerate(Rv.index)}
    gr = np.full(Gs.shape, np.nan)
    for k, p in enumerate(months):
        m = p - 1
        need = [m - 2, m - 1, m, m - 14, m - 13, m - 12]
        if not all(x in pidx for x in need) or any(x.year == 2013 for x in (m - 2, m - 1, m)):
            continue
        a = A[[pidx[x] for x in need]]
        with np.errstate(invalid='ignore', divide='ignore'):
            gr[k] = np.log(a[:3].sum(0) / a[3:].sum(0))
        gr[k][~np.all(np.isfinite(a), axis=0)] = np.nan
    # 成長（財報替代）：訊號日已可得的最新一季（可得後 200 個交易日內）營業利益年增 ÷ 總資產
    F = D['FIN'].sort_values('avail')
    gf = np.full(Gs.shape, np.nan)
    for k, s in enumerate(S):
        x = F[(F['avail'] <= s) & (F['avail'] > s - 200)]
        if len(x):
            x = x.drop_duplicates('j', keep='last')
            gf[k, x['j'].to_numpy()] = x['g'].to_numpy()
    raw['GR'] = gr; raw['GF'] = gf
    R = {k: pct_rank_rows(raw[k], U) for k in raw}
    R['V'] = np.where(U, v, np.nan)
    # 環境（0050 含息收盤；訊號日當天收盤可得）
    e = D['E50C']; ma200 = pd.Series(e).rolling(200, min_periods=200).mean().to_numpy()
    r60 = e / np.r_[np.full(60, np.nan), e[:-60]] - 1
    reg_daily = np.where((e > ma200) & (r60 > 0), 0, np.where((e < ma200) & (r60 < 0), 2, 1))
    reg_daily[~(np.isfinite(ma200) & np.isfinite(r60))] = 1
    P = dict(S=S, U=U, R=R, adv20=adv20, reg=reg_daily[S], reg_daily=reg_daily,
             avail=dict(V=np.isfinite(R['V']).any(1), GR=np.isfinite(R['GR']).any(1), GF=np.isfinite(R['GF']).any(1)),
             nU=U.sum(1))
    return P


def fac_key(f, cfg):
    return {'T': f"T{cfg.get('L', 120)}", 'M': cfg.get('mom', 'M52'), 'V': 'V', 'G': cfg.get('gr', 'GR'), 'X': 'X20'}[f]


def composite(P, facs, cfg):
    """等權排名合成：各因子股池內百分位（缺值補 0.5）平均。"""
    U = P['U']
    acc = np.zeros(U.shape)
    for f in facs:
        r = P['R'][fac_key(f, cfg)]
        acc += np.where(np.isfinite(r), r, 0.5)
    return np.where(U, acc / len(facs), np.nan)


def cascade(P, cfg):
    """條件串接：G > L 日均線 → 篩選因子百分位 ≥ 0.5（缺值補 0.5＝保留；該月全股池都缺＝不篩）→ 依動能排序。"""
    U = P['U']
    keep = U & P['Tpos'][cfg['L']]
    if cfg['screen'] == 'V':
        sc = P['R']['V']
    elif cfg['screen'] == 'G':
        sc = P['R'][cfg.get('gr', 'GR')]
    else:
        a = P['R']['V']; b = P['R'][cfg.get('gr', 'GR')]
        sc = (np.where(np.isfinite(a), a, 0.5) + np.where(np.isfinite(b), b, 0.5)) / 2
        sc = np.where(np.isfinite(a) | np.isfinite(b), sc, np.nan)
    scf = np.where(np.isfinite(sc), sc, 0.5)
    keep &= scf >= 0.5
    m = P['R'][cfg['mom']]
    return np.where(keep & np.isfinite(m), m, np.nan)


def add_trend_sign(D, P):
    """條件串接用：訊號日 G 是否在 L 日均線之上（原始值，不是百分位）。"""
    G = D['G']; S = P['S']
    P['Tpos'] = {L: np.nan_to_num(G[S] / roll_mean(G, L)[S] - 1 > 0, nan=0).astype(bool) for L in (60, 120, 200)}


# ================================================================ 引擎（月／季換股、日頻估值、開盤成交）
def tick(p):
    return SL.tick(p)


def simulate(D, P, scores, N, reb='M', expo=(1.0, 1.0, 1.0), cost_k=1.0, capital=CAPITAL, ban=None, keep_log=True):
    """scores：(len(S), Ncol) 分數（大＝好，NaN＝不選）。在訊號日 s 收盤決定、s+1 開盤成交。
    ban：{j: [(t_start, t_end), ...]} 該期間內不得新買（D4 用）。回傳 dict(nav, cash 序列, trades, stats)。"""
    IDX = D['IDX']; Tn = len(IDX)
    O, C, REF, R, has = D['O'], D['C'], D['REF'], D['R'], D['has']
    LU, LD, RATE = D['LIMUP'], D['LIMDN'], D['RATE']
    S = P['S']; qmask = np.ones(len(S), bool)
    if reb == 'Q':
        qmask = np.array([IDX[s].month in (3, 6, 9, 12) for s in S])
    exec_of = {}
    for k, s in enumerate(S):
        if qmask[k] and s + 1 < Tn:
            exec_of[s + 1] = k
    last_has = np.full(has.shape[1], -1)
    hh = np.where(has.any(0))[0]
    last_has[hh] = has.shape[0] - 1 - np.argmax(has[::-1, hh], axis=0)
    t0 = int(np.searchsorted(IDX.values, np.datetime64(T0)))
    feek, minfee, taxk = FEE * cost_k, MINFEE * cost_k, TAX * cost_k
    cash = capital
    pos = {}                     # j -> value（收盤估值）
    epi = {}                     # j -> [entry_t, cost_in, proceeds_out]
    pending = set()
    nav = np.full(Tn, np.nan); nav[t0] = capital
    costd = np.zeros(Tn); buyd = np.zeros(Tn)
    stock_frac = np.full(Tn, np.nan); stock_frac[t0] = 0.0
    trades = []
    tot_cost = 0.0; tot_buy = 0.0; tot_sell = 0.0

    def slip(o):
        return (0.5 * tick(o) / o + XSLIP) * cost_k

    def lot(t):
        return 1 if IDX[t] >= ODD_DATE else 1000

    def sell(t, j, vo, frac=1.0):
        nonlocal cash, tot_cost, tot_sell
        o = O[t, j]
        v = vo * frac
        if frac < 1.0:
            lt = lot(t)
            sh = math.floor(v / o / lt) * lt
            v = min(vo, sh * o)
            if v <= 0:
                return vo
        sr = slip(o) if np.isfinite(o) and o > 0 else XSLIP * cost_k
        gross = v * (1 - sr)
        fee = max(minfee, gross * feek); tax = gross * taxk
        net = max(0.0, gross - fee - tax)
        cash += net; tot_cost += v - net; tot_sell += v
        epi[j][2] += net
        rest = vo - v
        if rest <= 1e-6:
            e = epi.pop(j)
            trades.append((e[0], t, j, e[1], e[2]))
            return 0.0
        return rest

    def buy(t, j, amt):
        nonlocal cash, tot_cost, tot_buy
        o = O[t, j]; sr = slip(o); px = o * (1 + sr); lt = lot(t)
        sh = math.floor(amt / px / lt) * lt
        if sh <= 0:
            return 0.0
        notional = sh * px; fee = max(minfee, notional * feek)
        if notional + fee > cash:
            sh = math.floor((cash - minfee) / px / (1 + feek) / lt) * lt
            if sh <= 0:
                return 0.0
            notional = sh * px; fee = max(minfee, notional * feek)
        cash -= notional + fee
        val = sh * o
        tot_cost += notional + fee - val; tot_buy += notional
        if j not in epi:
            epi[j] = [t, 0.0, 0.0]
        epi[j][1] += notional + fee
        return val

    def can_buy(t, j):
        o = O[t, j]
        if not (np.isfinite(o) and o > 0):
            return False
        if np.isfinite(LU[t, j]) and o >= LU[t, j] - 1e-9:
            return False
        if ban is not None and j in ban:
            for a, b in ban[j]:
                if a <= t <= b:
                    return False
        return True

    def can_sell(t, j):
        o = O[t, j]
        if not (np.isfinite(o) and o > 0):
            return False
        if np.isfinite(LD[t, j]) and o <= LD[t, j] + 1e-9:
            return False
        return True

    for t in range(t0 + 1, Tn):
        c_prev, b_prev = tot_cost, tot_buy
        # 1) 開盤估值
        vo = {}
        for j, v in pos.items():
            o = O[t, j]
            vo[j] = v * o / REF[t, j] if (np.isfinite(o) and o > 0 and np.isfinite(REF[t, j]) and REF[t, j] > 0) else v
        # 2) 下市結清（之後再也沒有成交）
        for j in list(vo):
            if t > last_has[j]:
                v = vo.pop(j)
                gross = v; fee = max(minfee, gross * feek); tax = gross * taxk
                net = max(0.0, gross - fee - tax); cash += net; tot_cost += v - net; tot_sell += v
                epi[j][2] += net; e = epi.pop(j); trades.append((e[0], t, j, e[1], e[2]))
                pending.discard(j)
        # 3) 先前賣不掉的部位
        for j in list(pending):
            if j in vo and can_sell(t, j):
                rest = sell(t, j, vo[j]); vo.pop(j); pending.discard(j)
            elif j not in vo:
                pending.discard(j)
        # 4) 換股
        if t in exec_of:
            k = exec_of[t]; s = S[k]
            f = expo[P['reg'][k]]
            sc = scores[k]
            ok = np.isfinite(sc)
            order = np.where(ok)[0][np.argsort(-sc[ok], kind='stable')]
            desired = []
            for j in order:
                if len(desired) >= N:
                    break
                if (j in vo and j not in pending) or can_buy(t, j):
                    desired.append(j)
            dset = set(desired)
            navo = cash + sum(vo.values())
            tgt = f * navo / N if N > 0 else 0.0
            for j in list(vo):
                if j not in dset or tgt <= 0:
                    if can_sell(t, j):
                        sell(t, j, vo[j]); vo.pop(j)
                    else:
                        pending.add(j)
            for j in list(vo):
                if j in pending:
                    continue
                if vo[j] > (1 + BAND) * tgt and can_sell(t, j):
                    vo[j] = sell(t, j, vo[j], frac=(vo[j] - tgt) / vo[j])
                    if vo[j] <= 0:
                        vo.pop(j)
            buys = []
            for j in desired:
                cur = vo.get(j, 0.0)
                if j in pending:
                    continue
                if cur == 0.0 or cur < (1 - BAND) * tgt:
                    if can_buy(t, j):
                        amt = min(tgt - cur, CAP_PCT * P['adv20'][k, j] if np.isfinite(P['adv20'][k, j]) else 0.0)
                        if amt > 0:
                            buys.append((j, amt))
            need = sum(a for _, a in buys) * (1 + 0.01 * cost_k)
            scale = min(1.0, max(0.0, cash) / need) if need > 0 else 1.0
            for j, a in buys:
                val = buy(t, j, a * scale)
                if val > 0:
                    vo[j] = vo.get(j, 0.0) + val
        # 5) 收盤估值
        newpos = {}
        for j, v in vo.items():
            o = O[t, j]
            if np.isfinite(o) and o > 0 and has[t, j]:
                newpos[j] = v * C[t, j] / o
            else:
                newpos[j] = v * (1 + R[t, j]) if not (np.isfinite(o) and o > 0) else v
        pos = newpos
        cash *= (1 + RATE[t])
        sv = sum(pos.values())
        nav[t] = cash + sv
        stock_frac[t] = sv / nav[t] if nav[t] > 0 else 0.0
        costd[t] = tot_cost - c_prev; buyd[t] = tot_buy - b_prev
    # 期末未出場部位：以期末估值記錄（open episode）
    open_eps = [(e[0], Tn - 1, j, e[1], e[2] + pos.get(j, 0.0)) for j, e in epi.items()]
    tr = pd.DataFrame(trades + open_eps, columns=['t_in', 't_out', 'j', 'cost', 'proceeds'])
    tr['closed'] = [True] * len(trades) + [False] * len(open_eps)
    s_nav = pd.Series(nav[t0:], index=IDX[t0:])
    return dict(nav=s_nav, frac=pd.Series(stock_frac[t0:], index=IDX[t0:]), trades=tr,
                costd=pd.Series(costd[t0:], index=IDX[t0:]), buyd=pd.Series(buyd[t0:], index=IDX[t0:]),
                tot_cost=tot_cost, tot_buy=tot_buy, tot_sell=tot_sell)


# ================================================================ 成績
def window(nav, a, b):
    pa, pb = pd.Period(a, 'M'), pd.Period(b, 'M')
    idx = nav.index
    w = (idx >= pa.to_timestamp()) & (idx <= pb.to_timestamp(how='end'))
    pos = np.where(w)[0]
    if len(pos) == 0:
        return None
    i0 = max(pos[0] - 1, 0)
    return nav.iloc[i0:pos[-1] + 1]


def stats(nav, a, b, n_trials=None):
    x = window(nav, a, b)
    r = x.pct_change().dropna()
    n = len(r)
    cagr = float((x.iloc[-1] / x.iloc[0]) ** (ANN / n) - 1) if n > 0 else float('nan')
    sd = r.std()
    sh = float(r.mean() / sd * math.sqrt(ANN)) if sd > 0 else float('nan')
    dd = float((x / x.cummax() - 1).min())
    out = dict(cagr=cagr, mdd=dd, sharpe=sh, vol=float(sd * math.sqrt(ANN)), n=n)
    if n_trials:
        sk = float(r.skew()); ku = float(r.kurt() + 3)
        out['dsr'] = LB.dsr(sh, n, n_trials, skew=sk, kurt=ku)
    return out


def sharpe_r(r):
    r = np.asarray(r, float); r = r[np.isfinite(r)]
    if len(r) < 3 or r.std(ddof=1) == 0:
        return float('nan')
    return float(r.mean() / r.std(ddof=1) * math.sqrt(ANN))


def monthly_returns(nav):
    m = nav.resample('ME').last()
    return m.pct_change()


def pbo_cscv(M, S=16):
    """CSCV（Bailey et al.）：M＝(T 期, K 策略) 報酬矩陣；切 S 塊；回傳 PBO 與 logit 分布摘要。指標＝期間平均÷標準差。"""
    M = np.asarray(M, float)
    T, K = M.shape
    blocks = np.array_split(np.arange(T), S)
    lam = []
    for comb in itertools.combinations(range(S), S // 2):
        tr = np.concatenate([blocks[i] for i in comb]); te = np.concatenate([blocks[i] for i in range(S) if i not in comb])
        def sr(idx):
            x = M[idx]; sd = x.std(0, ddof=1)
            return np.where(sd > 0, x.mean(0) / np.where(sd > 0, sd, 1), -np.inf)
        a, b = sr(tr), sr(te)
        best = int(np.argmax(a))
        rk = (b < b[best]).sum() + 0.5 * ((b == b[best]).sum() - 1) + 1     # 1..K
        w = rk / (K + 1)
        lam.append(math.log(w / (1 - w)))
    lam = np.array(lam)
    return dict(pbo=float((lam <= 0).mean()), n_splits=len(lam), logit_median=float(np.median(lam)), S=S, K=K, T=T)


def regime_table(r_s, r_b, lab):
    """r_s、r_b：日報酬（同 index）；lab：同 index 的環境代碼（前一日收盤判定）。回傳每個環境的年化、MDD（串接環境日）、Sharpe、日勝率、對 0050 日勝率。"""
    out = {}
    for c, nm in enumerate(REG_NAMES):
        m = lab == c
        if m.sum() < 5:
            out[nm] = None
            continue
        a, b = r_s[m], r_b[m]
        def st(x):
            g = np.cumprod(1 + x); n = len(x)
            return dict(cagr=float(g[-1] ** (ANN / n) - 1), mdd=float((np.r_[1, g] / np.maximum.accumulate(np.r_[1, g]) - 1).min()),
                        sharpe=sharpe_r(x), win_day=float((x > 0).mean()))
        out[nm] = dict(days=int(m.sum()), strat=st(a), e50=st(b), beat_e50_day=float((a > b).mean()))
    return out
