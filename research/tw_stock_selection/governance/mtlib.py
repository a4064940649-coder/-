#!/usr/bin/env python3
"""mtlib：多重測試／過度擬合檢定共用函式庫（GOV-02）。

內容
- psr, expected_max_sr, dsr, dsr_dual_report      Deflated Sharpe Ratio（Bailey & López de Prado 2014）
- effective_n                                        有效獨立試驗數（特徵值法 Nyholt／Li-Ji／參與比；階層群聚）
- pbo_cscv                                           Probability of Backtest Overfitting，CSCV（Bailey, Borwein, López de Prado & Zhu 2017）
- stationary_bootstrap_indices, optimal_block_length 平穩拔靴（Politis & Romano 1994）與區塊長度（Politis & White 2004；Patton, Politis & White 2009 更正）
- reality_check, spa                                 White (2000) Reality Check；Hansen (2005) SPA（l／c／u 三種重心化）

約定
- 報酬一律為「每期」簡單報酬（日或月），Sharpe 也是每期單位；年化只在報告時換算（annualize_sr）。
- RC／SPA 的輸入是「相對表現」d[t,k] = r_k[t] − r_bench[t]（正＝策略較好）。基準序列由呼叫端給（例：BENCH-01 的 B-VOL）。
- 不連網、不讀資料；純 numpy／scipy。所有隨機性由 seed 控制。
用法：import 後呼叫；單元測試見 test/test_mtlib.py（python3 -I -B test/test_mtlib.py）。
"""
from __future__ import annotations
import math
from itertools import combinations
import numpy as np
from scipy import stats

EMC = 0.5772156649015329  # Euler–Mascheroni


# ============================================================ Sharpe 工具
def sharpe(x, axis=0, ddof=1):
    x = np.asarray(x, float)
    return x.mean(axis=axis) / x.std(axis=axis, ddof=ddof)


def annualize_sr(sr_per_period, periods_per_year):
    return sr_per_period * math.sqrt(periods_per_year)


def moments(x):
    """回傳（每期 SR, 偏度 γ3, 峰度 γ4〔非超額，常態＝3〕, T）"""
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    return float(sharpe(x)), float(stats.skew(x)), float(stats.kurtosis(x, fisher=False)), int(len(x))


# ============================================================ PSR／DSR
def psr(sr, T, skew=0.0, kurt=3.0, sr0=0.0):
    """Probabilistic Sharpe Ratio：P(真實 SR > sr0)。sr、sr0 為每期單位；kurt 非超額。"""
    den = 1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr * sr
    if den <= 0:
        raise ValueError('PSR 分母 ≤ 0（偏度／峰度與 SR 組合不合理）')
    return float(stats.norm.cdf((sr - sr0) * math.sqrt(T - 1.0) / math.sqrt(den)))


def expected_max_sr(n_trials, var_sr):
    """N 個獨立、真實 SR＝0 的試驗中，估計 SR 最大值的期望近似（False Strategy Theorem）。var_sr 為試驗間 SR 變異數（每期單位）。"""
    n = float(n_trials)
    if n < 1:
        raise ValueError('n_trials 必須 ≥ 1')
    if n == 1:
        return 0.0
    z1 = stats.norm.ppf(1.0 - 1.0 / n)
    z2 = stats.norm.ppf(1.0 - 1.0 / (n * math.e))
    return float(math.sqrt(var_sr) * ((1.0 - EMC) * z1 + EMC * z2))


def dsr(sr, T, n_trials, var_sr, skew=0.0, kurt=3.0):
    """Deflated Sharpe Ratio＝PSR(sr0＝E[max SR | N, V])。回傳 dict（dsr、sr0、z）。"""
    sr0 = expected_max_sr(n_trials, var_sr)
    den = 1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr * sr
    z = (sr - sr0) * math.sqrt(T - 1.0) / math.sqrt(den)
    return dict(dsr=float(stats.norm.cdf(z)), sr0=sr0, z=float(z), sr=float(sr), T=int(T), n_trials=float(n_trials),
                var_sr=float(var_sr), skew=float(skew), kurt=float(kurt))


