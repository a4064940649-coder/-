#!/usr/bin/env python3
"""S134 大盤風險開關：程式庫（訊號、部位層開關模擬、績效）。一律 python3 -I -B。

架構（部位層，不改正式 SURGE 規則）
------------------------------------
帳戶 X＝正式 SURGE 帳戶（30% 0050＋70% 衛星，build_base.py 用正式引擎重跑，含每日開盤市值 navO）。
帳戶 Y＝0050 含息（官方含息序列，開盤 e50O、收盤 e50C）。
開關＝決定 X 的權重 w（1＝原版；0.5＝70% 股票部位打五折；0＝全部轉 0050）。
因為 X 本身＝0.3×0050＋0.7×衛星，「w×X＋(1−w)×Y」正好等於「衛星部位打 w 折、其餘轉 0050」。

每日順序（交易日 t）：
  1. 隔夜：X×navO[t]/navC[t−1]，Y×e50O[t]/e50C[t−1]（隔夜漲跌歸「舊權重」）。
  2. 若 t 是換倉日：在開盤把 X 調到目標權重 w_t。成本＝|移轉金額|×X 的個股比例（用 t−1 收盤 stockfrac）
     ×（個股賣＋0050 買）或（0050 賣＋個股買）的單邊成本；X 內原本的 0050 部分搬動不收成本。成本從總資產扣。
  3. 盤中：X×navC[t]/navO[t]，Y×e50C[t]/e50O[t]。
訊號時點：w_t 只用「t 日開盤前已公開」的資料：
  期交所日資料（大額交易人、PCR）資料日 d 收盤後公布 → 只用 d < t；
  美股：照 tw_us_alignment.csv.gz 的 us_close_date[t]（台北清晨已收盤的最後一個美股日）；
  加權指數：t−1 收盤。
月頻：只在 SURGE 換股執行日（訊號日 k 的次一交易日 k+1，開盤成交）換倉，狀態用同一套「t 開盤前」規則。
日頻：每天看狀態，狀態改變的那天開盤換倉（持有期間權重隨漲跌漂移，不每天拉回）。
"""
import math, hashlib
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
TW = HERE.parents[1]                       # research/tw_stock_selection
RAW = TW / 'raw'
DSUM = RAW / 'ext_taifex/tables/daily_summary.csv.gz'
SOX = RAW / 'ext_usmkt/tables/best/SOX.csv.gz'
ALIGN = RAW / 'ext_usmkt/tables/tw_us_alignment.csv.gz'
TAIEX = TW / 'agents/integrate_o6/data/taiex_twii.csv'
BASE = HERE / 'base_daily.csv.gz'
ANN = 245

# 成本（單邊，比例）：手續費 0.1425%×2.8 折＝0.0399%、證交稅個股 0.3%／ETF 0.1%、正式嚴成本額外滑價 0.3%、半個跳動點（個股 0.1%、0050 0.05%）
FEE = 0.001425 * 0.28
C_STOCK_SELL = FEE + 0.003 + 0.003 + 0.001
C_STOCK_BUY = FEE + 0.003 + 0.001
C_E50_BUY = FEE + 0.0005
C_E50_SELL = FEE + 0.001 + 0.0005

TRAIN = ('2015-07-01', '2021-12-31')
VALID = ('2022-01-01', '2026-10-31')


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load_base():
    b = pd.read_csv(BASE, parse_dates=['date']).set_index('date')
    return b


# ====================================================================== 訊號（回傳以台股交易日 t 為索引的布林：True＝風險高，適用於 t 日開盤）
def _lag_to_tw(series, tw_dates):
    """期交所日資料：t 日開盤只能用資料日 < t 的最後一筆。"""
    s = series.dropna().sort_index()
    pos = np.searchsorted(s.index.values, tw_dates.values, side='left') - 1      # 嚴格早於 t
    out = np.where(pos >= 0, s.values[np.clip(pos, 0, None)], np.nan)
    return pd.Series(out, index=tw_dates)


def roll_pct_flag(x, win, q):
    """x 在「含當日最近 win 筆」中低於 q 分位 → True。只用當日以前資料。"""
    thr = x.rolling(win, min_periods=win).quantile(q)
    f = x < thr
    return f.where(thr.notna())


def sig_lt(tw_dates, q):
    """訊號 1：前十大特定法人台指期淨部位占全市場未平倉比，低於自己過去 250 個資料日的 q 分位 → 風險高。"""
    d = pd.read_csv(DSUM, parse_dates=['date']).set_index('date')
    x = (d['lt_tx_spec_top10_long'] - d['lt_tx_spec_top10_short']) / d['lt_tx_market_oi']
    f = roll_pct_flag(x.dropna(), 250, q).astype(float)
    return _lag_to_tw(f, tw_dates)


def sig_pcr(tw_dates, q):
    """訊號 2：臺指選擇權 Put/Call 未平倉比，低於自己過去 250 個資料日的 q 分位 → 風險高（買權未平倉相對偏多＝過度樂觀）。"""
    d = pd.read_csv(DSUM, parse_dates=['date']).set_index('date')
    x = d['pcr_oi_pct']
    f = roll_pct_flag(x.dropna(), 250, q).astype(float)
    return _lag_to_tw(f, tw_dates)


