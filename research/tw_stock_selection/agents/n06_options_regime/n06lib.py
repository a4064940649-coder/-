#!/usr/bin/env python3
"""N06 OPT-REGIME 共用程式庫（PREREG.txt 第三、四節；MON_PREREG_N06 第七節 N06-1～N06-4）。
引擎：與 N04 相同（import n04lib：s140lib 載入、s10lib.simulate_s10 原函式、W10_70、嚴成本、空位 0050；0050 陣列與成本函式的替換沿用 n04lib.swapped，
      該機制已由 MON_N04_CODE 第三節驗證）。n04、s140、s10lib、stlib、benchlib 任何檔案都不改。
快取：import n04lib 時引擎快取會被設到 scratchpad/n04/cache；本檔 import 後立即改回 scratchpad/n06/cache（不與 N04、確認題共用）。
本題與 N04 唯一的實作差異＝執行時點：訊號日 d 收盤後決定，d 之後第一個面板交易日 0050 開盤成交（PREREG 3.4、4.3），
  0<w<1 期間每月第一個交易日開盤拉回（4.2）。MA_HALF 對照＝n04lib.Mixer 的 RB_HALF 原樣（收盤成交、月底收盤拉回）。
訊號（PREREG 4.1）：S_OI（官方未平倉比率欄）、S_VOL（一般時段成交量自行加總）、S_DOI（未平倉量 5 公布日對數變化差），
  各對「到 d 為止、含 d 的最近 250 個公布日」的 20 分位（numpy.percentile 線性內插），嚴格小於 → off（w＝0.5）；不足 250 筆 → on。
一律 python3 -I -B。"""
import sys, csv, io, gzip, hashlib
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
ROOT = AG.parent
sys.path.insert(0, str(AG / 'n04_regime_base'))
import n04lib as N4                                          # noqa: E402
from n04lib import B, s19lib, s10lib, s9lib, s8lib, s7lib, s6lib, s5lib, s4lib, s3lib, s2lib, stlib, cslib, COSTS   # noqa: E402,F401

SCR = B.SCR.parent / 'n06'
TMP = SCR / 'cache'
TMP.mkdir(parents=True, exist_ok=True)
DRYDIR = SCR / 'dry'
for _mod, _attr in ((s19lib, 'S19'), (s10lib, 'S10'), (s9lib, 'S9'), (s8lib, 'S8'), (s7lib, 'S7'), (s6lib, 'S6'), (s5lib, 'S5'),
                    (s4lib, 'S4'), (s3lib, 'S3'), (s2lib, 'S2'), (stlib, 'S1'), (cslib, 'TMP')):
    setattr(_mod, _attr, TMP)
B.TMP = TMP

TD = ROOT / 'raw' / 'official' / 'taifex' / '20261221'
S121_PCR = Path('/home/user/jonatw/finlab-txd/data/raw/taifex_pcr.csv')
CELLS = ('OPT_OI_HALF', 'OPT_VOL_HALF', 'OPT_DOI_HALF')     # PREREG 第五節；登記順序
SIG_OF = {'OPT_OI_HALF': 'S_OI', 'OPT_VOL_HALF': 'S_VOL', 'OPT_DOI_HALF': 'S_DOI'}
STATIC_OF = {'OPT_OI_HALF': 'STATIC_OI', 'OPT_VOL_HALF': 'STATIC_VOL', 'OPT_DOI_HALF': 'STATIC_DOI'}
MAIN_CANDIDATE = 'OPT_OI_HALF'
W_OFF = 0.5
WIN, Q, DLAG = 250, 20.0, 5
FEE0, TAX0, ENC = N4.FEE0, N4.TAX0, N4.ENC
ORIG_TICK = N4.ORIG_TICK
CAPS, SHIFTS, TARGET = N4.CAPS, N4.SHIFTS, N4.TARGET
load, sim, swapped, restored_ok, empty_signal, cost_mult, rf_daily, window_mean_w = (
    N4.load, N4.sim, N4.swapped, N4.restored_ok, N4.empty_signal, N4.cost_mult, N4.rf_daily, N4.window_mean_w)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _num(s):
    s = s.strip().replace(',', '')
    return None if s in ('', '-') else float(s)


