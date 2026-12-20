#!/usr/bin/env python3
"""N04 REGIME-BASE 共用程式庫（PREREG.txt 第三、四節）。
引擎：沿用 S140 的載入與模擬（agents/s140_sbl_signal/s140lib：正式管線五個開關全開、s10lib.simulate_s10 原函式、W10_70、嚴成本、空位 0050）。
      S140、s10lib、stlib 任何檔案都不改；只把面板快取目錄改到 scratchpad/n04/cache（不與確認題或其他題共用快取）。
本題只換「0050 部位」：run 期間暫時把 P.E50、P.E50O 換成依 w_t 合成的「0050 含息＋定存」混合指數（LONG-S38 第二節寫法的時變版）：
  - 混合指數：前一日收盤後 0050 占比 f；當日收盤＝M[t−1]×(f×E50[t]/E50[t−1]＋(1−f)×(1＋rf[t]))；開盤＝M[t−1]×(f×E50O[t]/E50[t−1]＋(1−f))（定存開盤不變，LONG-S38）。
  - 調整日（收盤）：目標 w 改變的那天（訊號切換；LONG-TIMING 主時點＝t 日 TAIEX 收盤狀態、下一個面板交易日收盤成交），以及 0<w<1 時每月最後交易日（拉回，同 LONG-S38／STATIC）。
    移轉金額占比 |w−f_drift|，成本＝移轉 ×(手續費 0.1425%×0.28＋半個 0050 跳動點÷0050 原始收盤＋賣出 0050 方向 0.1% 證交稅)×成本倍數。
  - 引擎內部 0050 進出（換股時的停泊／釋出）的滑價與 ETF 稅按當日開盤 0050 占比 f 縮放（LONG-S38：滑價每邊 f×0.02%、稅 f×0.1%）：
    f<1 的日子把 P.E50O_raw／P.E50C_raw 換成編碼值 1e6×(1＋f)；stlib.etf_tick 換成解碼函式（編碼值 → 跳動點 2×f×0.0002×p，並記下 f；
    真實價格 → 原函式、f＝1）；s10lib.TAX_ETF 換成依記下的 f 縮放的物件（引擎每次用 TAX_ETF 前都先呼叫 etf_tick，求值順序由左至右）。
  - w≡1 時完全不替換（K1）；替換機制本身由 K2 驗收（傳入原陣列、成本不換 → 逐位相同）。
一律 python3 -I -B。"""
import sys, json, hashlib, contextlib
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
ROOT = AG.parent
sys.path.insert(0, str(AG / 's140_sbl_signal'))
import s140lib as B                                         # noqa: E402
from s140lib import s19lib, s10lib, s9lib, s8lib, s7lib, s6lib, s5lib, s4lib, s3lib, s2lib, stlib, cslib, COSTS   # noqa: E402,F401
SCR = B.SCR.parent / 'n04'
TMP = SCR / 'cache'
TMP.mkdir(parents=True, exist_ok=True)
DRYDIR = SCR / 'dry2'                                       # 乾跑輸出（MON_N04_CODE V2 後換新目錄；舊 dry/ 不再寫入）
for _mod, _attr in ((s19lib, 'S19'), (s10lib, 'S10'), (s9lib, 'S9'), (s8lib, 'S8'), (s7lib, 'S7'), (s6lib, 'S6'), (s5lib, 'S5'),
                    (s4lib, 'S4'), (s3lib, 'S3'), (s2lib, 'S2'), (stlib, 'S1'), (cslib, 'TMP')):
    setattr(_mod, _attr, TMP)
sys.path.insert(0, str(ROOT / 'benchmark'))
import benchlib as BL                                       # noqa: E402

CAPS, SHIFTS, SEGMENTS, SEGV, TARGET = B.CAPS, B.SHIFTS, B.SEGMENTS, B.SEGV, B.TARGET
load, signal_rows, fresh_from, seg_dd, top5_share = B.load, B.signal_rows, B.fresh_from, B.seg_dd, B.top5_share
VALID_FIRST_MONTH = B.VALID_FIRST_MONTH