def _sox_at_tw(tw_dates):
    s = pd.read_csv(SOX, parse_dates=['date']).set_index('date')['close'].dropna().sort_index()
    a = pd.read_csv(ALIGN, parse_dates=['tw_date', 'us_close_date']).dropna(subset=['us_close_date']).set_index('tw_date')
    ucd = a['us_close_date'].reindex(tw_dates)
    assert ucd.notna().all(), 'alignment missing'
    pos = np.searchsorted(s.index.values, ucd.values, side='right') - 1          # 美股日期 ≤ us_close_date 的最後收盤
    return s, pd.Series(pos, index=tw_dates), ucd


def sig_sox_trend(tw_dates, n):
    """訊號 3a：費半最近一個已收盤值（對齊表）低於自己 n 日均線（含當日）→ 風險高。"""
    s, pos, _ = _sox_at_tw(tw_dates)
    ma = s.rolling(n, min_periods=n).mean()
    f = (s < ma).astype(float).where(ma.notna())
    return pd.Series(f.values[pos.values], index=tw_dates)


def sig_sox_drop(tw_dates, thr, hold=5):
    """訊號 3b：t 日開盤前新出現的美股交易日裡，費半累計跌幅 ≤ −thr（無新美股交易日＝0）→ t 起連續 hold 個台股交易日風險高。"""
    s, pos, _ = _sox_at_tw(tw_dates)
    px = s.values[pos.values]
    ret = np.r_[np.nan, px[1:] / px[:-1] - 1]
    hit = ret <= -thr
    f = np.zeros(len(tw_dates))
    for i in np.flatnonzero(hit):
        f[i:i + hold] = 1.0
    return pd.Series(f, index=tw_dates)


def sig_taiex_ma(tw_dates, n=200):
    """訊號 4（對照）：加權指數 t−1 收盤低於含 t−1 的 n 日均線 → t 日風險高。"""
    t = pd.read_csv(TAIEX, parse_dates=['date']).set_index('date')['close'].sort_index()
    t = t[t > 0]
    ma = t.rolling(n, min_periods=n).mean()
    f = (t < ma).astype(float).where(ma.notna())
    return _lag_to_tw(f, tw_dates)


SIGNALS = {   # 名稱: (函式, 參數)
    'LT_q10': (sig_lt, 0.10), 'LT_q20': (sig_lt, 0.20), 'LT_q30': (sig_lt, 0.30),
    'PCR_q10': (sig_pcr, 0.10), 'PCR_q20': (sig_pcr, 0.20), 'PCR_q30': (sig_pcr, 0.30),
    'SOXMA_50': (sig_sox_trend, 50), 'SOXMA_100': (sig_sox_trend, 100), 'SOXMA_200': (sig_sox_trend, 200),
    'SOXDROP_3': (sig_sox_drop, 0.03), 'SOXDROP_4': (sig_sox_drop, 0.04), 'SOXDROP_5': (sig_sox_drop, 0.05),
    'TWMA_200': (sig_taiex_ma, 200),
}
FAMILY = {k: k.split('_')[0] for k in SIGNALS}


def build_signal(name, tw_dates):
    f, p = SIGNALS[name]
    return f(tw_dates, p)


# 參數格：月頻（打折 0.5、0）× 訊號（SOX 大跌不用於月頻）；日頻（全轉 0050）× 全部訊號
def grid():
    cells = []
    for nm in SIGNALS:
        if not nm.startswith('SOXDROP'):
            for disc in (0.5, 0.0):
                cells.append(dict(cell=f'M|{nm}|{disc}', mode='M', sig=nm, disc=disc))
    for nm in SIGNALS:
        cells.append(dict(cell=f'D|{nm}|0.0', mode='D', sig=nm, disc=0.0))
    return cells


