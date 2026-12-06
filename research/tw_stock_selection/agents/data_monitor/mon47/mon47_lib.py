#!/usr/bin/env python3
"""MON-47 監控員自寫程式庫（稽核 MIX-03）。一律 python3 -I -B。只讀資料，不寫被檢查的檔。
不 import 任何研究員程式（mix03lib／run／posthoc／mix02_mixlib_copy／new06_mlib_copy／swinglib／longlib 等）。
資料層、因子、MIX-02 子帳戶規則：抄自監控組 MON-46 自寫的 mon46_lib.py（監控員程式，非研究員程式；MON-46 已證明與 MIX-02 逐日差 ≤1.6e-9），
在本檔內複製（不 import），以便 mon47 自成一體。
GAPUP 訊號、NEW-06 兩資產引擎、MIX-03 單一帳戶組合引擎：依 MIX-03 PREREG 第三～五節、NEW-06 PREREG 第四～五節文字自寫。"""
import glob, math
from pathlib import Path
from statistics import NormalDist
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection'); RAW = RS / 'raw'; AG = RS / 'agents'
CACHE = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont')
REV_CSV = Path('/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv')
E50_FILE = AG / 's75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
MONEY_FILE = RAW / 'ext_macro/cbc/6024_貨幣總計數/EF17M01.csv.gz'
A13 = RAW / 'ext_macro/cbc/10359_五大銀行存放款利率歷史月資料/A13Rate.csv.gz'
END = pd.Timestamp('2026-10-22'); T0 = pd.Timestamp('2007-12-31'); ODD = pd.Timestamp('2020-10-26'); LIMCUT = pd.Timestamp('2015-06-01')
ANN = 245; CAP0 = 1e7
FEE, TAX, MINFEE, XS = 0.001425 * 0.28, 0.003, 20.0, 0.003        # 股票（MIX-02 PREREG）
EFEE, EMIN, ETAX, ESLIP = 0.001425 * 0.28, 20.0, 0.001, 0.001     # 0050（NEW-06 PREREG）
THR = 0.02
TRAIN = ('2008-01', '2016-12'); TUNE = ('2017-01', '2019-03'); OOS = ('2019-04', '2026-10'); FULL = ('2008-01', '2026-10')
WINS = dict(train=TRAIN, tune=TUNE, oos=OOS, full=FULL)
CELLS = {'H_CASH': ((1, 0), (0, 0)), 'H_E50': ((1, 0), (0, 1)), 'H_HALF': ((1, 0), (.5, 0)), 'H_E50H': ((1, 0), (0, .5)),
         'H_MIX': ((.5, .5), (0, 0)), 'C_SEL': ((1, 0), (1, 0)), 'C_5050': ((.5, .5), (.5, .5))}
HYB = ['H_CASH', 'H_E50', 'H_HALF', 'H_E50H', 'H_MIX']
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
         '2018': ('2018-01-01', '2018-12-31'), '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-07～2025-04': ('2024-07-01', '2025-04-30')}


def tick(p):
    p = np.asarray(p, float)
    return np.select([p < 10, p < 50, p < 100, p < 500, p < 1000], [0.01, 0.05, 0.1, 0.5, 1.0], 5.0)


def limits(ref, pct):
    u = ref * (1 + pct); u = np.floor(u / tick(u) + 1e-9) * tick(u)
    d = ref * (1 - pct); d = np.ceil(d / tick(d) - 1e-9) * tick(d)
    return u, d


def rmean(a, n):
    return pd.DataFrame(a).rolling(n, min_periods=n).mean().to_numpy()