CELLS = ('RB_HALF', 'RB_ZERO')                              # PREREG 第五節；登記順序
W_OFF = {'RB_HALF': 0.5, 'RB_ZERO': 0.0}
STATIC_OF = {'RB_HALF': 'STATIC_HALF', 'RB_ZERO': 'STATIC_ZERO'}
MAIN_CANDIDATE = 'RB_HALF'
TAIEX = AG / 'integrate_o6' / 'data' / 'taiex_twii.csv'
TAIEX_SHA = '648adb5c8c60cf20615403f38659d4d59d8cc6e51bfd3280a3d9199a15c10b20'
LT_RES = AG / 'long_timing' / 'results.json'
LT_BASE = AG / 'long_base_v3' / 'base_daily_v3.csv.gz'
FEE0 = 0.001425 * 0.28
TAX0 = float(s10lib.TAX_ETF)
assert TAX0 == 0.001
ORIG_TICK = stlib.etf_tick
ENC = 1e6


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


# ------------------------------------------------------------------ 訊號 D_MA200B（LONG-TIMING PREREG 第三節 S3）
def taiex_state():
    assert sha(TAIEX) == TAIEX_SHA, 'TAIEX sha256 與 LONG-TIMING 登記值不符（PREREG 第十節）'
    t = pd.read_csv(TAIEX, parse_dates=['date']).sort_values('date')
    t = t[t.date != '2026-09-20'].reset_index(drop=True)
    c = t.close.to_numpy(float)
    ma = pd.Series(c).rolling(200).mean().to_numpy()
    st = np.zeros(len(c), dtype=bool); first = int(np.argmax(~np.isnan(ma)))
    s = bool(c[first] >= ma[first])
    for i in range(first, len(c)):
        if s and c[i] < ma[i] * 0.98:
            s = False
        elif (not s) and c[i] > ma[i] * 1.02:
            s = True
        st[i] = s
    return pd.DatetimeIndex(t.date), st


def target_on(IDX, tdates, tstate):
    """面板第 i 天收盤的目標狀態＝最後一個「嚴格早於」第 i 天的 TAIEX 日的狀態（LONG-TIMING 主時點）。"""
    pos = np.searchsorted(tdates.values, pd.DatetimeIndex(IDX).values, side='left') - 1
    out = np.where(pos >= 0, tstate[np.clip(pos, 0, None)], False)
    return out.astype(bool)


def lt_events_check(tdates, tstate):
    """K4：TAIEX 日曆上 2008-01-02 起的切換事件，與 LONG-TIMING results.json main.D_MA200B.events（只取日期、方向）逐筆比。"""
    ev_lt = [(e['date'], e['dir']) for e in json.loads(LT_RES.read_text())['main']['D_MA200B']['events']]
    ds = tdates.strftime('%Y-%m-%d').values
    tgt = np.r_[False, tstate[:-1]]
    i0 = int(np.searchsorted(ds, '2008-01-02'))
    ev = [(ds[i], 'entry' if tgt[i] else 'exit') for i in range(i0 + 1, len(ds)) if tgt[i] != tgt[i - 1]]
    # off_frac：LONG-TIMING 的算法＝在其基底日曆（long_base_v3 base_daily_v3.csv.gz 的日期欄；只讀日期）上 1 − mean(目標狀態[1:])
    bidx = pd.DatetimeIndex(pd.read_csv(LT_BASE, usecols=['date'], parse_dates=['date'])['date'])
    tb = target_on(bidx, tdates, tstate)
    lt = json.loads(LT_RES.read_text())['main']['D_MA200B']
    off = float(1 - tb[1:].mean())
    return dict(n_ours=len(ev), n_long_timing=len(ev_lt), identical=bool(ev == ev_lt), start_state_on=bool(tb[0]), start_state_on_lt=bool(lt['start_state_on']),
                off_frac_ours=off, off_frac_lt=float(lt['off_frac']), off_frac_reldiff=abs(off / float(lt['off_frac']) - 1), n_base_days=len(bidx))