def dsr_dual_report(sr, T, n_full, var_sr, skew=0.0, kurt=3.0, n_eff=None, periods_per_year=None, threshold=0.95):
    """並列報告兩種口徑。主判定＝全帳 N（n_full）；有效獨立試驗數 n_eff 只作補充，不得取代主判定。"""
    main = dsr(sr, T, n_full, var_sr, skew, kurt)
    out = dict(primary=dict(caliber='全帳 N（主判定）', **main, passed=main['dsr'] >= threshold))
    if n_eff is not None:
        sup = dsr(sr, T, n_eff, var_sr, skew, kurt)
        out['supplementary'] = dict(caliber='有效獨立試驗數（補充，不得取代主判定）', **sup, passed_info_only=sup['dsr'] >= threshold)
    if periods_per_year:
        out['sr_annual'] = annualize_sr(sr, periods_per_year)
        out['sr0_annual_primary'] = annualize_sr(main['sr0'], periods_per_year)
    out['verdict_rule'] = f'判定只看 primary.dsr ≥ {threshold}；supplementary 只說明相依性對門檻的影響'
    return out


def var_sr_from_trials(returns_matrix, min_obs=24):
    """以已保存的試驗報酬（T×K，可含 NaN）估試驗間 SR 變異數（每期單位）。回傳（變異數, 使用的試驗數）。"""
    R = np.asarray(returns_matrix, float)
    srs = []
    for k in range(R.shape[1]):
        x = R[:, k]; x = x[np.isfinite(x)]
        if len(x) >= min_obs and x.std(ddof=1) > 0:
            srs.append(x.mean() / x.std(ddof=1))
    srs = np.array(srs)
    return (float(srs.var(ddof=1)) if len(srs) > 1 else float('nan')), int(len(srs))


# ============================================================ 有效獨立試驗數
def _nearest_psd_corr(C):
    C = np.asarray(C, float)
    C = (C + C.T) / 2
    w, V = np.linalg.eigh(C)
    w = np.clip(w, 1e-10, None)
    C2 = (V * w) @ V.T
    d = np.sqrt(np.diag(C2))
    C2 = C2 / d[:, None] / d[None, :]
    np.fill_diagonal(C2, 1.0)
    return C2


def corr_pairwise(R, min_periods=24):
    """T×K 報酬（可含 NaN）→ 成對相關矩陣（重疊期不足者以 0 代替，並修成半正定）。"""
    R = np.asarray(R, float)
    K = R.shape[1]
    M = np.isfinite(R)
    if M.all():
        C = np.corrcoef(R, rowvar=False)
    else:
        C = np.eye(K)
        for i in range(K):
            for j in range(i + 1, K):
                m = M[:, i] & M[:, j]
                if m.sum() >= min_periods:
                    a, b = R[m, i], R[m, j]
                    if a.std() > 0 and b.std() > 0:
                        C[i, j] = C[j, i] = np.corrcoef(a, b)[0, 1]
    C = np.nan_to_num(C, nan=0.0)
    np.fill_diagonal(C, 1.0)
    return _nearest_psd_corr(C)


def effective_n(R=None, corr=None, cluster_threshold=0.7, min_periods=24):
    """有效獨立試驗數的幾種估計（都只能當補充）。
    nyholt＝1＋(M−1)(1−Var(λ)/M)；li_ji＝Σ[I(λ≥1)＋(λ−⌊λ⌋)]；participation＝(Σλ)²/Σλ²；
    clusters＝平均連結階層群聚、距離 1−ρ、在相關 ≥ cluster_threshold 處切開後的群數。"""
    from scipy.cluster.hierarchy import linkage, fcluster
    from scipy.spatial.distance import squareform
    if corr is None:
        corr = corr_pairwise(R, min_periods)
    C = np.asarray(corr, float)
    M = C.shape[0]
    lam = np.clip(np.linalg.eigvalsh(C), 0, None)
    nyholt = 1.0 + (M - 1.0) * (1.0 - np.var(lam, ddof=1) / M) if M > 1 else 1.0
    li_ji = float(np.sum((lam >= 1).astype(float) + (lam - np.floor(lam))))
    pr = float(lam.sum() ** 2 / np.sum(lam ** 2))
    if M > 1:
        D = np.clip(1.0 - C, 0, 2); np.fill_diagonal(D, 0)
        Z = linkage(squareform(D, checks=False), method='average')
        ncl = int(len(np.unique(fcluster(Z, t=1.0 - cluster_threshold, criterion='distance'))))
    else:
        ncl = 1
    return dict(M=int(M), nyholt=float(max(1.0, nyholt)), li_ji=float(min(max(1.0, li_ji), M)), participation=pr,
                clusters=ncl, cluster_threshold=cluster_threshold, top_eig_share=float(lam.max() / lam.sum()))