# =================================================================== 資料（抄自 mon46_lib.load，未改規則）
def load():
    z = np.load(CACHE / 'panel_cs.npz', allow_pickle=False)
    idx = pd.DatetimeIndex(z['IDX']); k = idx <= END
    IDX = idx[k]; COLS = np.array(z['COLS']).astype(str); T, N = len(IDX), len(COLS)
    O, C, AMT, MK = z['O'][k].astype(float), z['C'][k].astype(float), z['AMT'][k].astype(float), z['MK'][k]
    CHG = z['CHG'][k].astype(float).copy()
    ci = {c: j for j, c in enumerate(COLS)}; di = {d: i for i, d in enumerate(IDX)}
    has = np.isfinite(C) & (C > 0)
    CF = pd.DataFrame(np.where(has, C, np.nan)).ffill().to_numpy(); prevC = np.vstack([np.full((1, N), np.nan), CF[:-1]])
    prev_tr = np.vstack([np.zeros((1, N), bool), has[:-1]])
    zero = np.nan_to_num(CHG) == 0
    tw = pd.concat([pd.read_csv(f, dtype={'code': str}) for f in sorted(glob.glob(str(RAW / 'twt49u/twse-exright/*/*.csv.gz')))], ignore_index=True)
    tw['date'] = pd.to_datetime(tw['date']); tw = tw[tw['code'].str.fullmatch(r'[1-9]\d{3}', na=False)].drop_duplicates(['date', 'code'], keep='last')
    tw = tw[tw['code'].isin(ci) & tw['date'].isin(di)]
    RX = np.full((T, N), np.nan); RX[tw['date'].map(di).to_numpy(), tw['code'].map(ci).to_numpy()] = tw['ref_price'].to_numpy(float)
    inx = np.isfinite(RX) & (MK == 1)
    with np.errstate(invalid='ignore', divide='ignore'):
        ma = has & inx & zero
        rr = C / RX
        RX2 = np.where(ma & ~((rr >= 0.899) & (rr <= 1.101)), prevC, RX)
        mb = has & np.isfinite(prevC) & zero & (np.abs(C - prevC) > 1e-9) & ~inx & ~prev_tr & (MK == 1) & (np.abs(C / prevC - 1) <= 0.105)
    CHG = np.where(ma, C - RX2, CHG); CHG = np.where(mb, C - prevC, CHG)
    rd = pd.read_csv(RAW / 'twse_reduce/twse_reduce_events.csv', dtype={'code': str})
    rd['date'] = pd.to_datetime(rd['date']); rd['ref_price'] = pd.to_numeric(rd['ref_price'], errors='coerce')
    rd = rd.drop_duplicates(['date', 'code'], keep='last'); rd = rd[rd['ref_price'] > 0]
    for d, c, r in zip(rd['date'], rd['code'], rd['ref_price']):
        if d in di and c in ci:
            t, j = di[d], ci[c]
            if MK[t, j] == 1 and has[t, j]:
                CHG[t, j] = C[t, j] - r
    ref = C - CHG; ref[~(ref > 0)] = np.nan
    with np.errstate(invalid='ignore', divide='ignore'):
        R = C / ref - 1
    R[np.abs(R) > 0.5] = np.nan
    with np.errstate(invalid='ignore', divide='ignore'):
        R = np.where(np.isfinite(R), R, np.where(has, C / prevC - 1, 0.0))
    R = np.where(np.isfinite(R), R, 0.0)
    REF = np.where(np.isfinite(ref), ref, prevC)
    INN = np.load(CACHE / 'innov.npz', allow_pickle=False)['A'].astype(bool)
    e = pd.read_csv(E50_FILE, parse_dates=['date']).set_index('date')['adj'].sort_index()
    e = e[e.index <= END]
    E50 = e.reindex(IDX.union(e.index)).ffill().reindex(IDX).to_numpy()
    EOK = np.asarray(IDX.isin(e.index))
    pf = sorted(glob.glob(str(RAW / 'tsd_extra/per_twse_early/*/*.parquet'))) + sorted(glob.glob(str(RAW / 'tsd_extra/per_twse/*/*.parquet')))
    pe = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'per', 'pbr', 'yield_pct']) for f in pf], ignore_index=True)
    pe['date'] = pd.to_datetime(pe['date']); pe['code'] = pe['code'].astype(str)
    pe = pe.drop_duplicates(['date', 'code'], keep='last'); pe = pe[pe['code'].isin(ci) & pe['date'].isin(di)]
    pt, pj = pe['date'].map(di).to_numpy(), pe['code'].map(ci).to_numpy()
    PER = np.full((T, N), np.nan); PBR = PER.copy(); YLD = PER.copy()
    PER[pt, pj] = pe['per'].to_numpy(float); PBR[pt, pj] = pe['pbr'].to_numpy(float); YLD[pt, pj] = pe['yield_pct'].to_numpy(float)
    dp = pd.read_csv(RAW / 'ext_ownership/upstream_tsd/data/meta/disposal.csv.gz', dtype={'stock_id': str})
    dp = dp[(dp['market'] == 'twse') & dp['stock_id'].isin(ci)].dropna(subset=['announce_date', 'start_date', 'end_date'])
    DX = np.zeros((T, N), bool); iv = IDX.values
    for c, a_, s_, e_ in zip(dp['stock_id'], dp['announce_date'], dp['start_date'], dp['end_date']):
        ia = np.searchsorted(iv, np.datetime64(pd.Timestamp(a_)), 'left'); i0 = np.searchsorted(iv, np.datetime64(pd.Timestamp(s_)), 'left')
        i1 = np.searchsorted(iv, np.datetime64(pd.Timestamp(e_)), 'right')
        DX[i0:i1, ci[c]] = True; DX[ia:i0, ci[c]] = True
    fd = pd.concat([pd.read_parquet(f, columns=['date', 'code']) for f in glob.glob(str(RAW / 'tsd_extra/fulldelivery_twse/*/*.parquet'))])
    fd['date'] = pd.to_datetime(fd['date']); fd['code'] = fd['code'].astype(str); fd = fd[fd['code'].isin(ci) & fd['date'].isin(di)]
    FD = np.zeros((T, N), bool); FD[fd['date'].map(di).to_numpy(), fd['code'].map(ci).to_numpy()] = True
    FDX = FD.copy(); FDX[:-1] |= FD[1:]
    D = dict(IDX=IDX, COLS=COLS, ci=ci, O=O, C=C, AMT=AMT, MK=MK, R=R, REF=REF, has=has, INN=INN, E50=E50, EOK=EOK, e50_raw=e,
             PER=PER, PBR=PBR, YLD=YLD, DX=DX, FDX=FDX)
    D['R1Y'], D['r1y_last'] = deposit(IDX, '定存利率-一年期-機動')
    D['R1M'], D['r1m_last'] = deposit(IDX, '定存利率-一個月-機動')
    cut = int(np.searchsorted(IDX.values, np.datetime64(LIMCUT), 'left'))
    LU = np.full(REF.shape, np.nan); LD = LU.copy()
    LU[:cut], LD[:cut] = limits(REF[:cut], 0.07); LU[cut:], LD[cut:] = limits(REF[cut:], 0.10)
    D['LU'], D['LD'] = LU, LD
    D['G'] = np.cumprod(1 + R, axis=0)
    D['AMT0'] = np.where(has & np.isfinite(AMT), AMT, 0.0)
    D['nbar'] = np.cumsum(MK > 0, axis=0)
    cs = pd.Series(COLS)
    D['common'] = (cs.str.fullmatch(r'[1-9]\d{3}') & ~cs.str.startswith('91')).to_numpy()
    D['REV'] = load_revenue(COLS)
    D['MONEY'] = read_money()
    return D


