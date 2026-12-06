# MON-51 監控員程式庫：逐字複製自 agents/data_monitor/mon48/mon48_lib.py（監控員自寫；MON-48 已驗證與 MIX-04 引擎逐日差 0），只改本段註解。
# 不 import 任何 agents/mix05、agents/mix04 程式；MIX-05 的「月底判斷日／前後移／月中」在 mon51_recompute.py 內另行自寫，經 mix04(decide=…) 傳入。
#!/usr/bin/env python3
"""MON-48 監控員自寫程式庫（稽核 MIX-04）。一律 python3 -I -B。只讀資料，不寫被檢查的檔。
不 import 任何研究員程式（mix04lib／run／dryrun_checks／mix02_mixlib_copy／swinglib／longlib 等）。
資料層、MIX-02 凍結格分數、統計：複製自監控組 MON-47 自寫的 mon47_lib.py（監控員程式；其資料層又抄自 MON-46），在本檔內複製（不 import）。
0050 含息開盤指數、MIX-04 單一帳戶環境切換引擎、多頭判定落後（判定段、zigzag）：依 MIX-04 PREREG 第二～五、八節文字自寫。"""
import glob, math
from pathlib import Path
from statistics import NormalDist
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection'); RAW = RS / 'raw'; AG = RS / 'agents'
CACHE = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont')
REV_CSV = Path('/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv')
E50_FILE = AG / 's75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
A13 = RAW / 'ext_macro/cbc/10359_五大銀行存放款利率歷史月資料/A13Rate.csv.gz'
END = pd.Timestamp('2026-10-22'); T0 = pd.Timestamp('2007-12-31'); ODD = pd.Timestamp('2020-10-26'); LIMCUT = pd.Timestamp('2015-06-01')
ANN = 245; CAP0 = 1e7
FEE, TAX, MINFEE, XS = 0.001425 * 0.28, 0.003, 20.0, 0.003        # 股票（MIX-02 PREREG）
EFEE, EMIN, ETAX, ESLIP = 0.001425 * 0.28, 20.0, 0.001, 0.001     # 0050（NEW-06 PREREG）
THR = 0.02
TRAIN = ('2008-01', '2016-12'); TUNE = ('2017-01', '2019-03'); OOS = ('2019-04', '2026-10'); FULL = ('2008-01', '2026-10')
WINS = dict(train=TRAIN, tune=TUNE, oos=OOS, full=FULL)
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




# =================================================================== MIX-04 專用（監控員自寫，依 MIX-04 PREREG 文字）
OHLC_FILE = CACHE / 'e50_ohlc.csv'
CELLS = {'B1': ((1, 0), (0, 1), (0, 1)), 'B2': ((1, 0), (0, 1), (0, 0)), 'B3': ((1, 0), (0, 0), (0, 0)),
         'B4': ((1, 0), (.5, .5), (0, 1)), 'B5': ((1, 0), (0, 1), (0, .5)), 'B6': ((.5, .5), (0, 1), (0, 1)),
         'C_SEL': ((1, 0), (1, 0), (1, 0))}
SELECTABLE = ['B1', 'B2', 'B3', 'B4', 'B5', 'B6']
ALT = [(m, r) for m in (150, 200, 250) for r in (40, 60, 80) if (m, r) != (200, 60)]


def e50_open(D, pre_mode='prevclose', taiex=None):
    """0050 含息開盤指數（PREREG 第二節）：官方開盤÷收盤×含息收盤；e50_ohlc 沒有的日子（2015-01-05 前、停牌）＝前一日含息收盤。
    pre_mode（只供 L4 敏感度）：'prevclose'＝正式；'close'＝2015 前以當天含息收盤成交（晚一整天，悲觀上界）；
    'taiex'＝2015 前以加權指數 開盤÷收盤 比代替 0050 比（代理）。"""
    IDX = D['IDX']; E = D['E50']
    o = pd.read_csv(OHLC_FILE, parse_dates=['date']).set_index('date').reindex(IDX)
    ratio = (o['open'] / o['close']).to_numpy()
    prev = np.r_[np.nan, E[:-1]]
    EO = np.where(np.isfinite(ratio), E * ratio, prev)
    pre = np.asarray(IDX < pd.Timestamp('2015-01-05'))
    if pre_mode == 'close':
        EO = np.where(pre, E, EO)
    elif pre_mode == 'taiex':
        tr = taiex.reindex(IDX)
        rr = (tr['open'] / tr['close']).to_numpy()
        EO = np.where(pre & np.isfinite(rr), E * rr, EO)
    elif pre_mode == 'prevclose_all':
        EO = prev.copy()
    return EO


