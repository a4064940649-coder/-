#!/usr/bin/env python3
"""SWING-02 共用程式庫（複製自 agents/swing01/swinglib.py sha256 428736f3…，於 swing02/ 修改；swing01/ 原檔未動）。一律 python3 -I -B。
SWING-02 的改動（其餘照 SWING-01 原樣）：
  (1) simulate() 加參數 idle（'e50' 閒置放 0050＝原行為；'cash' 閒置放現金、0 利率）、extend（持有中再出現同格訊號→續抱：時間出場鐘與停損基準重設）、
      ban（禁買遮罩，CHECKLIST D4 用）。三者預設值時與 SWING-01 引擎逐位相同（dryrun_checks 驗證）。
  (2) 財報事件多帶單季營業利益 opi_s 與去年同季 opi_q4；新訊號 sig_E2（E＋可選「本業確認」「法人同向」）。
  (3) load_real2()：只載入本題用得到的資料（不載本益比、發行股數），降低記憶體。
  (4) trade_stats 多報報酬率口徑前 10 大占比。
以下為 SWING-01 原說明：
SWING-01 共用程式庫：資料載入（真實／合成同一介面）、四種主訊號、可執行日頻引擎、成績單。一律 python3 -I -B。
只讀既有檔；不寫任何檔（寫檔由 run.py／dryrun.py 決定）。不連網、不呼叫 git。

主訊號（依總監範圍更新：選股主訊號＝財報／籌碼／價值；技術面只當時機確認、出場）
  E 財報：單季 EPS 年增驚奇（價格標準化 SUE_p），財報實際上傳時戳 PIT，公告反應確認（上傳前一日收盤→訊號日收盤含息報酬 > 0）
  T 籌碼（投信）：近 5 日投信累積買超 ÷ 近 5 日成交量 ≥ 5%、5 日中 ≥4 日買超、當日買超；時機：收盤 ≥ MA20、5 日漲幅 ≤ 10%
  F 籌碼（外資）：近 20 日外資累積買超 ÷ 發行股數 ≥ 0.5%、20 日中 ≥12 日買超、當日買超；時機：收盤 ≥ MA20 且 ≥ MA60
  V 價值：E/P、B/P、殖利率三者股池內百分位平均 ≥ 0.70 且本益比 > 0；時機：當日為 60 日收盤新高的第一天
細節與參數全部寫在 PREREG.txt；本檔是它的程式實作。"""
import sys, math, glob
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
RS = Path('/home/user/-/research/tw_stock_selection')
RAW = RS / 'raw'
CACHE = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont')
E50_SPLICED = AG / 's75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
FIN_LONG = AG / 'o_pead_margin_surprise_low_attention/data/fin_long.parquet'
SURGE_BASE = AG / 'long_base_v3/base_daily_v3.csv.gz'
sys.path.insert(0, str(AG / 'o_ext_canslim_xs'))
import cslib  # noqa: E402  只用 exright_fix_chg／reduce_fix_chg／load_twt49u／load_reduce／tick（純函式）
sys.path.insert(0, str(AG / 'long_base_v3'))
import longlib as LB  # noqa: E402  只用 dsr()

END = pd.Timestamp('2026-10-22')
LIM_CUT = pd.Timestamp('2015-06-01')          # 之前漲跌幅 7%，之後 10%
ODD_DATE = pd.Timestamp('2020-10-26')         # 盤中零股上路；之前只能整股
T_START = pd.Timestamp('2014-04-30')          # 帳戶起始日收盤＝本金；2014-05-02 開盤起第一次交易
TRAIN = ('2014-05', '2018-12'); VALID = ('2019-01', '2026-10'); FULL = ('2014-05', '2026-10')
BEARS = {'2008': None, '2011': None, '2015': ('2015-01-01', '2015-12-31'), '2018': ('2018-01-01', '2018-12-31'),
         '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'), '2024-07～2025-04': ('2024-07-01', '2025-04-30')}
ANN = 245
FEE, TAX, MINFEE, TAX_ETF, XSLIP = 0.001425 * 0.28, 0.003, 20.0, 0.001, 0.003
COSTS = {'strict': 1.0, 'x2': 2.0, 'zero': 0.0}
LIQ_MIN = 3e7        # 60 日均成交值（元，無成交日記 0）
PX_MIN = 10.0
NBAR_MIN = 120
SLOTS = 10
CAP_PCT = 0.05       # 單筆不超過當日成交值 5%

