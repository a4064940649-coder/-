#!/usr/bin/env python3
"""BENCH-01 基準程式庫（風險相近基準 B-VOL、B-0050、B-STATIC；統一績效指標與「打贏」檢定）。
一律 python3 -I -B 執行。只讀既有檔、不連網、不呼叫 git；本檔本身不寫任何檔（寫檔只在 run_bench.py）。
規格＝benchmark/BENCHMARK_SPEC.txt（v1.3，2026-12-07 依 DECISIONS D-004／D-005／D-006／D-015／D-016 修訂）；成本＝benchmark/COST_RULES.txt。所有參數為下方常數，事先寫死，不得依策略結果修改。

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


def week_end_pos(IDX, t_from):
    """敏感度用：每週（週五為界）最後一個交易日位置（≥t_from，不含資料最後一日）。"""
    s = pd.Series(np.arange(len(IDX)), index=IDX)
    wk = s.groupby(IDX.to_period('W-FRI')).max().to_numpy()
    return np.array([int(x) for x in wk if t_from <= x < len(IDX) - 1], int)


def b_vol(D, target, L=L_VOL, lag=LAG, cost_mult=COST_MULT, cap=CAP, freq='M'):
    """freq＝'M'（主規格，月調整）或 'W'（敏感度，週調整；只報告）。"""
    vol = realized_vol(D.IDX, D.e50, L)
    dec = D.dec if freq == 'M' else np.unique(np.r_[D.t0, week_end_pos(D.IDX, D.t0)]).astype(int)
    w = vol_target_weights(vol, dec, target, cap=cap)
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


class BenchInputError(ValueError):
    """v1.3（D-016 G-H2）：缺值、日期不一致、交集縮減、VR 非有限等一律報錯退件，不得靜默刪列或落入任何分支。"""


def _check_series(name, x):
    if not isinstance(x, pd.Series):
        raise BenchInputError(f'{name} 必須是以日期為索引的 pandas Series')
    if x.index.has_duplicates or not x.index.is_monotonic_increasing:
        raise BenchInputError(f'{name} 日期重複或未排序')
    if x.isna().any() or not np.isfinite(x.to_numpy(float)).all():
        raise BenchInputError(f'{name} 含缺值或非有限值（{int(x.isna().sum())} 列）；v1.3 不補值、不刪列，退件')


def validate_window(strategy_ret, bench_ret, rf=None, calendar=None):
    """策略、基準（、rf）日期集合必須完全相同；給 calendar 時還必須等於市場日曆在該窗內的全部交易日。不符即報錯。"""
    _check_series('strategy_ret', strategy_ret); _check_series('benchmark_ret', bench_ret)
    if not strategy_ret.index.equals(bench_ret.index):
        a, b = strategy_ret.index, bench_ret.index
        raise BenchInputError(f'策略與基準日期不一致（策略 {len(a)} 列、基準 {len(b)} 列、只在策略 {len(a.difference(b))}、只在基準 {len(b.difference(a))}）；不得取交集，退件')
    if rf is not None:
        rr = rf.reindex(strategy_ret.index)
        if rr.isna().any():
            raise BenchInputError(f'rf 在評估窗缺 {int(rr.isna().sum())} 日')
    if calendar is not None:
        cal = pd.DatetimeIndex(calendar)
        cal = cal[(cal >= strategy_ret.index[0]) & (cal <= strategy_ret.index[-1])]
        if not strategy_ret.index.equals(cal):
            raise BenchInputError(f'評估窗日期與市場日曆不符（序列 {len(strategy_ret)} 列、日曆 {len(cal)} 日、缺 {len(cal.difference(strategy_ret.index))} 日）；退件')


def excess_frame(strategy_ret, bench_ret, rf=None, h=None, calendar=None):
    """交給 GOV-02 的標準格式（v1.3）：date, strategy_ret, benchmark_ret, excess［, rf］［, excess_voladj, h］。
    v1.3：兩序列日期必須完全相同且無缺值，否則報錯（不再取交集、不再 dropna）。
    h 給定時加 excess_voladj＝(r_s−rf)−h·(r_b−rf)（D-015 O1 方案 B 的 d̃；h＝事前波動比，見 vol_ratio_h）。"""
    validate_window(strategy_ret, bench_ret, rf, calendar)
    df = pd.DataFrame({'strategy_ret': strategy_ret.astype(float), 'benchmark_ret': bench_ret.astype(float)})
    df['excess'] = df['strategy_ret'] - df['benchmark_ret']
    if rf is not None:
        df['rf'] = rf.reindex(df.index).astype(float)
    if h is not None:
        if rf is None or not np.isfinite(h):
            raise BenchInputError('excess_voladj 需要 rf 與有限的 h')
        df['excess_voladj'] = (df['strategy_ret'] - df['rf']) - float(h) * (df['benchmark_ret'] - df['rf'])
        df['h'] = float(h)
    df.index.name = 'date'
    return df


def excess_full_calendar(strategy_ret, bench_ret, rf, calendar, start, end):
    """全日曆版（D-015 Q3；只給 GOV-02 族群對齊，不得進 compare／evaluate）：市場日曆 [start,end] 每日一列；
    策略缺值日 excess＝0、strategy_present＝0。基準或 rf 缺值仍報錯。補 0 的使用限制見 SPEC 4.5（≤2% 零星缺日）。"""
    cal = pd.DatetimeIndex(calendar); idx = cal[(cal >= pd.Timestamp(start)) & (cal <= pd.Timestamp(end))]
    s = strategy_ret.reindex(idx); b = bench_ret.reindex(idx); f = rf.reindex(idx)
    if b.isna().any() or f.isna().any():
        raise BenchInputError('全日曆版：基準或 rf 有缺值')
    df = pd.DataFrame({'strategy_ret': s, 'benchmark_ret': b}, index=idx)
    df['strategy_present'] = s.notna().astype(int)
    df['excess'] = (s - b).where(s.notna(), 0.0)
    df['rf'] = f
    df.index.name = 'date'
    return df


def log_vol(r):
    """v1.3 統一口徑（D-016 G-L1）：日報酬 r（簡單）→ 對數報酬 log(1+r) 的樣本標準差（ddof=1）×√252。"""
    x = np.log1p(np.asarray(r, float))
    if not np.isfinite(x).all():
        raise BenchInputError('log_vol：含缺值或 ≤−100% 報酬')
    return float(np.std(x, ddof=1) * math.sqrt(ANN))


def sigma_star_from_returns(strategy_ret, train_start, train_end, min_days=504):
    """σ*（SPEC 2.5 預設）：策略扣成本日報酬在訓練段 (train_start, train_end]（市場日曆，停牌日 0 報酬照算）的對數報酬波動。
    回傳 (σ*, 日數)；日數 < min_days 時呼叫端須走例外路徑。"""
    r = strategy_ret[(strategy_ret.index > pd.Timestamp(train_start)) & (strategy_ret.index <= pd.Timestamp(train_end))]
    _check_series('訓練段 strategy_ret', r)
    return (log_vol(r) if len(r) > 2 else float('nan')), int(len(r))


def vol_ratio_h(sigma_star, bench_ret, train_start, train_end):
    """d̃ 的事前波動比 h＝σ*／σ_基準,訓練段（兩者皆對數口徑、同一訓練段）。"""
    b = bench_ret[(bench_ret.index > pd.Timestamp(train_start)) & (bench_ret.index <= pd.Timestamp(train_end))]
    _check_series('訓練段 bench_ret', b)
    return float(sigma_star) / log_vol(b)


def optimal_block_length(x):
    """Politis & White (2004)／Patton, Politis & White (2009) 平穩拔靴最適區塊長度。
    逐字移植自 governance/mtlib.py（GOV-02），用於 W1 的 PW 頻寬敏感度（D-015 Q5；只報告）。"""
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    n = len(x)
    if n < 10:
        return 1.0
    x = x - x.mean()
    kn = max(5, int(math.ceil(math.sqrt(math.log10(n)))))
    mmax = int(math.ceil(math.sqrt(n))) + kn
    bmax = math.ceil(min(3 * math.sqrt(n), n / 3))
    c = 2.0
    g0 = x @ x / n
    acv = np.array([x[k:] @ x[:n - k] / n for k in range(mmax + 1)])
    rho = acv / g0
    thr = c * math.sqrt(math.log10(n) / n)
    mhat = None
    for m in range(1, mmax - kn + 1):
        if np.all(np.abs(rho[m + 1:m + kn + 1]) < thr):
            mhat = m; break
    if mhat is None:
        mhat = mmax
    M = min(2 * mhat, mmax)
    k = np.arange(-M, M + 1)
    t = np.abs(k) / M if M > 0 else np.zeros_like(k, float)
    lam = np.where(t <= 0.5, 1.0, np.where(t <= 1.0, 2.0 * (1.0 - t), 0.0))
    R = acv[np.abs(k)]
    G = np.sum(lam * np.abs(k) * R)
    ghat = np.sum(lam * R)
    D = 2.0 * ghat ** 2
    if D <= 0:
        return 1.0
    b = (2.0 * G ** 2 / D) ** (1.0 / 3.0) * n ** (1.0 / 3.0)
    return float(min(max(b, 1.0), bmax))


def pw_lag(a, b):
    m1, m2 = a.mean(), b.mean()
    Y = np.column_stack([a - m1, b - m2, a * a - (a * a).mean(), b * b - (b * b).mean()])
    return int(math.ceil(np.median([optimal_block_length(Y[:, j]) for j in range(4)])))


def risk_match(s, b):
    """C5 增報（只報告）：波動比、下行波動比、β（對基準）、最大回撤比。"""
    s = np.asarray(s, float); b = np.asarray(b, float)
    dn = lambda x: math.sqrt(np.mean(np.minimum(x, 0) ** 2)) * math.sqrt(ANN)
    def mdd(x):
        n = np.cumprod(1 + x); return float((n / np.maximum.accumulate(n) - 1).min())
    return dict(vol_ratio=float(s.std(ddof=1) / b.std(ddof=1)), downside_vol_ratio=dn(s) / dn(b),
                beta=float(np.cov(s, b)[0, 1] / np.var(b, ddof=1)), mdd_ratio=mdd(s) / mdd(b) if mdd(b) < 0 else float('nan'))


def compare(strategy_ret, bench_ret, rf, base_date, alpha=0.05, mdd_tol=0.05, vol_band=(0.8, 1.25), p_adj=None, calendar=None, h=None):
    """單一「策略 vs 一個基準」比較（SPEC v1.3 第四節）。報酬為日簡單報酬 Series，日期必須完全相同、無缺值（否則報錯）。
    p_eff＝max(原始 p, 校正 p)（D-005）。輸出三種回撤條件供分支選用：
      cond_mdd        ＝ |MDD_s| ≤ |MDD_b| ＋ 5pp（W3，S／H2／L）
      cond_mdd_strict ＝ |MDD_s| ≤ |MDD_b|（H1 對 B-0050，D-016 方案 A(i)）
      cond_mdd_scaled ＝ |MDD_s| ≤ VR·|MDD_b| ＋ 5pp（H1 對 B-VOL，D-016 方案 A(ii)）"""
    df = excess_frame(strategy_ret, bench_ret, rf, h=h, calendar=calendar)
    ms = metrics(df['strategy_ret'], df['rf'], base_date); mb = metrics(df['benchmark_ret'], df['rf'], base_date)
    m, se, t = hac_mean_t(df['excess'].to_numpy())
    a = (df['strategy_ret'] - df['rf']).to_numpy(); b = (df['benchmark_ret'] - df['rf']).to_numpy()
    lw = sharpe_diff_lw(a, b)
    q_pw = pw_lag(a, b); lw_pw = sharpe_diff_lw(a, b, q=q_pw)
    jk = sharpe_diff_jk_memmel(a, b)
    ns = _nav_from_ret(df['strategy_ret']); nb = _nav_from_ret(df['benchmark_ret'])
    s_me = ns.groupby(ns.index.to_period('M')).last(); b_me = nb.groupby(nb.index.to_period('M')).last()
    win12 = ((s_me / s_me.shift(12)) > (b_me / b_me.shift(12)))[s_me.shift(12).notna()]
    vr = ms['vol'] / mb['vol']
    if not np.isfinite(vr):
        raise BenchInputError('波動比 VR 非有限，退件')
    p_raw = lw['p_one']
    if not np.isfinite(p_raw):
        raise BenchInputError('W1 原始 p 非有限（序列退化），退件')
    p_eff = p_raw if p_adj is None else max(p_raw, float(p_adj))
    c1 = bool(p_eff < alpha)
    c2 = bool(ms['cagr'] > mb['cagr'])
    S, Bm = abs(ms['mdd_daily']), abs(mb['mdd_daily'])
    c3 = bool(S <= Bm + mdd_tol)
    c3s = bool(S <= Bm)
    c3v = bool(S <= vr * Bm + mdd_tol)
    beat = bool(c1 and c2 and c3)
    out = dict(strategy=ms, benchmark=mb, verdict='打贏' if beat else '未打贏',
               excess_ann_mean=m * ANN, excess_hac_se_ann=se * ANN, excess_t_hac=t, nw_lag=nw_lag(len(df)),
               win12_share=float(win12.mean()) if len(win12) else float('nan'),
               sharpe_ann_diff=lw['diff'] * math.sqrt(ANN), lw_z=lw['z'], lw_p_one=p_raw, lw_p_two=lw['p_two'],
               lw_p_one_pwlag=lw_pw['p_one'], pw_lag=q_pw,
               p_adj=None if p_adj is None else float(p_adj), p_eff=p_eff,
               jk_memmel_z=jk['z'], vol_ratio=vr, risk_similar=bool(vol_band[0] <= vr <= vol_band[1]),
               risk_match=risk_match(df['strategy_ret'], df['benchmark_ret']),
               cond_sharpe=c1, cond_cagr=c2, cond_mdd=c3, cond_mdd_strict=c3s, cond_mdd_scaled=c3v, beat=beat, n_days=int(len(df)))
    if h is not None:
        mv, sev, tv = hac_mean_t(df['excess_voladj'].to_numpy())
        out.update(h=float(h), excess_voladj_ann_mean=mv * ANN, excess_voladj_t_hac=tv)
    return out


# ================================================================ v1.3 基準選擇與最終判定（D-004、D-005、D-006、D-016）
VOL_BAND = (0.8, 1.25)
REF_FACTOR = 0.75             # σ_ref＝min(σ*, 0.75×σ0050_train)（D-016 G-M2）
E50_FIRST = pd.Timestamp('2003-06-30')   # σ0050_preOOS 的起點（0050 含息檔首日 2003-07-01 之前一日）
MIN_TRAIN_DAYS, MIN_TRAIN_DAYS_ALT = 504, 126


def sigma_0050(D, start, end):
    """0050 含息在 (start, end] 的對數報酬波動（v1.3 口徑，與 σ̂ 相同：相鄰實際成交日對數報酬，ddof=1，×√252）。"""
    e = D.e50
    lr = np.log(e).diff()
    lr = lr[(lr.index > pd.Timestamp(start)) & (lr.index <= pd.Timestamp(end))].dropna()   # 首列無前值，非資料缺漏
    return float(lr.std(ddof=1) * math.sqrt(ANN))


def sigma_0050_preoos(D, oos_start):
    """D-016 方案 B：0050 自 2003-07-01 至樣本外起點前一日的全部波動（與訓練段選擇無關）。"""
    return sigma_0050(D, E50_FIRST, pd.Timestamp(oos_start) - pd.Timedelta(days=1))


def sigma_ref(sigma_star, sigma_0050_train):
    return float(min(sigma_star, REF_FACTOR * sigma_0050_train))


# 分支要求：基準 → 必須成立的條件
_REQ = {
    'S':  {'BVOL': ('W1', 'W2', 'W3'), 'BVOL_REF': ('W1',)},
    'H1': {'B0050': ('W1', 'W2', 'W3_strict'), 'BVOL': ('W1', 'W3_scaled'), 'BVOL_REF': ('W1',)},
    'H2': {'BVOL': ('W1', 'W2', 'W3'), 'B0050': ('W1', 'W2', 'W3'), 'BVOL_REF': ('W1',)},
    'L':  {'BVOL': ('W1', 'W2', 'W3'), 'BVOL_REF': ('W1',)},
}
_COND = {'W1': 'cond_sharpe', 'W2': 'cond_cagr', 'W3': 'cond_mdd', 'W3_strict': 'cond_mdd_strict', 'W3_scaled': 'cond_mdd_scaled'}
_PRIMARY = {'S': 'BVOL', 'H1': 'B0050', 'H2': 'BVOL', 'L': 'BVOL'}


def choose_branch(vr_bvol, sigma_star, sigma_0050_train, sigma_0050_preoos, band=VOL_BAND):
    """回傳 (分支, 主要基準, 要求 dict{基準: 條件 tuple})。v1.3：
    S ：band 內。 H1：VR＞上界 且 σ* ≥ max(σ0050_train, σ0050_preOOS)（D-016 方案 B）。 H2：VR＞上界、其餘。 L：VR＜下界。
    所有分支另須對 B-VOL(σ_ref) 的 W1（D-016 G-M2）。任何輸入非有限一律報錯（D-016 G-H2）。"""
    for nm, v in (('VR', vr_bvol), ('σ*', sigma_star), ('σ0050_train', sigma_0050_train), ('σ0050_preOOS', sigma_0050_preoos)):
        if v is None or not np.isfinite(v):
            raise BenchInputError(f'choose_branch：{nm} 非有限（{v}），退件')
    lo, hi = band
    if lo <= vr_bvol <= hi:
        br = 'S'
    elif vr_bvol > hi:
        br = 'H1' if sigma_star >= max(sigma_0050_train, sigma_0050_preoos) else 'H2'
    else:
        br = 'L'
    return br, _PRIMARY[br], {k: tuple(v) for k, v in _REQ[br].items()}


def evaluate(strategy_ret, bvol_ret, b0050_ret, rf, base_date, sigma_star, sigma_0050_train, p_adj=None, alpha=0.05, *,
             bvol_ref_ret=None, sigma_0050_preoos=None, calendar=None, h=None, sens_bvol=None):
    """v1.3 單一 σ* 版判定。三個基準序列都必須以同一凍結 σ*（B-VOL）／σ_ref（B-VOL_REF）建構，與策略同一評估窗、日期完全相同。
    bvol_ref_ret、sigma_0050_preoos、calendar 為必要參數（v1.3）。h＝{'BVOL':h1,'B0050':h2,'BVOL_REF':h3}（d̃ 用；可省略）。
    p_adj＝{'BVOL','B0050','BVOL_REF'}（GOV-02 校正 p；缺任一則判定標「暫定」）。
    sens_bvol＝{'L42': series, 'L126': …, 'W': …, 'open2015': …}（只報告：任一版 W1 p 與主版跨 α 即標 sensitive）。"""
    if bvol_ref_ret is None or sigma_0050_preoos is None or calendar is None:
        raise BenchInputError('v1.3 evaluate 需要 bvol_ref_ret、sigma_0050_preoos、calendar')
    p_adj = p_adj or {}; h = h or {}
    series = {'BVOL': bvol_ret, 'B0050': b0050_ret, 'BVOL_REF': bvol_ref_ret}
    res = {k: compare(strategy_ret, v, rf, base_date, alpha=alpha, p_adj=p_adj.get(k), calendar=calendar, h=h.get(k)) for k, v in series.items()}
    branch, primary, req = choose_branch(res['BVOL']['vol_ratio'], sigma_star, sigma_0050_train, sigma_0050_preoos)
    failed = [f'{b}:{c}' for b, cs in req.items() for c in cs if not res[b][_COND[c]]]
    beat = not failed
    final_ok = all(res[k]['p_adj'] is not None for k in res)
    sens = {}
    for lab, ser in (sens_bvol or {}).items():
        c = compare(strategy_ret, ser, rf, base_date, alpha=alpha, calendar=calendar)
        sens[lab] = c['lw_p_one']
    sens['PW_lag'] = res['BVOL']['lw_p_one_pwlag']
    main_p = res['BVOL']['lw_p_one']
    sensitive = any((p < alpha) != (main_p < alpha) for p in sens.values() if np.isfinite(p))
    verdict = '打贏' if beat else '未打贏'
    return dict(branch=branch, primary=primary, requirements={k: list(v) for k, v in req.items()}, failed=failed,
                sigma_star=float(sigma_star), sigma_0050_train=float(sigma_0050_train), sigma_0050_preoos=float(sigma_0050_preoos),
                h1_threshold=float(max(sigma_0050_train, sigma_0050_preoos)),
                vol_ratio_bvol=res['BVOL']['vol_ratio'], vol_ratio_b0050=res['B0050']['vol_ratio'],
                p_raw={k: res[k]['lw_p_one'] for k in res}, p_adj={k: res[k]['p_adj'] for k in res}, p_eff={k: res[k]['p_eff'] for k in res},
                sensitivity_w1_p=sens, sensitive_to_benchmark_params=bool(sensitive),
                verdict=verdict if final_ok else f'暫定{verdict}（GOV-02 校正 p 未併入）', beat=beat, final=final_ok,
                secondary_vs_B0050=res['B0050']['verdict'], detail=res)


def b_vol_ex_post(D, strategy_oos_ret):
    """只供資訊（SPEC 4.3 低風險情況 (3)）：以策略「樣本外實現波動」（對數口徑）為 σ* 重建的事後 B-VOL。用到樣本外資訊，不得參與判定。"""
    sig = log_vol(strategy_oos_ret)
    out = b_vol(D, sig)
    out.attrs['note'] = f'事後 B-VOL（σ*＝策略樣本外實現波動 {sig:.4f}），只供資訊'
    return out


# ================================================================ v1.3 一站式判定（建議所有候選使用）
_OPEN_CACHE = {}


def e50_open_index(D):
    """0050 含息開盤指數（2015-01-05 起；官方開盤÷收盤×含息收盤），之前為 NaN。只用於敏感度。"""
    key = (len(D.IDX), str(D.IDX[-1]))
    if key not in _OPEN_CACHE:
        import glob
        fs = sorted(glob.glob(str(ROOT / 'raw/tsd_extra/daily/*/*.parquet')))
        d = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'open', 'close']) for f in fs])
        d = d[d['code'] == '0050']; d['date'] = pd.to_datetime(d['date'])
        d = d.drop_duplicates('date').set_index('date').sort_index()
        _OPEN_CACHE[key] = (pd.Series(D.C, index=D.IDX) * (d['open'] / d['close']).reindex(D.IDX)).to_numpy(float)
    return _OPEN_CACHE[key]


def simulate_open(D, targets, t0, O, cost_mult=COST_MULT):
    """敏感度用：判斷日 d → d+1 開盤成交（停牌或無開盤價順延）。成交日：前收→開盤用舊權重，開盤調整→收盤用新權重；現金整日計息。"""
    IDX, C, TR, rf = D.IDX, D.C, D.TRADED, D.rf; T = len(IDX)
    ex = {}
    for d, w in targets.items():
        if d < t0 or not np.isfinite(w):
            continue
        e = d + 1
        while e < T and not (TR[e] and np.isfinite(O[e])):
            e += 1
        if e < T:
            ex[e] = w
    NAV, x = float(CAPITAL), 0.0; nav = [NAV]
    for t in range(t0 + 1, T):
        if t in ex:
            E = NAV * x * (O[t] / C[t - 1]); K = NAV * (1 - x) * (1 + rf[t]); NAV = E + K; x = E / NAV
            w = ex[t]; V = abs(w - x) * NAV; NAV -= etf_trade_cost(V, 1 if w > x else -1, mult=cost_mult); x = w
            E = NAV * x * (C[t] / O[t]); K = NAV * (1 - x); NAV = E + K; x = E / NAV
        else:
            E = NAV * x * (C[t] / C[t - 1]); K = NAV * (1 - x) * (1 + rf[t]); NAV = E + K; x = E / NAV
        nav.append(NAV)
    return pd.Series(nav, index=IDX[t0:]).pct_change().iloc[1:]


def _sigma_star_simple_v12(r):
    return float(r.std(ddof=1) * math.sqrt(ANN))


def judge(strategy_ret, train_start, train_end, oos_start, oos_end, declared_sigma=None, p_adj=None, alpha=0.05,
          with_sensitivity=True, with_v12_floor=True, D=None):
    """v1.3 一站式判定（SPEC 4.6）。strategy_ret＝策略自基期次一交易日起、扣全部成本的日簡單報酬（市場日曆，不得有缺日）。
    基期＝strategy_ret 第一日的前一個市場交易日（SPEC 2.6）。σ* 依 SPEC 2.5：訓練段 ≥504 日用實現值；否則用 declared_sigma，
    且訓練段 ≥126 日時另以實現值建第二組基準，兩組都要打贏（D-016 G-M3）。
    with_v12_floor＝True 時，最終判定另須通過 v1.2 規則（benchlib_v12，v1.2 的 σ 口徑），保證 v1.3 只會更嚴（D-016 總則）。"""
    D = D or Data()
    _check_series('strategy_ret', strategy_ret)
    cal = D.IDX
    i0 = int(np.searchsorted(cal.values, np.datetime64(strategy_ret.index[0]), 'left'))
    if i0 == 0 or cal[i0] != strategy_ret.index[0]:
        raise BenchInputError('策略首日不是市場交易日或無前一交易日可當基期')
    base = cal[i0 - 1]
    validate_window(strategy_ret, strategy_ret, None, cal[(cal >= strategy_ret.index[0]) & (cal <= strategy_ret.index[-1])])
    if strategy_ret.index[-1] > cal[-1]:
        raise BenchInputError('策略日期超出基準資料')
    Db = Data(base)
    rf = pd.Series(Db.rf, index=Db.IDX)
    win = lambda x: x[(x.index >= pd.Timestamp(oos_start)) & (x.index <= pd.Timestamp(oos_end))]
    s_oos = win(strategy_ret)
    sig_real, n_train = sigma_star_from_returns(strategy_ret, train_start, train_end)
    s50_tr = sigma_0050(Db, train_start, train_end)
    s50_pre = sigma_0050_preoos(Db, s_oos.index[0])
    variants = []
    if n_train >= MIN_TRAIN_DAYS:
        variants.append(('realized', sig_real))
    else:
        if declared_sigma is None:
            raise BenchInputError(f'訓練段只有 {n_train} 日（<504），必須提供事前宣告 σ*')
        variants.append(('declared', float(declared_sigma)))
        if n_train >= MIN_TRAIN_DAYS_ALT:
            variants.append(('realized_short', sig_real))
    b0050 = b_0050(Db)['ret'].iloc[1:]
    out = dict(base=str(base.date()), n_train_days=n_train, variants={}, oos=(str(s_oos.index[0].date()), str(s_oos.index[-1].date())))
    for lab, sig in variants:
        bv = b_vol(Db, sig)['ret'].iloc[1:]; sref = sigma_ref(sig, s50_tr); bref = b_vol(Db, sref)['ret'].iloc[1:]
        h = {'BVOL': vol_ratio_h(sig, bv, train_start, train_end), 'B0050': vol_ratio_h(sig, b0050, train_start, train_end),
             'BVOL_REF': vol_ratio_h(sig, bref, train_start, train_end)}
        sens = {}
        if with_sensitivity:
            sens = {'L42': win(b_vol(Db, sig, L=42)['ret'].iloc[1:]), 'L126': win(b_vol(Db, sig, L=126)['ret'].iloc[1:]),
                    'W': win(b_vol(Db, sig, freq='W')['ret'].iloc[1:])}
            if s_oos.index[0] >= pd.Timestamp('2015-01-06'):
                O = e50_open_index(Db)
                w = vol_target_weights(realized_vol(Db.IDX, Db.e50), Db.dec, sig)
                sens['open_t1'] = win(simulate_open(Db, w, Db.t0, O))
        oos_base = cal[int(np.searchsorted(cal.values, np.datetime64(s_oos.index[0]), 'left')) - 1]
        ev = evaluate(s_oos, win(bv), win(b0050), rf, oos_base, sig, s50_tr, p_adj=p_adj, alpha=alpha,
                      bvol_ref_ret=win(bref), sigma_0050_preoos=s50_pre, calendar=cal, h=h, sens_bvol=sens)
        ev['sigma_ref'] = sref
        out['variants'][lab] = ev
    beat13 = all(v['beat'] for v in out['variants'].values())
    final_ok = all(v['final'] for v in out['variants'].values())
    floor = None
    if with_v12_floor:
        import importlib.util
        spec = importlib.util.spec_from_file_location('benchlib_v12', str(Path(__file__).resolve().parent / 'benchlib_v12.py'))
        V12 = importlib.util.module_from_spec(spec); spec.loader.exec_module(V12)
        tr = strategy_ret[(strategy_ret.index > pd.Timestamp(train_start)) & (strategy_ret.index <= pd.Timestamp(train_end))]
        sig12 = _sigma_star_simple_v12(tr) if n_train >= MIN_TRAIN_DAYS else float(declared_sigma)
        D12 = V12.Data(base)
        bv12 = win(V12.b_vol(D12, sig12)['ret'].iloc[1:])
        ev12 = V12.evaluate(s_oos, bv12, win(V12.b_0050(D12)['ret'].iloc[1:]), rf, oos_base, sig12,
                            V12.sigma_0050(D12, train_start, train_end),
                            p_adj={k: v for k, v in (p_adj or {}).items() if k in ('BVOL', 'B0050')}, alpha=alpha)
        floor = dict(sigma_star_v12=sig12, branch=ev12['branch'], verdict=ev12['verdict'],
                     beat=('打贏' in ev12['verdict'] and '未打贏' not in ev12['verdict']))
    beat = beat13 and (floor is None or floor['beat'])
    v = '打贏' if beat else '未打贏'
    out.update(beat=beat, final=final_ok, v12_floor=floor, verdict=v if final_ok else f'暫定{v}（GOV-02 校正 p 未併入）')
    return out