def regime(e, ma=200, rl=60):
    e = np.asarray(e, float)
    m = pd.Series(e).rolling(ma, min_periods=ma).mean().to_numpy()
    r = np.full(len(e), np.nan); r[rl:] = e[rl:] / e[:-rl] - 1
    g = np.ones(len(e), int)
    with np.errstate(invalid='ignore'):
        g[(e > m) & (r > 0)] = 0; g[(e < m) & (r < 0)] = 2
    return g


def mix04(D, F, cell, reg, EO, ck=1.0, capital=CAP0, cap_pct=0.05, ban=None, band=0.25, N=10, decide=None):
    """MIX-04 單一帳戶：選股子帳戶（股票＋子帳戶現金）、0050、自由現金。第 t 日目標＝cell[reg[t−1]]。
    decide（只供事後描述）：若給定一組收盤日 t 集合，環境只在這些日子收盤更新（其他日沿用上次判定）。"""
    IDX = D['IDX']; Tn = len(IDX)
    O, C, REF, R, has, LU, LD = D['O'], D['C'], D['REF'], D['R'], D['has'], D['LU'], D['LD']
    R1Y, E, EOK = D['R1Y'], D['E50'], D['EOK']
    S = F['S']; sc_all = F['sc']; adv = F['adv20']
    qex = {s + 1: k for k, s in enumerate(S) if IDX[s].month in (3, 6, 9, 12) and s + 1 < Tn}
    lastt = np.where(has.any(0), Tn - 1 - np.argmax(has[::-1], axis=0), -1)
    t0 = int(np.where(IDX == T0)[0][0])
    fk, mf, tk = FEE * ck, MINFEE * ck, TAX * ck
    ef, em, et, es = EFEE * ck, EMIN * ck, ETAX * ck, ESLIP * ck
    A = dict(fc=float(capital), sc=0.0, ev=0.0, scost=0.0, ecost=0.0, sbuy=0.0, ebuy=0.0)
    pos = {}; book = {}; stuck = set(); trades = []; elog = []; sw = []; blog = []
    nav = np.full(Tn, np.nan); nav[t0] = capital
    fs = np.zeros(Tn); fe = np.zeros(Tn); fsc = np.zeros(Tn); ffc = np.zeros(Tn); ffc[t0] = 1.0
    cday = np.zeros(Tn); bday = np.zeros(Tn); kind = np.zeros(Tn, int); gv = np.full(Tn, -1)
    cur = None; lastq = None; epend = False
    eff = np.asarray(reg).copy()
    if decide is not None:
        g = 1
        for t in range(Tn):
            if t in decide:
                g = reg[t]
            eff[t] = g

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
        blog.append((t, j, sh * o, lim))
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
        ws_ = set(want)
        tg = (A['sc'] + sum(vo.values())) / N
        for j in list(vo):
            if j not in ws_ or tg <= 0:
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
            c_ = vo.get(j, 0.0)
            if j in stuck:
                continue
            if (c_ == 0.0 or c_ < (1 - band) * tg) and okbuy(t, j):
                lim = cap_pct * advrow[j] if np.isfinite(advrow[j]) else 0.0
                a = min(tg - c_, lim)
                if a > 0:
                    orders.append((j, a, lim))
        need = sum(a for _, a, _ in orders) * (1 + 0.01 * ck)
        sca = min(1.0, max(0.0, A['sc']) / need) if need > 0 else 1.0
        for j, a, lim in orders:
            v = do_buy(t, j, a * sca, lim)
            if v > 0:
                vo[j] = vo.get(j, 0.0) + v

    def adv_before(t):
        km = int(np.searchsorted(S, t, side='left')) - 1
        return adv[km]

    def align(t, vo, tgt, quarterly):
        ws, we = tgt
        nv = A['fc'] + A['sc'] + sum(vo.values()) + A['ev']
        if nv <= 0:
            return False
        sub = A['sc'] + sum(vo.values())
        # (a) 子帳戶減碼
        if ws <= 0:
            for j in list(vo):
                if oksell(t, j):
                    do_sell(t, j, vo.pop(j))
                else:
                    stuck.add(j)
            A['fc'] += A['sc']; A['sc'] = 0.0
        elif sub - ws * nv > THR * nv:
            ex = sub - ws * nv
            mv = min(ex, max(0.0, A['sc'])); A['sc'] -= mv; A['fc'] += mv
            rem = ex - mv; sv = sum(vo.values())
            if rem > 0 and sv > 0:
                fr = min(1.0, rem / sv); before = A['sc']
                for j in list(vo):
                    if j in stuck or not oksell(t, j):
                        continue
                    vo[j] = do_sell(t, j, vo[j], part=vo[j] * fr)
                    if vo[j] <= 0:
                        vo.pop(j)
                got = A['sc'] - before; A['sc'] = before; A['fc'] += got
        # (b) 0050 賣
        et_ = we * nv
        sell_e = (we <= 0 and A['ev'] > 0) or (A['ev'] - et_ > THR * nv)
        buy_e = (we > 0 and A['ev'] <= 0) or (et_ - A['ev'] > THR * nv)
        pend = bool((sell_e or buy_e) and not EOK[t])
        if sell_e and not pend:
            x = A['ev'] if we <= 0 else A['ev'] - et_
            c = max(ef * x, em) + (et + es) * x
            A['ev'] -= x; A['fc'] += x - c; A['ecost'] += c; elog.append((t, -x, c))
        # (c) 買進
        sub = A['sc'] + sum(vo.values())
        need_s = 0.0
        if ws > 0 and ((not vo and sub < ws * nv) or (ws * nv - sub > THR * nv)):
            need_s = ws * nv - sub
        need_e = et_ - A['ev'] if (buy_e and not pend) else 0.0
        room = max(0.0, A['fc'] - max(0.0, 1 - ws - we) * nv)
        tot = need_s + need_e * (1 + ef + es)
        sca = min(1.0, room / tot) if tot > 0 else 1.0
        if need_e > 0:
            x = min(need_e * sca, max(0.0, A['fc']) / (1 + ef + es) * (1 - 1e-12))
            if ef * x < em:
                x = min(x, max(0.0, A['fc'] - em) / (1 + es))
            if x > 0:
                c = max(ef * x, em) + es * x
                A['ev'] += x; A['fc'] -= x + c; A['ecost'] += c; A['ebuy'] += x; elog.append((t, x, c))
        if need_s > 0:
            amt = min(need_s * sca, max(0.0, A['fc']))
            A['fc'] -= amt; A['sc'] += amt
            if not vo:
                if not quarterly and lastq is not None and A['sc'] > 0:
                    requalify(t, vo, lastq, adv_before(t))
            else:
                sv = sum(vo.values()); fr = amt / sv if sv > 0 else 0.0; ar = adv_before(t)
                for j in list(vo):
                    if j in stuck or not okbuy(t, j):
                        continue
                    lim = cap_pct * ar[j] if np.isfinite(ar[j]) else 0.0
                    a = min(fr * vo[j], lim)
                    if a > 0:
                        vo[j] += do_buy(t, j, a, lim)
        return pend

    for t in range(t0 + 1, Tn):
        c0 = A['scost'] + A['ecost']; b0 = A['sbuy'] + A['ebuy']
        vo = {}
        for j, v in pos.items():
            o, rf = O[t, j], REF[t, j]
            vo[j] = v * o / rf if (o > 0 and rf > 0) else v
        if A['ev'] > 0 and EO[t] > 0 and E[t - 1] > 0:
            A['ev'] *= EO[t] / E[t - 1]
        for j in [j for j in vo if t > lastt[j]]:
            v = vo.pop(j); net = max(0.0, v - max(mf, v * fk) - v * tk)
            A['sc'] += net; A['scost'] += v - net; book[j][2] += net; b = book.pop(j); trades.append((b[0], t, j, b[1], b[2], True)); stuck.discard(j)
        for j in list(stuck):
            if j not in vo:
                stuck.discard(j)
            elif oksell(t, j):
                do_sell(t, j, vo.pop(j)); stuck.discard(j)
        g = int(eff[t - 1]); gv[t] = g
        tgt = cell[g]
        swi = cur is None or tgt != cur
        if swi and cur is not None:
            sw.append((t, cur, tgt, g))
        cur = tgt
        q = t in qex
        if swi or q or epend:
            epend = align(t, vo, cur, q)
        kind[t] = 1 if (swi and t > t0 + 1) else (2 if q else 0)
        if q:
            k = qex[t]; lastq = k
            if cur[0] > 0 and (A['sc'] + sum(vo.values())) > 0:
                requalify(t, vo, k, adv[k])
        pos = {}
        for j, v in vo.items():
            o = O[t, j]
            if o > 0:
                pos[j] = v * C[t, j] / o if has[t, j] else v
            else:
                pos[j] = v * (1 + R[t, j])
        if A['ev'] > 0 and EO[t] > 0:
            A['ev'] *= E[t] / EO[t]
        if cur[0] <= 0 and A['sc'] != 0:
            A['fc'] += A['sc']; A['sc'] = 0.0
        A['sc'] *= 1 + R1Y[t]; A['fc'] *= 1 + R1Y[t]
        sv = sum(pos.values()); nav[t] = A['fc'] + A['sc'] + sv + A['ev']
        fs[t] = sv / nav[t]; fe[t] = A['ev'] / nav[t]; fsc[t] = A['sc'] / nav[t]; ffc[t] = A['fc'] / nav[t]
        cday[t] = A['scost'] + A['ecost'] - c0; bday[t] = A['sbuy'] + A['ebuy'] - b0
    for j, b in book.items():
        trades.append((b[0], Tn - 1, j, b[1], b[2] + pos.get(j, 0.0), False))
    ix = IDX[t0:]
    s_ = lambda a: pd.Series(a[t0:], ix)
    return dict(nav=s_(nav), fs=s_(fs), fe=s_(fe), fsc=s_(fsc), ffc=s_(ffc), g=s_(gv), kind=s_(kind), cost=s_(cday), buy=s_(bday),
                trades=pd.DataFrame(trades, columns=['t_in', 't_out', 'j', 'cost', 'proceeds', 'closed']),
                elog=pd.DataFrame(elog, columns=['t', 'amt', 'cost']), sw=pd.DataFrame(sw, columns=['t', 'from', 'to', 'g']),
                blog=pd.DataFrame(blog, columns=['t', 'j', 'val', 'lim']), scost=A['scost'], ecost=A['ecost'])