CELLS = {   # 名稱: (訊號, 時間出場 H 日, 停損)
    'E_S10': ('E', 10, 0.08), 'E_M40': ('E', 40, 0.15), 'E_M60': ('E', 60, 0.15),
    'T_S5': ('T', 5, 0.08), 'T_S10': ('T', 10, 0.08), 'T_M20': ('T', 20, 0.15),
    'F_S10': ('F', 10, 0.08), 'F_M20': ('F', 20, 0.15), 'F_M40': ('F', 40, 0.15),
    'V_S10': ('V', 10, 0.08), 'V_M40': ('V', 40, 0.15), 'V_M60': ('V', 60, 0.15)}
PRM = dict(E_SUE_MIN=0.005, T_RATIO=0.05, T_DAYS=4, T_RET5_MAX=0.10, F_RATIO=0.005, F_DAYS=12, V_SCORE=0.70, V_HI=60)
# ---- SWING-02 格（名稱: (本業確認, 法人同向, 時間出場 H, 停損)）；全部格：續抱、閒置放 0050、10 檔、嚴成本
CELLS2 = {'E40X': (False, False, 40, 0.15), 'E60X': (False, False, 60, 0.15), 'EO40X': (True, False, 40, 0.15),
          'EI40X': (False, True, 40, 0.15), 'EOI40X': (True, True, 40, 0.15)}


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


def load_inst(IDX, ci):
    """上市三大法人逐股（股），2012-05-02 起：inst_twse_early（2012～2014）＋inst_twse（2015～）。缺列＝0。"""
    d = _read_parquets([RAW / 'tsd_extra/inst_twse_early/*/*.parquet', RAW / 'tsd_extra/inst_twse/*/*.parquet'], ['date', 'code', 'foreign', 'trust'])
    d['date'] = pd.to_datetime(d['date']); d['code'] = d['code'].astype(str)
    d = d.groupby(['date', 'code'], as_index=False)[['foreign', 'trust']].sum()
    first = d['date'].min()
    FO = to_panel(d, IDX, ci, 'foreign', 0.0); TR = to_panel(d, IDX, ci, 'trust', 0.0)
    avail = np.asarray(IDX >= first)
    return FO, TR, avail, str(first.date())


def load_per(IDX, ci):
    """上市本益比、股價淨值比、殖利率（官方，當日收盤算、盤後公布），2012-01 起。"""
    d = _read_parquets([RAW / 'tsd_extra/per_twse_early/*/*.parquet', RAW / 'tsd_extra/per_twse/*/*.parquet'], ['date', 'code', 'per', 'pbr', 'yield_pct'])
    d['date'] = pd.to_datetime(d['date']); d['code'] = d['code'].astype(str)
    d = d.drop_duplicates(['date', 'code'], keep='last')
    return to_panel(d, IDX, ci, 'per', np.nan), to_panel(d, IDX, ci, 'pbr', np.nan), to_panel(d, IDX, ci, 'yield_pct', np.nan), str(d['date'].min().date())


def load_shares(IDX, ci):
    """發行股數：外資持股月快照（上市）issued_shares，每個交易日用「快照日嚴格早於當日」的最新一份（MON-13 建議的 PIT 來源）。"""
    fs = sorted(glob.glob(str(RAW / 'ext_ownership/upstream_tsd/data/meta/foreign_holding/foreign_holding_*.csv.gz')))
    d = pd.concat([pd.read_csv(f, dtype={'stock_id': str}, usecols=['date', 'market', 'stock_id', 'issued_shares']) for f in fs], ignore_index=True)
    d = d[d['market'] == 'twse'].rename(columns={'stock_id': 'code'})
    d['date'] = pd.to_datetime(d['date'])
    d = d[d['code'].isin(ci) & (d['issued_shares'] > 0)].drop_duplicates(['date', 'code'], keep='last')
    sd = pd.DatetimeIndex(sorted(d['date'].unique()))
    S = np.full((len(sd), len(ci)), np.nan)
    si = {x: i for i, x in enumerate(sd)}
    S[d['date'].map(si).to_numpy(), d['code'].map(ci).to_numpy()] = d['issued_shares'].to_numpy(float)
    k = np.searchsorted(sd.values, IDX.values, side='left') - 1
    SH = np.full((len(IDX), len(ci)), np.nan)
    ok = k >= 0
    SH[ok] = S[k[ok]]
    return SH