# ============================================================ PBO（CSCV）
def pbo_cscv(R, S=16, metric='sharpe', max_combos=None, seed=0):
    """R：T×N 每期報酬矩陣（同一期間、無 NaN；N 個候選＝「被挑選的那一整組」）。
    把 T 列依時間切成 S 塊（S 偶數），所有 C(S, S/2) 種 IS／OOS 組合：IS 最佳者在 OOS 的相對名次 ω，logit λ＝ln(ω/(1−ω))。
    PBO＝P(λ ≤ 0)。另回傳 OOS 表現對 IS 表現的退化斜率與 OOS 為負的機率。"""
    R = np.asarray(R, float)
    T, N = R.shape
    if S % 2 or S < 2:
        raise ValueError('S 必須為偶數')
    if not np.isfinite(R).all():
        raise ValueError('R 不可含 NaN（先對齊期間）')
    T2 = (T // S) * S
    R = R[T - T2:]                       # 丟掉最前面的餘數列，各塊等長
    blk = R.reshape(S, T2 // S, N)
    n_b = T2 // S
    s1 = blk.sum(1); s2 = (blk ** 2).sum(1)          # S×N
    combos = list(combinations(range(S), S // 2))
    if max_combos and len(combos) > max_combos:
        rng = np.random.default_rng(seed)
        combos = [combos[i] for i in sorted(rng.choice(len(combos), max_combos, replace=False))]
    full = set(range(S))

    def perf(idx):
        idx = list(idx); n = n_b * len(idx)
        m = s1[idx].sum(0) / n
        if metric == 'mean':
            return m
        v = (s2[idx].sum(0) - n * m * m) / (n - 1)
        return m / np.sqrt(np.maximum(v, 1e-300))

    lam, is_best, oos_best = [], [], []
    for c in combos:
        pi, po = perf(c), perf(sorted(full - set(c)))
        n_star = int(np.argmax(pi))
        rank = stats.rankdata(po)[n_star]            # 1..N（N＝最好）
        w = rank / (N + 1.0)
        lam.append(math.log(w / (1.0 - w)))
        is_best.append(pi[n_star]); oos_best.append(po[n_star])
    lam = np.array(lam); is_best = np.array(is_best); oos_best = np.array(oos_best)
    slope = float(np.polyfit(is_best, oos_best, 1)[0]) if len(lam) > 2 else float('nan')
    return dict(pbo=float(np.mean(lam <= 0)), n_combos=len(lam), S=S, T_used=int(T2), N=int(N), metric=metric,
                logit_median=float(np.median(lam)), degradation_slope=slope, prob_oos_loss=float(np.mean(oos_best < 0)),
                logits=lam)


# ============================================================ 平穩拔靴與區塊長度
def stationary_bootstrap_indices(T, B, mean_block, seed=None):
    """Politis–Romano 平穩拔靴：回傳 B×T 的索引（環狀）。每期以機率 p＝1/mean_block 開新區塊。"""
    rng = np.random.default_rng(seed)
    p = 1.0 / float(mean_block)
    idx = np.empty((B, T), dtype=np.int64)
    idx[:, 0] = rng.integers(0, T, B)
    new = rng.random((B, T)) < p
    starts = rng.integers(0, T, (B, T))
    for t in range(1, T):
        idx[:, t] = np.where(new[:, t], starts[:, t], (idx[:, t - 1] + 1) % T)
    return idx


def optimal_block_length(x):
    """Politis & White (2004)／Patton, Politis & White (2009) 的平穩拔靴最適平均區塊長度。x 為一維序列。"""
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


def _boot_means(d, idx_chunks):
    for idx in idx_chunks:
        yield d[idx].mean(axis=1)          # b×K


def _chunks(T, B, L, seed, chunk):
    done = 0; s = 0
    while done < B:
        b = min(chunk, B - done)
        yield stationary_bootstrap_indices(T, b, L, None if seed is None else seed + s)
        done += b; s += 1


# ============================================================ White RC 與 Hansen SPA
def reality_check(d, B=1000, mean_block=None, seed=0, chunk=200):
    """White (2000) Reality Check。d：T×K 相對表現（策略−基準），H0：max_k E[d_k] ≤ 0。
    統計量 V＝max_k √T·d̄_k；拔靴 V*＝max_k √T·(d̄*_k − d̄_k)。p＝P(V* ≥ V)。"""
    d = np.asarray(d, float)
    if d.ndim == 1: d = d[:, None]
    T, K = d.shape
    if not np.isfinite(d).all():
        raise ValueError('d 不可含 NaN（缺值須先處理，不能當不存在）')
    L = mean_block or float(np.median([optimal_block_length(d[:, k]) for k in range(min(K, 50))]))
    dbar = d.mean(0)
    V = math.sqrt(T) * dbar.max()
    Vs = np.concatenate([(math.sqrt(T) * (m - dbar)).max(1) for m in _boot_means(d, _chunks(T, B, L, seed, chunk))])
    return dict(p=float(np.mean(Vs >= V)), stat=float(V), B=int(B), mean_block=float(L), T=int(T), K=int(K),
                best=int(np.argmax(dbar)))


def spa(d, B=1000, mean_block=None, seed=0, chunk=200):
    """Hansen (2005) SPA。d：T×K 相對表現（策略−基準）。以拔靴估各 k 的標準差 ω̂_k 標準化。
    回傳 p_l（下界、最寬鬆）、p_c（一致，主報告）、p_u（上界＝標準化 RC，最保守）。"""
    d = np.asarray(d, float)
    if d.ndim == 1: d = d[:, None]
    T, K = d.shape
    if not np.isfinite(d).all():
        raise ValueError('d 不可含 NaN（缺值須先處理，不能當不存在）')
    L = mean_block or float(np.median([optimal_block_length(d[:, k]) for k in range(min(K, 50))]))
    dbar = d.mean(0)
    BM = np.concatenate(list(_boot_means(d, _chunks(T, B, L, seed, chunk))))      # B×K
    omega = np.sqrt(T) * BM.std(0, ddof=1)
    omega = np.where(omega > 0, omega, np.inf)
    tstat = math.sqrt(T) * dbar / omega
    T_spa = max(0.0, float(tstat.max()))
    thr = -math.sqrt(2.0 * math.log(math.log(T)))
    mu = dict(l=np.maximum(dbar, 0.0), c=np.where(tstat >= thr, dbar, 0.0), u=dbar)
    p = {}
    for k_, m in mu.items():
        Z = math.sqrt(T) * (BM - m) / omega
        Ts = np.maximum(Z.max(1), 0.0)
        p['p_' + k_] = float(np.mean(Ts >= T_spa)) if T_spa > 0 else 1.0
    return dict(**p, stat=T_spa, B=int(B), mean_block=float(L), T=int(T), K=int(K), best=int(np.argmax(tstat)),
                note='p_c 為主報告；p_l、p_u 為上下界')


__all__ = ['sharpe', 'annualize_sr', 'moments', 'psr', 'expected_max_sr', 'dsr', 'dsr_dual_report', 'var_sr_from_trials',
           'corr_pairwise', 'effective_n', 'pbo_cscv', 'stationary_bootstrap_indices', 'optimal_block_length',
           'reality_check', 'spa']
