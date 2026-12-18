#!/usr/bin/env python3
"""MON-GOV07 獨立重算 GOV07 可達性表（未讀 GOV07_reachability.py；方法與參數只取自提案 B、C 節與表頭）。
執行：python3 -I -B mon_recalc.py   描述性計算，試驗數 +0；不跑策略回測；只讀 S75 v3 既有淨值與 benchlib 基準。
輸出：mon_recalc_results.json（同目錄）。
"""
import sys, json, math, time
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'benchmark'))
import benchlib as bl

NAV = ROOT / 'agents/s75_continuous_2008_2026/v3_2026-11-25_limit7/nav_2008_2026_v3.csv.gz'
DPY = 245.54
YEARS = {2: 491, 4: 982, 6: 1473, 10: 2455}
SIGMA_STAR = 0.2476
NSIM = 20000
SEED = 20261218          # 與原表同一數字，但亂數流程不同，結果不會逐位相同
Z = {1: 1.6448536269514722}
from statistics import NormalDist
ND = NormalDist()
def zk(k): return ND.inv_cdf(1 - 0.05 / k)


def load(col, h_fixed=None):
    nav = pd.read_csv(NAV, index_col=0, parse_dates=True)
    base = nav.index[0]
    rs = nav[col].pct_change().dropna()
    D = bl.Data(start=base)
    b0 = bl.b_0050(D)['ret'].reindex(rs.index)
    bv = bl.b_vol(D, SIGMA_STAR)['ret'].reindex(rs.index)
    rf = pd.Series(D.rf, index=D.IDX).reindex(rs.index)
    assert not (b0.isna().any() or bv.isna().any() or rf.isna().any())
    if h_fixed is None:
        h0 = bl.log_vol(rs) / bl.log_vol(b0); hv = bl.log_vol(rs) / bl.log_vol(bv)
    else:
        h0, hv = h_fixed
    df = pd.DataFrame({'d0': rs - b0, 'dv': rs - bv,
                       'dt0': (rs - rf) - h0 * (b0 - rf), 'dtv': (rs - rf) - hv * (bv - rf),
                       'rs': rs, 'rf': rf, 'b0': b0})
    return df, (h0, hv)


def hac_t(x):
    m = x.mean(); y = x - m; T = len(x); q = bl.nw_lag(T)
    S = (y @ y) / T
    for j in range(1, q + 1):
        S += 2 * (1 - j / (q + 1)) * (y[j:] @ y[:-j]) / T
    return m / math.sqrt(S / T)


def params(df, label):
    out = {}
    for c in ['d0', 'dv', 'dt0', 'dtv']:
        x = df[c].values; m = x.mean(); s = x.std(ddof=1)
        out[c] = dict(n=len(x), ann_mean_pp=m * DPY * 100, te_pp=s * math.sqrt(DPY) * 100, ir=m / s * math.sqrt(DPY),
                      skew=float(pd.Series(x).skew()), kurt=float(pd.Series(x).kurt() + 3),
                      ac1=float(pd.Series(x).autocorr(1)), t_iid=m / s * math.sqrt(len(x)), t_hac=hac_t(x))
    return out