def load_events(IDX, ci, G):
    """財報事件：fin_long 單季 EPS（2013Q1 起）＋filing_dates 中文財報最早上傳時戳。
    訊號日 s＝上傳日之後（嚴格）的第一個交易日；u0＝上傳日當天或之前最後一個交易日。"""
    f = pd.read_parquet(FIN_LONG, columns=['code', 'y', 'q', 'eps_s', 'opi_s'])
    f['code'] = f['code'].astype(str)
    f = f[f['code'].isin(ci)]
    fd = _read_parquets([RAW / 'tsd_extra/filing_dates/*/*.parquet'], ['code', 'year', 'season', 'doc_type', 'uploaded_at'])
    fd['code'] = fd['code'].astype(str)
    fd = fd[~fd['doc_type'].astype(str).str.contains('英文')]
    up = fd.groupby(['code', 'year', 'season'], as_index=False)['uploaded_at'].min().rename(columns={'year': 'y', 'season': 'q'})
    prev = f[['code', 'y', 'q', 'eps_s', 'opi_s']].copy(); prev['y'] = prev['y'] + 1; prev = prev.rename(columns={'eps_s': 'eps_q4', 'opi_s': 'opi_q4'})
    ev = f.merge(prev, on=['code', 'y', 'q'], how='left').merge(up, on=['code', 'y', 'q'], how='inner')
    return finish_events(ev, IDX, ci, G)


def finish_events(ev, IDX, ci, G):
    ev = ev.dropna(subset=['eps_s', 'eps_q4', 'uploaded_at']).copy()
    ud = pd.to_datetime(ev['uploaded_at']).dt.normalize().values
    s = np.searchsorted(IDX.values, ud, side='right')
    u0 = np.searchsorted(IDX.values, ud, side='right') - 1
    ok = (s < len(IDX)) & (u0 >= 1)
    ev = ev[ok].copy(); ev['s'] = s[ok]; ev['u0'] = u0[ok]; ev['j'] = ev['code'].map(ci).astype(int)
    ev['ear'] = G[ev['s'].to_numpy(), ev['j'].to_numpy()] / G[ev['u0'].to_numpy() - 1, ev['j'].to_numpy()] - 1
    return ev.reset_index(drop=True)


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


def load_real2():
    """SWING-02：只載入價格、0050、法人、財報事件、處置／全額交割（不載本益比、發行股數）。"""
    D = load_prices()
    IDX, ci = D['IDX'], D['ci']
    D['E50C'], D['E50O'], D['E50O_raw'] = load_e50(IDX)
    D['FO'], D['TR'], D['inst_avail'], D['inst_first'] = load_inst(IDX, ci)
    D['EV'] = load_events(IDX, ci, D['G'])
    D['DISP_X'], D['FD_X'], D['fd_first'] = load_lists(IDX, ci)
    codes = pd.Series(D['COLS'])
    D['common'] = (codes.str.fullmatch(r'[1-9]\d{3}') & ~codes.str.startswith('91')).to_numpy()
    return D


def load_real():
    D = load_prices()
    IDX, ci = D['IDX'], D['ci']
    D['E50C'], D['E50O'], D['E50O_raw'] = load_e50(IDX)
    D['FO'], D['TR'], D['inst_avail'], D['inst_first'] = load_inst(IDX, ci)
    D['PER'], D['PBR'], D['YLD'], D['per_first'] = load_per(IDX, ci)
    D['SH'] = load_shares(IDX, ci)
    D['EV'] = load_events(IDX, ci, D['G'])
    D['DISP_X'], D['FD_X'], D['fd_first'] = load_lists(IDX, ci)
    codes = pd.Series(D['COLS'])
    D['common'] = (codes.str.fullmatch(r'[1-9]\d{3}') & ~codes.str.startswith('91')).to_numpy()
    return D


