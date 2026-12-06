#!/usr/bin/env python3
"""NEW-03 共用程式庫：US-01S「美股同業牽動、台股落後補漲」。一律 python3 -I -B。
複製自 agents/swing02/swinglib.py（sha256 d8824ab7…；監控組 MON-34 已驗算該引擎），於 new03/ 修改；swing02/ 原檔未動（new03/swinglib_orig_copy.py 為原檔複本）。
原樣保留（逐字複製，未改一字）：tick／etf_tick／limits／roll_*／shift、load_prices／finish_prices／load_e50、_read_parquets／to_panel、load_lists／load_surge、
  synth_surge／universe、simulate（引擎）、_bounds／win／bears／yearly／trade_stats／cell_report（成績單）。
NEW-03 改動：
  (1) 常數：期間 2007-12-31 收盤起算、2008-01-02 開盤起交易；訓練 2008-01～2019-04、驗證 2019-05～2026-10；七段空頭含 2008、2011；20 檔。
  (2) 刪除財報、法人、本益比、發行股數載入與 E／T／F／V 訊號（本題不用）。
  (3) 新增：美股對齊報酬 us_returns()／load_us()、牽動統計 link_stats()、訊號 sig_us()、合成資料 make_synth()（含合成美股與對齊表）、load_real()。
只讀既有檔；不寫任何檔（寫檔由 run.py／dryrun_checks.py 決定）。不連網、不呼叫 git。規則全文在 PREREG.txt。"""
import sys, math, glob
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
RS = Path('/home/user/-/research/tw_stock_selection')
RAW = RS / 'raw'
CACHE = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont')
E50_SPLICED = AG / 's75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
SURGE_BASE = AG / 'long_base_v3/base_daily_v3.csv.gz'
USMKT = RAW / 'ext_usmkt/tables'
sys.path.insert(0, str(AG / 'o_ext_canslim_xs'))
import cslib  # noqa: E402  只用 exright_fix_chg／reduce_fix_chg／load_twt49u／load_reduce／tick（純函式）
sys.path.insert(0, str(AG / 'long_base_v3'))
import longlib as LB  # noqa: E402  只用 dsr()

END = pd.Timestamp('2026-10-22')
LIM_CUT = pd.Timestamp('2015-06-01')          # 之前漲跌幅 7%，之後 10%
ODD_DATE = pd.Timestamp('2020-10-26')         # 盤中零股上路；之前只能整股
T_START = pd.Timestamp('2007-12-31')          # 帳戶起始日收盤＝本金；2008-01-02 開盤起第一次交易
TRAIN = ('2008-01', '2019-04'); VALID = ('2019-05', '2026-10'); FULL = ('2008-01', '2026-10')
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
         '2018': ('2018-01-01', '2018-12-31'), '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-07～2025-04': ('2024-07-01', '2025-04-30')}
ANN = 245
FEE, TAX, MINFEE, TAX_ETF, XSLIP = 0.001425 * 0.28, 0.003, 20.0, 0.001, 0.003
COSTS = {'strict': 1.0, 'x2': 2.0, 'zero': 0.0}
LIQ_MIN = 3e7        # 60 日均成交值（元，無成交日記 0）
PX_MIN = 10.0
NBAR_MIN = 120
SLOTS = 20
CAP_PCT = 0.05       # 單筆不超過當日成交值 5%
CAPITAL = 1e7        # 主帳戶 1,000 萬

# ---- NEW-03 參數（PREREG 第五節，全部事前固定）
US_SER = ('SOX', 'NDX')
EST_WIN = 240        # 牽動估計窗（台股交易日）
EST_MIN = 180        # 窗內至少有成交的日數
LINK_Q = 0.70        # 牽動相關在股池內百分位 ≥ 0.70（前 30%）
TOPM = 2             # 每日訊號名單＝缺口前 TOPM×SLOTS（40）名
H_HOLD = 20          # 持有交易日
STOP_NONE = 1.0      # 不設停損（simulate 的停損條件 v ≤ ref×0 永不成立）
CELLS = {'SOX_K5': ('SOX', 5), 'SOX_K10': ('SOX', 10), 'SOX_K20': ('SOX', 20),
         'NDX_K5': ('NDX', 5), 'NDX_K10': ('NDX', 10), 'NDX_K20': ('NDX', 20)}


def tick(p):
    return cslib.tick(p)


def etf_tick(p):
    return np.where(np.asarray(p) < 50, 0.01, 0.05)


def limits(ref, pct):
    u = ref * (1 + pct); t = tick(u); u = np.floor(u / t + 1e-9) * t
    d = ref * (1 - pct); t = tick(d); d = np.ceil(d / t - 1e-9) * t
    return u, d


def roll_sum(a, n):
    return pd.DataFrame(a).rolling(n, min_periods=n).sum().to_numpy()


def roll_mean(a, n):
    return pd.DataFrame(a).rolling(n, min_periods=n).mean().to_numpy()


