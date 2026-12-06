#!/usr/bin/env python3
"""NEW-04 共用程式庫：事件型「現金減資」策略（董事會決議現金減資公告後買進、持有 H 個交易日）。一律 python3 -I -B。
複製自 agents/new03/uslib.py（sha256 5e9d89f8…；其引擎複製自 swing02/swinglib.py，監控組 MON-34 驗算過），於 new04/ 修改；new03/ 原檔未動
（new04/uslib_orig_copy.py 為原檔複本，dryrun_checks 用它比對引擎逐位相同）。
逐字複製（未改一字）：tick／etf_tick／limits／roll_*／shift、finish_prices／load_e50、_read_parquets／to_panel、load_lists／load_surge、synth_surge、
  simulate（引擎）、_bounds／win／bears／yearly／trade_stats／cell_report（成績單）。
NEW-04 改動：
  (1) 常數：訓練 2008-01～2019-03、驗證 2019-04～2026-10；10 檔；股池 60 日均成交值 ≥ 500 萬、日 K ≥ 60 根、不設價格下限。
  (2) 刪除美股與牽動訊號。
  (3) 新增：現金減資事件辨識 load_events()（重大訊息主旨，規則同 phase1_events.py）、首次條件、事件訊號 sig_ev()、
      減資參考價重建 rebuild_reduce()／apply_reduce_ref()（停止買賣期與恢復買賣日價格不連續的修正）、load_prices_ev()、合成資料 make_synth()（含合成減資停止買賣）、
      同日同池等權對照 pool_excess()（描述）。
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
NEWS = RAW / 'ext_events/news_subjects'
FHOLD = RAW / 'ext_ownership/upstream_tsd/data/meta/foreign_holding'
sys.path.insert(0, str(AG / 'o_ext_canslim_xs'))
import cslib  # noqa: E402  只用 exright_fix_chg／reduce_fix_chg／load_twt49u／load_reduce／tick（純函式）
sys.path.insert(0, str(AG / 'long_base_v3'))
import longlib as LB  # noqa: E402  只用 dsr()

END = pd.Timestamp('2026-10-22')
LIM_CUT = pd.Timestamp('2015-06-01')          # 之前漲跌幅 7%，之後 10%
ODD_DATE = pd.Timestamp('2020-10-26')         # 盤中零股上路；之前只能整股
T_START = pd.Timestamp('2007-12-31')          # 帳戶起始日收盤＝本金；2008-01-02 開盤起第一次交易
TRAIN = ('2008-01', '2019-03'); VALID = ('2019-04', '2026-10'); FULL = ('2008-01', '2026-10')
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
         '2018': ('2018-01-01', '2018-12-31'), '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-07～2025-04': ('2024-07-01', '2025-04-30')}
ANN = 245
FEE, TAX, MINFEE, TAX_ETF, XSLIP = 0.001425 * 0.28, 0.003, 20.0, 0.001, 0.003
COSTS = {'strict': 1.0, 'x2': 2.0, 'zero': 0.0}
LIQ_MIN = 5e6        # 60 日均成交值（元，無成交日記 0）≥ 500 萬
PX_MIN = 0.0         # 不設價格下限
NBAR_MIN = 60
SLOTS = 10
CAP_PCT = 0.05       # 單筆不超過當日成交值 5%
CAPITAL = 1e7        # 主帳戶 1,000 萬

# ---- NEW-04 參數（PREREG，全部事前固定）
CASH_RE = '現金減資|退還股款|現金退還|返還股款|退還股東|現金返還|發還股款|退回股款'
BOARD_RE = '董事會'
ACT_RE = '決議|通過|擬'
EXCL_RE = ('彌補虧損|子公司|代.{0,12}公告|基準日|換股|換發|變更登記|債權人|調整|不繼續|撤銷|撤回|取消|終止|停止辦理|暫緩|延後|'
           '更正|補充|股東會|股東常會|股東臨時會|恢復買賣|停止買賣|庫藏|限制員工|註銷|投資公司|轉投資|被投資|孫公司|分公司|核准|生效|發放|計畫書|計劃書')
DEDUP_DAYS = 180     # 同公司 180 個日曆日內只取第一則
FIRST_DAYS = 1095    # 「首次」：過去 1,095 個日曆日內同公司沒有現金減資董事會決議（主旨史料 1998-12 起）
STOP_NONE = 1.0      # 不設停損
PAR = 10.0           # 面額（2019 前全部 10 元；重建只用在 2015-08 前）
REDUCE_OFFICIAL_FROM = pd.Timestamp('2015-08-24')
CELLS = {'ALL_H20': ('all', 20), 'ALL_H60': ('all', 60), 'ALL_H120': ('all', 120),
         'FIRST_H20': ('first', 20), 'FIRST_H60': ('first', 60), 'FIRST_H120': ('first', 120)}
MIN_TRAIN_TRADES = 40

# ---- 以下逐字複製自 uslib_orig_copy.py：tick、etf_tick、limits、roll_sum、roll_mean、roll_max、shift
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
# ---- 逐字複製結束


# ================================================================ 價格面板（真實）＋減資參考價
def load_prices_ev(rebuilt=None):
    """同 uslib.load_prices（S75 連續面板快取、TWT49U 除權息修正、官方減資表修正），另在 finish_prices 之前套用 2015-08-24 前的重建減資參考價
    （apply_reduce_ref；rebuilt＝rebuild_reduce() 的表）。"""
    z = np.load(CACHE / 'panel_cs.npz', allow_pickle=False)
    idx = pd.DatetimeIndex(z['IDX']); keep = idx <= END
    D = dict(IDX=idx[keep], COLS=np.array(z['COLS']).astype(str))
    g = lambda k: z[k][keep]
    O, C, VOL, AMT, CHG, MK = g('O'), g('C'), g('VOL'), g('AMT'), g('CHG'), g('MK')
    CHG, info1 = cslib.exright_fix_chg(D['IDX'], D['COLS'], C, CHG, MK, cslib.load_twt49u())
    CHG, info2 = cslib.reduce_fix_chg(D['IDX'], D['COLS'], C, CHG, MK, cslib.load_reduce())
    info3 = None
    if rebuilt is not None:
        CHG, info3 = apply_reduce_ref(D['IDX'], D['COLS'], C, CHG, rebuilt)
    zi = np.load(CACHE / 'innov.npz', allow_pickle=False)
    assert zi['A'].shape == C.shape and np.array_equal(zi['COLS'].astype(str), D['COLS'])
    D.update(O=O, C=C, VOL=VOL, AMT=AMT, CHG=CHG, MK=MK, INNOV=zi['A'].astype(bool), info=dict(exright=info1, reduce=info2, reduce_rebuilt=info3))
    return finish_prices(D)


# ---- 以下逐字複製自 uslib_orig_copy.py：finish_prices、load_e50、_read_parquets、to_panel、load_lists、load_surge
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
# ---- 逐字複製結束


# ================================================================ NEW-04：事件
def classify_subjects(s):
    """s：主旨（已去空白）Series → 布林：現金減資董事會決議。"""
    return s.str.contains(CASH_RE) & s.str.contains(BOARD_RE) & s.str.contains(ACT_RE) & ~s.str.contains(EXCL_RE)


def dedupe_first(ev):
    """ev：欄 stock_id、date（Timestamp）、time，已過濾為現金減資董事會決議。回傳 (去重後事件, 加 first 欄)。
    去重：同公司距上一個「保留事件」≤ DEDUP_DAYS 日曆日者丟掉。first：距同公司前一個保留事件 > FIRST_DAYS 日曆日（或沒有前例）。"""
    ev = ev.sort_values(['stock_id', 'date', 'time'], kind='mergesort')
    keep, first = [], []
    last = {}
    for i, c, d in zip(ev.index, ev['stock_id'], ev['date']):
        p = last.get(c)
        if p is None or (d - p).days > DEDUP_DAYS:
            keep.append(i); first.append(p is None or (d - p).days > FIRST_DAYS); last[c] = d
    out = ev.loc[keep].copy(); out['first'] = first
    return out


def load_events():
    """重大訊息主旨全歷史 → 現金減資董事會決議事件（4 碼代號；全部市場，是否上市由價格面板在訊號日判定）。欄：stock_id、date、time、subject、first。"""
    L = []
    for f in sorted(glob.glob(str(NEWS / 'news_*.csv.gz'))):
        d = pd.read_csv(f, dtype=str, usecols=['stock_id', 'date', 'time', 'subject'])
        d = d[d['subject'].str.contains('減資', na=False)]
        L.append(d)
    d = pd.concat(L, ignore_index=True)
    d = d[d['stock_id'].str.fullmatch(r'\d{4}', na=False)].copy()
    d['s'] = d['subject'].str.replace(r'\s', '', regex=True)
    d = d[classify_subjects(d['s'])].copy()
    d['date'] = pd.to_datetime(d['date']); d['time'] = d['time'].fillna('')
    return dedupe_first(d)[['stock_id', 'date', 'time', 'subject', 'first']].reset_index(drop=True)


def sig_ev(D, U, ev, mode):
    """事件 → 訊號矩陣。進場日 e＝發布日之後第一個交易日（盤前、盤中、盤後公告一律等次日）；訊號日＝e−1（引擎在 t+1 開盤買）。
    訊號日須在股池 U；mode＝'first' 只用首次事件。排序值＝訊號日 60 日均成交值（大者先）。回傳 sig、rank、事件明細 DataFrame。"""
    IDX, ci = D['IDX'], D['ci']
    T, N = len(IDX), len(ci)
    sig = np.zeros((T, N), bool); rank = np.full((T, N), np.nan)
    amt60 = roll_mean(D['AMT0'], 60)
    rows = []
    for c, d, f in zip(ev['stock_id'], ev['date'], ev['first']):
        if mode == 'first' and not f:
            continue
        if c not in ci:
            continue
        e = int(np.searchsorted(IDX.values, np.datetime64(d), side='right'))
        if e >= T or e < 1:
            continue
        assert IDX[e] > d, '前視：進場日不晚於公告日'
        j = ci[c]; t = e - 1
        inu = bool(U[t, j])
        rows.append((c, d, IDX[e], inu, bool(f)))
        if inu:
            sig[t, j] = True; rank[t, j] = amt60[t, j]
    det = pd.DataFrame(rows, columns=['code', 'pub_date', 'entry_date', 'in_universe', 'first'])
    return sig, rank, det


# ================================================================ NEW-04：減資停止買賣期與參考價
def find_halts(D, ev, horizon_days=500):
    """每個事件（上市欄）公告後 horizon_days 日曆日內，面板上第一段「連續 ≥ 2 個交易日沒有成交、前後都有成交」的缺口 → (code, gap_start, gap_end)。
    只用來修正價格（事後資料，不當進場條件）。"""
    IDX, ci, has = D['IDX'], D['ci'], D['has_raw'] if 'has_raw' in D else None
    out = []
    for c, d in zip(ev['stock_id'], ev['date']):
        if c not in ci:
            continue
        j = ci[c]
        h = has[:, j]
        k = int(np.searchsorted(IDX.values, np.datetime64(d), side='right'))
        k2 = int(np.searchsorted(IDX.values, np.datetime64(d + pd.Timedelta(days=horizon_days)), side='right'))
        t = max(k, 1)
        while t < min(k2, len(IDX)):
            if not h[t] and h[t - 1]:
                u = t
                while u < len(IDX) and not h[u]:
                    u += 1
                if u < len(IDX) and u - t >= 2:
                    out.append((c, IDX[t], IDX[u])); break
                t = u
            t += 1
    return pd.DataFrame(out, columns=['code', 'gap_start', 'gap_end']).drop_duplicates()


def rebuild_reduce(D0, halts, shares, official):
    """2015-08-24 前（官方表沒有）的恢復買賣日參考價重建。D0：未修正的面板 dict（IDX、ci、C、has_raw）；halts：find_halts()；
    shares：DataFrame(date, code, issued_shares) 月快照；official：官方減資表（date、code、ref_price；含 tail）。
    r＝1 − S(恢復日含後第一份)÷S(停止前最後一份)；ref＝(停止前收盤 − PAR×r)÷(1 − r)。
    合格：r ≥ 0.01、ref > 0、|恢復日收盤 ÷ ref − 1| ≤ 漲跌幅 + 0.005。回傳表（code、date＝恢復日、ref_price、r、ok、src）。"""
    IDX, ci, C = D0['IDX'], D0['ci'], D0['C']
    offk = dict(zip(zip(official['code'], official['date']), official['ref_price']))
    rows = []
    for c, gs, ge in zip(halts['code'], halts['gap_start'], halts['gap_end']):
        if ge >= REDUCE_OFFICIAL_FROM:
            continue                                       # 官方表（cslib.reduce_fix_chg）已處理
        if (c, ge) in offk:                                # 2015-08-24 前但有官方參考價（build_info tail：3040 2015-01-23）
            rows.append((c, ge, float(offk[(c, ge)]), np.nan, True, 'official_tail')); continue
        j = ci[c]
        s = shares[shares['code'] == c].sort_values('date')
        b = s[s['date'] < gs]; a = s[s['date'] >= ge]
        t0 = IDX.get_loc(gs); t = IDX.get_loc(ge)
        prev = C[t0 - 1, j]
        if not len(b) or not len(a):
            rows.append((c, ge, np.nan, np.nan, False, 'no_shares')); continue
        r = 1 - float(a['issued_shares'].iloc[0]) / float(b['issued_shares'].iloc[-1])
        ref = (prev - PAR * r) / (1 - r) if r < 1 else np.nan
        lim = 0.07 if ge < LIM_CUT else 0.10
        ok = bool(r >= 0.01 and np.isfinite(ref) and ref > 0 and abs(C[t, j] / ref - 1) <= lim + 0.005)
        rows.append((c, ge, ref, r, ok, 'rebuilt'))
    return pd.DataFrame(rows, columns=['code', 'date', 'ref_price', 'r', 'ok', 'src'])


def apply_reduce_ref(IDX, COLS, C, CHG, tab):
    """tab 中 ok＝True 的列：恢復日當天有成交 → CHG＝收盤 − 參考價（同 cslib.reduce_fix_chg 的做法）。
    不合格的列：CHG＝0（參考價視同當日收盤、當日報酬 0）。理由：cslib.exright_fix_chg 規則 (b) 會把「前一日無成交、漲跌 ≤ 10.5%」的恢復日
    改成 收盤 − 停止前收盤，等於把減資的機械跳升記成報酬；本題不合格時一律中性處理（只抹掉當天真實漲跌，誤差 ≤ 漲跌幅）。"""
    CHG = np.array(CHG, dtype=float, copy=True)
    di = {d: i for i, d in enumerate(pd.DatetimeIndex(IDX))}; ci = {c: j for j, c in enumerate(COLS)}
    n = nf = 0
    for c, d, ref, ok in zip(tab['code'], tab['date'], tab['ref_price'], tab['ok']):
        if d in di and c in ci:
            t, j = di[d], ci[c]
            if np.isfinite(C[t, j]) and C[t, j] > 0:
                if ok:
                    CHG[t, j] = C[t, j] - ref; n += 1
                else:
                    CHG[t, j] = 0.0; nf += 1
    return CHG, dict(n_applied=n, n_failed_set_zero=nf)


def load_shares_snap():
    fs = sorted(glob.glob(str(FHOLD / 'foreign_holding_*.csv.gz')))
    d = pd.concat([pd.read_csv(f, dtype={'stock_id': str}, usecols=['date', 'market', 'stock_id', 'issued_shares']) for f in fs], ignore_index=True)
    d = d[(d['market'] == 'twse') & (d['issued_shares'] > 0)].rename(columns={'stock_id': 'code'})
    d['date'] = pd.to_datetime(d['date'])
    return d[['date', 'code', 'issued_shares']]


def load_official_reduce():
    e = cslib.load_reduce()[['date', 'code', 'ref_price']].copy()
    tail = pd.DataFrame([(pd.Timestamp('2015-01-23'), '3040', 41.28)], columns=['date', 'code', 'ref_price'])   # build_info tail_only_dropped
    return pd.concat([e, tail], ignore_index=True)


def load_real():
    """NEW-04：事件、價格（含重建減資參考價）、0050、處置／全額交割。"""
    ev = load_events()
    # 第一次：未修正面板，只拿來找停止買賣缺口與停止前收盤
    z = np.load(CACHE / 'panel_cs.npz', allow_pickle=False)
    idx = pd.DatetimeIndex(z['IDX']); keep = idx <= END
    COLS = np.array(z['COLS']).astype(str)
    C0 = z['C'][keep]
    D0 = dict(IDX=idx[keep], ci={c: j for j, c in enumerate(COLS)}, C=C0, has_raw=np.isfinite(C0) & (C0 > 0))
    del z
    halts = find_halts(D0, ev)
    rebuilt = rebuild_reduce(D0, halts, load_shares_snap(), load_official_reduce())
    del D0, C0
    D = load_prices_ev(rebuilt)
    IDX, ci = D['IDX'], D['ci']
    D['E50C'], D['E50O'], D['E50O_raw'] = load_e50(IDX)
    D['DISP_X'], D['FD_X'], D['fd_first'] = load_lists(IDX, ci)
    codes = pd.Series(D['COLS'])
    D['common'] = (codes.str.fullmatch(r'[1-9]\d{3}') & ~codes.str.startswith('91')).to_numpy()
    D['EV'] = ev; D['HALTS'] = halts; D['REBUILT'] = rebuilt
    return D


# ================================================================ 股池（PREREG 第三節）
def universe(D):
    """訊號日 t 的股池：上市 4 碼普通股（排除 91 開頭、創新板）、t 日有成交、60 日均成交值 ≥ 500 萬（無成交日記 0）、日 K ≥ 60 根、不在處置／隔日處置、t 或 t+1 非全額交割。"""
    amt60 = roll_mean(D['AMT0'], 60)
    U = (D['MK'] == 1) & D['common'][None, :] & ~D['INNOV'] & D['has'] & (D['C'] >= PX_MIN) & (amt60 >= LIQ_MIN) & (D['nbar'] >= NBAR_MIN)
    U &= ~D['DISP_X'] & ~D['FD_X']
    return np.nan_to_num(U, nan=0).astype(bool)


def pool_excess(D, U, lg):
    """描述：每筆交易（進場 e、出場 x）事件股收盤含息報酬 G[x−1]/G[e−1] 減「訊號日 e−1 股池全部股票」同期等權平均。回傳 DataFrame。"""
    G = D['G']; rows = []
    for j, e, x, dt in zip(lg['j'], lg['ent_t'], lg['exit_t'], lg['ent_date']):
        a, b = e - 1, max(x - 1, e)
        u = np.flatnonzero(U[a])
        if not len(u):
            continue
        ev = G[b, j] / G[a, j] - 1
        pl = float(np.nanmean(G[b, u] / G[a, u] - 1))
        rows.append((dt, ev, pl, ev - pl))
    return pd.DataFrame(rows, columns=['ent_date', 'ev_ret', 'pool_ret', 'excess'])


def clustered_t(x, dates):
    """按進場年月叢集的 t（平均÷叢集標準誤）。"""
    s = pd.Series(np.asarray(x, float), index=pd.DatetimeIndex(dates))
    g = s.groupby(s.index.to_period('M'))
    m = s.mean(); n = len(s); k = g.ngroups
    if k < 2:
        return float('nan')
    u = g.apply(lambda v: (v - m).sum()).to_numpy()
    se = math.sqrt((k / (k - 1)) * (u ** 2).sum()) / n
    return float(m / se) if se > 0 else float('nan')


# ---- 以下逐字複製自 uslib_orig_copy.py：synth_surge
def synth_surge(IDX, seed=11):
    rng = np.random.default_rng(seed)
    return pd.Series(1e6 * np.exp(np.cumsum(rng.normal(0.0006, 0.015, len(IDX)))), index=IDX)
# ---- 逐字複製結束


# ================================================================ 合成資料（乾跑專用；結構同真實）
def make_synth(seed=7, N=60):
    """合成台股面板＋合成現金減資事件（含停止買賣 7 日、恢復日原始價格跳升、漲跌價差記 0 的舊資料型態）＋合成發行股數月快照＋合成官方減資表。
    乾跑只檢查程式與不變式，不代表真實。"""
    rng = np.random.default_rng(seed)
    IDX = pd.bdate_range('2007-01-02', END)
    T = len(IDX)
    COLS = np.array([str(1101 + k) for k in range(N - 2)] + ['0050', '9101'])
    mu = rng.normal(0.0002, 0.0003, N); sg = rng.uniform(0.01, 0.025, N)
    r = mu + rng.normal(0, 1, (T, N)) * sg
    C = np.round(30 * np.exp(np.cumsum(r, 0)) * rng.uniform(0.5, 3, N), 2)
    C = np.maximum(C, 1.0)
    MK = np.ones((T, N), np.int8)
    MK[:300, 5] = 0                                        # 晚上市
    MK[2500:, 7] = 0                                       # 下市
    halt = rng.random((T, N)) < 0.002
    # 合成事件：每年 3～5 月隨機 6 檔公告現金減資；公告後 80～140 個交易日停止買賣 7 日，恢復日原始價格依參考價公式跳升
    ev_rows, red_rows, sh_rows = [], [], []
    shares = np.full(N, 1e8)
    for y in range(2007, 2026):
        cand = rng.choice(np.arange(N - 2), 6, replace=False)
        for j in cand:
            d = pd.Timestamp(f'{y}-{rng.integers(3, 6):02d}-{rng.integers(1, 28):02d}')
            ev_rows.append((COLS[j], d, f'{rng.integers(9, 23):02d}:{rng.integers(0, 59):02d}:00', '公告本公司董事會決議辦理現金減資案'))
            k = int(np.searchsorted(IDX.values, np.datetime64(d), 'right'))
            gs = k + int(rng.integers(80, 140)); ge = gs + 7
            if ge + 5 >= T:
                continue
            rr = float(rng.choice([0.1, 0.2, 0.3, 0.5]))
            prev = C[gs - 1, j]
            if prev <= PAR * rr + 1:
                continue
            ref = (prev - PAR * rr) / (1 - rr)
            C[gs:ge, j] = np.nan                           # 停止買賣
            factor = ref * (1 + rng.uniform(-0.03, 0.03)) / C[ge, j]   # 恢復日收盤＝參考價×(1±3%)，之後路徑等比例平移
            C[ge:, j] = np.round(C[ge:, j] * factor, 2)       # 每次修改立即取到 0.01，使 prev_close 與最終面板一致
            red_rows.append((IDX[ge], COLS[j], prev, ref, rr, IDX[gs]))
            sh_rows.append((COLS[j], IDX[gs], IDX[ge], rr))
    C = np.round(C, 2)
    CF0 = pd.DataFrame(C).ffill().to_numpy()
    O = np.round(np.vstack([CF0[:1], CF0[:-1]]) * (1 + rng.normal(0, 0.005, (T, N))), 2)
    for d, c, ref in zip([x[0] for x in red_rows], [x[1] for x in red_rows], [x[3] for x in red_rows]):
        t = int(np.searchsorted(IDX.values, np.datetime64(d))); j = int(np.flatnonzero(COLS == c)[0])
        O[t, j] = np.round(ref * (1 + rng.normal(0, 0.005)), 2)   # 恢復日開盤在參考價附近
    O[~np.isfinite(C)] = np.nan
    C[halt] = np.nan; O[halt] = np.nan
    C[MK == 0] = np.nan; O[MK == 0] = np.nan
    CF = pd.DataFrame(C).ffill().to_numpy()
    prevC = np.vstack([np.full((1, N), np.nan), CF[:-1]])
    CHG = C - prevC
    red = pd.DataFrame(red_rows, columns=['date', 'code', 'prev_close', 'ref_price', 'r', 'gap_start'])
    di = {d: i for i, d in enumerate(IDX)}; ci = {c: j for j, c in enumerate(COLS)}
    for d, c in zip(red['date'], red['code']):
        t, j = di[d], ci[c]
        if np.isfinite(C[t, j]):
            CHG[t, j] = 0.0                                # 舊資料型態：恢復日漲跌價差 0
    exd = rng.random((T, N)) < 0.002                       # 合成除息：參考價＝前收×0.95
    CHG[exd & np.isfinite(C)] = C[exd & np.isfinite(C)] - prevC[exd & np.isfinite(C)] * 0.95
    VOL = rng.uniform(2e5, 5e6, (T, N)); VOL[~np.isfinite(C)] = np.nan
    AMT = VOL * np.nan_to_num(C, nan=0.0); AMT[~np.isfinite(C)] = np.nan
    # 合成發行股數月快照（月底）：恢復日起股數 ×(1−r)
    me = pd.DatetimeIndex(sorted(set(IDX.to_period('M').to_timestamp(how='end').normalize())))
    me = pd.DatetimeIndex([IDX[IDX <= m][-1] for m in me if (IDX <= m).any()])
    S = np.full((len(me), N), 1e8)
    for c, gs, ge, rr in sh_rows:
        j = ci[c]
        S[me >= ge, j] *= (1 - rr)
    sh = pd.DataFrame([(me[i], COLS[j], S[i, j]) for i in range(len(me)) for j in range(N)], columns=['date', 'code', 'issued_shares'])
    ev = pd.DataFrame(ev_rows, columns=['stock_id', 'date', 'time', 'subject'])
    ev = dedupe_first(ev)[['stock_id', 'date', 'time', 'subject', 'first']].reset_index(drop=True)
    D0 = dict(IDX=IDX, ci=ci, C=C, has_raw=np.isfinite(C) & (C > 0))
    halts = find_halts(D0, ev)
    split = pd.Timestamp('2015-08-24')
    official = red.loc[red['date'] >= split, ['date', 'code', 'ref_price']]
    rebuilt = rebuild_reduce(D0, halts, sh, official)
    CHG2 = CHG.copy()
    CHG2, info2 = cslib.reduce_fix_chg(IDX, COLS, C, CHG2, MK, official)
    CHG2, info3 = apply_reduce_ref(IDX, COLS, C, CHG2, rebuilt)
    D = dict(IDX=IDX, COLS=COLS, O=O, C=C, VOL=VOL, AMT=AMT, CHG=CHG2, MK=MK, INNOV=np.zeros((T, N), bool), info=dict(reduce=info2, reduce_rebuilt=info3))
    D = finish_prices(D)
    e = 50 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, T)))
    D['E50C'] = e; D['E50O'] = np.r_[e[0], e[:-1]] * (1 + rng.normal(0, 0.003, T)); D['E50O_raw'] = D['E50O'] / 2
    D['DISP_X'] = rng.random((T, N)) < 0.001; D['FD_X'] = rng.random((T, N)) < 0.0005; D['fd_first'] = '2015-01-05'
    D['common'] = np.array([c[0] != '0' and not c.startswith('91') for c in COLS])
    D['EV'] = ev; D['HALTS'] = halts; D['REBUILT'] = rebuilt
    D['SYN'] = dict(red=red, shares=sh, CHG_raw=CHG, official=official)
    return D


# ---- 以下逐字複製自 uslib_orig_copy.py：simulate、_bounds、win、bears、yearly、trade_stats、cell_report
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
# ---- 逐字複製結束