def w_series(on, cell):
    """cell → 每日目標水位 w（on→1；off→W_OFF）。STATIC_* 由呼叫者傳常數。"""
    return np.where(on, 1.0, W_OFF[cell]).astype(float)


def rf_daily(IDX):
    rm = BL.load_rate_monthly()
    r, last = BL.rf_daily(pd.DatetimeIndex(IDX), rm)
    return r, last


def month_end_mask(IDX):
    s = pd.Series(np.arange(len(IDX)), index=pd.DatetimeIndex(IDX))
    last = s.groupby(s.index.to_period('M')).max().to_numpy()
    m = np.zeros(len(IDX), bool); m[last] = True
    return m


def window_mean_w(IDX, w, a, b):
    """評估窗 (a, b] 內 w 的時間平均（只由訊號決定，與報酬無關；STATIC 的 w̄）。"""
    idx = pd.DatetimeIndex(IDX)
    msk = (idx > pd.Timestamp(a)) & (idx <= pd.Timestamp(b))
    return float(np.mean(w[msk]))


# ------------------------------------------------------------------ 混合指數
def build_mix(P, w, rf, cm=1.0, force_general=False):
    """回傳 dict(E50, E50O, f_open, n_adj, transfer)；w≡1 且 force_general=False → identity（原陣列，不替換）。"""
    T, t0 = P.T, P.t0
    if np.all(w[t0:] == 1.0) and not force_general:
        return dict(identity=True, E50=P.E50, E50O=P.E50O, f_open=np.ones(T), n_adj=0, transfer=0.0)
    E, EO, RC = np.asarray(P.E50, float), np.asarray(P.E50O, float), np.asarray(P.E50C_raw, float)
    me = month_end_mask(P.IDX)
    M = E.copy(); MO = EO.copy(); f_open = np.ones(T)
    f = float(w[t0]); f_open[t0] = f
    n_adj, tr = 0, 0.0
    for t in range(t0 + 1, T):
        f_open[t] = f
        g = E[t] / E[t - 1]
        MO[t] = M[t - 1] * (f * EO[t] / E[t - 1] + (1.0 - f))
        if f == 1.0:
            m = M[t - 1] * g; fd = 1.0
        elif f == 0.0:
            m = M[t - 1] * (1.0 + rf[t]); fd = 0.0
        else:
            a = M[t - 1] * f * g; b = M[t - 1] * (1.0 - f) * (1.0 + rf[t]); m = a + b; fd = a / m
        wt = float(w[t])
        if (wt != float(w[t - 1])) or (me[t] and 0.0 < wt < 1.0 and fd != wt):
            x = abs(wt - fd)
            if x > 0:
                pc = RC[t] if np.isfinite(RC[t]) and RC[t] > 0 else 100.0
                c = x * (FEE0 + 0.5 * ORIG_TICK(pc) / pc + (TAX0 if fd > wt else 0.0)) * cm
                m *= (1.0 - c); n_adj += 1; tr += x
            fd = wt
        M[t] = m; f = fd
    return dict(identity=False, E50=M, E50O=MO, f_open=f_open, n_adj=n_adj, transfer=tr)


class _Cur:
    w = 1.0
    n_enc = 0          # 解碼路徑被呼叫次數（驗收用：確認成本縮放真的有作用）


class _WTax:
    """TAX_ETF 的替身：乘上 _Cur.w（由 etf_tick 解碼時設定）。w＝1 時與原值逐位相同。"""
    def __mul__(self, o):
        return (TAX0 * _Cur.w) * o
    __rmul__ = __mul__


def _tick(p):
    if p >= ENC:
        f = p / ENC - 1.0; _Cur.w = f; _Cur.n_enc += 1
        return 2.0 * f * 0.0002 * p
    _Cur.w = 1.0
    return ORIG_TICK(p)