# ------------------------------------------------------------------ 資料（PREREG 3.1）
def sums_table():
    out = {}
    for line in (TD / 'SHA256SUMS').read_text().splitlines():
        h, name, nb = line.split()
        out[name] = h
    return out


def read_options():
    """讀 PCR 月檔與 TXO 每日行情（逐月），讀前核對 SHA256SUMS（任一不符即停：PREREG 第十節）。
    回傳 DataFrame（index＝公布日）：oi_ratio（官方未平倉比率%）、put_oi、call_oi、put_vol_all、call_vol_all（PCR 檔，含盤後）、
    put_vol_reg、call_vol_reg（TXO 一般時段加總）、put_oi_reg、call_oi_reg（TXO 一般時段未沖銷量加總，K6 用）、oi_reg_minus_exp_ok（K6）。"""
    S = sums_table()
    pcr = {}
    pfiles = sorted(p for p in TD.glob('PCR_2*.csv') if len(p.stem) == 10)
    assert len(pfiles) == 144, len(pfiles)
    for p in pfiles:
        assert sha(p) == S[p.name], f'SHA256SUMS 不符：{p.name}'
        for r in list(csv.reader(io.StringIO(p.read_bytes().decode('big5', 'replace'))))[1:]:
            if r and r[0].strip():
                d = r[0].strip().replace('/', '-')
                assert d not in pcr, d
                pcr[d] = (_num(r[1]), _num(r[2]), _num(r[4]), _num(r[5]), _num(r[6]))
    agg = {}
    exp_oi = {}
    tfiles = sorted(TD.glob('TXO_daily_*.csv.gz'))
    assert len(tfiles) == 144, len(tfiles)
    for p in tfiles:
        assert sha(p) == S[p.name], f'SHA256SUMS 不符：{p.name}'
        rd = csv.reader(io.StringIO(gzip.open(p).read().decode('big5', 'replace')))
        h = next(rd); ix = {k: i for i, k in enumerate(h)}
        for r in rd:
            if len(r) < 18 or not r[0].strip() or r[ix['交易時段']].strip() != '一般':
                continue
            d = r[0].strip().replace('/', '-')
            put = r[ix['買賣權']].strip() == '賣權'
            a = agg.setdefault(d, [0, 0, 0, 0])
            v = _num(r[ix['成交量']]) or 0.0
            oi = _num(r[ix['未沖銷契約數']])
            a[0 if put else 1] += int(v)
            if oi is not None:
                a[2 if put else 3] += int(oi)
                e = exp_oi.setdefault(d, {}).setdefault(r[ix['到期月份(週別)']].strip(), [0, 0])
                e[0 if put else 1] += int(oi)
    dates = sorted(pcr)
    assert sorted(agg) == dates, 'PCR 與 TXO 公布日不一致'
    rows = []
    for d in dates:
        pv, cv, po, co, ratio = pcr[d]
        a = agg[d]
        tot = (a[2], a[3])
        ok = tot == (po, co) or any((a[2] - v[0], a[3] - v[1]) == (po, co) for v in exp_oi[d].values())
        rows.append((d, ratio, po, co, pv, cv, a[0], a[1], a[2], a[3], ok))
    df = pd.DataFrame(rows, columns=['date', 'oi_ratio', 'put_oi', 'call_oi', 'put_vol_all', 'call_vol_all', 'put_vol_reg', 'call_vol_reg',
                                     'put_oi_reg', 'call_oi_reg', 'oi_reg_minus_exp_ok'])
    df['date'] = pd.to_datetime(df['date'])
    df = df.set_index('date')
    assert df[['oi_ratio', 'put_oi', 'call_oi', 'put_vol_reg', 'call_vol_reg']].notna().all().all(), '訊號欄有缺值'
    return df


def vol_ratio(put, call):
    """100 × 賣 ÷ 買，四捨五入到小數 2 位（與官方比率欄同精度；PREREG 4.1 S_VOL）。"""
    return float((Decimal(int(put)) * 100 / Decimal(int(call))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))