def roll_max(a, n):
    return pd.DataFrame(a).rolling(n, min_periods=n).max().to_numpy()


def shift(a, n):
    out = np.full(a.shape, np.nan)
    out[n:] = a[:-n]
    return out


# ================================================================ 價格面板（真實）
def load_prices():
    """S75 連續面板快取（上市；2015-01-05 前 asoul＋data_panel，之後官方）。漲跌價差經 TWT49U 除權息修正與減資修正（同正式口徑），
    含息日報酬 R、含息累積指數 G、參考價 REF、漲跌停（2015-06-01 前 7%）。"""
    z = np.load(CACHE / 'panel_cs.npz', allow_pickle=False)
    idx = pd.DatetimeIndex(z['IDX']); keep = idx <= END
    D = dict(IDX=idx[keep], COLS=np.array(z['COLS']).astype(str))
    g = lambda k: z[k][keep]
    O, C, VOL, AMT, CHG, MK = g('O'), g('C'), g('VOL'), g('AMT'), g('CHG'), g('MK')
    CHG, info1 = cslib.exright_fix_chg(D['IDX'], D['COLS'], C, CHG, MK, cslib.load_twt49u())
    CHG, info2 = cslib.reduce_fix_chg(D['IDX'], D['COLS'], C, CHG, MK, cslib.load_reduce())
    zi = np.load(CACHE / 'innov.npz', allow_pickle=False)
    assert zi['A'].shape == C.shape and np.array_equal(zi['COLS'].astype(str), D['COLS'])
    D.update(O=O, C=C, VOL=VOL, AMT=AMT, CHG=CHG, MK=MK, INNOV=zi['A'].astype(bool), info=dict(exright=info1, reduce=info2))
    return finish_prices(D)


def finish_prices(D):
    O, C, CHG, MK = D['O'], D['C'], D['CHG'], D['MK']
    T, N = C.shape
    has = np.isfinite(C) & (C > 0)
    ref = C - CHG
    ref[~(ref > 0)] = np.nan
    with np.errstate(invalid='ignore', divide='ignore'):
        R = C / ref - 1
    R[np.abs(R) > 0.5] = np.nan
    CF = pd.DataFrame(np.where(has, C, np.nan)).ffill().to_numpy()
    prevC = np.vstack([np.full((1, N), np.nan), CF[:-1]])
    with np.errstate(invalid='ignore', divide='ignore'):
        R = np.where(np.isfinite(R), R, np.where(has, C / prevC - 1, 0.0))
    R = np.where(np.isfinite(R), R, 0.0)
    REF = np.where(np.isfinite(ref), ref, prevC)
    cut = int(np.searchsorted(D['IDX'].values, np.datetime64(LIM_CUT), side='left'))
    LU = np.full((T, N), np.nan); LD = np.full((T, N), np.nan)
    LU[:cut], LD[:cut] = limits(REF[:cut], 0.07)
    LU[cut:], LD[cut:] = limits(REF[cut:], 0.10)
    D.update(has=has, R=R, CF=CF, REF=REF, LIMUP=LU, LIMDN=LD, G=np.cumprod(1 + R, axis=0),
             nbar=np.cumsum(MK > 0, axis=0), AMT0=np.where(has & np.isfinite(D['AMT']), D['AMT'], 0.0),
             VOL0=np.where(has & np.isfinite(D['VOL']), D['VOL'], 0.0))
    D['ci'] = {c: j for j, c in enumerate(D['COLS'])}
    return D


def load_e50(IDX):
    """0050 含息收盤指數（v2 銜接檔）與含息開盤指數（官方 OHLC：開盤÷收盤×含息收盤）。2015-01-05 前沒有開盤價：
    開盤指數＝前一日含息收盤（開盤成交視為以前一日收盤價位成交，不使用當天任何價格；PREREG 第四節）。"""
    s = pd.read_csv(E50_SPLICED, parse_dates=['date']).set_index('date')['adj'].sort_index()
    Cx = s.reindex(IDX.union(s.index)).ffill().reindex(IDX).to_numpy()
    e = pd.read_csv(CACHE / 'e50_ohlc.csv', parse_dates=['date']).set_index('date').reindex(IDX)
    ratio = (e['open'] / e['close']).to_numpy()
    prevC = np.r_[np.nan, Cx[:-1]]
    Ox = np.where(np.isfinite(ratio), Cx * ratio, prevC)
    raw_open = e['open'].to_numpy()
    return Cx, Ox, raw_open


# ================================================================ 其他輸入（真實）
def _read_parquets(pats, cols):
    fs = []
    for p in pats:
        fs += sorted(glob.glob(str(p)))
    return pd.concat([pd.read_parquet(f, columns=cols) for f in fs], ignore_index=True)


def to_panel(df, IDX, ci, col, fill):
    A = np.full((len(IDX), len(ci)), fill, dtype=float)
    di = {d: i for i, d in enumerate(IDX)}
    df = df[df['code'].isin(ci) & df['date'].isin(di)]
    A[df['date'].map(di).to_numpy(), df['code'].map(ci).to_numpy()] = df[col].to_numpy(float)
    return A


