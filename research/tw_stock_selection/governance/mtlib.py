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
- 不連網；純 numpy／scipy。所有隨機性由 seed 控制。唯一例外是 p_adj_pipeline（GOV-05，MON-58R H4）：它自行讀 trial_registry 帳尾
  （經 gov03_registry.tail 驗證）與 o5 族群檔 agents/o_main_spa_breaks/data/family_members.csv，不接受呼叫端填 N、N_upper、trial_ids。
用法：import 後呼叫；單元測試見 test/test_mtlib.py（python3 -I -B test/test_mtlib.py）。
"""
from __future__ import annotations
import hashlib, importlib.util, json, math
from pathlib import Path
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


def dsr_dual_report(sr, T, n_full, var_sr, skew=0.0, kurt=3.0, n_eff=None, periods_per_year=None, threshold=0.95,
                    n_upper=None, n_hist=None):
    """並列報告。主判定＝全帳 N（n_full）；v1.1／v1.2：另給 n_upper 時 upper 也是判定欄，passed＝兩者都過（D-012）；
    n_hist（4,766）只報告；有效獨立試驗數 n_eff 只作補充，不得取代主判定。"""
    main = dsr(sr, T, n_full, var_sr, skew, kurt)
    out = dict(primary=dict(caliber='全帳 N（主判定）', **main, passed=main['dsr'] >= threshold))
    if n_upper is not None:
        if n_upper < n_full:
            raise ValueError('n_upper 不得小於 n_full')
        up = dsr(sr, T, n_upper, var_sr, skew, kurt)
        out['upper'] = dict(caliber='N_upper（判定，D-012）', **up, passed=up['dsr'] >= threshold)
    if n_hist is not None:
        h = dsr(sr, T, n_hist, var_sr, skew, kurt)
        out['hist'] = dict(caliber='歷史帳值（只報告）', **h)
    out['passed'] = bool(out['primary']['passed'] and (n_upper is None or out['upper']['passed']))
    if n_eff is not None:
        sup = dsr(sr, T, n_eff, var_sr, skew, kurt)
        out['supplementary'] = dict(caliber='有效獨立試驗數（補充，不得取代主判定）', **sup, passed_info_only=sup['dsr'] >= threshold)
    if periods_per_year:
        out['sr_annual'] = annualize_sr(sr, periods_per_year)
        out['sr0_annual_primary'] = annualize_sr(main['sr0'], periods_per_year)
    out['verdict_rule'] = (f'判定只看 primary.dsr ≥ {threshold}' + ('（且 upper.dsr ≥ 同門檻）' if n_upper is not None else '')
                          + '；supplementary 只說明相依性對門檻的影響')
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
    first = rng.integers(0, T, B)
    new = rng.random((B, T)) < p
    starts = rng.integers(0, T, (B, T))
    # 向量化（GOV-03）：與逐期迴圈 idx[t]＝new ? start : idx[t−1]＋1 (mod T) 完全相同（同一組亂數）
    new[:, 0] = True; starts[:, 0] = first
    tt = np.arange(T)
    last = np.maximum.accumulate(np.where(new, tt[None, :], 0), axis=1)
    return (np.take_along_axis(starts, last, axis=1) + (tt[None, :] - last)) % T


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
    """拔靴平均：以次數矩陣（b×T）乘 d（T×K）計算，避免 b×T×K 的大陣列（GOV-03；與 d[idx].mean(1) 數學上相同）。"""
    T = d.shape[0]
    for idx in idx_chunks:
        b = idx.shape[0]
        cnt = np.bincount((idx + (np.arange(b) * T)[:, None]).ravel(), minlength=b * T).reshape(b, T)
        yield (cnt @ d) / idx.shape[1]       # b×K


def block_length(d, cand_col=None):
    """SPA／RC 平均區塊長度（MT_SPEC v1.2 4.3；MON-58 G7）：全部欄 Politis–White 長度的中位數；給 cand_col 時再與候選欄自身長度取較大。
    與欄序無關（v1.1 以前只取前 50 欄，欄序可移動 L 與 p）。"""
    d = np.asarray(d, float)
    if d.ndim == 1: d = d[:, None]
    L = float(np.median([optimal_block_length(d[:, k]) for k in range(d.shape[1])]))
    if cand_col is not None:
        L = max(L, optimal_block_length(d[:, cand_col]))
    return L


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
    L = mean_block or block_length(d)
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
    L = mean_block or block_length(d)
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



# ============================================================ v1.2 判定管線（GOV-03；MON-58 G6、G7、G8；MT_SPEC v1.2 4.6、5.6）
BENCHES = ('BVOL', 'B0050', 'BVOL_REF')
B_MIN_JUDGE = 10000
N_HIST = 4766
_HERE = Path(__file__).resolve().parent
REGISTRY_FILE = _HERE / 'trial_registry.csv'
MEMBERS_FILE = _HERE.parent / 'agents' / 'o_main_spa_breaks' / 'data' / 'family_members.csv'


class PipelineInputError(ValueError):
    """p_adj_pipeline 輸入未綁定或被竄改（MON-58R H4）：直接拒絕，不輸出任何 p。"""


def excess_sha256(x):
    """候選超額序列指紋（GOV-05；MT_SPEC v1.3 10.2）：float64 值依序的位元組 sha256（不含日期）。
    judge JSON 須在 sha256 欄以鍵「<variant>:d:<X>」「<variant>:dtilde:<X>」（月頻加 _M：「<variant>:d_M:<X>」）記錄同一指紋。"""
    return hashlib.sha256(np.ascontiguousarray(np.asarray(x, dtype=np.float64)).tobytes()).hexdigest()


def judge_sha256(judge):
    """judge JSON 指紋：原始字串／位元組直接取 sha256；dict 以正規化 JSON（sort_keys、ensure_ascii=False、緊湊分隔；numpy 純量取值、陣列取 excess_sha256、其餘物件取 str）取 sha256。"""
    if isinstance(judge, bytes):
        return hashlib.sha256(judge).hexdigest()
    if isinstance(judge, str):
        return hashlib.sha256(judge.encode('utf8')).hexdigest()
    return _canon_sha(judge)


def _canon_sha(obj):
    def enc(o):
        if isinstance(o, np.ndarray):
            return excess_sha256(o)
        if isinstance(o, (np.floating, np.integer)):
            return o.item()
        return str(o)
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':'), default=enc).encode('utf8')).hexdigest()


def series_sha256(x):
    """與 benchlib.series_sha256 同法：日期 int64 ns ＋ float64 值的位元組 sha256（judge sha256 欄的序列指紋）。"""
    import pandas as pd
    x = pd.Series(x)
    return hashlib.sha256(np.asarray(pd.DatetimeIndex(x.index).asi8, np.int64).tobytes()
                          + np.asarray(x.to_numpy(float), np.float64).tobytes()).hexdigest()


def judge_core_sha256(judge):
    """依 benchlib v1.5 judge_core 重算 judge_core_sha256（D-026）：規格版本、策略首日與 sha、窗、宣告 σ*、sha256 欄全部、延伸清單 sha、
    各 variant 的 σ*、σ 來源、p_raw、n_days；正規 JSON（sort_keys、無空白）的 sha256。judge 輸出的任何上述欄位被改，重算值即不符。"""
    if isinstance(judge, (str, bytes)):
        judge = json.loads(judge)
    core = dict(spec_version=judge['spec_version'], strategy_start=judge['strategy_start'], strategy_sha256=judge['strategy_sha256'],
                windows={k: list(v) for k, v in judge['windows'].items()}, declared_sigma=judge['declared_sigma'],
                sha256=dict(judge['sha256']), data_ext_manifest_sha256=(judge.get('data_ext') or {}).get('manifest_sha256'),
                variants={k: dict(sigma_star=float(v['sigma_star']), sigma_source=v['sigma_source'],
                                  p_raw={x: float(y) for x, y in v['p_raw'].items()},
                                  n_days={x: int(v['detail'][x]['n_days']) for x in BENCHES}) for k, v in judge['variants'].items()})
    txt = json.dumps(core, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(txt.encode('utf-8')).hexdigest()


def candidate_from_components(judge, comp):
    """D-026：由 judge 已記錄指紋的序列重建候選 d、d̃（MT_SPEC 1.1、1.6），任何序列與 judge sha256 欄不符即拒絕。
    comp＝{'strategy_ret': 全期策略日報酬 Series（＝PREREG 凍結序列）, 'rf': judge 所用 rf 全期 Series,
           'bench': {v: {'BVOL': 評估窗 B-VOL 日報酬, 'B0050': 評估窗 B-0050, 'BVOL_REF': 評估窗 B-VOL_REF}}}。
    d＝r_s − r_b；d̃＝(r_s − rf) − h·(r_b − rf)，h 讀 judge（detail[X].h，無則 variants[v].h[X]）；ex_post 無 h 時只給 d。"""
    import pandas as pd
    sh = judge.get('sha256') or {}
    s, rf = pd.Series(comp['strategy_ret'], dtype=float), pd.Series(comp['rf'], dtype=float)
    if series_sha256(s) != sh.get('strategy_ret') or s.index[0] != pd.Timestamp(judge.get('strategy_start')):
        raise PipelineInputError('strategy_ret 與 judge 記錄的序列（sha256、首日）不符')
    if series_sha256(rf) != sh.get('rf'):
        raise PipelineInputError('rf 與 judge 記錄的 sha256 不符')
    a, b = (pd.Timestamp(x) for x in judge['windows']['oos'])
    so = s[(s.index >= a) & (s.index <= b)]
    out = {}
    for v, jv in judge['variants'].items():
        bv = (comp.get('bench') or {}).get(v) or {}
        for X, key in (('BVOL', f'{v}:bvol'), ('B0050', 'b0050'), ('BVOL_REF', f'{v}:bvol_ref')):
            if X not in bv:
                continue
            bx = pd.Series(bv[X], dtype=float)
            if series_sha256(bx) != sh.get(key):
                raise PipelineInputError(f'{v}/{X} 基準序列與 judge sha256[{key}] 不符')
            if not bx.index.equals(so.index):
                raise PipelineInputError(f'{v}/{X} 基準序列日期與評估窗策略序列不同')
            rfo = rf.reindex(so.index)
            if rfo.isna().any():
                raise PipelineInputError('rf 在評估窗有缺值')
            det = (jv.get('detail') or {}).get(X) or {}
            h = det.get('h')
            if h is None and isinstance(jv.get('h'), dict):
                h = jv['h'].get(X)
            e = {'d': (so - bx).to_numpy(float)}
            if h is not None:
                e['dtilde'] = ((so - rfo) - float(h) * (bx - rfo)).to_numpy(float)
            out.setdefault(v, {})[X] = {'D': e}
    return out


def save_pipeline_output(out, path):
    """把 p_adj_pipeline 輸出存成 JSON（供 BENCH v1.5 judge 的 p_adj_source 引用，D-026）；回傳 {'path', 'sha256'}。"""
    def conv(o):
        if isinstance(o, (np.floating, np.integer)):
            return o.item()
        if isinstance(o, np.bool_):
            return bool(o)
        if isinstance(o, np.ndarray):
            return o.tolist()
        return str(o)
    txt = json.dumps(out, ensure_ascii=False, indent=1, sort_keys=True, default=conv)
    Path(path).write_text(txt, encoding='utf-8')
    return {'path': str(path), 'sha256': hashlib.sha256(txt.encode('utf-8')).hexdigest()}


def _registry_tail():
    sp = importlib.util.spec_from_file_location('gov03_registry_for_mtlib', str(_HERE / 'gov03_registry.py'))
    m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
    try:
        return m.tail()
    except m.RegistryError as e:
        raise PipelineInputError(f'帳本驗證失敗，拒絕：{e}')


SUPP_FILE = _HERE / 'supplementary_members.csv'
FREEZE_FILE = _HERE / 'FREEZE.sha256'
O5_MEMBERS_SHA256 = 'abe0d2b671f5fabb1d830914c2ebf4291ce1efcb327f17fb62f581ad26e77435'   # o5 族群檔凍結值（6,872 條；不得增刪改）
SUPP_COLS = ['trial_id', '家族', 'in_N', '題目代號', '狀態', '序列路徑', '序列sha256', '備註']


def _members():
    """可進族群的 trial_id（D-024 H4；D-027 B1）＝o5 族群檔（sha 須等於凍結值，不得移除或改動）∪ 補充成員檔 supplementary_members.csv。
    補充檔規則：須列在 FREEZE.sha256 且雜湊相符；欄位＝SUPP_COLS；trial_id 不得與 o5 重複、檔內不得重複；in_N∈{True, False}；
    狀態＝'在帳'（題目代號須存在於帳本，序列檔須存在且 sha256 相符）或 '預留'（PREREG 預留 id；含預留 id 的族群只能「暫定」）。
    違反即 PipelineInputError。回傳 (members {id: in_N}, info)。"""
    import csv as _csv
    if not MEMBERS_FILE.exists():
        raise PipelineInputError(f'族群檔不存在：{MEMBERS_FILE}')
    b = MEMBERS_FILE.read_bytes(); o5sha = hashlib.sha256(b).hexdigest()
    if o5sha != O5_MEMBERS_SHA256:
        raise PipelineInputError(f'o5 族群檔 sha256 {o5sha[:12]}… ≠ 凍結值（o5 成員不得移除或改動，D-027）')
    members = {r['member_id']: (r['F_long'] == 'True') for r in _csv.DictReader(b.decode('utf8').splitlines())}
    info = dict(o5=dict(path=str(MEMBERS_FILE.relative_to(_HERE.parent)), sha256=o5sha, n=len(members)), supplementary=None, reserved=set())
    sp = Path(SUPP_FILE)
    if not sp.exists():
        return members, info
    sb = sp.read_bytes(); ssha = hashlib.sha256(sb).hexdigest()
    fz = Path(FREEZE_FILE)
    frozen = {}
    if fz.exists():
        for ln in fz.read_text(encoding='utf8').splitlines():
            if ln and not ln.startswith('#') and '  ' in ln:
                h, f = ln.split('  ', 1); frozen[f.strip()] = h
    key = sp.name if sp.parent == Path(FREEZE_FILE).parent else str(sp)
    if key not in frozen:
        raise PipelineInputError(f'補充成員檔 {sp.name} 未列在 FREEZE.sha256（D-027：未凍結的補充檔一律拒絕）')
    if frozen[key] != ssha:
        raise PipelineInputError(f'補充成員檔 {sp.name} 的 sha256 與 FREEZE 不符（凍結後被改）')
    rows = list(_csv.DictReader(sb.decode('utf8').splitlines()))
    if rows and list(rows[0].keys()) != SUPP_COLS:
        raise PipelineInputError(f'補充成員檔欄位須為 {SUPP_COLS}')
    codes = None
    seen = set()
    for r in rows:
        tid = r['trial_id']
        if not tid or tid in members or tid in seen:
            raise PipelineInputError(f'補充成員 {tid!r} 空白、與 o5 成員重複或檔內重複（只能增加成員，不得覆寫 o5）')
        seen.add(tid)
        if r['in_N'] not in ('True', 'False'):
            raise PipelineInputError(f'補充成員 {tid} 的 in_N 須為 True／False')
        if r['狀態'] == '預留':
            info['reserved'].add(tid)
        elif r['狀態'] == '在帳':
            if codes is None:
                codes = {x['題目代號'] for x in _csv.DictReader(REGISTRY_FILE.read_text(encoding='utf8').splitlines())}
            if r['題目代號'] not in codes:
                raise PipelineInputError(f'補充成員 {tid} 的題目代號 {r["題目代號"]!r} 不在帳本')
            fp = _HERE.parent / r['序列路徑']
            if not r['序列路徑'] or not fp.is_file() or hashlib.sha256(fp.read_bytes()).hexdigest() != r['序列sha256']:
                raise PipelineInputError(f'補充成員 {tid} 的序列檔不存在或 sha256 不符')
        else:
            raise PipelineInputError(f'補充成員 {tid} 的狀態須為「在帳」或「預留」')
        members[tid] = r['in_N'] == 'True'
    info['supplementary'] = dict(path=str(sp.relative_to(_HERE.parent)) if sp.is_relative_to(_HERE.parent) else str(sp), sha256=ssha,
                                 n=len(rows), n_reserved=len(info['reserved']))
    return members, info


def n_missing(N, N_upper, n_family_in_N, n_family_total):
    """缺序列試驗數（MT_SPEC v1.2 4.6(b)；MON-58 G8）：執行時以「實際進 SPA 族群的試驗數」計算，兩口徑取較大（較嚴）。
    n_family_in_N：族群中屬正式 N 的試驗數；n_family_total：族群全部試驗數（含只在 N_upper 的 4,553 條等）。"""
    if N_upper < N:
        raise ValueError('N_upper 不得小於 N')
    if not (0 <= n_family_in_N <= n_family_total):
        raise ValueError('n_family_in_N 須介於 0 與 n_family_total')
    a, b = N - n_family_in_N, N_upper - n_family_total
    return dict(n_missing=int(max(a, b, 0)), caliber_N=int(a), caliber_N_upper=int(b),
                chosen='N_upper' if b >= a else 'N')


def _finite_arr(x):
    a = np.asarray(x, float)
    return a if a.size and np.isfinite(a).all() else None


def p_adj_pipeline(judge, candidate, families, prereg):
    """一站式校正 p（MT_SPEC v1.2 5.6）。缺任何輸入一律「暫定」：p_adj_final＝None，只給 p_adj_provisional 與缺漏原因。

    judge     ：benchlib.judge() 的輸出 dict（或其 JSON）。用 variants[v].p_raw[X]（LW 原始單尾 p）與 variants[v].detail[X]['h'、'n_days']。
    candidate ：{v: {X: {'D': {'d': 日超額, 'dtilde': 日 d̃}, 'M': {'d': …, 'dtilde': …}}}}，v＝judge 的每個 σ* 版本，X∈BVOL／B0050／BVOL_REF。
                或 {'components': {'strategy_ret', 'rf', 'bench': {v: {X: 評估窗基準}}}}（D-026；由 candidate_from_components 依 judge 綁定重建）。
                'M'（月頻）只在有月頻族群時必需。日序列長度須等於 judge 的 n_days。
    families  ：[{'name', 'freq':'D'|'M', 'window', 'trial_ids': [...], 'in_N': [bool…],
                  'versions': {'BVOL': {'d': T×K, 'dtilde': T×K}, 'B0050': {...}, 'BVOL_REF': {...}}}, …]
                競爭者矩陣須已對齊候選（同列數、無缺值）；4.4c 分窗以多個 window 條目表示。三個近似版本缺一即暫定。
    prereg    ：{選填 'judge_core_sha256'／'judge_sha256'／'variants'（PREREG／MON 記錄值，有則須相符）,
                 'V'（日頻每期 SR 變異數，2.3 取最大口徑）, 'B'（int，≥10,000）, 'seed', 'alpha'（預設 0.05）}。
                N、N_upper 一律由本函式讀 trial_registry 帳尾（gov03_registry.tail，含錨點與 git 驗證）；prereg 若帶 N／N_upper 且與帳尾不同即拒絕。

    輸入綁定（GOV-05，MON-58R H4；違反即 PipelineInputError，不輸出任何 p）：
      - 錨點＝judge 輸出的 judge_core_sha256（BENCH v1.5，D-026）：管線以 judge_core_sha256() 重算，須與 judge 所記相同
        （variants、p_raw、n_days、σ*、序列 sha 任何一項被改即不符）；輸出 JSON 原樣抄錄此值，供 judge 的 p_adj_source 核對。
        prereg 若記 judge_core_sha256／judge_sha256／variants，也須相符；judge 無 judge_core_sha256 只能「暫定」。
      - variants 須與 judge 自身 sha256 欄記錄的版本（'<v>:bvol' 鍵）相同；每個版本須有三個基準的 p_raw 鍵。
      - 候選：建議以 candidate＝{'components': …} 輸入，由 judge 已記指紋的 strategy_ret、rf、基準序列重建 d、d̃（candidate_from_components）；
        直接給陣列時，各序列 excess_sha256 須等於 judge sha256 欄「<v>:d:<X>」等鍵，judge 未記錄者只能「暫定」。
      - trial_ids 須全部屬於 o5 族群檔（family_members.csv，sha 須等於凍結值）或 FREEZE 所列補充成員檔（D-027），in_N 須相符；同族群不得重複；
        補充檔「預留」id 只能暫定。
      - 輸出 inputs_sha256 記錄 judge、prereg、候選、族群、帳本（sha、行數、鏈頭）、族群檔與 mtlib.py 的指紋。

    p_adj[X]＝max over σ* 版本 v 之 max( p_SPA[X]（d／d̃ × 0.5L／L／2L × 全部族群與分窗 × 競爭者三版近似；T<1,000 用 max(p_c, p_u)）,
                                         p_bonf[X]＝min(1, N_missing×p_raw[X]＋p_SPA[X]),
                                         1 − min(DSR_N, DSR_N_upper)（d 與 d̃ 取較小 DSR） )。"""
    reasons = []
    prereg = dict(prereg or {})
    # ---------------- 輸入綁定（MON-58R H4；D-026：以 judge_core_sha256 為錨點）
    jsha = judge_sha256(judge)
    if isinstance(judge, (str, bytes)):
        judge = json.loads(judge)
    judge = judge or {}
    if prereg.get('judge_sha256') is not None and prereg['judge_sha256'] != jsha:
        raise PipelineInputError(f'judge JSON sha256 {jsha[:12]}… 與 prereg 記錄不符（judge 輸出被改）')
    variants = judge.get('variants') or {}
    jsh = judge.get('sha256') or {}
    core_decl = judge.get('judge_core_sha256')
    core_calc = None
    if variants:
        for v, jv in variants.items():
            miss = [X for X in BENCHES if X not in (jv.get('p_raw') or {})]
            if miss:
                raise PipelineInputError(f'judge 版本 {v} 缺 p_raw 鍵 {miss}')
        if prereg.get('variants') is not None and set(prereg['variants']) != set(variants):
            raise PipelineInputError(f'judge variants {sorted(variants)} ≠ PREREG {sorted(prereg["variants"])}')
        labs = {k.rsplit(':', 1)[0] for k in jsh if k.endswith(':bvol')}
        if labs != set(variants):
            raise PipelineInputError(f'judge variants {sorted(variants)} 與其 sha256 欄記錄的版本 {sorted(labs)} 不一致（疑似刪改）')
        if core_decl is None:
            reasons.append('judge 輸出無 judge_core_sha256（非 BENCH v1.5 judge 原始輸出，D-026）')
        else:
            try:
                core_calc = judge_core_sha256(judge)
            except (KeyError, TypeError, ValueError) as e:
                raise PipelineInputError(f'judge 輸出缺 judge_core 欄位（{type(e).__name__}: {e}）')
            if core_calc != core_decl:
                raise PipelineInputError('judge 輸出內容與其 judge_core_sha256 不符（variants／p_raw／n_days／序列 sha 被改）')
    if prereg.get('judge_core_sha256') is not None and prereg['judge_core_sha256'] != core_decl:
        raise PipelineInputError('judge_core_sha256 與 prereg（MON 記錄）不符')
    tl = _registry_tail()
    for k, key in (('N', 'N'), ('N_upper', 'N_upper')):
        if prereg.get(k) is not None and prereg[k] != tl[key]:
            raise PipelineInputError(f'prereg {k}＝{prereg[k]} 與帳尾 {tl[key]:,} 不符；N、N_upper 一律讀帳本（D-024 K3）')
    members, members_info = _members()
    for f in families or []:
        ids, inN = f.get('trial_ids'), f.get('in_N')
        if ids is None or inN is None:
            continue
        if len(set(ids)) != len(ids):
            raise PipelineInputError(f'族群 {f.get("name")} trial_ids 重複')
        unk = [i for i in ids if i not in members]
        if unk:
            raise PipelineInputError(f'族群 {f.get("name")} 有 {len(unk)} 個 trial_id 不在 o5 族群檔或 FREEZE 所列補充成員檔（例 {unk[0]!r}）')
        badf = [i for i, fl in zip(ids, inN) if bool(fl) != members[i]]
        if badf:
            raise PipelineInputError(f'族群 {f.get("name")} 有 {len(badf)} 個 in_N 與族群檔 F_long／補充檔 in_N 不符（例 {badf[0]!r}）')
        res = [i for i in ids if i in members_info['reserved']]
        if res:
            reasons.append(f'族群 {f.get("name")} 含 {len(res)} 個補充檔「預留」trial_id（例 {res[0]!r}；登記入帳並凍結序列後才可定版）')
    cand_mode = 'arrays'
    if isinstance(candidate, dict) and 'components' in candidate:
        candidate = candidate_from_components(judge, candidate['components'])
        cand_mode = 'components（由 judge 綁定的 strategy_ret、rf、基準序列重建）'
    cand_sha = {}
    for v in variants:
        for X in BENCHES:
            cX = ((candidate or {}).get(v) or {}).get(X) or {}
            for fk, suf in (('D', ''), ('M', '_M')):
                for t in ('d', 'dtilde'):
                    arr = (cX.get(fk) or {}).get(t) if isinstance(cX.get(fk), dict) else None
                    if arr is None:
                        continue
                    key = f'{v}:{t}{suf}:{X}'
                    hsh = excess_sha256(arr); cand_sha[key] = hsh
                    if cand_mode != 'arrays':
                        continue
                    if key not in jsh:
                        reasons.append(f'候選序列未綁定 judge（judge sha256 無 {key}；請以 components 形式輸入，D-026）')
                    elif jsh[key] != hsh:
                        raise PipelineInputError(f'候選序列 {key} 的 sha256 與 judge JSON 記錄不符')
    fam_sha = {}
    for f in families or []:
        vers = f.get('versions') or {}
        fam_sha[str(f.get('name'))] = dict(trial_ids=_canon_sha(list(f.get('trial_ids') or [])), in_N=_canon_sha([bool(x) for x in (f.get('in_N') or [])]),
                                         versions={X: {t: excess_sha256(vers[X][t]) for t in ('d', 'dtilde') if vers.get(X, {}).get(t) is not None}
                                                   for X in BENCHES if X in vers})
    inputs_sha = dict(judge=jsha, judge_core=core_decl, prereg=_canon_sha(prereg), candidate_mode=cand_mode, candidate=cand_sha, families=fam_sha,
                      registry=dict(sha256=tl['registry_sha256'], lines=tl['lines'], last_seq=tl['last_seq'], chain_head=tl['chain_head']),
                      members=dict(path=members_info['o5']['path'], sha256=members_info['o5']['sha256'], supplementary=members_info['supplementary']),
                      mtlib=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    # ---------------- 參數
    alpha = float(prereg.get('alpha', 0.05))
    if alpha != 0.05:
        reasons.append(f'alpha＝{alpha} ≠ 0.05（D-019：不得改 α）')
    for k in ('V', 'B', 'seed'):
        if prereg.get(k) is None:
            reasons.append(f'prereg 缺 {k}')
    Braw = prereg.get('B')
    if Braw is not None and (isinstance(Braw, bool) or not isinstance(Braw, (int, np.integer))):
        reasons.append(f'B 須為整數（收到 {type(Braw).__name__}）')
    B = int(Braw) if isinstance(Braw, (int, np.integer)) and not isinstance(Braw, bool) else 0
    if B < B_MIN_JUDGE:
        reasons.append(f'B＝{B} < {B_MIN_JUDGE}')
    N, NU, V = tl['N'], tl['N_upper'], prereg.get('V')
    if N is not None and NU is not None and NU < N:
        reasons.append('N_upper < N')
    if V is not None and not (np.isfinite(V) and V > 0):
        reasons.append('V 非正有限值')
    if not variants:
        reasons.append('judge 無 variants')
    if not families:
        reasons.append('族群為空')
    fam_ok = []
    for f in families or []:
        nm = f.get('name', '?')
        ids, inN = f.get('trial_ids'), f.get('in_N')
        vers = f.get('versions') or {}
        miss = [X for X in BENCHES if X not in vers or any(_finite_arr(vers[X].get(t)) is None for t in ('d', 'dtilde'))]
        if f.get('freq') not in ('D', 'M'):
            reasons.append(f'族群 {nm} freq 不明')
        elif miss:
            reasons.append(f'族群 {nm} 缺近似版本或含缺值：{miss}')
        elif ids is None or inN is None or len(ids) != len(inN):
            reasons.append(f'族群 {nm} 缺 trial_ids／in_N')
        else:
            K = {np.asarray(vers[X][t]).shape[1] if np.asarray(vers[X][t]).ndim == 2 else 1 for X in BENCHES for t in ('d', 'dtilde')}
            if K != {len(ids)}:
                reasons.append(f'族群 {nm} 欄數與 trial_ids 不符')
            else:
                fam_ok.append(f)
    ids_all, ids_N = set(), set()
    for f in fam_ok:
        for i, flag in zip(f['trial_ids'], f['in_N']):
            ids_all.add(i)
            if flag: ids_N.add(i)
    nm_info = None
    if N is not None and NU is not None and NU >= N:
        nm_info = n_missing(int(N), int(NU), len(ids_N), len(ids_all))
    out = dict(status=None, reasons=reasons, judge_core_sha256=core_decl, alpha=alpha, B=B, N=N, N_upper=NU,
               N_source='trial_registry 帳尾（gov03_registry.tail）', N_hist=N_HIST, V=V, inputs_sha256=inputs_sha,
               n_family_trials=len(ids_all), n_family_trials_in_N=len(ids_N), n_missing=nm_info, per_variant={})
    best = {X: None for X in BENCHES}
    cand_eff = {}     # ex_post 以 d 代 d̃ 後的候選（D-021）
    # D-021：先為所有 ex_post 無 h 的版本建好 d̃＝d，讓其他版本把它當族群欄
    for v, jv in variants.items():
        if v == 'ex_post' or jv.get('sigma_source') == 'ex_post_oos':
            for X in BENCHES:
                det = (jv.get('detail') or {}).get(X) or {}
                hv = det.get('h') if det.get('h') is not None else (jv.get('h') or {}).get(X) if isinstance(jv.get('h'), dict) else None
                cX = ((candidate or {}).get(v) or {}).get(X)
                if hv is None and isinstance(cX, dict):
                    e = dict(cX)
                    for fk in ('D', 'M'):
                        if isinstance(e.get(fk), dict): e[fk] = dict(e[fk], dtilde=e[fk].get('d'))
                    cand_eff.setdefault(v, {})[X] = e
    for v, jv in variants.items():
        pv = {}
        for X in BENCHES:
            rec = dict(benchmark=X)
            praw = (jv.get('p_raw') or {}).get(X)
            det = (jv.get('detail') or {}).get(X) or {}
            cX = (cand_eff.get(v) or {}).get(X) or ((candidate or {}).get(v) or {}).get(X) or {}
            cD = cX.get('D') or {}
            d, dt = _finite_arr(cD.get('d')), _finite_arr(cD.get('dtilde'))
            if praw is None or not np.isfinite(praw):
                reasons.append(f'{v}/{X} p_raw 缺或非有限')
            hv = det.get('h')
            if hv is None and isinstance(jv.get('h'), dict):
                hv = jv['h'].get(X)
            is_ex_post = (v == 'ex_post') or (jv.get('sigma_source') == 'ex_post_oos')
            if hv is None and is_ex_post:
                # D-021：ex_post 組沒有 h 時以 d 計（h＝1 ⇒ d̃＝d）
                hv = 1.0; rec['h_rule'] = 'ex_post 無 h，以 d 計（h＝1，D-021）'
                dt = d
                cX = dict(cX); cX['D'] = dict(cD, dtilde=cD.get('d'))
                if cX.get('M'): cX['M'] = dict(cX['M'], dtilde=cX['M'].get('d'))
                cand_eff.setdefault(v, {})[X] = cX
            rec['h_used'] = hv
            if hv is None or not np.isfinite(hv):
                reasons.append(f'{v}/{X} judge 無有限 h（d̃ 無法對應）')
            if d is None or dt is None:
                reasons.append(f'{v}/{X} 候選日序列缺或含缺值'); pv[X] = rec; continue
            if len(d) != len(dt) or (det.get('n_days') is not None and len(d) != int(det['n_days'])):
                reasons.append(f'{v}/{X} 候選日序列長度與 judge n_days 不符'); pv[X] = rec; continue
            T = len(d)
            # ---- DSR（d 與 d̃，N 與 N_upper；取最小）
            dsr_rows = {}
            if N is not None and NU is not None and V is not None and np.isfinite(V) and V > 0:
                for t, x in (('d', d), ('dtilde', dt)):
                    sr, sk, ku, TT = moments(x)
                    rep = dsr_dual_report(sr, TT, int(N), float(V), sk, ku, n_upper=int(max(NU, N)), n_hist=N_HIST)
                    dsr_rows[t] = dict(sr=sr, dsr_full=rep['primary']['dsr'], dsr_upper=rep['upper']['dsr'], dsr_hist=rep['hist']['dsr'])
                rec['dsr'] = dsr_rows
                rec['dsr_min'] = float(min(min(r['dsr_full'], r['dsr_upper']) for r in dsr_rows.values()))
            # ---- SPA（全部組合取最大）
            runs = []
            for f in fam_ok:
                key = 'D' if f['freq'] == 'D' else 'M'
                cand_f = cX.get(key) or {}
                for t in ('d', 'dtilde'):
                    cvec = _finite_arr(cand_f.get(t))
                    if cvec is None:
                        reasons.append(f'{v}/{X} 族群 {f.get("name")} 需要候選 {key} 頻 {t}'); continue
                    for cv in BENCHES:
                        comp = np.asarray(f['versions'][cv][t], float)
                        if comp.ndim == 1: comp = comp[:, None]
                        if comp.shape[0] != len(cvec):
                            reasons.append(f'{v}/{X} 族群 {f.get("name")} 列數 {comp.shape[0]} ≠ 候選 {len(cvec)}'); continue
                        sib = []      # D-021：同候選其他 σ* 版本的 excess 也進族群
                        for v2 in variants:
                            if v2 == v: continue
                            c2 = (cand_eff.get(v2) or {}).get(X) or ((candidate or {}).get(v2) or {}).get(X) or {}
                            s2 = _finite_arr((c2.get(key) or {}).get(t)) if isinstance(c2.get(key), dict) else None
                            if s2 is not None and len(s2) == len(cvec):
                                sib.append(s2)
                        D_ = np.column_stack([cvec, comp] + sib)
                        L0 = block_length(D_, cand_col=0)
                        for mult in (0.5, 1.0, 2.0):
                            L = max(1.0, mult * L0)
                            if B >= 1:
                                r = spa(D_, B=B, mean_block=L, seed=int(prereg.get('seed') or 0), chunk=2000)
                                p = max(r['p_c'], r['p_u']) if len(cvec) < 1000 else r['p_c']
                                runs.append(dict(family=f.get('name'), window=f.get('window'), freq=key, version=t, comp_approx=cv, n_sibling_variants=len(sib),
                                                 L=L, L_base=L0, p_c=r['p_c'], p_u=r['p_u'], p_used=p, T=len(cvec), K=D_.shape[1]))
            if runs:
                top = max(runs, key=lambda z: z['p_used'])
                rec['p_spa'] = top['p_used']; rec['p_spa_argmax'] = top; rec['n_spa_runs'] = len(runs)
            if nm_info is not None and praw is not None and np.isfinite(praw) and 'p_spa' in rec:
                rec['p_bonf'] = float(min(1.0, nm_info['n_missing'] * float(praw) + rec['p_spa']))
            parts = [rec.get('p_spa'), rec.get('p_bonf'), None if 'dsr_min' not in rec else 1.0 - rec['dsr_min']]
            if all(x is not None for x in parts):
                rec['p_adj'] = float(max(parts))
                best[X] = rec['p_adj'] if best[X] is None else max(best[X], rec['p_adj'])
            else:
                reasons.append(f'{v}/{X} p_adj 組件不全')
            rec['p_raw'] = praw; rec['T'] = T
            pv[X] = rec
        out['per_variant'][v] = pv
    out['reasons'] = sorted(set(reasons))
    out['p_adj_provisional'] = best
    ok = not out['reasons'] and all(best[X] is not None for X in BENCHES)
    out['status'] = '定版' if ok else '暫定'
    out['p_adj_final'] = dict(best) if ok else None
    out['rule'] = 'p_adj＝max(SPA 全組合最大, p_bonf, 1−min DSR(N,N_upper;d,d̃))；跨 σ* 版本取最大；暫定時 p_adj_final＝None，不得回填 judge'
    return out


__all__ = ['sharpe', 'annualize_sr', 'moments', 'psr', 'expected_max_sr', 'dsr', 'dsr_dual_report', 'var_sr_from_trials',
           'corr_pairwise', 'effective_n', 'pbo_cscv', 'stationary_bootstrap_indices', 'optimal_block_length',
           'reality_check', 'spa', 'block_length', 'n_missing', 'p_adj_pipeline', 'PipelineInputError', 'excess_sha256', 'judge_sha256',
           'series_sha256', 'judge_core_sha256', 'candidate_from_components', 'save_pipeline_output']