def raw_series(df):
    """三條訊號的原始值序列（index＝公布日）。S_DOI 前 5 個公布日為 NaN（不進視窗）。"""
    x = df['oi_ratio'].astype(float)
    v = pd.Series([vol_ratio(p, c) for p, c in zip(df['put_vol_reg'], df['call_vol_reg'])], index=df.index)
    po, co = df['put_oi'].astype(float).to_numpy(), df['call_oi'].astype(float).to_numpy()
    y = np.full(len(df), np.nan)
    y[DLAG:] = np.log(po[DLAG:] / po[:-DLAG]) - np.log(co[DLAG:] / co[:-DLAG])
    return {'S_OI': x, 'S_VOL': v, 'S_DOI': pd.Series(y, index=df.index)}


def state_from(z):
    """z：公布日序列（可含前置 NaN）。回傳 (on 布林序列, 有狀態旗標)；不足 250 筆有效值 → on、旗標 False。"""
    zz = z.dropna()
    a = zz.to_numpy(float)
    on = np.ones(len(a), bool); have = np.zeros(len(a), bool)
    for i in range(WIN - 1, len(a)):
        q = np.percentile(a[i - WIN + 1:i + 1], Q)
        on[i] = not (a[i] < q); have[i] = True
    s_on = pd.Series(True, index=z.index); s_have = pd.Series(False, index=z.index)
    s_on.loc[zz.index] = on; s_have.loc[zz.index] = have
    return s_on, s_have


def signal_states(df):
    rs = raw_series(df)
    return {k: state_from(v) for k, v in rs.items()}


def panel_target(IDX, pdates, pon):
    """面板第 i 天開盤的目標狀態＝最後一個「公布日 < 面板日」的狀態（PREREG 3.4）；之前沒有公布日 → on。
    回傳 (on 陣列, 所用公布日的位置陣列；−1＝無)。"""
    pd_ = pd.DatetimeIndex(pdates).values
    pos = np.searchsorted(pd_, pd.DatetimeIndex(IDX).values, side='left') - 1
    on = np.where(pos >= 0, np.asarray(pon)[np.clip(pos, 0, None)], True).astype(bool)
    return on, pos


def w_of_on(on):
    return np.where(on, 1.0, W_OFF).astype(float)


def month_first_mask(IDX):
    s = pd.Series(np.arange(len(IDX)), index=pd.DatetimeIndex(IDX))
    first = s.groupby(s.index.to_period('M')).min().to_numpy()
    m = np.zeros(len(IDX), bool); m[first] = True
    return m


# ------------------------------------------------------------------ 開盤執行版混合指數（PREREG 4.3）
def build_mix_open(P, w, rf, cm=1.0, force_general=False):
    """回傳 dict(E50, E50O, f_open, n_adj, transfer, cost)。f_open[t]＝當日開盤調整後 0050 占比 g（供引擎內部 0050 成本縮放）。
    開盤：MO[t]＝M[t−1]×(f×E50O[t]/E50[t−1]＋(1−f))；f_o＝開盤漂移後占比；
    調整（w 改變，或每月第一個交易日且 0<g<1 且 f_o≠g）：移轉 x＝|g−f_o|，成本＝x×(手續費＋半跳動點÷0050 原始開盤價＋賣 0050 方向 0.1% 稅)×cm，MO 乘 (1−成本)；
    不調整則 g＝f_o；收盤：M[t]＝MO[t]×(g×E50[t]/E50O[t]＋(1−g)×(1＋rf[t]))（定存開盤不計息）。w≡1 且 force_general=False → identity。"""
    T, t0 = P.T, P.t0
    if np.all(w[t0:] == 1.0) and not force_general:
        return dict(identity=True, E50=P.E50, E50O=P.E50O, f_open=np.ones(T), n_adj=0, transfer=0.0, cost=0.0)
    E, EO, RO = np.asarray(P.E50, float), np.asarray(P.E50O, float), np.asarray(P.E50O_raw, float)
    mf = month_first_mask(P.IDX)
    M = E.copy(); MO = EO.copy(); f_open = np.ones(T)
    f = float(w[t0]); f_open[t0] = f
    n_adj, tr, ctot = 0, 0.0, 0.0
    adj_days = np.zeros(T, bool); cost_days = np.zeros(T); tr_days = np.zeros(T)
    for t in range(t0 + 1, T):
        go = EO[t] / E[t - 1]
        if f == 1.0:
            mo = M[t - 1] * go; fo = 1.0
        elif f == 0.0:
            mo = M[t - 1]; fo = 0.0
        else:
            a = M[t - 1] * f * go; b = M[t - 1] * (1.0 - f); mo = a + b; fo = a / mo
        wt = float(w[t])
        g = fo
        if (wt != float(w[t - 1])) or (mf[t] and 0.0 < wt < 1.0 and fo != wt):
            x = abs(wt - fo)
            if x > 0:
                po = RO[t] if np.isfinite(RO[t]) and RO[t] > 0 else 100.0
                c = x * (FEE0 + 0.5 * ORIG_TICK(po) / po + (TAX0 if fo > wt else 0.0)) * cm
                mo *= (1.0 - c); n_adj += 1; tr += x; ctot += c; adj_days[t] = True; cost_days[t] = c; tr_days[t] = x
            g = wt
        MO[t] = mo
        f_open[t] = g
        gc_ = E[t] / EO[t]
        if g == 1.0:
            m = mo * gc_; fd = 1.0
        elif g == 0.0:
            m = mo * (1.0 + rf[t]); fd = 0.0
        else:
            a = mo * g * gc_; b = mo * (1.0 - g) * (1.0 + rf[t]); m = a + b; fd = a / m
        M[t] = m; f = fd
    return dict(identity=False, E50=M, E50O=MO, f_open=f_open, n_adj=n_adj, transfer=tr, cost=ctot, adj_days=adj_days, cost_days=cost_days, tr_days=tr_days)