def load_lists(IDX, ci):
    """處置（上市）與全額交割名單 → (DISP_X, FD_X)：訊號日 t 應排除的格（PREREG 第三節 d、e）。"""
    T, N = len(IDX), len(ci)
    d = pd.read_csv(RAW / 'ext_ownership/upstream_tsd/data/meta/disposal.csv.gz', dtype={'stock_id': str})
    d = d[(d['market'] == 'twse') & d['stock_id'].isin(ci)]
    iv = IDX.values
    X = np.zeros((T, N), bool)
    for c, a, s, e in zip(d['stock_id'], d['announce_date'], d['start_date'], d['end_date']):
        if pd.isna(s) or pd.isna(e) or pd.isna(a):
            continue
        j = ci[c]
        a, s, e = np.datetime64(pd.Timestamp(a)), np.datetime64(pd.Timestamp(s)), np.datetime64(pd.Timestamp(e))
        i0 = int(np.searchsorted(iv, s, 'left')); i1 = int(np.searchsorted(iv, e, 'right'))
        X[i0:i1, j] = True                                   # 處置期間內的訊號日
        ia = int(np.searchsorted(iv, a, 'left'))             # 公告日（含）起到處置開始前一日：隔日將進入處置
        X[ia:i0, j] |= True
    f = _read_parquets([RAW / 'tsd_extra/fulldelivery_twse/*/*.parquet'], ['date', 'code'])
    f['date'] = pd.to_datetime(f['date']); f['code'] = f['code'].astype(str); f['v'] = 1.0
    FD = to_panel(f, IDX, ci, 'v', 0.0) > 0
    FDX = FD.copy(); FDX[:-1] |= FD[1:]                       # t 或 t+1 在名單（t+1 名單於 t 盤後公告）
    return X, FDX, str(f['date'].min().date())


def load_surge():
    b = pd.read_csv(SURGE_BASE, parse_dates=['date']).set_index('date')['navC']
    return b


# ================================================================ NEW-03：美股對齊報酬
def us_returns(align, px, IDX):
    """align：台美對齊表（欄 tw_date、us_close_date、n_new_us_sessions、us_prev_close_date_for_return；字串日期）。px：美股收盤 Series（index 日期）。
    回傳 IDX 每個台股日 D 的 u[D]＝收盤(us_close_date[D]) ÷ 收盤(us_prev_close_date_for_return[D]) − 1；n_new_us_sessions＝0 → 0（沒有新資訊）。
    u[D] 只含台北 D 日 09:00 開盤前已收盤的美股（對齊表規則）。美股收盤缺值時用該日或之前最後一筆（次數回報在 info）。"""
    a = align.copy()
    a.index = pd.to_datetime(a['tw_date'])
    miss = IDX.difference(a.index)
    assert len(miss) == 0, f'對齊表缺 {len(miss)} 個台股日'
    a = a.reindex(IDX)
    px = px.dropna().sort_index()
    d1 = pd.to_datetime(a['us_close_date']); d0 = pd.to_datetime(a['us_prev_close_date_for_return'])
    n = a['n_new_us_sessions'].astype(float).to_numpy()
    exact1 = d1.isin(px.index).to_numpy(); exact0 = d0.isin(px.index).to_numpy()
    c1 = px.reindex(d1, method='ffill').to_numpy(float); c0 = px.reindex(d0, method='ffill').to_numpy(float)
    with np.errstate(invalid='ignore', divide='ignore'):
        u = np.where(n > 0, c1 / c0 - 1, 0.0)
    assert np.isfinite(u).all(), '美股報酬有缺值'
    assert (d1.to_numpy() < IDX.values).all(), '前視：美股收盤日不早於台股日'
    info = dict(n_zero=int((n == 0).sum()), n_multi=int((n >= 2).sum()), ffill_close=int(((~exact1) & (n > 0)).sum()), ffill_prev=int(((~exact0) & (n > 0)).sum()))
    return u, info


def load_us(IDX):
    align = pd.read_csv(USMKT / 'tw_us_alignment.csv.gz', dtype=str,
                        usecols=['tw_date', 'us_close_date', 'n_new_us_sessions', 'us_prev_close_date_for_return'])
    U, INFO = {}, {}
    for s in US_SER:
        b = pd.read_csv(USMKT / 'best' / f'{s}.csv.gz', usecols=['date', 'close'])
        px = pd.Series(b['close'].to_numpy(float), index=pd.to_datetime(b['date']))
        U[s], INFO[s] = us_returns(align, px, IDX)
    return U, INFO


def load_real():
    """NEW-03：價格、0050、處置／全額交割、美股（不載財報、法人、本益比）。"""
    D = load_prices()
    IDX, ci = D['IDX'], D['ci']
    D['E50C'], D['E50O'], D['E50O_raw'] = load_e50(IDX)
    D['DISP_X'], D['FD_X'], D['fd_first'] = load_lists(IDX, ci)
    codes = pd.Series(D['COLS'])
    D['common'] = (codes.str.fullmatch(r'[1-9]\d{3}') & ~codes.str.startswith('91')).to_numpy()
    D['US'], D['US_INFO'] = load_us(IDX)
    return D


