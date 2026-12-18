#!/usr/bin/env python3
"""REP-MON-GOV07 第二步：獨立重算 MON_REVIEW_GOV07 第三節 3.4～3.5 與第二節 2.4 的通過機率。
描述性模擬（循環區塊拔靴重排既有日報酬）；不跑策略回測、不新增試驗（+0）、不連網。
獨立複核：本程式從零撰寫，未讀 agents/mon_gov07/ 的程式與 governance/GOV07_reachability.py。
亂數種子寫死為 SEED＝7130519（原表 20261218；MON 的種子未讀，因其只在未讀的程式內）。
用法：python3 -B rep_sim.py [main|sens]
"""
import sys, json, math, time, datetime
from pathlib import Path
from multiprocessing import Pool
import numpy as np
from scipy import stats

H = Path(__file__).resolve().parent
SEED = 7130519
NSIM = 40000
BATCH = 2500
ANN_D = 245.54
HORIZ = {2: 491, 4: 982, 6: 1473, 10: 2455}
KZ = {'k1': stats.norm.ppf(0.95), 'a2.5': stats.norm.ppf(0.975), 'k5': stats.norm.ppf(1 - 0.05 / 5),
      'k6': stats.norm.ppf(1 - 0.05 / 6), 'k7': stats.norm.ppf(1 - 0.05 / 7)}
GATES = ['STAT', 'S1', 'S2', 'S3n', 'S3w', 'S4', 'S5']          # 位元 0～6
BASE_DATE = datetime.date(2027, 1, 29)                           # 評估起點 2027-02-01 的前一個交易日（基期）
END_DATE = {2: datetime.date(2029, 1, 31), 4: datetime.date(2031, 1, 31), 6: datetime.date(2033, 1, 31), 10: datetime.date(2037, 1, 30)}

with np.load(H / 'rep_inputs.npz', allow_pickle=True) as _z:
    Z = {k: _z[k] for k in _z.files}        # 先全部讀進記憶體（子行程共用延遲讀取的檔案控制代碼會壞）
DATES = Z['dates'].astype(str)
M_EARLY = DATES <= '2018-12-31'; M_LATE = DATES >= '2019-01-01'; M_ALL = np.ones(len(DATES), bool)


def nw_lag(T):
    return int(math.floor(4 * (T / 100.0) ** (2.0 / 9.0)))


def build_pool(ver, scen):
    """回傳 (X, info)。X 欄：0 r_s、1 rf、2 d0、3 dV、4 d̃0、5 d̃V（情境的位移已加好）。"""
    rs, rf, r0, rv = Z['rs_' + ver], Z['rf'], Z['r0'], Z['rv']
    h0, hv = Z['h_' + ver]
    E = np.column_stack([rs - r0, rs - rv, (rs - rf) - h0 * (r0 - rf), (rs - rf) - hv * (rv - rf)])
    if scen == 'N0_full':        # 無效：四條受檢序列各自去均值（全期池）；策略報酬下移 mean(d0)（＝對 0050 平均超額為 0）
        m = M_ALL; sh_e = -E[m].mean(0); sh_s = -E[m, 0].mean()
    elif scen == 'N0_late':
        m = M_LATE; sh_e = -E[m].mean(0); sh_s = -E[m, 0].mean()
    elif scen == 'I_early':      # 像 2008～2018
        m = M_EARLY; sh_e = np.zeros(4); sh_s = 0.0
    elif scen == 'I_full':       # 像全期
        m = M_ALL; sh_e = np.zeros(4); sh_s = 0.0
    elif scen == 'I_late':       # 像 2019～2026
        m = M_LATE; sh_e = np.zeros(4); sh_s = 0.0
    elif scen == 'II_full':      # 日超額平均同全期，但起伏取 2019 年後：四欄同加常數
        m = M_LATE; c = E[M_ALL, 0].mean() - E[m, 0].mean(); sh_e = np.full(4, c); sh_s = c
    elif scen == 'II_early':
        m = M_LATE; c = E[M_EARLY, 0].mean() - E[m, 0].mean(); sh_e = np.full(4, c); sh_s = c
    else:
        raise ValueError(scen)
    X = np.column_stack([rs[m] + sh_s, rf[m], E[m] + sh_e])
    info = {'pool_days': int(m.sum()), 'true_ann_mean_pp': (X[:, 2:].mean(0) * ANN_D * 100).tolist(),
            'true_IR': (X[:, 2:].mean(0) / X[:, 2:].std(0, ddof=1) * math.sqrt(ANN_D)).tolist(),
            'strategy_shift_ann_pp': float(sh_s * ANN_D * 100)}
    return X, info