@contextlib.contextmanager
def swapped(P, mix, scale_costs=True):
    """run 期間替換 0050 陣列與成本函式；結束（含例外）一律還原。scale_costs=False 只換陣列（K2 驗收用）。"""
    keep = (P.E50, P.E50O, P.E50O_raw, P.E50C_raw, stlib.etf_tick, s10lib.TAX_ETF)
    try:
        P.E50 = mix['E50']; P.E50O = mix['E50O']
        if scale_costs:
            fo = mix['f_open']
            enc = np.where(fo < 1.0, ENC * (1.0 + fo), np.nan)
            P.E50O_raw = np.where(np.isfinite(enc), enc, keep[2]); P.E50C_raw = np.where(np.isfinite(enc), enc, keep[3])
            stlib.etf_tick = _tick; s10lib.TAX_ETF = _WTax()
        yield
    finally:
        P.E50, P.E50O, P.E50O_raw, P.E50C_raw = keep[:4]
        stlib.etf_tick = keep[4]; s10lib.TAX_ETF = keep[5]; _Cur.w = 1.0


def restored_ok(P, keep_ids):
    return (id(P.E50), id(P.E50O), id(P.E50O_raw), id(P.E50C_raw)) == keep_ids and stlib.etf_tick is ORIG_TICK and s10lib.TAX_ETF == TAX0


def empty_signal(P):
    """CUR：名單永遠空白（全部放 0050；同 s140lib.make_signal 'CUR'）。"""
    return dict(sig=np.zeros((P.T, P.N), bool), rank=np.full((P.T, P.N), np.nan), X=np.zeros((P.T, P.N), bool), SD=None, max_hold=None, info=[],
                sigrows=np.zeros(P.T, bool))


def sim(P, S, U, mix, cap=1e6, cost='strict', block=None, fresh=False):
    if mix is None or mix.get('identity'):
        return B.sim(P, S, U, cap=cap, cost=cost, block=block, fresh=fresh)
    with swapped(P, mix):
        return B.sim(P, S, U, cap=cap, cost=cost, block=block, fresh=fresh)


def cost_mult(cost):
    return float(COSTS[cost]['cmult'])


# ------------------------------------------------------------------ 格子 → w 序列與混合指數（訓練、驗證共用）
def dry_random_w(IDX, seed=204):
    """K5 乾跑用亂數 w：每個月從 {0, 0.5, 1} 抽一個值、月內固定（seed 204）。只測程式路徑。"""
    per = pd.PeriodIndex(pd.DatetimeIndex(IDX), freq='M')
    u = per.unique()
    v = np.random.default_rng(seed).choice(np.array([0.0, 0.5, 1.0]), size=len(u))
    return pd.Series(v, index=u).reindex(per).to_numpy(float)


class Mixer:
    """依 (格, 成本倍數) 快取混合指數。cell：'E0'／'CUR'＝不替換（w≡1）；'RB_*'＝訊號水位；'STATIC_*'＝固定 w̄（呼叫者給 wbar）。
    dry_w：乾跑時把 RB 格的 w 換掉（{'RB_HALF': 陣列, ...}）。"""
    def __init__(self, P, on, rf, wbar=None, dry_w=None):
        self.P, self.on, self.rf, self.wbar, self.dry_w = P, on, rf, dict(wbar or {}), dict(dry_w or {})
        self.cache = {}

    def w_of(self, cell):
        T = self.P.T
        if cell in ('E0', 'CUR'):
            return np.ones(T)
        if cell in CELLS:
            return np.asarray(self.dry_w[cell], float) if cell in self.dry_w else w_series(self.on, cell)
        if cell.startswith('STATIC_'):
            return np.full(T, float(self.wbar[cell]))
        raise KeyError(cell)

    def get(self, cell, cost='strict'):
        k = (cell, cost)
        if k not in self.cache:
            self.cache[k] = build_mix(self.P, self.w_of(cell), self.rf, cm=cost_mult(cost))
        return self.cache[k]


def static_of_w(w_cell_name):
    return STATIC_OF[w_cell_name]