# ================================================================ 合成資料（乾跑專用；結構同真實）
def make_synth(seed=7, N=80):
    """合成台股面板＋合成美股兩序列＋合成對齊表（有美股休市日 n=0、連假 n≥2）。部分股票對美股有正 β，另加「落後補漲」成分（乾跑只檢查程式，不代表真實）。"""
    rng = np.random.default_rng(seed)
    IDX = pd.bdate_range('2007-01-02', END)
    T = len(IDX)
    # 美股日曆：台股日的前一個工作日；隨機 3% 台股日前一晚美股休市（n=0），隨機 1% 為連假（n=2）
    us_days = pd.bdate_range('2006-12-01', END)
    px = {s: pd.Series(1000 * np.exp(np.cumsum(rng.normal(0.0004, 0.016, len(us_days)))), index=us_days) for s in US_SER}
    rows = []; last = None
    for d in IDX:
        prev = us_days[us_days < d]
        c = prev[-1]
        k = rng.random()
        if k < 0.03 and last is not None:
            c = last                                         # 美股休市：us_close_date 沿用舊日
        n = int(((us_days > (last if last is not None else c - pd.Timedelta(days=1))) & (us_days <= c)).sum())
        p0 = last if last is not None else us_days[us_days < c][-1]
        rows.append((str(d.date()), str(c.date()), str(float(n)), str(p0.date())))
        last = c
    align = pd.DataFrame(rows, columns=['tw_date', 'us_close_date', 'n_new_us_sessions', 'us_prev_close_date_for_return'])
    US, INFO = {}, {}
    for s in US_SER:
        US[s], INFO[s] = us_returns(align, px[s], IDX)
    COLS = np.array([str(1101 + k) for k in range(N - 2)] + ['0050', '9101'])
    beta = rng.uniform(-0.2, 1.2, N)
    mu = rng.normal(0.0002, 0.0003, N); sg = rng.uniform(0.01, 0.025, N)
    uu = US['SOX']
    lag5 = pd.Series(uu).rolling(5, min_periods=1).sum().shift(1).fillna(0).to_numpy()
    r = mu + beta[None, :] * uu[:, None] * 0.6 + 0.02 * beta[None, :] * lag5[:, None] + rng.normal(0, 1, (T, N)) * sg
    C = np.round(30 * np.exp(np.cumsum(r, 0)) * rng.uniform(0.5, 3, N), 2)
    C = np.maximum(C, 1.0)
    O = np.round(np.vstack([C[:1], C[:-1]]) * (1 + rng.normal(0, 0.005, (T, N))), 2)
    MK = np.ones((T, N), np.int8)
    MK[:300, 5] = 0                                        # 晚上市
    MK[2500:, 7] = 0                                       # 下市
    halt = rng.random((T, N)) < 0.003
    C[halt] = np.nan; O[halt] = np.nan
    C[MK == 0] = np.nan; O[MK == 0] = np.nan
    CF = pd.DataFrame(C).ffill().to_numpy()
    prevC = np.vstack([np.full((1, N), np.nan), CF[:-1]])
    CHG = C - prevC
    exd = rng.random((T, N)) < 0.002                       # 合成除息：參考價＝前收×0.95
    CHG[exd] = C[exd] - prevC[exd] * 0.95
    VOL = rng.uniform(2e5, 5e6, (T, N)); VOL[~np.isfinite(C)] = np.nan
    AMT = VOL * C
    D = dict(IDX=IDX, COLS=COLS, O=O, C=C, VOL=VOL, AMT=AMT, CHG=CHG, MK=MK, INNOV=np.zeros((T, N), bool), info={})
    D = finish_prices(D)
    e = 50 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, T)))
    D['E50C'] = e; D['E50O'] = np.r_[e[0], e[:-1]] * (1 + rng.normal(0, 0.003, T)); D['E50O_raw'] = D['E50O'] / 2
    D['DISP_X'] = rng.random((T, N)) < 0.002; D['FD_X'] = rng.random((T, N)) < 0.001; D['fd_first'] = '2015-01-05'
    D['common'] = np.array([c[0] != '0' and not c.startswith('91') for c in COLS])
    D['US'], D['US_INFO'] = US, INFO
    D['SYN'] = dict(align=align, px=px, beta=beta)
    return D


# ================================================================ NEW-03：牽動統計與訊號
def _rsum(x, w):
    """滾動和：第 t 列＝x[t−w+1..t] 之和；t < w−1 為 NaN。"""
    c = np.cumsum(x, axis=0)
    out = np.full(x.shape, np.nan)
    out[w - 1] = c[w - 1]
    out[w:] = c[w:] - c[:-w]
    return out