# =================================================================== 多頭判定落後（自寫，依 PREREG 第八節文字）
def episodes(e, reg, t0):
    """判定段：連續 reg==0 的 [b, x)；起漲點＝上一段結束日（第一段 t0）到 b 之間 e 最低；高點＝[b, x] 內最高。"""
    e = np.asarray(e, float); reg = np.asarray(reg); out = []; prev = t0; t = t0
    n = len(e)
    while t < n:
        if reg[t] == 0:
            b = t
            while t < n and reg[t] == 0:
                t += 1
            x = t if t < n else None
            lo = prev + int(np.argmin(e[prev:b + 1]))
            row = dict(b=b, x=x, trough=lo, entry_lag=b - lo, missed=e[b] / e[lo] - 1)
            if x is not None:
                pk = b + int(np.argmax(e[b:x + 1]))
                row.update(peak=pk, exit_lag=x - pk, giveback=e[x] / e[pk] - 1, dur=x - b)
            else:
                row.update(peak=None, exit_lag=None, giveback=None, dur=n - b)
            out.append(row); prev = x if x is not None else n - 1
        else:
            t += 1
    return pd.DataFrame(out)


def zz(e, thr):
    """zigzag：反轉 ≥thr 確認；回傳交替極值 [(i, 'T'/'P')]，最後未確認極值不列。自寫版。"""
    e = np.asarray(e, float); n = len(e)
    lo = hi = 0; mode = None
    for t in range(1, n):
        if e[t] < e[lo]:
            lo = t
        if e[t] > e[hi]:
            hi = t
        if e[t] / e[lo] - 1 >= thr:
            mode = 'up'; piv = [(lo, 'T')]; ext = lo; break
        if e[t] / e[hi] - 1 <= -thr:
            mode = 'down'; piv = [(hi, 'P')]; ext = hi; break
    if mode is None:
        return []
    for t in range(ext + 1, n):
        if mode == 'up':
            if e[t] > e[ext]:
                ext = t
            elif e[t] <= e[ext] * (1 - thr):
                piv.append((ext, 'P')); mode = 'down'; ext = t
        else:
            if e[t] < e[ext]:
                ext = t
            elif e[t] >= e[ext] * (1 + thr):
                piv.append((ext, 'T')); mode = 'up'; ext = t
    return piv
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
