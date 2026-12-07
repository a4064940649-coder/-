#!/usr/bin/env python3
"""MON-58 獨立實作（不 import benchlib／mtlib；只依 BENCHMARK_SPEC v1.3 與 MULTIPLE_TESTING_SPEC v1.1 文字與原始文獻重寫）。
python3 -I -B 執行；只讀資料檔，不寫任何標的檔。
"""
import math
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import norm, skew as _skew, kurtosis as _kurt

TS = Path(__file__).resolve().parents[3]          # research/tw_stock_selection
E50 = TS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
TDF = TS / 'raw/ext_ownership/trading_days.txt'
RATEF = TS / 'raw/ext_macro/cbc/10359_五大銀行存放款利率歷史月資料/A13Rate.csv.gz'


# ------------------------------------------------------------------ 資料
def load():
    e = pd.read_csv(E50)
    e['date'] = pd.to_datetime(e['date'])
    e = e.set_index('date')['adj'].sort_index()
    td = pd.to_datetime(pd.Series(open(TDF).read().split()))
    cut = pd.Timestamp('2015-01-05')
    cal = sorted(set(e.index[e.index < cut]) | set(td[(td >= cut) & (td <= e.index[-1])]))
    cal = pd.DatetimeIndex(cal)
    px = e.reindex(cal).ffill()
    traded = cal.isin(e.index)
    a = pd.read_csv(RATEF)
    a = a[a['銀行'] == '臺灣銀行']
    rate = {}
    for ym, v in zip(a['年月'], a['定存利率-一年期-機動']):
        if pd.notna(v):
            ym = int(ym); rate[(ym // 100 + 1911, ym % 100)] = float(v) / 100.0
    return dict(e=e, cal=cal, px=px.to_numpy(float), traded=np.asarray(traded), rate=rate)


def rf_series(cal, rate):
    keys = sorted(rate)
    out = np.zeros(len(cal))
    for i in range(1, len(cal)):
        p = cal[i - 1]; k = (p.year, p.month)
        # 該月牌告；若無（超過最後月）用 ≤ 該月的最後一個
        if k in rate:
            R = rate[k]
        else:
            prev = [x for x in keys if x <= k]
            R = rate[prev[-1]]
        days = (cal[i] - cal[i - 1]).days
        out[i] = (1 + R) ** (days / 365.0) - 1
    return out


def sigma_hat(e, cal, L=63):
    """≤t 的最後 L 個實際成交日對數報酬 std(ddof1)×√252；非成交日沿用前值。手寫迴圈。"""
    lr = np.diff(np.log(e.to_numpy(float)))
    dates = e.index[1:]
    vals = {}
    for j in range(L - 1, len(lr)):
        w = lr[j - L + 1:j + 1]
        vals[dates[j]] = float(np.sqrt(((w - w.mean()) ** 2).sum() / (L - 1)) * math.sqrt(252))
    s = pd.Series(vals)
    return s.reindex(cal, method='ffill').to_numpy(float)


def decision_positions(cal, t0):
    pos = [t0]
    last_month = (cal[-1].year, cal[-1].month)
    for i in range(t0, len(cal) - 1):
        if (cal[i].year, cal[i].month) != (cal[i + 1].year, cal[i + 1].month):
            if (cal[i].year, cal[i].month) != last_month:
                pos.append(i)
    return sorted(set(pos))


def cost(V, sell, mult=1.0):
    if V <= 0:
        return 0.0
    return mult * (max(20.0, 0.001425 * 0.28 * V) + 0.001 * V + (0.001 * V if sell else 0.0))


def run_account(D, rf, targets, t0, capital=1e7, lag=1):
    """targets {判斷日位置: w}。成交＝d+lag 起第一個 0050 有成交的日子收盤。"""
    px, tr = D['px'], D['traded']; T = len(px)
    execs = {}
    for d, w in targets.items():
        if not np.isfinite(w):
            continue
        e = d + lag
        while e < T and not tr[e]:
            e += 1
        if e < T:
            execs[e] = w
    nav = capital; eq = 0.0           # 0050 市值
    navs = np.empty(T - t0); xs = np.empty(T - t0)
    for i in range(t0, T):
        if i > t0:
            eq_new = eq * px[i] / px[i - 1]
            cash = (nav - eq) * (1 + rf[i])
            eq, nav = eq_new, eq_new + cash
        if i in execs:
            w = execs[i]; cur = eq / nav
            V = abs(w - cur) * nav
            c = cost(V, w < cur)
            nav -= c; eq = w * nav
        navs[i - t0] = nav; xs[i - t0] = eq / nav if nav else 0
    idx = D['cal'][t0:]
    nav_s = pd.Series(navs, index=idx)
    return nav_s.pct_change().iloc[1:], pd.Series(xs, index=idx)


def bvol(D, rf, sig_star, t0, L=63):
    vol = sigma_hat(D['e'], D['cal'], L)
    tg = {}
    for d in decision_positions(D['cal'], t0):
        v = vol[d]
        tg[d] = min(1.0, max(0.0, sig_star / v)) if np.isfinite(v) and v > 0 else np.nan
    return run_account(D, rf, tg, t0)


def b0050(D, rf, t0):
    return run_account(D, rf, {t0: 1.0}, t0)


# ------------------------------------------------------------------ 統計
def nw_q(T):
    return int(math.floor(4 * (T / 100.0) ** (2 / 9)))


def lrv(X, q):
    """Bartlett 長期共變異 Ω（除以 T），X 已去均值 T×k。逐 lag 自寫。"""
    T = X.shape[0]
    O = np.zeros((X.shape[1], X.shape[1]))
    for j in range(0, q + 1):
        G = sum(np.outer(X[t], X[t - j]) for t in range(j, T)) / T if T < 300 else (X[j:].T @ X[:T - j]) / T
        w = 1.0 if j == 0 else 1 - j / (q + 1)
        O += w * (G if j == 0 else G + G.T)
    return O


def nw_t(x, q=None):
    x = np.asarray(x, float); T = len(x); q = nw_q(T) if q is None else q
    m = x.mean(); O = lrv((x - m)[:, None], q)[0, 0]
    se = math.sqrt(O / T)
    return m, se, m / se


def lw_sharpe_diff(a, b, q=None):
    """Ledoit & Wolf (2008) eq.(3)-(5)：v=(μa, μb, γa, γb)，γ＝未中心二階動差；f(v)＝μa/√(γa−μa²) − μb/√(γb−μb²)。"""
    a = np.asarray(a, float); b = np.asarray(b, float); T = len(a); q = nw_q(T) if q is None else q
    mu_a, mu_b = a.mean(), b.mean(); ga, gb = (a ** 2).mean(), (b ** 2).mean()
    va, vb = ga - mu_a ** 2, gb - mu_b ** 2
    delta = mu_a / math.sqrt(va) - mu_b / math.sqrt(vb)
    grad = np.array([ga / va ** 1.5, -gb / vb ** 1.5, -0.5 * mu_a / va ** 1.5, 0.5 * mu_b / vb ** 1.5])
    Y = np.column_stack([a - mu_a, b - mu_b, a ** 2 - ga, b ** 2 - gb])
    Psi = lrv(Y, q)
    se = math.sqrt(grad @ Psi @ grad / T)
    z = delta / se
    return dict(delta=delta, se=se, z=z, p_one=float(norm.sf(z)))


def dsr(sr, T, N, V, g3=0.0, g4=3.0):
    """Bailey & López de Prado (2014) eq. 自寫。"""
    gam = 0.5772156649015329
    sr0 = math.sqrt(V) * ((1 - gam) * norm.ppf(1 - 1.0 / N) + gam * norm.ppf(1 - 1.0 / (N * math.e)))
    z = (sr - sr0) * math.sqrt(T - 1) / math.sqrt(1 - g3 * sr + (g4 - 1) / 4 * sr ** 2)
    return float(norm.cdf(z)), sr0


def pbo(M, S=16):
    """CSCV：自寫（逐組合、以 pandas rank）。M：T×N。"""
    from itertools import combinations
    M = np.asarray(M, float); T, N = M.shape
    n = T // S; M = M[T - n * S:]
    blocks = [M[i * n:(i + 1) * n] for i in range(S)]
    lams = []
    for J in combinations(range(S), S // 2):
        Jc = [i for i in range(S) if i not in J]
        IS = np.vstack([blocks[i] for i in J]); OS = np.vstack([blocks[i] for i in Jc])
        sr_is = IS.mean(0) / IS.std(0, ddof=1); sr_os = OS.mean(0) / OS.std(0, ddof=1)
        k = int(np.argmax(sr_is))
        r = pd.Series(sr_os).rank().iloc[k]
        w = r / (N + 1)
        lams.append(math.log(w / (1 - w)))
    lams = np.array(lams)
    return float((lams <= 0).mean()), lams


def sb_indices(T, B, Lbar, rng):
    """Politis–Romano 平穩拔靴：區塊長度幾何分布，起點均勻，環狀。以「區塊」方式自寫（與逐期法機率等價）。"""
    out = np.empty((B, T), np.int64)
    p = 1.0 / Lbar
    for b in range(B):
        filled = 0
        while filled < T:
            s = rng.integers(0, T); l = rng.geometric(p)
            l = min(l, T - filled)
            out[b, filled:filled + l] = (s + np.arange(l)) % T
            filled += l
    return out


def rc_spa(d, B, Lbar, seed):
    """White RC 與 Hansen SPA（l/c/u），自寫。ω̂ 以拔靴 √T·d̄* 的標準差。"""
    d = np.asarray(d, float); T, K = d.shape
    rng = np.random.default_rng(seed)
    idx = sb_indices(T, B, Lbar, rng)
    dbar = d.mean(0)
    bm = np.stack([d[i].mean(0) for i in idx])          # B×K
    rc_stat = math.sqrt(T) * dbar.max()
    rc_star = (math.sqrt(T) * (bm - dbar)).max(1)
    p_rc = float((rc_star >= rc_stat).mean())
    om = math.sqrt(T) * bm.std(0, ddof=1)
    t = math.sqrt(T) * dbar / om
    Tspa = max(0.0, t.max())
    thr = -math.sqrt(2 * math.log(math.log(T)))
    g = {'l': np.maximum(dbar, 0), 'c': dbar * (t >= thr), 'u': dbar}
    ps = {}
    for k, gk in g.items():
        Z = math.sqrt(T) * (bm - gk) / om
        ps['p_' + k] = float((np.maximum(Z.max(1), 0) >= Tspa).mean()) if Tspa > 0 else 1.0
    return dict(p_rc=p_rc, **ps, stat=Tspa)


def moments(x):
    x = np.asarray(x, float)
    return x.mean() / x.std(ddof=1), float(_skew(x)), float(_kurt(x, fisher=False)), len(x)
