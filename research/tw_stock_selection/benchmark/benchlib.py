#!/usr/bin/env python3
"""BENCH-01 基準程式庫（風險相近基準 B-VOL、B-0050、B-STATIC；統一績效指標與「打贏」檢定）。
一律 python3 -I -B 執行。只讀既有檔、不連網、不呼叫 git；本檔本身不寫任何檔（寫檔只在 run_bench.py）。
規格＝benchmark/BENCHMARK_SPEC.txt（v1.2，2026-12-07 依 DECISIONS D-004／D-005／D-006 修訂）；成本＝benchmark/COST_RULES.txt。所有參數為下方常數，事先寫死，不得依策略結果修改。

資料（唯讀）：
  0050 含息收盤指數＝agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv（MIX-05 經 swinglib.E50_SPLICED 引用的同一檔）
  交易日曆＝2015-01-05 起 raw/ext_ownership/trading_days.txt；之前＝e50_spliced 本身的日期（2015 前無獨立日曆，限制見 FINDINGS）
  無風險／現金利率＝raw/ext_macro/cbc/10359_五大銀行存放款利率歷史月資料/A13Rate.csv.gz，臺灣銀行「定存利率-一年期-機動」
"""
import math
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[1]           # research/tw_stock_selection
E50_FILE = ROOT / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
TD_FILE = ROOT / 'raw/ext_ownership/trading_days.txt'
RATE_FILE = ROOT / 'raw/ext_macro/cbc/10359_五大銀行存放款利率歷史月資料/A13Rate.csv.gz'
RATE_BANK, RATE_COL = '臺灣銀行', '定存利率-一年期-機動'
TD_START = pd.Timestamp('2015-01-05')

# ---------------------------------------------------------------- 事先寫死的參數（BENCHMARK_SPEC 第二節）
ANN = 252                     # 波動、Sharpe 年化日數（年化報酬另以日曆天 365.25 計）
L_VOL = 63                    # 實現波動回看交易日數（約一季）
CAP, FLOOR = 1.0, 0.0         # 0050 曝險上下限：不槓桿、不放空
LAG = 1                       # 判斷日 t 收盤決定 → t+1 交易日收盤成交（遇 0050 停牌順延）
START = pd.Timestamp('2007-12-31')   # 基期（全現金，淨值＝CAPITAL）；首次判斷日＝基期本身（月底）
CAPITAL = 1e7                 # 帳戶金額（元），只影響最低手續費
# 0050 成本（＝倉庫 NEW-06／MIX-04 PREREG 第 61 行；COST_RULES 第三節）
ETF_FEE, ETF_MINFEE, ETF_TAX, ETF_SLIP = 0.001425 * 0.28, 20.0, 0.001, 0.001
COST_MULT = 1.0
DEMO_TARGETS = (0.10, 0.15, 0.20)    # 示範目標波動（非任何策略的值）


# ================================================================ 載入
def load_calendar_and_e50(e50_file=E50_FILE, td_file=TD_FILE):
    """回傳 (IDX, C, TRADED, e50_raw)。C＝0050 含息收盤指數向前帶到市場日曆；TRADED＝當日 0050 有成交（在 e50 檔內）。"""
    s = pd.read_csv(e50_file, parse_dates=['date']).set_index('date')['adj'].sort_index()
    td = pd.DatetimeIndex(pd.read_csv(td_file, header=None)[0].astype(str).str.strip().pipe(pd.to_datetime))
    end = s.index[-1]
    IDX = s.index[s.index < TD_START].union(td[(td >= TD_START) & (td <= end)])
    C = s.reindex(IDX).ffill().to_numpy(float)
    TRADED = np.asarray(IDX.isin(s.index))
    return IDX, C, TRADED, s