def sim(pool, T, b, rng, nsim=NSIM, want_gates=False, batch=1000):
    """pool：n×C 陣列，前 4 欄＝d0, dv, dt0, dtv；若 want_gates，第 5、6、7 欄＝rs、rf、b0。
    回傳每條路徑：zpsr(4)、thac(4)；以及（want_gates）S1～S5 近似旗標與 S69 近似統計。"""
    n = len(pool); nb = math.ceil(T / b); q = bl.nw_lag(T)
    zp = np.empty((nsim, 4)); th = np.empty((nsim, 4)); gates = None
    if want_gates:
        gates = np.zeros((nsim, 6), dtype=bool)
        s69 = np.zeros(nsim, dtype=bool)
    off = np.arange(b)
    for s0 in range(0, nsim, batch):
        m_ = min(batch, nsim - s0)
        st = rng.integers(0, n, size=(m_, nb))
        idx = ((st[:, :, None] + off[None, None, :]) % n).reshape(m_, nb * b)[:, :T]
        X = pool[idx]                         # m_ × T × C
        x = X[:, :, :4]
        mu = x.mean(axis=1); y = x - mu[:, None, :]
        var = (y ** 2).mean(axis=1)
        sd1 = np.sqrt(var * T / (T - 1))
        sr = mu / sd1
        g3 = (y ** 3).mean(axis=1) / var ** 1.5
        g4 = (y ** 4).mean(axis=1) / var ** 2
        den = 1 - g3 * sr + (g4 - 1) / 4 * sr ** 2
        zp[s0:s0 + m_] = sr * math.sqrt(T - 1) / np.sqrt(den)
        S = var.copy()
        for j in range(1, q + 1):
            S += 2 * (1 - j / (q + 1)) * (y[:, j:, :] * y[:, :-j, :]).sum(axis=1) / T
        th[s0:s0 + m_] = mu / np.sqrt(S / T)
        if want_gates:
            rs = X[:, :, 4]; rf = X[:, :, 5]
            nav = np.cumprod(1 + rs, axis=1)
            yrs = T / DPY
            cagr = nav[:, -1] ** (1 / yrs) - 1
            ex = rs - rf
            sharpe = ex.mean(axis=1) / ex.std(axis=1, ddof=1) * math.sqrt(252)
            me_i = np.arange(20, T, 21)                       # 近似月底：每 21 個交易日
            me = np.concatenate([np.ones((m_, 1)), nav[:, me_i]], axis=1)
            mdd = (me / np.maximum.accumulate(me, axis=1) - 1).min(axis=1)
            r12 = me[:, 12:] / me[:, :-12] - 1
            pos12 = (r12 > 0).mean(axis=1)
            ye_i = (np.arange(1, int(round(yrs)) + 1) * DPY).round().astype(int) - 1
            ye_i = np.minimum(ye_i, T - 1)
            ye = np.concatenate([np.ones((m_, 1)), nav[:, ye_i]], axis=1)
            yr = ye[:, 1:] / ye[:, :-1] - 1
            Y = yr.shape[1]
            g = gates[s0:s0 + m_]
            g[:, 0] = cagr >= 0.06
            g[:, 1] = mdd >= -0.20
            g[:, 2] = ((yr < 0).sum(axis=1) <= math.floor(3 * Y / 19)) & (yr.min(axis=1) >= -0.10)
            g[:, 3] = pos12 >= 0.80
            g[:, 4] = sharpe >= 0.8
            g[:, 5] = g[:, :5].all(axis=1)
            # S69 近似：月超額＝策略 21 日複利報酬 − 0050 21 日複利報酬；年度檢視 O'Brien-Fleming 界線（PLAN_FROZEN）
            b0 = X[:, :, 6]
            navb = np.cumprod(1 + b0, axis=1)
            meb = np.concatenate([np.ones((m_, 1)), navb[:, me_i]], axis=1)
            xm = (me[:, 1:] / me[:, :-1]) - (meb[:, 1:] / meb[:, :-1])
            hit = np.zeros(m_, dtype=bool)
            for look, ut in enumerate(S69_UT, 1):
                nm = 12 * look
                if nm > xm.shape[1]:
                    break
                w = xm[:, :nm]
                t = w.mean(axis=1) / (w.std(axis=1, ddof=1) / math.sqrt(nm))
                hit |= t >= ut
            s69[s0:s0 + m_] = hit
    if want_gates:
        return zp, th, gates, s69
    return zp, th


S69_UT = [18.627786736504152, 5.278275913514081, 3.726505391729833, 3.0591683498978446, 2.665185528858801,
          2.396388914054859, 2.197281649480654, 2.041799463996215, 1.9158411483400295, 1.8110030902225844]


def judge(zp, th, z, mode='both'):
    ok = (zp >= z) & (th >= z)                 # 每條序列：PSR 與 HAC 都過
    g0 = ok[:, 0] & ok[:, 2]; gv = ok[:, 1] & ok[:, 3]
    return dict(both=(g0 & gv), either=(g0 | gv), g0=g0, gv=gv, d_only=(ok[:, 0] & ok[:, 1]),
                psr_d0=(zp[:, 0] >= z))[mode]