def link_stats(D, u, win=EST_WIN):
    """每個訊號日 t、每檔股票：過去 win 個台股交易日（含 t）中「該股有成交」的日子，台股含息日報酬 R 對同日美股對齊報酬 u 的 β、相關、樣本數。
    R[t] 是 t−1 收盤 → t 收盤，u[t] 是 t 開盤前已收盤的美股，兩者同一段資訊期間；t 收盤後全部已知。"""
    M = (D['has'] & (D['MK'] > 0)).astype(float)
    r = np.where(M > 0, D['R'], 0.0)
    uu = u[:, None] * M
    n = _rsum(M, win)
    Sr = _rsum(r, win); Su = _rsum(uu, win)
    Sru = _rsum(r * uu, win); Suu = _rsum(uu * uu, win); Srr = _rsum(r * r, win)
    del r, uu, M
    with np.errstate(invalid='ignore', divide='ignore'):
        mr = Sr / n; mu = Su / n
        cov = Sru / n - mr * mu
        vu = Suu / n - mu * mu
        vr = Srr / n - mr * mr
        beta = cov / vu
        corr = cov / np.sqrt(vu * vr)
    ok = np.isfinite(beta) & np.isfinite(corr) & (n >= EST_MIN) & (vu > 0) & (vr > 0)
    beta[~ok] = np.nan; corr[~ok] = np.nan
    return beta, corr, n


def pct_rank_rows(X, M):
    """每列在 M 為 True 且 X 有值的格內做百分位（平均名次÷個數，0～1]；其餘 NaN。"""
    out = np.full(X.shape, np.nan)
    for t in range(X.shape[0]):
        m = M[t] & np.isfinite(X[t])
        k = int(m.sum())
        if k < 20:
            continue
        out[t, m] = pd.Series(X[t, m]).rank(method='average').to_numpy() / k
    return out


def us_cum(u, K):
    """U_K[t]＝Π_{d=t−K+1..t}(1+u[d]) − 1（t 收盤後已知；u[d] 皆在 d 開盤前已收盤）。"""
    lg = np.log1p(u)
    s = pd.Series(lg).rolling(K, min_periods=K).sum().to_numpy()
    return np.expm1(s)


def sig_us(D, U, beta, cpct, u, K, mode='up', beta_zero=False, topm=TOPM, slots=SLOTS):
    """訊號日 t（盤後）：
      牽動股 L＝股池 U ∩ β>0 ∩ 相關百分位 cpct ≥ LINK_Q；
      缺口 gap＝β×U_K − R_K（beta_zero＝True 時 gap＝−R_K，純反轉對照）；R_K＝G[t]÷G[t−K]−1（含息）；
      條件：L、gap>0；mode＝'up' 另要求 U_K>0（美股過去 K 日上漲）；'all' 不要求。
      訊號＝符合條件者中 gap 前 topm×slots 名；rank＝gap（大者先買）。"""
    T, N = D['C'].shape
    G = D['G']
    UK = us_cum(u, K)
    RK = np.full((T, N), np.nan)
    RK[K:] = G[K:] / G[:-K] - 1
    with np.errstate(invalid='ignore'):
        L = U & np.isfinite(beta) & (beta > 0) & np.isfinite(cpct) & (cpct >= LINK_Q)
        gap = (-RK) if beta_zero else (beta * UK[:, None] - RK)
        cond = L & np.isfinite(gap) & (gap > 0)
        if mode == 'up':
            cond &= (np.nan_to_num(UK, nan=-1.0) > 0)[:, None]
        else:
            assert mode == 'all'
    cond = np.nan_to_num(cond, nan=0).astype(bool)
    sig = np.zeros((T, N), bool); rank = np.full((T, N), np.nan)
    cap = topm * slots
    for t in np.flatnonzero(cond.any(1)):
        js = np.flatnonzero(cond[t])
        if len(js) > cap:
            o = np.lexsort((js, -gap[t, js]))[:cap]          # gap 大到小，同值依代號欄序
            js = js[o]
        sig[t, js] = True; rank[t, js] = gap[t, js]
    info = dict(days_with_signal=int(sig.any(1).sum()), mean_n_sig=float(sig.sum(1)[sig.any(1)].mean()) if sig.any() else 0.0,
                days_up=int((np.nan_to_num(UK, nan=-1) > 0).sum()), mean_linked=float(L.sum(1).mean()))
    return sig, rank, info


def synth_surge(IDX, seed=11):
    rng = np.random.default_rng(seed)
    return pd.Series(1e6 * np.exp(np.cumsum(rng.normal(0.0006, 0.015, len(IDX)))), index=IDX)


# ================================================================ 股池與訊號
def universe(D):
    """訊號日 t 的股池（PREREG 第三節）。"""
    amt60 = roll_mean(D['AMT0'], 60)
    U = (D['MK'] == 1) & D['common'][None, :] & ~D['INNOV'] & D['has'] & (D['C'] >= PX_MIN) & (amt60 >= LIQ_MIN) & (D['nbar'] >= NBAR_MIN)
    U &= ~D['DISP_X'] & ~D['FD_X']
    return np.nan_to_num(U, nan=0).astype(bool)