def load_rate_monthly(rate_file=RATE_FILE, bank=RATE_BANK, col=RATE_COL):
    """月牌告利率（年利率，小數），PeriodIndex(M)。民國年月 → 西元。"""
    a = pd.read_csv(rate_file)
    a = a[a['銀行'] == bank][['年月', col]].dropna()
    per = pd.PeriodIndex([pd.Period(year=int(x) // 100 + 1911, month=int(x) % 100, freq='M') for x in a['年月']])
    return pd.Series(a[col].to_numpy(float) / 100, index=per).sort_index()


def rf_daily(IDX, rm):
    """第 t 日現金報酬＝(1＋R)^(日曆天數(t−1→t)/365)−1；R＝t−1 日所屬月份的牌告利率（區間起點已知，無前視）。
    牌告最後月之後沿用最後一個值（GOV-01 缺口 G05：臺銀 2025-12 起缺，土地銀行同期牌告不變）。第 0 日＝0。"""
    mp = pd.PeriodIndex(IDX, freq='M')
    full = rm.reindex(rm.index.union(mp.unique())).sort_index().ffill()
    R = full.reindex(mp).to_numpy(float)
    dd = np.r_[0, np.diff(IDX.values).astype('timedelta64[D]').astype(int)]
    out = np.zeros(len(IDX))
    out[1:] = (1 + R[:-1]) ** (dd[1:] / 365.0) - 1
    return out, str(rm.index.max())


# ================================================================ 訊號
def realized_vol(IDX, e50_raw, L=L_VOL):
    """vol[t]＝0050 含息收盤在 ≤t 的最後 L 個「實際成交日」對數報酬標準差（ddof=1）×√252。只用 t 日（含）以前資料。"""
    lr = np.log(e50_raw).diff().dropna()
    v = lr.rolling(L, min_periods=L).std(ddof=1) * math.sqrt(ANN)
    return v.reindex(IDX, method='ffill').to_numpy(float)   # 停牌日沿用最後一個成交日的估計


def month_end_pos(IDX, t_from, drop_last_incomplete=True):
    """市場日曆每月最後一個交易日的位置（≥t_from）。資料最後一個月視為未完成而排除（無法確認是月底）。"""
    s = pd.Series(np.arange(len(IDX)), index=IDX)
    me = s.groupby(IDX.to_period('M')).max()
    if drop_last_incomplete:
        me = me[me.index < IDX[-1].to_period('M')]
    return np.array([int(x) for x in me.to_numpy() if x >= t_from], int)


def vol_target_weights(vol, decide_pos, target, cap=CAP, floor=FLOOR):
    """判斷日目標曝險 w＝clip(target/vol, floor, cap)；vol 缺值＝不調整（NaN）。回傳 {pos: w}。"""
    out = {}
    for t in decide_pos:
        v = vol[t]
        out[int(t)] = float(min(cap, max(floor, target / v))) if np.isfinite(v) and v > 0 else np.nan
    return out


# ================================================================ 成本與模擬
def etf_trade_cost(value, side, mult=COST_MULT, fee=ETF_FEE, minfee=ETF_MINFEE, tax=ETF_TAX, slip=ETF_SLIP):
    """單筆 0050 成交成本（元）：手續費＝max(最低, 費率×成交值)；證交稅只在賣（side<0）；滑價＝單邊比率×成交值。成本×mult 全部項目（含最低手續費）一起乘。"""
    if value <= 0:
        return 0.0
    c = max(minfee, fee * value) + slip * value + (tax * value if side < 0 else 0.0)
    return float(c * mult)


def simulate(IDX, C, TRADED, rf, targets, lag=LAG, t0=None, capital=CAPITAL, cost_mult=COST_MULT):
    """0050＋現金帳戶。targets＝{判斷日位置: 目標曝險}（NaN＝不調整）。判斷日 d 收盤決定，於 d+lag 日收盤成交；該日 0050 停牌則順延到下一個成交日。
    每日先以前一日收盤部位計報酬（0050 含息報酬、現金 rf），再於成交日收盤以收盤價調整到目標，成本自淨值扣除。
    回傳 DataFrame(index=IDX[t0:])：nav、ret、x（收盤後 0050 占淨值比）、cost（當日成本元）、traded_value。"""
    t0 = int(np.searchsorted(IDX.values, np.datetime64(START), 'left')) if t0 is None else t0
    T = len(IDX)
    exec_at = {}
    for d, w in targets.items():
        if d < t0 or not np.isfinite(w):
            continue
        e = d + lag
        while e < T and not TRADED[e]:
            e += 1
        if e < T:
            exec_at[e] = w                     # 同一成交日若有兩個判斷（不會發生於月調整），以後者為準
    re = np.r_[0.0, C[1:] / C[:-1] - 1]
    nav = np.empty(T - t0); x_arr = np.empty(T - t0); cost = np.zeros(T - t0); tv = np.zeros(T - t0)
    NAV, x = float(capital), 0.0
    for k, t in enumerate(range(t0, T)):
        if t > t0:
            E = NAV * x * (1 + re[t]); K = NAV * (1 - x) * (1 + rf[t])
            NAV = E + K; x = E / NAV if NAV > 0 else 0.0
        if t in exec_at:
            w = exec_at[t]; V = abs(w - x) * NAV
            c = etf_trade_cost(V, 1 if w > x else -1, mult=cost_mult)
            NAV -= c; x = w; cost[k] = c; tv[k] = V
        nav[k] = NAV; x_arr[k] = x
    df = pd.DataFrame({'nav': nav, 'x': x_arr, 'cost': cost, 'traded_value': tv}, index=IDX[t0:])
    df['ret'] = df['nav'].pct_change().fillna(0.0)
    return df


# ================================================================ 三種基準
class Data:
    """start＝基期（必須是市場交易日；與待評策略同一基期）。判斷日＝基期本身（首筆建倉）∪ 其後各月最後交易日。"""
    def __init__(self, start=START):
        self.IDX, self.C, self.TRADED, self.e50 = load_calendar_and_e50()
        self.rm = load_rate_monthly()
        self.rf, self.rate_last = rf_daily(self.IDX, self.rm)
        start = pd.Timestamp(start)
        self.t0 = int(np.searchsorted(self.IDX.values, np.datetime64(start), 'left'))
        assert self.t0 < len(self.IDX) and self.IDX[self.t0] == start, '基期必須是市場交易日'
        self.dec = np.unique(np.r_[self.t0, month_end_pos(self.IDX, self.t0)]).astype(int)


def b_vol(D, target, L=L_VOL, lag=LAG, cost_mult=COST_MULT, cap=CAP):
    vol = realized_vol(D.IDX, D.e50, L)
    w = vol_target_weights(vol, D.dec, target, cap=cap)
    out = simulate(D.IDX, D.C, D.TRADED, D.rf, w, lag=lag, t0=D.t0, cost_mult=cost_mult)
    out['vol_est'] = vol[D.t0:]
    return out


def b_0050(D, lag=LAG, cost_mult=COST_MULT):
    return simulate(D.IDX, D.C, D.TRADED, D.rf, {D.t0: 1.0}, lag=lag, t0=D.t0, cost_mult=cost_mult)


def b_static(D, k, lag=LAG, cost_mult=COST_MULT):
    return simulate(D.IDX, D.C, D.TRADED, D.rf, {int(d): float(k) for d in D.dec}, lag=lag, t0=D.t0, cost_mult=cost_mult)


def b_static_match(D, target_vol, lag=LAG, tol=1e-6):
    """B-STATIC：找固定比例 k 使全期日報酬年化波動＝target_vol（二分法）。用到全期資訊，只能當參考。k 上限 1。"""
    lo, hi = 0.0, 1.0
    if b_static(D, 1.0, lag)['ret'].iloc[1:].std(ddof=1) * math.sqrt(ANN) <= target_vol:
        return 1.0
    for _ in range(40):
        m = (lo + hi) / 2
        v = b_static(D, m, lag)['ret'].iloc[1:].std(ddof=1) * math.sqrt(ANN)
        lo, hi = (m, hi) if v < target_vol else (lo, m)
        if hi - lo < tol:
            break
    return (lo + hi) / 2


# ================================================================ 指標
def nw_lag(T):
    """Newey-West（1994）建議的固定法則落後期數 floor(4·(T/100)^(2/9))。"""
    return int(math.floor(4 * (T / 100.0) ** (2.0 / 9.0)))


def hac_cov(Y, q=None):
    """Y：T×k 已去均值矩陣。Bartlett 核 HAC 長期共變異（未除 T）。"""
    Y = np.asarray(Y, float)
    if Y.ndim == 1:
        Y = Y[:, None]
    T = len(Y); q = nw_lag(T) if q is None else q
    S = Y.T @ Y / T
    for j in range(1, q + 1):
        G = Y[j:].T @ Y[:-j] / T
        S += (1 - j / (q + 1)) * (G + G.T)
    return S


def hac_mean_t(x, q=None):
    """平均數、HAC 標準誤、t（Newey-West Bartlett）。"""
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    m = x.mean(); S = hac_cov(x - m, q)[0, 0]
    se = math.sqrt(S / len(x)) if S > 0 else float('nan')
    return m, se, (m / se if se and se > 0 else float('nan'))


def sharpe_diff_lw(r1, r2, q=None):
    """Ledoit-Wolf（2008）HAC 版 Sharpe 差檢定（delta method；核＝Bartlett、落後期數＝nw_lag）。r1、r2 為「超額報酬」（已減 rf）日序列。
    回傳 dict：sr1、sr2、diff（日頻）、se、z、p_one（H1：sr1>sr2）、p_two。"""
    a = np.asarray(r1, float); b = np.asarray(r2, float)
    ok = np.isfinite(a) & np.isfinite(b); a, b = a[ok], b[ok]; T = len(a)
    m1, m2, g1, g2 = a.mean(), b.mean(), (a * a).mean(), (b * b).mean()
    s1, s2 = math.sqrt(g1 - m1 * m1), math.sqrt(g2 - m2 * m2)
    d = m1 / s1 - m2 / s2
    grad = np.array([g1 / s1 ** 3, -g2 / s2 ** 3, -m1 / (2 * s1 ** 3), m2 / (2 * s2 ** 3)])
    Y = np.column_stack([a - m1, b - m2, a * a - g1, b * b - g2])
    Psi = hac_cov(Y, q)
    var = float(grad @ Psi @ grad) / T
    se = math.sqrt(var) if var > 0 else float('nan')
    z = d / se if se and se > 0 else float('nan')
    from math import erf
    Phi = lambda u: 0.5 * (1 + erf(u / math.sqrt(2)))
    return dict(sr1=m1 / s1, sr2=m2 / s2, diff=d, se=se, z=z,
                p_one=(1 - Phi(z)) if np.isfinite(z) else float('nan'),
                p_two=(2 * (1 - Phi(abs(z)))) if np.isfinite(z) else float('nan'), T=T)


def sharpe_diff_jk_memmel(r1, r2):
    """Jobson-Korkie（1981）經 Memmel（2003）修正的 Sharpe 差 z（假設 iid 常態；只當參考）。"""
    a = np.asarray(r1, float); b = np.asarray(r2, float)
    ok = np.isfinite(a) & np.isfinite(b); a, b = a[ok], b[ok]; T = len(a)
    s1, s2 = a.mean() / a.std(ddof=1), b.mean() / b.std(ddof=1); rho = np.corrcoef(a, b)[0, 1]
    th = (2 - 2 * rho + 0.5 * (s1 ** 2 + s2 ** 2 - 2 * s1 * s2 * rho ** 2)) / T
    return dict(diff=s1 - s2, z=(s1 - s2) / math.sqrt(th) if th > 0 else float('nan'))


def _nav_from_ret(r):
    return (1 + r).cumprod()


def metrics(ret, rf, base_date):
    """ret、rf：同 index 的日簡單報酬 Series（不含基期）。base_date＝淨值 1 的基期日。"""
    r = ret.astype(float); f = rf.reindex(r.index).astype(float)
    nav = _nav_from_ret(r); yrs = (r.index[-1] - pd.Timestamp(base_date)).days / 365.25
    cagr = nav.iloc[-1] ** (1 / yrs) - 1
    vol = r.std(ddof=1) * math.sqrt(ANN)
    ex = r - f
    sd = ex.std(ddof=1)
    sharpe = ex.mean() / sd * math.sqrt(ANN) if sd > 1e-12 else float('nan')
    nav0 = pd.concat([pd.Series([1.0], index=[pd.Timestamp(base_date)]), nav])
    mdd = float((nav0 / nav0.cummax() - 1).min())
    me = nav0.groupby(nav0.index.to_period('M')).last()
    mdd_m = float((me / me.cummax() - 1).min())
    r12 = me / me.shift(12) - 1
    yr = nav0.groupby(nav0.index.year).last(); yr_ret = (yr / yr.shift(1) - 1).dropna()
    return dict(cagr=float(cagr), vol=float(vol), sharpe=float(sharpe), mdd_daily=mdd, mdd_monthend=mdd_m,
                calmar=float(cagr / abs(mdd)) if mdd < 0 else float('nan'),
                pos12_share=float((r12.dropna() > 0).mean()), n_loss_years=int((yr_ret < 0).sum()),
                worst_year=float(yr_ret.min()), years=round(yrs, 2), n_days=int(len(r)),
                yearly={int(k): float(v) for k, v in yr_ret.items()})


def excess_frame(strategy_ret, bench_ret, rf=None):
    """交給 GOV-02 的標準格式：date, strategy_ret, benchmark_ret, excess（＝策略−基準，日簡單報酬）［, rf］。兩序列取交集日期。"""
    df = pd.concat([strategy_ret.rename('strategy_ret'), bench_ret.rename('benchmark_ret')], axis=1, join='inner').dropna()
    df['excess'] = df['strategy_ret'] - df['benchmark_ret']
    if rf is not None:
        df['rf'] = rf.reindex(df.index)
    df.index.name = 'date'
    return df


def compare(strategy_ret, bench_ret, rf, base_date, alpha=0.05, mdd_tol=0.05, vol_band=(0.8, 1.25), p_adj=None):
    """單一「策略 vs 一個基準」比較（BENCHMARK_SPEC v1.1 第四節 W1～W3）。報酬為日簡單報酬 Series。
    p_adj＝GOV-02 多重測試校正後 p（無則 None）；W1 用 p_eff＝max(原始 p, 校正 p)（取較嚴者，D-005）。
    v1.1 起本函式不再輸出「無法判定」：風險相近與否只記錄（risk_similar），基準選擇由 evaluate() 決定（D-004）。"""
    df = excess_frame(strategy_ret, bench_ret, rf)
    ms = metrics(df['strategy_ret'], df['rf'], base_date); mb = metrics(df['benchmark_ret'], df['rf'], base_date)
    m, se, t = hac_mean_t(df['excess'].to_numpy())
    lw = sharpe_diff_lw((df['strategy_ret'] - df['rf']).to_numpy(), (df['benchmark_ret'] - df['rf']).to_numpy())
    jk = sharpe_diff_jk_memmel((df['strategy_ret'] - df['rf']).to_numpy(), (df['benchmark_ret'] - df['rf']).to_numpy())
    ns = _nav_from_ret(df['strategy_ret']); nb = _nav_from_ret(df['benchmark_ret'])
    s_me = ns.groupby(ns.index.to_period('M')).last(); b_me = nb.groupby(nb.index.to_period('M')).last()
    win12 = ((s_me / s_me.shift(12)) > (b_me / b_me.shift(12)))[s_me.shift(12).notna()]
    vr = ms['vol'] / mb['vol']
    p_raw = lw['p_one']
    p_eff = p_raw if p_adj is None else max(p_raw, float(p_adj))
    c1 = bool(p_eff < alpha)
    c2 = bool(ms['cagr'] > mb['cagr'])
    c3 = bool(abs(ms['mdd_daily']) <= abs(mb['mdd_daily']) + mdd_tol)
    beat = bool(c1 and c2 and c3)
    return dict(strategy=ms, benchmark=mb, verdict='打贏' if beat else '未打贏',
                excess_ann_mean=m * ANN, excess_hac_se_ann=se * ANN, excess_t_hac=t, nw_lag=nw_lag(len(df)),
                win12_share=float(win12.mean()) if len(win12) else float('nan'),
                sharpe_ann_diff=lw['diff'] * math.sqrt(ANN), lw_z=lw['z'], lw_p_one=p_raw, lw_p_two=lw['p_two'],
                p_adj=None if p_adj is None else float(p_adj), p_eff=p_eff,
                jk_memmel_z=jk['z'], vol_ratio=vr, risk_similar=bool(vol_band[0] <= vr <= vol_band[1]),
                cond_sharpe=c1, cond_cagr=c2, cond_mdd=c3, beat=beat)


# ================================================================ v1.1 基準選擇與最終判定（D-004、D-005）
VOL_BAND = (0.8, 1.25)


def sigma_0050(D, start, end):
    """0050 含息在 (start, end] 實際成交日的日簡單報酬標準差（ddof=1）×√252（與策略 σ* 同一算法：日簡單報酬）。"""
    e = D.e50
    r = e.pct_change()
    r = r[(r.index > pd.Timestamp(start)) & (r.index <= pd.Timestamp(end))].dropna()
    return float(r.std(ddof=1) * math.sqrt(ANN))


def choose_branch(vr_bvol, sigma_star, sigma_0050_train, band=VOL_BAND):
    """回傳 (分支, 主要基準, 必須全面打贏（W1～W3）的基準清單, 只要求 W1 Sharpe 差檢定通過的基準清單)。vr_bvol＝評估窗 策略÷B-VOL 年化波動比。
    S ：band 內 → B-VOL。
    H1：vr＞上界 且 σ*≥0050 訓練段波動 → 全面打贏 B-0050（D-004），且對 B-VOL 的 W1 也須通過（D-006；W2、W3 對 B-VOL 不要求）。
    H2：vr＞上界 但 σ*＜0050 訓練段波動（樣本外風險高於自身訓練段）→ B-VOL 與 B-0050 都須打贏（不得免檢、不得挑較易者）。
    L ：vr＜下界 → B-VOL（三條件照舊；W1 Sharpe 與規模無關，W2 對低風險策略較嚴，不降低門檻）。"""
    lo, hi = band
    if lo <= vr_bvol <= hi:
        return 'S', 'BVOL', ['BVOL'], []
    if vr_bvol > hi:
        if sigma_star >= sigma_0050_train:
            return 'H1', 'B0050', ['B0050'], ['BVOL']
        return 'H2', 'BVOL', ['BVOL', 'B0050'], []
    return 'L', 'BVOL', ['BVOL'], []


def evaluate(strategy_ret, bvol_ret, b0050_ret, rf, base_date, sigma_star, sigma_0050_train, p_adj=None, alpha=0.05):
    """v1.2 最終判定（v1.1＋D-006：H1 另須對 B-VOL 的 W1 通過）。strategy_ret、bvol_ret、b0050_ret 為同一評估窗（樣本外）日報酬；bvol_ret 必須是以 σ*（凍結值）建構的 B-VOL。
    p_adj＝{'BVOL': p, 'B0050': p}（GOV-02 校正後；兩個檢定都在多重測試族群內，D-005）。缺值時判定標「暫定」。
    結果永遠是「打贏」或「未打贏」（v1.1 取消「無法判定」）。"""
    p_adj = p_adj or {}
    res = {'BVOL': compare(strategy_ret, bvol_ret, rf, base_date, alpha=alpha, p_adj=p_adj.get('BVOL')),
           'B0050': compare(strategy_ret, b0050_ret, rf, base_date, alpha=alpha, p_adj=p_adj.get('B0050'))}
    branch, primary, required, sharpe_only = choose_branch(res['BVOL']['vol_ratio'], sigma_star, sigma_0050_train)
    beat = all(res[k]['beat'] for k in required) and all(res[k]['cond_sharpe'] for k in sharpe_only)
    final_ok = all(res[k]['p_adj'] is not None for k in res)
    verdict = ('打贏' if beat else '未打贏')
    return dict(branch=branch, primary=primary, required=required, sharpe_only=sharpe_only, sigma_star=float(sigma_star), sigma_0050_train=float(sigma_0050_train),
                vol_ratio_bvol=res['BVOL']['vol_ratio'], vol_ratio_b0050=res['B0050']['vol_ratio'],
                p_raw={k: res[k]['lw_p_one'] for k in res}, p_adj={k: res[k]['p_adj'] for k in res}, p_eff={k: res[k]['p_eff'] for k in res},
                verdict=verdict if final_ok else f'暫定{verdict}（GOV-02 校正 p 未併入）', final=final_ok,
                secondary_vs_B0050=res['B0050']['verdict'], detail=res)


def b_vol_ex_post(D, strategy_oos_ret):
    """只供資訊（v1.1 4.3 低風險情況 (3)）：以策略「樣本外實現波動」為 σ* 重建的事後 B-VOL。用到樣本外資訊，不得參與判定。"""
    sig = float(strategy_oos_ret.std(ddof=1) * math.sqrt(ANN))
    out = b_vol(D, sig)
    out.attrs['note'] = f'事後 B-VOL（σ*＝策略樣本外實現波動 {sig:.4f}），只供資訊'
    return out