# ====================================================================== 開關模擬
def overlay(base, risk, mode, disc, start, end, cost_mult=1.0):
    """base：load_base()；risk：以交易日為索引的 0/1/NaN（NaN 視為 0＝不減碼）；mode 'M'／'D'；disc＝風險高時 X 的權重。
    回傳 dict(ret＝日報酬 Series［已扣成本］, w＝每日開盤後 X 權重, n_switch, cost_total［占期初資產比例的累計成本，日成本加總］)。"""
    b = base.loc[:end]
    idx = b.index
    i0 = int(np.searchsorted(idx.values, np.datetime64(pd.Timestamp(start)), side='left'))
    i0 = max(i0, 1)                        # 第一天（2015-07-01）沒有前一日收盤與開盤市值，從第二天起算（與原版日報酬同起點）
    i1 = len(idx)
    navC, navO, sf = b['navC'].values, b['navO'].values, b['stockfrac'].values
    eC, eO, ex = b['e50C'].values, b['e50O'].values, b['exec_day'].values
    rk = risk.reindex(idx).fillna(0.0).values > 0.5
    tgt = np.where(rk, disc, 1.0)
    VX, VY = 1.0, 0.0                      # 期初＝原版 SURGE（全在 X）
    out_r = np.full(i1, np.nan); W = np.full(i1, np.nan); cost_day = np.zeros(i1)
    n_sw = 0; cur = 1.0; prev_tot = 1.0
    for t in range(i0, i1):
        if t > i0 or i0 > 0:
            VX *= navO[t] / navC[t - 1]; VY *= eO[t] / eC[t - 1]
        tot = VX + VY
        do = False
        if mode == 'M':
            do = bool(ex[t]) or t == i0
        else:
            do = (tgt[t] != cur) or t == i0
        if do:
            w_t = tgt[t]
            dX = w_t * tot - VX
            sfp = sf[t - 1] if t > 0 and np.isfinite(sf[t - 1]) else 0.0
            if abs(dX) > 1e-12:
                c = (abs(dX) * sfp * ((C_STOCK_SELL + C_E50_BUY) if dX < 0 else (C_E50_SELL + C_STOCK_BUY))) * cost_mult
                if w_t != cur:
                    n_sw += 1
                VX += dX; VY -= dX
                fct = 1.0 - c / tot                    # 成本按比例從兩個帳戶扣（權重不變）
                VX *= fct; VY *= fct
                cost_day[t] = c / tot
            cur = w_t
        VX *= navC[t] / navO[t]; VY *= eC[t] / eO[t]
        newtot = VX + VY
        out_r[t] = newtot / prev_tot - 1
        prev_tot = newtot
        W[t] = VX / newtot if newtot > 0 else np.nan
    r = pd.Series(out_r[i0:], index=idx[i0:])
    return dict(ret=r, w=pd.Series(W[i0:], index=idx[i0:]), n_switch=int(n_sw), cost_sum=float(cost_day[i0:].sum()),
                risk_frac=float(rk[i0:].mean()), mean_w=float(np.nanmean(W[i0:])))


def static_mix(base, wbar, start, end):
    """同平均曝險對照：每個 SURGE 換股執行日把 X 拉回固定 wbar（月頻），成本同上。"""
    risk = pd.Series(1.0, index=base.index)
    return overlay(base, risk, 'M', wbar, start, end)


def metrics(r):
    r = pd.Series(r).dropna()
    eq = (1 + r).cumprod(); yrs = len(r) / ANN
    dd = eq / eq.cummax() - 1
    cagr = float(eq.iloc[-1] ** (1 / yrs) - 1)
    mdd = float(dd.min())
    sd = r.std(ddof=1)
    return dict(n_days=int(len(r)), start=str(r.index[0].date()), end=str(r.index[-1].date()), CAGR=cagr, maxDD=mdd,
                sharpe=float(r.mean() / sd * math.sqrt(ANN)) if sd > 0 else float('nan'),
                calmar=float(cagr / abs(mdd)) if mdd < 0 else float('nan'), vol=float(sd * math.sqrt(ANN)),
                skew=float(r.skew()), kurt=float(r.kurt() + 3))


def dsr(sr_ann, n_obs, n_trials, skew=0.0, kurt=3.0, sr_var_ann=0.25):
    """Deflated Sharpe Ratio（Bailey & López de Prado 2014），同 s132 combo_engine.dsr。"""
    from statistics import NormalDist
    nd = NormalDist()
    sr = sr_ann / math.sqrt(ANN)
    v = sr_var_ann / ANN
    g = 0.5772156649
    e_max = math.sqrt(v) * ((1 - g) * nd.inv_cdf(1 - 1 / n_trials) + g * nd.inv_cdf(1 - 1 / (n_trials * math.e)))
    den = math.sqrt(max(1e-12, 1 - skew * sr + (kurt - 1) / 4 * sr * sr))
    return float(nd.cdf((sr - e_max) * math.sqrt(n_obs - 1) / den))


def placebo(base, risk, mode, disc, start, end, n=500, seed=134):
    """任意日同抱法：月頻＝把「風險高」的換股月份隨機重排（同月數）；日頻＝把每日狀態序列做隨機循環位移（保留段數、段長、切換次數）。
    回傳各次的 CAGR／MDD／Calmar 陣列。"""
    rng = np.random.default_rng(seed)
    b = base.loc[start:end]
    idx = b.index
    rk = risk.reindex(idx).fillna(0.0).values > 0.5
    res = []
    if mode == 'M':
        exd = np.flatnonzero(b['exec_day'].values)
        if len(exd) == 0 or exd[0] != 0:
            exd = np.r_[0, exd]
        seg_state = rk[exd]
        bounds = list(exd) + [len(idx)]
    for _ in range(n):
        if mode == 'M':
            st = rng.permutation(seg_state)
            f = np.zeros(len(idx))
            for j in range(len(exd)):
                f[bounds[j]:bounds[j + 1]] = st[j]
        else:
            sh = int(rng.integers(20, len(idx) - 20))
            f = np.roll(rk.astype(float), sh)
        o = overlay(base, pd.Series(f, index=idx), mode, disc, start, end)
        m = metrics(o['ret'])
        res.append((m['CAGR'], m['maxDD'], m['calmar']))
    return np.array(res)