# ================================================================ 合成資料（乾跑專用；結構同真實）
def make_synth(seed=7, N=60):
    rng = np.random.default_rng(seed)
    IDX = pd.bdate_range('2012-01-02', END)
    T = len(IDX)
    COLS = np.array([str(1101 + k) for k in range(N - 2)] + ['0050', '9101'])
    mu = rng.normal(0.0002, 0.0004, N); sg = rng.uniform(0.01, 0.03, N)
    r = rng.normal(mu, sg, (T, N))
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
    ci = D['ci']
    e = 50 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, T)))
    D['E50C'] = e; D['E50O'] = np.r_[e[0], e[:-1]] * (1 + rng.normal(0, 0.003, T)); D['E50O_raw'] = D['E50O'] / 2
    FO = rng.normal(0, 2e5, (T, N)); TR = rng.normal(0, 5e4, (T, N)) + (rng.random((T, N)) < 0.05) * 3e5
    av = np.asarray(IDX >= pd.Timestamp('2012-05-02')); FO[~av] = 0; TR[~av] = 0
    D.update(FO=FO, TR=TR, inst_avail=av, inst_first='2012-05-02')
    D['PER'] = np.where(rng.random((T, N)) < 0.1, np.nan, rng.uniform(-5, 40, (T, N)))
    D['PBR'] = rng.uniform(0.4, 5, (T, N)); D['YLD'] = rng.uniform(0, 8, (T, N)); D['per_first'] = '2012-01-02'
    D['SH'] = np.full((T, N), 5e7)
    rows = []
    for j, c in enumerate(COLS[:-2]):
        for y in range(2013, 2027):
            for q in (1, 2, 3, 4):
                dl = pd.Timestamp(y + (q == 4), {1: 5, 2: 8, 3: 11, 4: 3}[q], {1: 15, 2: 14, 3: 14, 4: 31}[q])
                if dl > END:
                    continue
                rows.append((c, y, q, rng.normal(1, 0.8), dl - pd.Timedelta(days=int(rng.integers(0, 40))) + pd.Timedelta(hours=int(rng.integers(9, 20)))))
    ev = pd.DataFrame(rows, columns=['code', 'y', 'q', 'eps_s', 'uploaded_at'])
    rng2 = np.random.default_rng(seed + 1000)                 # SWING-02：另一個亂數流產生合成營業利益，不改變 SWING-01 的合成序列
    ev['opi_s'] = np.where(rng2.random(len(ev)) < 0.1, np.nan, ev['eps_s'] * 1e8 + rng2.normal(0, 3e7, len(ev)))
    pv = ev[['code', 'y', 'q', 'eps_s', 'opi_s']].copy(); pv['y'] += 1; pv = pv.rename(columns={'eps_s': 'eps_q4', 'opi_s': 'opi_q4'})
    ev = ev.merge(pv, on=['code', 'y', 'q'], how='left')
    D['EV'] = finish_events(ev, IDX, ci, D['G'])
    D['DISP_X'] = rng.random((T, N)) < 0.002; D['FD_X'] = rng.random((T, N)) < 0.001; D['fd_first'] = '2015-01-05'
    D['common'] = np.array([c[0] != '0' and not c.startswith('91') for c in COLS])
    return D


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


def sig_E(D, U):
    T, N = D['C'].shape
    ev = D['EV']
    P = D['C'][ev['s'].to_numpy(), ev['j'].to_numpy()]
    sue = (ev['eps_s'].to_numpy() - ev['eps_q4'].to_numpy()) / P
    ok = np.isfinite(sue) & (ev['eps_s'].to_numpy() > 0) & (sue >= PRM['E_SUE_MIN']) & (ev['ear'].to_numpy() > 0)
    ok &= U[ev['s'].to_numpy(), ev['j'].to_numpy()]
    sig = np.zeros((T, N), bool); rank = np.full((T, N), np.nan)
    s, j, v = ev['s'].to_numpy()[ok], ev['j'].to_numpy()[ok], sue[ok]
    o = np.argsort(v)                                       # 同股同日多筆（罕見）→ 取 SUE 較大者
    sig[s[o], j[o]] = True; rank[s[o], j[o]] = v[o]
    return sig, rank


def sig_T(D, U):
    vol5 = roll_sum(D['VOL0'], 5)
    tr5 = roll_sum(D['TR'], 5)
    nb5 = roll_sum((D['TR'] > 0).astype(float), 5)
    av5 = roll_sum(D['inst_avail'][:, None].astype(float) * np.ones((1, D['C'].shape[1])), 5) >= 5
    with np.errstate(invalid='ignore', divide='ignore'):
        ratio = np.where(vol5 > 0, tr5 / vol5, np.nan)
        G = D['G']; ma20 = roll_mean(G, 20); r5 = G / shift(G, 5) - 1
        sig = U & av5 & (ratio >= PRM['T_RATIO']) & (nb5 >= PRM['T_DAYS']) & (D['TR'] > 0) & (G >= ma20) & (r5 <= PRM['T_RET5_MAX'])
    return np.nan_to_num(sig, nan=0).astype(bool), ratio