def scenarios(df):
    C = ['d0', 'dv', 'dt0', 'dtv', 'rs', 'rf', 'b0']
    a = df[C].values
    early = df.loc[:'2018-12-31', C].values; late = df.loc['2019-01-01':, C].values
    # 第 5 欄（策略日報酬 rs）跟著對 0050 超額的平移量一起移，使 rs − b0 與 d0 一致（S1～S5、S69 近似用）
    def demean(p):
        p = p.copy(); mu = p[:, :4].mean(axis=0); p[:, :4] -= mu; p[:, 4] -= mu[0]; return p
    def shift(p, target_ann_pp):
        p = p.copy(); c = target_ann_pp / 100 / DPY - p[:, 0].mean(); p[:, :5] += c; return p
    def n1(p):
        p = p.copy(); c = -p[:, 0].mean(); p[:, :5] += c; return p
    m_early = early[:, 0].mean() * DPY * 100; m_all = a[:, 0].mean() * DPY * 100
    return {'N0_full': demean(a), 'N0_late': demean(late), 'N1_late': n1(late),
            'I_2.4': early, 'I_9': a, 'I_20': late,
            'II_2.4': shift(late, m_early), 'II_9': shift(late, m_all)}


def run(col, tag, h_fixed, blocks=(21,), years=(2, 4, 6, 10), ks=(1, 5, 6, 7), gates_for=('I_2.4', 'I_9', 'I_20', 'N0_full', 'N0_late', 'II_9')):
    df, h = load(col, h_fixed)
    res = {'col': col, 'h': h, 'days': len(df), 'first': str(df.index[0].date()), 'last': str(df.index[-1].date()),
           'params': {'full': params(df, 'full'), '2008_2018': params(df.loc[:'2018-12-31'], 'e'),
                      '2019_2026': params(df.loc['2019-01-01':], 'l')}, 'cells': {}}
    sc = scenarios(df)
    rng = np.random.default_rng(SEED)
    for b in blocks:
        for name, pool in sc.items():
            for y in years:
                T = YEARS[y]
                wg = (b == 21) and (name in gates_for) and (y in (4, 6, 10))
                t0 = time.time()
                out = sim(pool, T, b, rng, want_gates=wg)
                zp, th = out[0], out[1]
                cell = {}
                for k in ks:
                    z = zk(k)
                    for mode in ('both', 'either', 'g0', 'gv', 'd_only', 'psr_d0'):
                        cell[f'k{k}_{mode}'] = float(judge(zp, th, z, mode).mean())
                # 個別序列（PSR∧HAC）與只 PSR、只 HAC 的單序列尺寸
                ok = (zp >= zk(1)) & (th >= zk(1))
                cell['single_series_pass'] = [float(v) for v in ok.mean(axis=0)]
                cell['single_psr'] = [float(v) for v in (zp >= zk(1)).mean(axis=0)]
                cell['single_hac'] = [float(v) for v in (th >= zk(1)).mean(axis=0)]
                cell['alpha2.5_both'] = float(judge(zp, th, 1.959963984540054).mean())
                if wg:
                    g, s69 = out[2], out[3]
                    both = judge(zp, th, zk(1))
                    cell['gates'] = dict(S1=float(g[:, 0].mean()), S2=float(g[:, 1].mean()), S3=float(g[:, 2].mean()),
                                         S4=float(g[:, 3].mean()), S5=float(g[:, 4].mean()), S1to5=float(g[:, 5].mean()),
                                         both_and_S1to5=float((both & g[:, 5]).mean()),
                                         both_and_S5=float((both & g[:, 4]).mean()),
                                         both_and_S1S5=float((both & g[:, 0] & g[:, 4]).mean()),
                                         s69_eff=float(s69.mean()), both_or_s69=float((both | s69).mean()),
                                         k6_both_or_s69=float((judge(zp, th, zk(6)) | s69).mean()))
                res['cells'][f'{name}|b{b}|{y}y'] = cell
                print(tag, name, b, y, f"both={cell['k1_both']:.4f} k6={cell['k6_both']:.4f} ({time.time()-t0:.1f}s)", flush=True)
    return res


if __name__ == '__main__':
    out = {}
    # 一、照原表參數（V_BRIDGE；h 用表頭給的 1.1032／1.2208）
    out['V_BRIDGE'] = run('V_BRIDGE', 'BR', (1.1032, 1.2208), blocks=(21, 1, 63))
    # 二、完全照現行凍結規則（V_MASK；h 以同一口徑重算）
    out['V_MASK'] = run('V_MASK', 'MK', None, blocks=(21,))
    out['z'] = {str(k): zk(k) for k in (1, 5, 6, 7)}
    (Path(__file__).parent / 'mon_recalc_results.json').write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print('done')