def deposit(IDX, col):
    a = pd.read_csv(A13)
    a = a[a['銀行'] == '第一銀行'][['年月', col]].dropna()
    per = pd.PeriodIndex([pd.Period(year=int(x) // 100 + 1911, month=int(x) % 100, freq='M') for x in a['年月']])
    rs = pd.Series(a[col].to_numpy(float), index=per).sort_index()
    mp = pd.PeriodIndex(IDX, freq='M')
    rate = rs.reindex(rs.index.union(mp.unique())).sort_index().ffill().reindex(mp).to_numpy() / 100
    return (1 + rate) ** (1 / ANN) - 1, str(rs.index.max())


def load_revenue(COLS):
    r = pd.read_csv(REV_CSV, dtype={'code': str}, parse_dates=['month'])
    r['p'] = (r['market'] != 'sii').astype(int)
    r = r.sort_values(['month', 'code', 'p']).drop_duplicates(['month', 'code'], keep='first')
    W = r.pivot(index='month', columns='code', values='revenue_k_twd')
    W.index = pd.PeriodIndex(W.index, freq='M')
    W = W.reindex(pd.period_range(W.index.min(), W.index.max(), freq='M')).reindex(columns=list(COLS))
    return W.where(W > 0)


def read_money(path=MONEY_FILE):
    a = pd.read_csv(path, dtype=str, encoding='utf-8-sig')
    c1 = [c for c in a.columns if 'Ｍ１Ｂ-年增率' in c][0]; c2 = [c for c in a.columns if 'Ｍ２-年增率' in c][0]
    per = pd.PeriodIndex([pd.Period(f'{s[:4]}-{s[5:]}', 'M') for s in a[a.columns[0]]])
    f = lambda c: pd.to_numeric(a[c].replace('-', np.nan), errors='coerce').to_numpy(float)
    return pd.DataFrame({'m1b_yoy': f(c1), 'm2_yoy': f(c2)}, index=per).sort_index()


# =================================================================== MIX-02 凍結格分數（TMVG、L200、M52、GR、N10、季換）
def signal_days(IDX):
    s = pd.Series(np.arange(len(IDX)), index=IDX)
    s = s[IDX >= T0]
    last = s.groupby(s.index.to_period('M')).max()
    return last[last.index < pd.Period(END, 'M')].to_numpy()


def prank(X, U):
    return pd.DataFrame(np.where(U, X, np.nan)).rank(axis=1, pct=True).to_numpy()


def frozen_scores(D):
    IDX, G = D['IDX'], D['G']; S = signal_days(IDX)
    with np.errstate(invalid='ignore'):
        U = ((D['MK'] == 1) & D['common'][None, :] & ~D['INN'] & D['has'] & (np.nan_to_num(D['C']) >= 10)
             & (np.nan_to_num(rmean(D['AMT0'], 60)) >= 3e7) & (D['nbar'] >= 240) & ~D['DX'] & ~D['FDX'])[S]
    adv20 = rmean(D['AMT0'], 20)[S]
    Gs = G[S]
    T200 = Gs / rmean(G, 200)[S] - 1
    M52 = Gs / pd.DataFrame(G).rolling(250, min_periods=240).max().to_numpy()[S]
    PER, PBR, YLD = D['PER'][S], D['PBR'][S], D['YLD'][S]
    av = np.isfinite(PER) | np.isfinite(PBR) | np.isfinite(YLD)
    with np.errstate(invalid='ignore', divide='ignore'):
        EP = np.where(np.isfinite(PER) & (PER > 0), 1 / PER, np.where(av, 0.0, np.nan))
        BP = np.where(np.isfinite(PBR) & (PBR > 0), 1 / PBR, np.where(av, 0.0, np.nan))
    DY = np.where(np.isfinite(YLD), YLD, np.where(av, 0.0, np.nan))
    Uv = U & av
    V = np.where(U, (prank(EP, Uv) + prank(BP, Uv) + prank(DY, Uv)) / 3, np.nan)
    W = D['REV']; Wa = W.to_numpy(float); pos = {p: i for i, p in enumerate(W.index)}
    gr = np.full(Gs.shape, np.nan)
    for k, s in enumerate(S):
        p = pd.Period(IDX[s], 'M'); ms = [p - 1, p - 2, p - 3]; ls = [m - 12 for m in ms]
        if any(m.year == 2013 for m in ms) or not all(m in pos for m in ms + ls):
            continue
        a = Wa[[pos[m] for m in ms]]; b = Wa[[pos[m] for m in ls]]
        ok = np.isfinite(a).all(0) & np.isfinite(b).all(0)
        with np.errstate(invalid='ignore', divide='ignore'):
            gr[k] = np.where(ok, np.log(a.sum(0) / b.sum(0)), np.nan)
    acc = 0
    for r in (prank(T200, U), prank(M52, U), V, prank(gr, U)):
        acc = acc + np.where(np.isfinite(r), r, 0.5)
    sc = np.where(U, acc / 4, np.nan)
    e = D['E50']; ma = pd.Series(e).rolling(200, min_periods=200).mean().to_numpy()
    r60 = np.full(len(e), np.nan); r60[60:] = e[60:] / e[:-60] - 1
    reg = np.full(len(e), 1)
    reg[(e > ma) & (r60 > 0)] = 0; reg[(e < ma) & (r60 < 0)] = 2
    return dict(S=S, U=U, sc=sc, adv20=adv20, reg_daily=reg)


# =================================================================== GAPUP（自寫，依 NEW-06／MIX-03 PREREG 文字）
def exec_days(IDX):
    t0 = int(np.where(IDX == T0)[0][0])
    mon = pd.PeriodIndex(IDX, freq='M')
    out = [t0]
    for m in pd.unique(mon[t0 + 1:]):
        ii = np.where(mon == m)[0]
        ii = ii[ii > t0]
        if len(ii) >= 2:
            out.append(int(ii[1]))
    return out


def gap_state(money, month):
    L = month - 2
    def g(p):
        if p not in money.index:
            return np.nan
        return money.at[p, 'm1b_yoy'] - money.at[p, 'm2_yoy']
    a, b = g(L), g(L - 3)
    if not (np.isfinite(a) and np.isfinite(b)):
        return 1
    return int(a > b)


def gap_signals(IDX, money):
    return {x: gap_state(money, pd.Period(IDX[x], 'M')) for x in exec_days(IDX)}


# =================================================================== NEW-06 兩資產引擎（自寫；e50_spliced 自己的日曆）
def new06_gap(D, money, ck=1.0):
    e = D['e50_raw']; IDX = e.index; E = e.to_numpy(float)
    r1m, _ = deposit(IDX, '定存利率-一個月-機動')
    t0 = int(np.searchsorted(IDX.values, np.datetime64(T0), side='right') - 1)
    mon = pd.PeriodIndex(IDX, freq='M')
    ex = {t0}
    for m in pd.unique(mon[t0 + 1:]):
        ii = np.where(mon == m)[0]; ii = ii[ii > t0]
        if len(ii) >= 2:
            ex.add(int(ii[1]))
    ve, vc = 0.0, CAP0; last = None
    nav = np.full(len(IDX), np.nan)
    for t in range(t0, len(IDX)):
        if t > t0:
            ve *= E[t] / E[t - 1]; vc *= 1 + r1m[t]
        if t in ex:
            w = float(gap_state(money, mon[t]))
            if last is None or w != last:
                v = ve + vc; tr = w * v - ve
                if tr > 0:
                    x = tr
                    cf = lambda q: ck * max(EFEE * q, EMIN) + ck * ESLIP * q
                    if x + cf(x) > vc:
                        x = vc / (1 + ck * (EFEE + ESLIP))
                        if ck * EFEE * x < ck * EMIN:
                            x = (vc - ck * EMIN) / (1 + ck * ESLIP)
                    ve += x; vc -= x + cf(x)
                elif tr < 0:
                    x = -tr; c = ck * max(EFEE * x, EMIN) + ck * (ETAX + ESLIP) * x
                    ve -= x; vc += x - c
                last = w
        nav[t] = ve + vc
    s = pd.Series(nav[t0:], IDX[t0:])
    MI = D['IDX']; tm = int(np.where(MI == T0)[0][0])
    return s, s.reindex(MI[tm:].union(s.index)).ffill().reindex(MI[tm:])


# =================================================================== MIX-03 單一帳戶組合引擎（自寫，依 MIX-03 PREREG 第四節）
def combo(D, F, cell, sig, ck=1.0, capital=CAP0, ban=None, cap_pct=0.05, band=0.25, N=10):
    on, off = cell
    IDX = D['IDX']; Tn = len(IDX)
    O, C, REF, R, has, LU, LD = D['O'], D['C'], D['REF'], D['R'], D['has'], D['LU'], D['LD']
    R1Y, R1M, E, EOK = D['R1Y'], D['R1M'], D['E50'], D['EOK']
    S = F['S']; sc_all = F['sc']; adv = F['adv20']
    qex = {s + 1: k for k, s in enumerate(S) if IDX[s].month in (3, 6, 9, 12) and s + 1 < Tn}
    lastt = np.where(has.any(0), Tn - 1 - np.argmax(has[::-1], axis=0), -1)
    t0 = int(np.where(IDX == T0)[0][0])
    fk, mf, tk = FEE * ck, MINFEE * ck, TAX * ck
    ef, em, et, es = EFEE * ck, EMIN * ck, ETAX * ck, ESLIP * ck
    A = dict(fc=float(capital), sc=0.0, ev=0.0, scost=0.0, ecost=0.0, sbuy=0.0, ebuy=0.0)
    pos = {}; book = {}; stuck = set(); trades = []; elog = []; blog = []
    nav = np.full(Tn, np.nan); nav[t0] = capital
    fs = np.zeros(Tn); fe = np.zeros(Tn); stv = np.full(Tn, np.nan)
    cday = np.zeros(Tn); bday = np.zeros(Tn)
    target = None; state = None; adj = {}; e_pend = None   # e_pend=(最早日, 目標權重, 'sell'/'buy')
    e_sell = None; e_buy = None; lastq = None

    def slp(o):
        return (0.5 * float(tick(o)) / o + XS) * ck

    def lot(t):
        return 1 if IDX[t] >= ODD else 1000

    def okbuy(t, j):
        o = O[t, j]
        if not (o > 0):
            return False
        if np.isfinite(LU[t, j]) and o >= LU[t, j] - 1e-9:
            return False
        if ban and j in ban and any(a <= t <= b for a, b in ban[j]):
            return False
        return True

    def oksell(t, j):
        o = O[t, j]
        return bool(o > 0) and not (np.isfinite(LD[t, j]) and o <= LD[t, j] + 1e-9)

    def do_sell(t, j, val, part=None):
        o = O[t, j]; v = val
        if part is not None:
            sh = math.floor(part / o / lot(t)) * lot(t); v = min(val, sh * o)
            if v <= 0:
                return val
        g = v * (1 - slp(o)); net = max(0.0, g - max(mf, g * fk) - g * tk)
        A['sc'] += net; A['scost'] += v - net; book[j][2] += net
        if val - v <= 1e-6:
            b = book.pop(j); trades.append((b[0], t, j, b[1], b[2], True)); return 0.0
        return val - v

    def do_buy(t, j, amt, lim=np.nan):
        o = O[t, j]; px = o * (1 + slp(o)); lt = lot(t)
        sh = math.floor(amt / px / lt) * lt
        if sh <= 0:
            return 0.0
        nt = sh * px; fee = max(mf, nt * fk)
        if nt + fee > A['sc']:
            sh = math.floor((A['sc'] - mf) / px / (1 + fk) / lt) * lt
            if sh <= 0:
                return 0.0
            nt = sh * px; fee = max(mf, nt * fk)
        A['sc'] -= nt + fee; A['scost'] += nt + fee - sh * o; A['sbuy'] += nt
        book.setdefault(j, [t, 0.0, 0.0]); book[j][1] += nt + fee
        blog.append((t, j, sh * o, nt + fee, lim))
        return sh * o

    def requalify(t, vo, k, advrow):
        s_ = sc_all[k]
        cand = np.where(np.isfinite(s_))[0]; cand = cand[np.argsort(-s_[cand], kind='stable')]
        want = []
        for j in cand:
            if len(want) >= N:
                break
            if (j in vo and j not in stuck) or okbuy(t, j):
                want.append(j)
        ws = set(want)
        tg = (A['sc'] + sum(vo.values())) / N
        for j in list(vo):
            if j not in ws or tg <= 0:
                if oksell(t, j):
                    do_sell(t, j, vo.pop(j))
                else:
                    stuck.add(j)
        for j in list(vo):
            if j not in stuck and vo[j] > (1 + band) * tg and oksell(t, j):
                vo[j] = do_sell(t, j, vo[j], part=vo[j] - tg)
                if vo[j] <= 0:
                    vo.pop(j)
        orders = []
        for j in want:
            cur = vo.get(j, 0.0)
            if j in stuck:
                continue
            if (cur == 0.0 or cur < (1 - band) * tg) and okbuy(t, j):
                lim = cap_pct * advrow[j] if np.isfinite(advrow[j]) else 0.0
                a = min(tg - cur, lim)
                if a > 0:
                    orders.append((j, a, lim))
        need = sum(a for _, a, _ in orders) * (1 + 0.01 * ck)
        sca = min(1.0, max(0.0, A['sc']) / need) if need > 0 else 1.0
        for j, a, lim in orders:
            v = do_buy(t, j, a * sca, lim)
            if v > 0:
                vo[j] = vo.get(j, 0.0) + v

    def etrade(t, w):
        if not EOK[t]:
            return False
        nv = A['fc'] + A['sc'] + sum(pos.values()) + A['ev']
        d = w * nv - A['ev']
        if d < 0:
            x = A['ev'] if w <= 0 else -d
            c = max(ef * x, em) + (et + es) * x
            A['ev'] -= x; A['fc'] += x - c; A['ecost'] += c; elog.append((t, -x, c))
        elif d > 0:
            res = max(0.0, 1.0 - (target[0] if target else 0.0) - w) * nv
            room = max(0.0, A['fc'] - res)
            x = min(d, room / (1 + ef + es))
            if ef * x < em:
                x = min(d, max(0.0, (room - em) / (1 + es)))
            if x > 0:
                c = max(ef * x, em) + es * x
                A['ev'] += x; A['fc'] -= x + c; A['ecost'] += c; A['ebuy'] += x; elog.append((t, x, c))
        return True

    def month_signal_row(t):
        km = int(np.searchsorted(S, t, side='left')) - 1
        return adv[km]

    if t0 in sig:
        state = sig[t0]; target = on if state == 1 else off
        adj[t0 + 1] = target
        if target[1] > 0:
            e_buy = (t0 + 1, target[1])
        stv[t0] = state
    for t in range(t0 + 1, Tn):
        c0 = A['scost'] + A['ecost']; b0 = A['sbuy'] + A['ebuy']
        vo = {}
        for j, v in pos.items():
            o, rf = O[t, j], REF[t, j]
            vo[j] = v * o / rf if (o > 0 and rf > 0) else v
        for j in [j for j in vo if t > lastt[j]]:
            v = vo.pop(j); net = max(0.0, v - max(mf, v * fk) - v * tk)
            A['sc'] += net; A['scost'] += v - net; book[j][2] += net; b = book.pop(j); trades.append((b[0], t, j, b[1], b[2], True)); stuck.discard(j)
        for j in list(stuck):
            if j not in vo:
                stuck.discard(j)
            elif oksell(t, j):
                do_sell(t, j, vo.pop(j)); stuck.discard(j)
        # x+1 開盤：選股子帳戶調整
        if t in adj:
            ws, we = adj.pop(t)
            nvo = A['fc'] + A['sc'] + sum(vo.values()) + A['ev']
            cur = A['sc'] + sum(vo.values()); tgt_s = ws * nvo
            if ws <= 0:
                for j in list(vo):
                    if oksell(t, j):
                        do_sell(t, j, vo.pop(j))
                    else:
                        stuck.add(j)
                A['fc'] += A['sc']; A['sc'] = 0.0
            elif not vo:
                keep = max(0.0, 1 - ws - we) * nvo + max(0.0, we * nvo - A['ev'])
                amt = min(max(0.0, tgt_s - cur), max(0.0, A['fc'] - keep))
                A['fc'] -= amt; A['sc'] += amt
                if lastq is not None and A['sc'] > 0:
                    requalify(t, vo, lastq, month_signal_row(t))
            elif abs(tgt_s - cur) > THR * nvo:
                if tgt_s < cur:
                    fr = (cur - tgt_s) / cur
                    for j in list(vo):
                        if j in stuck or not oksell(t, j):
                            continue
                        vo[j] = do_sell(t, j, vo[j], part=vo[j] * fr)
                        if vo[j] <= 0:
                            vo.pop(j)
                    mv = min(cur - tgt_s, A['sc']); A['sc'] -= mv; A['fc'] += mv
                else:
                    keep = max(0.0, 1 - ws - we) * nvo + max(0.0, we * nvo - A['ev'])
                    amt = min(tgt_s - cur, max(0.0, A['fc'] - keep))
                    if amt > 0:
                        fr = amt / cur
                        A['fc'] -= amt; A['sc'] += amt
                        ar = month_signal_row(t)
                        for j in list(vo):
                            if j in stuck or not okbuy(t, j):
                                continue
                            lim = cap_pct * ar[j] if np.isfinite(ar[j]) else 0.0
                            a = min(fr * vo[j], lim)
                            if a > 0:
                                vo[j] += do_buy(t, j, a, lim)
        # 季換股（子帳戶內）
        if t in qex:
            k = qex[t]; lastq = k
            if target is not None and target[0] > 0 and (A['sc'] + sum(vo.values())) > 0:
                requalify(t, vo, k, adv[k])
        # 收盤估值
        pos = {}
        for j, v in vo.items():
            o = O[t, j]
            if o > 0:
                pos[j] = v * C[t, j] / o if has[t, j] else v
            else:
                pos[j] = v * (1 + R[t, j])
        if A['ev'] > 0 and E[t - 1] > 0:
            A['ev'] *= E[t] / E[t - 1]
        if target is not None and target[0] <= 0 and A['sc'] != 0:
            A['fc'] += A['sc']; A['sc'] = 0.0
        # 收盤 0050
        if e_sell is not None and t >= e_sell[0] and etrade(t, e_sell[1]):
            e_sell = None
        if e_buy is not None and t >= e_buy[0] and etrade(t, e_buy[1]):
            e_buy = None
        if t in sig:
            state = sig[t]; target = on if state == 1 else off
            e_sell = None; e_buy = None
            ws, we = target
            if t + 1 < Tn:
                adj[t + 1] = target
            nv = A['fc'] + A['sc'] + sum(pos.values()) + A['ev']
            if (we <= 0 and A['ev'] > 0) or (A['ev'] - we * nv > THR * nv):
                if not etrade(t, we):
                    e_sell = (t, we)
            if (we > 0 and A['ev'] <= 0) or (we * nv - A['ev'] > THR * nv):
                e_buy = (t + 1, we)
        A['sc'] *= 1 + R1Y[t]; A['fc'] *= 1 + R1M[t]
        sv = sum(pos.values()); nav[t] = A['fc'] + A['sc'] + sv + A['ev']
        fs[t] = sv / nav[t]; fe[t] = A['ev'] / nav[t]; stv[t] = state if state is not None else np.nan
        cday[t] = A['scost'] + A['ecost'] - c0; bday[t] = A['sbuy'] + A['ebuy'] - b0
    for j, b in book.items():
        trades.append((b[0], Tn - 1, j, b[1], b[2] + pos.get(j, 0.0), False))
    ix = IDX[t0:]
    return dict(nav=pd.Series(nav[t0:], ix), fs=pd.Series(fs[t0:], ix), fe=pd.Series(fe[t0:], ix), state=pd.Series(stv[t0:], ix),
                trades=pd.DataFrame(trades, columns=['t_in', 't_out', 'j', 'cost', 'proceeds', 'closed']),
                elog=pd.DataFrame(elog, columns=['t', 'amt', 'cost']), blog=pd.DataFrame(blog, columns=['t', 'j', 'val', 'paid', 'lim']), cost=pd.Series(cday[t0:], ix), buy=pd.Series(bday[t0:], ix),
                scost=A['scost'], ecost=A['ecost'])


# =================================================================== 成績
def win(nav, a, b):
    ix = nav.index
    w = np.where((ix >= pd.Period(a, 'M').start_time) & (ix <= pd.Period(b, 'M').end_time))[0]
    return nav.iloc[max(w[0] - 1, 0):w[-1] + 1]


def dsr(sr_ann, n, nt, sk, ku, srv=0.25):
    nd = NormalDist(); sr = sr_ann / math.sqrt(ANN)
    em = math.sqrt(srv / ANN) * ((1 - 0.5772156649) * nd.inv_cdf(1 - 1 / nt) + 0.5772156649 * nd.inv_cdf(1 - 1 / (nt * math.e))) if nt > 1 else 0.0
    return nd.cdf((sr - em) * math.sqrt(n - 1) / math.sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4 * sr * sr)))


def st(nav, a, b, nt=None):
    x = win(nav, a, b); r = x.pct_change().dropna(); n = len(r)
    o = dict(cagr=float((x.iloc[-1] / x.iloc[0]) ** (ANN / n) - 1), mdd=float((x / x.cummax() - 1).min()),
             sharpe=float(r.mean() / r.std() * math.sqrt(ANN)), vol=float(r.std() * math.sqrt(ANN)), n=n)
    if nt:
        o['dsr'] = dsr(o['sharpe'], n, nt, float(r.skew()), float(r.kurt() + 3))
    return o


def kchk(s, b):
    return dict(K1=s['sharpe'] > b['sharpe'], K2=s['mdd'] >= b['mdd'] + 0.10, K3=s['cagr'] >= b['cagr'] - 0.05)


def sh(r):
    r = np.asarray(r, float); r = r[np.isfinite(r)]
    return float(r.mean() / r.std(ddof=1) * math.sqrt(ANN)) if len(r) > 2 and r.std(ddof=1) > 0 else float('nan')


def ann_of(r):
    r = np.asarray(r, float)
    return float(np.prod(1 + r) ** (ANN / len(r)) - 1) if len(r) else float('nan')