def sig_F(D, U):
    f20 = roll_sum(D['FO'], 20)
    nb20 = roll_sum((D['FO'] > 0).astype(float), 20)
    av20 = roll_sum(D['inst_avail'][:, None].astype(float) * np.ones((1, D['C'].shape[1])), 20) >= 20
    with np.errstate(invalid='ignore', divide='ignore'):
        ratio = f20 / D['SH']
        G = D['G']; ma20 = roll_mean(G, 20); ma60 = roll_mean(G, 60)
        sig = U & av20 & (ratio >= PRM['F_RATIO']) & (nb20 >= PRM['F_DAYS']) & (D['FO'] > 0) & (G >= ma20) & (G >= ma60)
    return np.nan_to_num(sig, nan=0).astype(bool), ratio


def _pct_rank_rows(X, M):
    """每列在 M 為 True 的格內做百分位排名（0～1，平均名次÷個數）；其餘 NaN。"""
    out = np.full(X.shape, np.nan)
    for t in range(X.shape[0]):
        m = M[t] & np.isfinite(X[t])
        if m.sum() < 20:
            continue
        out[t, m] = pd.Series(X[t, m]).rank(pct=True).to_numpy()
    return out


def sig_V(D, U):
    per, pbr, yld = D['PER'], D['PBR'], D['YLD']
    with np.errstate(invalid='ignore', divide='ignore'):
        ep = np.where(per > 0, 1 / per, np.nan)
        bp = np.where(pbr > 0, 1 / pbr, np.nan)
    dy = np.where(np.isfinite(yld), yld, 0.0)
    base = U & np.isfinite(ep) & np.isfinite(bp)
    sc = (_pct_rank_rows(ep, base) + _pct_rank_rows(bp, base) + _pct_rank_rows(np.where(base, dy, np.nan), base)) / 3
    G = D['G']; n = PRM['V_HI']
    hi = roll_max(G, n); hi_prev = shift(hi, 1)
    with np.errstate(invalid='ignore'):
        first_hi = (G >= hi - 1e-12) & (shift(G, 1) < hi_prev - 1e-12)
        sig = base & (sc >= PRM['V_SCORE']) & first_hi
    return np.nan_to_num(sig, nan=0).astype(bool), sc


def sig_E2(D, U, op_confirm=False, inst_confirm=False):
    """SWING-02：E（同 SWING-01：EPS_q>0、SUE_p≥0.5%、EAR>0、訊號日 s 在股池）
    ＋可選 本業確認：本季單季營業利益 − 去年同季單季營業利益 > 0（兩者都要有值；缺值＝不符合）
    ＋可選 法人同向：上傳日 u0 到訊號日 s（含兩端，與 EAR 同一段報酬日）外資＋投信買超股數合計 > 0，且這幾天法人資料都已開始提供。
    排序值＝SUE_p。回傳 (sig, rank, 事件表含各條件欄)。"""
    T, N = D['C'].shape
    ev = D['EV']
    s_, j_, u0 = ev['s'].to_numpy(), ev['j'].to_numpy(), ev['u0'].to_numpy()
    P = D['C'][s_, j_]
    with np.errstate(invalid='ignore', divide='ignore'):
        sue = (ev['eps_s'].to_numpy() - ev['eps_q4'].to_numpy()) / P
    base = np.isfinite(sue) & (ev['eps_s'].to_numpy() > 0) & (sue >= PRM['E_SUE_MIN']) & (ev['ear'].to_numpy() > 0) & U[s_, j_]
    opd = ev['opi_s'].to_numpy(float) - ev['opi_q4'].to_numpy(float)
    op_ok = np.isfinite(opd) & (opd > 0)
    INS = D['FO'] + D['TR']
    cs = np.vstack([np.zeros((1, N)), np.cumsum(INS, axis=0)])
    flow = cs[s_ + 1, j_] - cs[u0, j_]                         # 第 u0 日到第 s 日（含）合計
    av = D['inst_avail']
    in_ok = (flow > 0) & av[u0]
    ok = base.copy()
    if op_confirm:
        ok &= op_ok
    if inst_confirm:
        ok &= in_ok
    sig = np.zeros((T, N), bool); rank = np.full((T, N), np.nan)
    s, j, v = s_[ok], j_[ok], sue[ok]
    o = np.argsort(v)
    sig[s[o], j[o]] = True; rank[s[o], j[o]] = v[o]
    info = dict(n_base=int(base.sum()), n_op=int((base & op_ok).sum()), n_inst=int((base & in_ok).sum()), n_both=int((base & op_ok & in_ok).sum()), n_sel=int(ok.sum()))
    return sig, rank, info


def build_signals(D):
    U = universe(D)
    out = {'U': U}
    out['E'] = sig_E(D, U); out['T'] = sig_T(D, U); out['F'] = sig_F(D, U); out['V'] = sig_V(D, U)
    return out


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