def dry_random_w(IDX, seed=206):
    """K7 乾跑用亂數 w：每個月從 {0.5, 1} 抽一個值、月內固定（seed 206）。只測程式路徑。"""
    per = pd.PeriodIndex(pd.DatetimeIndex(IDX), freq='M')
    u = per.unique()
    v = np.random.default_rng(seed).choice(np.array([0.5, 1.0]), size=len(u))
    return pd.Series(v, index=u).reindex(per).to_numpy(float)


class Mixer:
    """依 (格, 成本倍數) 快取混合指數。'E0'／'CUR'＝w≡1；CELLS＝訊號水位（開盤執行）；'STATIC_*'＝固定 w̄（開盤、月初拉回）；
    'MA_HALF'＝n04lib 的 RB_HALF 原樣（D_MA200B、收盤執行）。w_override：{格: 陣列}（乾跑或 T0-K7 改寫用）。"""
    def __init__(self, P, ons, rf, ma_on, wbar=None, w_override=None):
        self.P, self.ons, self.rf, self.ma_on = P, ons, rf, ma_on
        self.wbar, self.wo = dict(wbar or {}), dict(w_override or {})
        self.cache = {}

    def w_of(self, cell):
        T = self.P.T
        if cell in self.wo:
            return np.asarray(self.wo[cell], float)
        if cell in ('E0', 'CUR'):
            return np.ones(T)
        if cell in CELLS:
            return w_of_on(self.ons[cell])
        if cell.startswith('STATIC_'):
            return np.full(T, float(self.wbar[cell]))
        if cell == 'MA_HALF':
            return N4.w_series(self.ma_on, 'RB_HALF')
        raise KeyError(cell)

    def get(self, cell, cost='strict'):
        k = (cell, cost)
        if k not in self.cache:
            if cell == 'MA_HALF':                               # N04 原樣（收盤執行）；乾跑時 w 由 w_override 換掉
                self.cache[k] = N4.build_mix(self.P, self.w_of(cell), self.rf, cm=cost_mult(cost))
            else:
                self.cache[k] = build_mix_open(self.P, self.w_of(cell), self.rf, cm=cost_mult(cost))
        return self.cache[k]


def episodes(mask):
    """布林陣列 → [(起, 迄含)] 連續 True 區間（N06-1、N06-4 的 off 段）。"""
    out, i, n = [], 0, len(mask)
    while i < n:
        if mask[i]:
            j = i
            while j + 1 < n and mask[j + 1]:
                j += 1
            out.append((i, j)); i = j + 1
        else:
            i += 1
    return out