# ================================================================ 引擎
def simulate(D, sig, rank, H, stop, capital=1e6, cost='strict', slots=SLOTS, cap_pct=CAP_PCT, t_start=None, t_end=None, idle='e50', extend=False, ban=None):
    """日頻可執行模擬（PREREG 第五節）。訊號日 t 盤後 → t+1 開盤買；持有滿 H 個交易日於第 e+H 日開盤賣，或收盤市值 ≤ 買進金額×(1−stop) 的次日開盤賣。
    開盤漲停（≥漲停價）不買、改下一名；開盤跌停（≤跌停價）或無開盤價延後賣。閒置資金全部放 0050（含息，開盤成交，含成本）。"""
    cm = COSTS[cost]
    assert idle in ('e50', 'cash')
    use50 = idle == 'e50'
    if ban is not None:
        sig = sig & ~ban                                      # D4：禁買遮罩（訊號日 t 被遮掉＝t+1 不買）
    IDX = D['IDX']; T = t_end if t_end is not None else len(IDX)
    t0 = int(np.searchsorted(IDX.values, np.datetime64(T_START), side='left')) if t_start is None else t_start
    O, C, R, REF, AMT, MK = D['O'], D['CF'], D['R'], D['REF'], D['AMT'], D['MK']
    LU, LD = D['LIMUP'], D['LIMDN']
    E50C, E50O, E50raw = D['E50C'], D['E50O'], D['E50O_raw']
    fee, tax, minfee, xs = FEE * cm, TAX * cm, MINFEE * cm, XSLIP * cm
    odd_t = int(np.searchsorted(IDX.values, np.datetime64(ODD_DATE), side='left'))
    cash = 0.0 if use50 else float(capital); v50 = float(capital) if use50 else 0.0; pos = {}
    nav = np.full(T, np.nan); nav[t0] = capital
    log = []
    st = dict(n_sig=0, n_buy=0, blk_limup=0, blk_noopen=0, blk_lot=0, blk_cap=0, blk_nocash=0, noslot=0, sell_defer_limdn=0, sell_defer_noopen=0,
              sell_partial_cap=0, n_delist=0, buy_val=0.0, sell_val=0.0, fee=0.0, tax=0.0, slip=0.0, e50_cost=0.0, npos_sum=0, stockfrac_sum=0.0, n_extend=0)

    for t in range(t0 + 1, T):
        po = E50raw[t] if np.isfinite(E50raw[t]) and E50raw[t] > 0 else 100.0
        sl50 = 0.5 * cm * float(etf_tick(po)) / po
        if use50:
            v50 *= E50O[t] / E50C[t - 1]
        sold = set()
        # ---- 開盤：賣
        for j in list(pos):
            p = pos[j]
            if MK[t, j] == 0 and not MK[t:, j].any():
                cash += p['v']; st['n_delist'] += 1
                log.append((j, p['sig'], p['e'], t, p['cost'], p['proc'] + p['v'], 'delist', p['buyv'], p['next']))
                del pos[j]; sold.add(j); continue
            if not p['flag']:
                continue
            o = O[t, j]
            if not (np.isfinite(o) and o > 0):
                st['sell_defer_noopen'] += 1; continue
            if o <= LD[t, j] + 1e-9:
                st['sell_defer_limdn'] += 1; continue
            vopen = p['v'] * o / REF[t, j]
            frac = 1.0
            if cap_pct and np.isfinite(AMT[t, j]) and vopen > cap_pct * AMT[t, j]:
                frac = cap_pct * AMT[t, j] / vopen; st['sell_partial_cap'] += 1
            sl = 0.5 * cm * float(tick(o)) / o + xs
            gross = vopen * frac * (1 - sl)
            f = max(minfee, gross * fee) if fee > 0 else 0.0
            tx = gross * tax
            net = max(gross - f - tx, 0.0)                    # 極小部位時手續費下限不可使賣出淨額為負
            f = gross - tx - net if net == 0.0 else f
            cash += net; sold.add(j)
            st['sell_val'] += vopen * frac; st['fee'] += f; st['tax'] += tx; st['slip'] += vopen * frac * sl
            if frac >= 1.0:
                log.append((j, p['sig'], p['e'], t, p['cost'], p['proc'] + net, p['why'], p['buyv'], p['next']))
                del pos[j]
            else:
                p['proc'] += net; p['v'] *= (1 - frac)
        # ---- 開盤：買
        cand = np.flatnonzero(sig[t - 1])
        if len(cand):
            held = set(pos) | sold
            cand = [j for j in cand if j not in held]
            st['n_sig'] += len(cand)
            free = slots - len(pos)
            if cand:
                rk = rank[t - 1, cand]
                order = [cand[i] for i in np.lexsort((np.arange(len(cand)), -np.nan_to_num(rk, nan=-1e18)))]
                eq = cash + v50 + sum(p['v'] * (O[t, k] / REF[t, k] if np.isfinite(O[t, k]) and O[t, k] > 0 else 1.0) for k, p in pos.items())
                target = eq / slots
                avail = cash + v50 * (1 - sl50 - fee - TAX_ETF * cm) if use50 else cash
                for j in order:
                    if free <= 0:
                        st['noslot'] += 1; continue
                    o = O[t, j]
                    if not (np.isfinite(o) and o > 0):
                        st['blk_noopen'] += 1; continue
                    if o >= LU[t, j] - 1e-9:
                        st['blk_limup'] += 1; continue
                    sl = 0.5 * cm * float(tick(o)) / o + xs
                    px = o * (1 + sl)
                    budget = min(target, avail)
                    sh = int(budget / (px * (1 + fee)))
                    if t < odd_t:
                        sh = (sh // 1000) * 1000
                    if sh <= 0:
                        st['blk_lot' if budget >= 0.5 * target else 'blk_nocash'] += 1; continue
                    if cap_pct and np.isfinite(AMT[t, j]):
                        mx = int(cap_pct * AMT[t, j] / o)
                        if t < odd_t:
                            mx = (mx // 1000) * 1000
                        if sh > mx:
                            sh = mx; st['blk_cap'] += 1
                            if sh <= 0:
                                continue
                    f = max(minfee, sh * px * fee) if fee > 0 else 0.0
                    cst = sh * px + f
                    if cst > avail + 1e-6:
                        st['blk_nocash'] += 1; continue
                    avail -= cst; cash -= cst
                    st['buy_val'] += sh * o; st['fee'] += f; st['slip'] += sh * o * sl; st['n_buy'] += 1
                    pos[j] = dict(v=sh * o, buyv=sh * o, e=t, sig=t - 1, cost=cst, flag=False, why='', proc=0.0, new=True, ec=t, ref=sh * o, next=0)
                    free -= 1
        # ---- 結算 0050（閒置資金全部放 0050）；idle='cash' 時現金不動
        if not use50:
            pass
        elif cash < 0:
            g = -cash / (1 - sl50 - fee - TAX_ETF * cm)
            v50 -= g; st['e50_cost'] += g * (sl50 + fee + TAX_ETF * cm); cash = 0.0
        elif cash > 0:
            v50 += cash * (1 - sl50 - fee); st['e50_cost'] += cash * (sl50 + fee); cash = 0.0
        if use50:
            v50 *= E50C[t] / E50O[t]
        # ---- 收盤估值
        tot = 0.0
        for j, p in pos.items():
            if p['new']:
                p['v'] = p['v'] * (C[t, j] / O[t, j]); p['new'] = False
            else:
                p['v'] *= (1 + R[t, j])
            tot += p['v']
        nav[t] = v50 + cash + tot
        st['npos_sum'] += len(pos); st['stockfrac_sum'] += tot / nav[t]
        # ---- 盤後：續抱（SWING-02）：持有中、尚未掛出場單的部位，當日出現同格新訊號 → 視同明日開盤重新進場但不交易：
        #      時間出場鐘從明日起算、停損基準改為今日收盤市值
        if extend:
            for j, p in pos.items():
                if not p['flag'] and sig[t, j]:
                    p['ec'] = t + 1; p['ref'] = p['v']; p['next'] += 1; st['n_extend'] += 1
        # ---- 盤後：出場旗標
        for j, p in pos.items():
            if p['flag']:
                continue
            if t - p['ec'] + 1 >= H:
                p['flag'] = True; p['why'] = 'time'
            elif p['v'] <= p['ref'] * (1 - stop):
                p['flag'] = True; p['why'] = 'stop'
    for j, p in pos.items():
        log.append((j, p['sig'], p['e'], T - 1, p['cost'], p['proc'] + p['v'], 'open_end', p['buyv'], p['next']))
    navs = pd.Series(nav[t0:T], index=IDX[t0:T])
    lg = pd.DataFrame(log, columns=['j', 'sig_t', 'ent_t', 'exit_t', 'cost', 'proceeds', 'why', 'buyv', 'n_extend'])
    if len(lg):
        lg['code'] = D['COLS'][lg['j'].to_numpy()]; lg['ret'] = lg['proceeds'] / lg['cost'] - 1; lg['pnl'] = lg['proceeds'] - lg['cost']
        lg['sig_date'] = IDX[lg['sig_t'].to_numpy()]; lg['ent_date'] = IDX[lg['ent_t'].to_numpy()]; lg['exit_date'] = IDX[lg['exit_t'].to_numpy()]
        lg['hold_days'] = lg['exit_t'] - lg['ent_t']
    nd = T - 1 - t0
    st['avg_npos'] = st.pop('npos_sum') / nd; st['avg_stockfrac'] = st.pop('stockfrac_sum') / nd
    return navs, lg, st


# ================================================================ 成績單
def _bounds(idx, a, b):
    pa, pb = pd.Period(a, 'M'), pd.Period(b, 'M')
    w = idx[(idx >= pa.to_timestamp()) & (idx <= pb.to_timestamp(how='end'))]
    pre = idx[idx < w[0]]
    return (pre[-1] if len(pre) else w[0]), w[0], w[-1]


def win(nav, a, b, n_trials=1):
    nav = pd.Series(nav).dropna().astype(float)
    d0, w0, w1 = _bounds(nav.index, a, b)
    s = nav.loc[d0:w1]; r = s.pct_change().iloc[1:]; n = len(r)
    g = float((1 + r).prod()); cagr = g ** (ANN / n) - 1 if g > 0 else -1.0
    dd = s / s.cummax() - 1; tr = dd.idxmin(); pk = s.loc[:tr].idxmax()
    sd = float(r.std(ddof=1)); sh = float(r.mean() / sd * math.sqrt(ANN)) if sd > 0 else float('nan')
    sk, ku = float(r.skew()), float(r.kurt() + 3)
    return dict(base=str(d0.date()), end=str(w1.date()), n_days=n, total_ret=g - 1, CAGR=cagr, maxDD=float(dd.min()), dd_peak=str(pk.date()),
                dd_trough=str(tr.date()), sharpe=sh, vol=sd * math.sqrt(ANN), skew=sk, kurt=ku, dsr=LB.dsr(sh, n, n_trials, sk, ku), n_trials=int(n_trials))


def bears(nav):
    nav = pd.Series(nav).dropna().astype(float); o = {}
    for k, w in BEARS.items():
        if w is None or nav.index[0] > pd.Timestamp(w[0]):
            o[k] = None; continue
        s = nav.loc[w[0]:w[1]]; dd = s / s.cummax() - 1
        o[k] = dict(mdd=float(dd.min()), seg_ret=float(s.iloc[-1] / s.iloc[0] - 1))
    return o


def yearly(nav):
    nav = pd.Series(nav).dropna().astype(float); ye = nav.groupby(nav.index.year).last(); prev = nav.iloc[0]; out = {}
    for y, v in ye.items():
        out[int(y)] = float(v / prev - 1); prev = v
    return out


def trade_stats(lg, a, b):
    """以進場日落在 [a 月, b 月] 的交易統計（含期末未平倉，以最後收盤估值）。"""
    if lg is None or not len(lg):
        return dict(n=0)
    x = lg[(lg['ent_date'] >= pd.Period(a, 'M').to_timestamp()) & (lg['ent_date'] <= pd.Period(b, 'M').to_timestamp(how='end'))]
    if not len(x):
        return dict(n=0)
    pn = x['pnl'].sort_values(ascending=False)
    tot = float(x['pnl'].sum())
    top10 = float(pn.iloc[:10].sum())
    rr = x['ret'].sort_values(ascending=False); rtot = float(x['ret'].sum()); rtop = float(rr.iloc[:10].sum())
    return dict(n=int(len(x)), n_closed=int((x['why'] != 'open_end').sum()), win_rate=float((x['ret'] > 0).mean()), mean_ret=float(x['ret'].mean()),
                median_ret=float(x['ret'].median()), avg_hold_days=float(x['hold_days'].mean()), total_pnl=tot, top10_pnl=top10,
                top10_share=(top10 / tot) if tot > 0 else float('nan'), why=x['why'].value_counts().to_dict(),
                ret_sum=rtot, top10_ret_sum=rtop, top10_share_ret=(rtop / rtot) if rtot > 0 else float('nan'),
                n_extended=int((x['n_extend'] > 0).sum()) if 'n_extend' in x else 0)


def cell_report(nav, lg, st, e50nav, n_trials):
    rep = dict(train=win(nav, *TRAIN, n_trials), valid=win(nav, *VALID, n_trials), full=win(nav, *FULL, n_trials),
               bears=bears(nav), yearly=yearly(nav), trades=dict(train=trade_stats(lg, *TRAIN), valid=trade_stats(lg, *VALID), full=trade_stats(lg, *FULL)))
    yrs = len(nav) / ANN
    avgnav = float(nav.mean())
    costs = st['fee'] + st['tax'] + st['slip'] + st['e50_cost']
    rep['turnover_per_year'] = st['buy_val'] / avgnav / yrs
    rep['cost_pct_nav_per_year'] = costs / avgnav / yrs
    rep['cost_total'] = costs
    pnl_gross = (float(lg['pnl'].sum()) if len(lg) else 0.0) + st['fee'] + st['tax'] + st['slip']
    rep['stock_cost_share_of_gross_trade_pnl'] = (st['fee'] + st['tax'] + st['slip']) / pnl_gross if pnl_gross > 0 else float('nan')
    rep['engine'] = {k: (float(v) if isinstance(v, (float, np.floating)) else int(v)) for k, v in st.items()}
    yb = yearly(e50nav.loc[nav.index[0]:]); yy = rep['yearly']
    rep['yearly_vs_0050_pp'] = {y: (yy[y] - yb[y]) * 100 for y in yy if y in yb}
    return rep