def boot_idx(rng, n, P, T, b):
    nb = -(-T // b)
    st = rng.integers(0, P, size=(n, nb))
    return ((st[:, :, None] + np.arange(b)[None, None, :]) % P).reshape(n, nb * b)[:, :T]


def stat_min(Ex, T):
    """Ex：n×T×4。回傳每條路徑四條序列的 min(PSR z, HAC t) 之最小值，以及各序列的 min(z,t)。"""
    q = nw_lag(T)
    m = Ex.mean(1); xc = Ex - m[:, None, :]
    v0 = (xc * xc).mean(1)
    sd1 = np.sqrt(v0 * T / (T - 1))
    sr = m / sd1
    g3 = (xc ** 3).mean(1) / v0 ** 1.5
    g4 = (xc ** 4).mean(1) / v0 ** 2
    den = 1 - g3 * sr + (g4 - 1) / 4 * sr * sr
    z = sr * math.sqrt(T - 1) / np.sqrt(den)
    S = v0.copy()
    for j in range(1, q + 1):
        S += 2 * (1 - j / (q + 1)) * (xc[:, j:, :] * xc[:, :-j, :]).sum(1) / T
    t = m / np.sqrt(S / T)
    per = np.minimum(z, t)
    return per.min(1), per, z, t


def cal_layout(yrs, T):
    """日曆版（比照 C4-B 7.6／benchlib.metrics）：把第 i 個模擬交易日（1..T）等距對到 基期→評估日 的日曆日。
    回傳 月底位置（含基期 0）、年底位置、首年是否不完整、Y、日曆年數。"""
    span = (END_DATE[yrs] - BASE_DATE).days
    ds = [BASE_DATE + datetime.timedelta(days=int(math.floor(i * span / T + 1e-9))) for i in range(T + 1)]
    ym = np.array([d.year * 12 + d.month for d in ds]); yy = np.array([d.year for d in ds])
    me = np.r_[np.nonzero(np.diff(ym))[0], T]          # 每個日曆月最後一個位置
    ye = np.r_[np.nonzero(np.diff(yy))[0], T]          # 每個日曆年最後一個位置（第一個＝首年年底）
    Y = len(np.unique(yy))
    return me, ye, Y, span / 365.25


def s_gates(rs, rf, yrs, T, mode):
    """rs、rf：n×T。mode 'A'＝等長近似（月＝21 交易日、年＝245.54 交易日；與 MON 文字所述相同）；
    'B'＝日曆版（C4-B 7.6：月底淨值、日曆年、首年不完整年度補計、Y 含不完整年）。回傳各關布林與月底回撤。"""
    n = rs.shape[0]
    nav = np.concatenate([np.ones((n, 1)), np.cumprod(1 + rs, axis=1)], axis=1)      # 位置 0＝基期
    ex = rs - rf
    sharpe = ex.mean(1) / ex.std(1, ddof=1) * math.sqrt(252)
    if mode == 'A':
        me = np.unique(np.r_[np.arange(0, T + 1, 21), T])
        yb = np.unique(np.r_[0, np.round(np.arange(1, yrs + 1) * ANN_D).astype(int)])
        yb = yb[yb <= T]
        yr_ret = nav[:, yb[1:]] / nav[:, yb[:-1]] - 1
        Y = yrs; years = T / ANN_D
        n_loss = (yr_ret < 0).sum(1); worst = yr_ret.min(1)
    else:
        me, ye, Y, years = cal_layout(yrs, T)
        # benchlib.metrics：yearly 不含首年（基期所在年）；7.6 首年補計 NAV1＝首年年底淨值
        ynav = nav[:, ye]
        yr_ret = ynav[:, 1:] / ynav[:, :-1] - 1
        nav1 = ynav[:, 0]
        n_loss = (yr_ret < 0).sum(1) + (nav1 < 1)
        worst = np.minimum(yr_ret.min(1), nav1 - 1)
    mnav = nav[:, me]
    mdd_m = (mnav / np.maximum.accumulate(mnav, axis=1) - 1).min(1)
    r12 = mnav[:, 12:] / mnav[:, :-12] - 1
    pos12 = (r12 > 0).mean(1)
    cagr = nav[:, -1] ** (1 / years) - 1
    cap = int(math.floor(3 * Y / 19))
    return {'S1': cagr >= 0.06, 'S2': mdd_m >= -0.20, 'S3n': n_loss <= cap, 'S3w': worst >= -0.10,
            'S4': pos12 >= 0.80, 'S5': sharpe >= 0.8}, mdd_m, worst, {'Y': int(Y), 'loss_cap': cap, 'n_monthends': int(len(me))}


def run_cell(args):
    ver, scen, yrs, b, cell_no = args
    T = HORIZ[yrs]
    X, info = build_pool(ver, scen)
    P = len(X)
    rng = np.random.default_rng(np.random.SeedSequence([SEED, cell_no]))
    hist = {md: {k: np.zeros(128, np.int64) for k in KZ} for md in 'AB'}
    series_pass = np.zeros(4, np.int64); psr_d0 = 0; hac_d0 = 0
    mdd_all = {'A': [], 'B': []}; worst_all = {'A': [], 'B': []}; meta = {}
    done = 0
    while done < NSIM:
        n = min(BATCH, NSIM - done)
        ix = boot_idx(rng, n, P, T, b)
        Xp = X[ix]                                    # n×T×6
        smin, per, z, t = stat_min(Xp[:, :, 2:], T)
        series_pass += (per >= KZ['k1']).sum(0)
        psr_d0 += int((z[:, 0] >= KZ['k1']).sum()); hac_d0 += int((t[:, 0] >= KZ['k1']).sum())
        for md in 'AB':
            g, mdd_m, worst, mt = s_gates(Xp[:, :, 0], Xp[:, :, 1], yrs, T, md)
            meta[md] = mt
            code_s = sum((g[nm].astype(np.int64) << (i + 1)) for i, nm in enumerate(GATES[1:]))
            for k, zc in KZ.items():
                code = code_s + (smin >= zc).astype(np.int64)
                hist[md][k] += np.bincount(code, minlength=128)
            mdd_all[md].append(mdd_m); worst_all[md].append(worst)
        done += n
    out = {'ver': ver, 'scen': scen, 'years': yrs, 'T': T, 'block': b, 'nsim': NSIM, 'pool': info, 'cell_no': cell_no,
           'series_pass_k1': (series_pass / NSIM).tolist(), 'psr_d0_k1': psr_d0 / NSIM, 'hac_d0_k1': hac_d0 / NSIM, 'meta': meta,
           'hist': {md: {k: hist[md][k].tolist() for k in KZ} for md in 'AB'},
           'mdd_monthend_q': {md: np.quantile(np.concatenate(mdd_all[md]), [0.05, 0.25, 0.5, 0.75, 0.95]).tolist() for md in 'AB'},
           'worst_year_q': {md: np.quantile(np.concatenate(worst_all[md]), [0.05, 0.25, 0.5, 0.75, 0.95]).tolist() for md in 'AB'}}
    return out


def _set_nsim(n):
    global NSIM
    NSIM = n


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else 'main'
    scens = ['N0_full', 'N0_late', 'I_early', 'I_full', 'I_late', 'II_full', 'II_early']
    cells = []; no = 0
    if what == 'main':
        for ver in ['V_BRIDGE', 'V_MASK']:
            for sc in scens:
                for y in HORIZ:
                    cells.append((ver, sc, y, 21, no)); no += 1
    else:   # 區塊長度敏感度（S2 對長空頭的敏感）：63、250 日；每格 20,000 次（為在時限內跑完而減半）
        global NSIM
        NSIM = 20000
        no = 1000
        for ver in ['V_BRIDGE', 'V_MASK']:
            for sc in ['N0_full', 'I_early', 'I_full', 'I_late']:
                for b in [63, 250]:
                    for y in [4, 6, 10]:
                        cells.append((ver, sc, y, b, no)); no += 1
    t0 = time.time()
    with Pool(3, initializer=_set_nsim, initargs=(NSIM,)) as p:
        res = []
        for r in p.imap(run_cell, cells):
            res.append(r)
            print(f"{time.time() - t0:7.0f}s {r['ver']} {r['scen']} {r['years']}y b{r['block']}", flush=True)
    json.dump({'seed': SEED, 'nsim': NSIM, 'gates_bits': GATES, 'kz': {k: float(v) for k, v in KZ.items()}, 'cells': res},
              open(H / f'rep_sim_{what}_results.json', 'w'), ensure_ascii=False)


if __name__ == '__main__':
    main()
