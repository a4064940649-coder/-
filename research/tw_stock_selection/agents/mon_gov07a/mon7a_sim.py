#!/usr/bin/env python3
"""MON-GOV07a 獨立重算：GOV07a 白話頁（正式日曆口徑）出現的各個機率。
性質：描述性模擬（既有日報酬的循環區塊拔靴），試驗數 +0；不跑策略回測；不讀任何前推或實盤淨值；不連網。
獨立性：S1～S5 的日曆月／日曆年算法只依 agents/c4b/PREREG_v1.2.txt 7.6 與 benchlib.metrics 的定義自行實作
        （寫本程式時尚未讀 governance/GOV07a_reachability.py）；並以 benchlib.metrics 逐路徑抽核（--selftest）。
        模擬骨架（拔靴、PSR、HAC、情境）沿用 agents/mon_gov07/mon_recalc.py。亂數種子 77190318（治理組 2026121802）。
與治理組不同之處（刻意）：2028 年起的交易日不用「每年 245.54 日、12 個等長月」，改用 MON 近似日曆
        （週一至週五扣除推算的國定假日與春節封關；未核對官方，資料不足），再照真的日曆月底、日曆年計算。
另算：評估日訂在 1 月底（原稿 2031-01-31／2033-01-31／2037-01-30）的同一算法，供審「評估日改年底」。
執行：python3 -I -B mon7a_sim.py [--nsim N] [--proc P] [--selftest]
"""
import sys, json, math, time, argparse, datetime as dt
from pathlib import Path
from statistics import NormalDist
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'benchmark'))
import benchlib as bl

NAV = ROOT / 'agents/s75_continuous_2008_2026/v3_2026-11-25_limit7/nav_2008_2026_v3.csv.gz'
CAL = ROOT / 'data_official/calendar/tpex_scheduled_calendar_2008_2027.csv'
PLAN = json.loads((ROOT / 'agents/s69_forward_validation_plan/PLAN_FROZEN.json').read_text())
UT = np.array([l['efficacy_t_min'] for l in PLAN['looks']]); FT = np.array([l['futility_t3_max'] for l in PLAN['looks']])
PRAG = [l['pragmatic_stop_if_m_lt0'] for l in PLAN['looks']]
DPY = 245.54
SEED = 77190318
ND = NormalDist()
def zk(k): return ND.inv_cdf(1 - 0.05 / k)
KS = (1, 6, 7)
BASE = pd.Timestamp('2027-01-29'); S69_START = pd.Timestamp('2026-11-12')
EVALS = {'ye4': '2030-12-31', 'ye6': '2032-12-31', 'ye10': '2036-12-31',
         'jan4': '2031-01-31', 'jan6': '2033-01-31', 'jan10': '2037-01-30'}

# ---------------------------------------------------------------- 日曆
LNY = {2028: '2028-01-26', 2029: '2029-02-13', 2030: '2030-02-03', 2031: '2031-01-23', 2032: '2032-02-11',
       2033: '2033-01-31', 2034: '2034-02-19', 2035: '2035-02-08', 2036: '2036-01-28', 2037: '2037-02-15'}
DRAGON = ['2028-05-28', '2029-06-16', '2030-06-05', '2031-06-24', '2032-06-12', '2033-06-01', '2034-06-20', '2035-06-10', '2036-05-30']
MIDAUT = ['2028-10-03', '2029-09-22', '2030-09-12', '2031-10-01', '2032-09-19', '2033-09-08', '2034-09-27', '2035-09-16', '2036-10-04']
FIXED = ['01-01', '02-28', '04-04', '04-05', '05-01', '09-28', '10-10', '10-25', '12-25']


def build_calendar():
    """2026-11-12～2027-12-31：櫃買中心排定行事曆的開市日；2028-01-01～2037-01-30：MON 近似日曆。"""
    c = pd.read_csv(CAL, parse_dates=['date'])
    off = c[(c.scheduled_status == 'open') & (c.date >= S69_START) & (c.date <= '2027-12-31')].date
    wd = pd.bdate_range('2028-01-01', '2037-01-30')
    hol = set()
    for y in range(2028, 2038):
        for md in FIXED:
            d = pd.Timestamp(f'{y}-{md}')
            # 落在週六補週五、週日補週一（近似）
            if d.weekday() == 5: d -= pd.Timedelta(days=1)
            elif d.weekday() == 6: d += pd.Timedelta(days=1)
            hol.add(d)
        l = pd.Timestamp(LNY[y])
        for k in range(-3, 5): hol.add(l + pd.Timedelta(days=k))      # 封關二日＋除夕～初四（近似）
    for s in DRAGON + MIDAUT:
        d = pd.Timestamp(s)
        if d.weekday() == 5: d -= pd.Timedelta(days=1)
        elif d.weekday() == 6: d += pd.Timedelta(days=1)
        hol.add(d)
    fut = pd.DatetimeIndex([d for d in wd if d not in hol])
    return pd.DatetimeIndex(off).append(fut)


def horizon_spec(dates, end):
    """回傳某評估窗的位置索引資訊（全部以 C4-B 7.6／benchlib.metrics 的定義）。"""
    i0 = int(np.searchsorted(dates, BASE, side='right'))            # 首報酬日位置（2027-02-01）
    assert dates[i0 - 1] == BASE and dates[i0] == pd.Timestamp('2027-02-01')
    i1 = int(np.searchsorted(dates, pd.Timestamp(end), side='right'))  # 評估日（含）；非交易日取前一交易日
    d = dates[i0:i1]; T = len(d)
    idx0 = pd.DatetimeIndex([BASE]).append(d)                       # nav0 的索引（基期＋窗內各日）
    pos = pd.Series(np.arange(T + 1), index=idx0)
    me = pos.groupby(idx0.to_period('M')).last().to_numpy()        # 各日曆月最後一筆（含基期所在月）
    ye = pos.groupby(idx0.year).last()
    years = ye.index.to_numpy(); ye = ye.to_numpy()
    Y = len(np.unique(d.year))                                      # 評估窗涵蓋日曆年數（含不完整年）
    return dict(i0=i0, T=T, me=me, ye=ye, ye_years=years, Y=Y, allow=math.floor(3 * Y / 19),
                yrs=(d[-1] - BASE).days / 365.25, first=str(d[0].date()), last=str(d[-1].date()),
                y1=int(d[0].year))


# ---------------------------------------------------------------- 輸入
def load(col):
    nav = pd.read_csv(NAV, index_col=0, parse_dates=True)
    base = nav.index[0]
    rs = nav[col].pct_change().dropna()
    D = bl.Data(start=base)
    sigma = bl.log_vol(rs)                                          # σ*＝登記版本回測淨值 (2008-01-02, 2026-10-22] 對數波動
    b0 = bl.b_0050(D)['ret'].reindex(rs.index)
    bv = bl.b_vol(D, sigma)['ret'].reindex(rs.index)
    rf = pd.Series(D.rf, index=D.IDX).reindex(rs.index)
    assert not (b0.isna().any() or bv.isna().any() or rf.isna().any())
    h0 = sigma / bl.log_vol(b0); hv = sigma / bl.log_vol(bv)
    df = pd.DataFrame({'d0': rs - b0, 'dv': rs - bv, 'dt0': (rs - rf) - h0 * (b0 - rf), 'dtv': (rs - rf) - hv * (bv - rf),
                       'rs': rs, 'rf': rf, 'b0': b0})
    return df, dict(sigma_star=sigma, h0=h0, hv=hv, first=str(rs.index[0].date()), last=str(rs.index[-1].date()), n=len(rs))


def scenarios(df):
    C = ['d0', 'dv', 'dt0', 'dtv', 'rs', 'rf', 'b0']
    a = df[C].values; early = df.loc[:'2018-12-31', C].values; late = df.loc['2019-01-01':, C].values
    def demean(p):
        p = p.copy(); mu = p[:, :4].mean(axis=0); p[:, :4] -= mu; p[:, 4] -= mu[0]; return p
    def shift(p, target_daily):
        p = p.copy(); c = target_daily - p[:, 0].mean(); p[:, :5] += c; return p
    return {'N0_full': demean(a), 'N0_late': demean(late), 'I_early': early, 'I_full': a, 'I_late': late,
            'II_full_lateTE': shift(late, a[:, 0].mean())}


# ---------------------------------------------------------------- 單批計算
def stat_gate(x):
    """x：m×T×4。回傳 m×4 的 min(PSR z, HAC t)。"""
    T = x.shape[1]
    mu = x.mean(axis=1); y = x - mu[:, None, :]
    var = (y ** 2).mean(axis=1)
    sr = mu / np.sqrt(var * T / (T - 1))
    g3 = (y ** 3).mean(axis=1) / var ** 1.5; g4 = (y ** 4).mean(axis=1) / var ** 2
    zp = sr * math.sqrt(T - 1) / np.sqrt(1 - g3 * sr + (g4 - 1) / 4 * sr ** 2)
    q = bl.nw_lag(T); S = var.copy()
    for j in range(1, q + 1):
        S += 2 * (1 - j / (q + 1)) * (y[:, j:, :] * y[:, :-j, :]).sum(axis=1) / T
    th = mu / np.sqrt(S / T)
    return np.minimum(zp, th)


def s_gates(rs, rf, hs):
    """rs、rf：m×T（評估窗內）。照 C4-B 7.6。回傳 m×6 bool：S1, S2, S3a(虧損年數), S3b(最差年), S4, S5。"""
    m = rs.shape[0]
    nav0 = np.concatenate([np.ones((m, 1)), np.cumprod(1 + rs, axis=1)], axis=1)
    cagr = nav0[:, -1] ** (1 / hs['yrs']) - 1
    me = nav0[:, hs['me']]
    mdd_m = (me / np.maximum.accumulate(me, axis=1) - 1).min(axis=1)
    r12 = me[:, 12:] / me[:, :-12] - 1
    pos12 = (r12 > 0).mean(axis=1)
    ye = nav0[:, hs['ye']]                                          # 各日曆年最後一筆；第一個＝y1（基期所在年）年底
    yr = ye[:, 1:] / ye[:, :-1] - 1                                 # m['yearly']：不含基期所在年
    # 首年不完整年度補計：y1 不在 yearly（基期在 y1 年內）→ NAV1＝y1 最後交易日淨值
    nav1 = ye[:, 0]
    if yr.shape[1]:
        nloss = (yr < 0).sum(axis=1) + (nav1 < 1); worst = np.minimum(yr.min(axis=1), nav1 - 1)
    else:
        nloss = (nav1 < 1).astype(int); worst = nav1 - 1
    ex = rs - rf
    sharpe = ex.mean(axis=1) / ex.std(axis=1, ddof=1) * math.sqrt(252)
    return np.stack([cagr >= 0.06, mdd_m >= -0.20, nloss <= hs['allow'], worst >= -0.10, pos12 >= 0.80, sharpe >= 0.8], axis=1)


def s69(rs, b0, s69me):
    """S69（PLAN_FROZEN）：日曆月，自 2026-11-12；回傳每條路徑『判定有效』的檢視次序（0＝無）與停用次序（0＝無；11＝第 10 次終局停用）。"""
    m = rs.shape[0]
    nav = np.concatenate([np.ones((m, 1)), np.cumprod(1 + rs, axis=1)], axis=1)[:, s69me]
    nb = np.concatenate([np.ones((m, 1)), np.cumprod(1 + b0, axis=1)], axis=1)[:, s69me]
    x = nav[:, 1:] / nav[:, :-1] - nb[:, 1:] / nb[:, :-1]           # 120 個月
    eff = np.zeros(m, int); stop = np.zeros(m, int)
    for k in range(1, 11):
        w = x[:, :12 * k]; mean = w.mean(axis=1); se = w.std(axis=1, ddof=1) / math.sqrt(12 * k)
        live = (eff == 0) & (stop == 0)
        e = live & (mean / se >= UT[k - 1]); eff[e] = k
        live &= ~e
        f = live & (((mean - 0.0025) / se <= FT[k - 1]) | (PRAG[k - 1] & (mean < 0))); stop[f] = k
        if k == 10:
            live &= ~f
            stop[live & (mean * 12 < 0.03)] = 11
    return eff, stop


def run_one(args):
    tag, pool, b, nsim, seed, H, s69me, L = args
    rng = np.random.default_rng(seed)
    n = len(pool); nb = math.ceil(L / b); off = np.arange(b)
    zs = {k: zk(k) for k in KS}
    out = {h: dict(T=hs['T'], Y=hs['Y'], allow=hs['allow'], combo=np.zeros(512, int),
                   single_k1=np.zeros(4), either_k1=0, s69x={}) for h, hs in H.items()}
    s69acc = dict(eff=np.zeros(12, int), stop=np.zeros(12, int))
    cross = {h: np.zeros((3, 4), int) for h in H}                    # [k_idx] × [s69eff_before&~pass, s69eff_any&~pass, pass|s69eff_any, pass&stop_before]
    batch = 400; t0 = time.time()
    for s0 in range(0, nsim, batch):
        m = min(batch, nsim - s0)
        st = rng.integers(0, n, size=(m, nb))
        idx = ((st[:, :, None] + off[None, None, :]) % n).reshape(m, nb * b)[:, :L]
        X = pool[idx]
        eff, stop = s69(X[:, :, 4], X[:, :, 6], s69me)
        s69acc['eff'] += np.bincount(eff, minlength=12); s69acc['stop'] += np.bincount(stop, minlength=12)
        for h, hs in H.items():
            W = X[:, hs['i0']:hs['i0'] + hs['T'], :]
            zmin = stat_gate(W[:, :, :4])                           # m×4
            g = s_gates(W[:, :, 4], W[:, :, 5], hs)
            code = np.zeros(m, int)
            for j in range(6): code |= g[:, j].astype(int) << j
            ok1 = zmin >= zs[1]
            for i, k in enumerate(KS):
                p = (zmin >= zs[k]).all(axis=1); code |= p.astype(int) << (6 + i)
                nl = int(h[2:] if h.startswith('ye') else h[3:])      # 評估日前已完成的 S69 檢視次數＝Y
                eb = (eff > 0) & (eff <= nl); ea = eff > 0; sb = (stop > 0) & (stop <= nl)
                cross[h][i] += np.array([(eb & ~p).sum(), (ea & ~p).sum(), (p | ea).sum(), (p & sb).sum()])
            out[h]['combo'] += np.bincount(code, minlength=512)
            out[h]['single_k1'] += ok1.sum(axis=0)
            out[h]['either_k1'] += int(((ok1[:, 0] & ok1[:, 2]) | (ok1[:, 1] & ok1[:, 3])).sum())
    for h in H:
        out[h]['combo'] = out[h]['combo'].tolist(); out[h]['single_k1'] = (out[h]['single_k1'] / nsim).tolist()
        out[h]['either_k1'] /= nsim; out[h]['cross'] = (cross[h] / nsim).tolist(); del out[h]['s69x']
    res = dict(tag=tag, nsim=nsim, block=b, seed=seed, horizons=out,
               s69_eff_by_look=s69acc['eff'].tolist(), s69_stop_by_look=s69acc['stop'].tolist(), secs=round(time.time() - t0, 1))
    print(tag, f'done {res["secs"]}s', flush=True)
    return res


def selftest(dates, H, df):
    """以 benchlib.metrics＋C4-B 7.6 條文的逐字流程（pandas）對 s_gates 的向量化結果逐路徑核對。"""
    rng = np.random.default_rng(1234); pool = scenarios(df)['I_late']; L = len(dates); n = len(pool)
    bad = 0; tot = 0
    for h, hs in H.items():
        st = rng.integers(0, n, size=(150, math.ceil(L / 21)))
        idx = ((st[:, :, None] + np.arange(21)) % n).reshape(150, -1)[:, :L]
        X = pool[idx][:, hs['i0']:hs['i0'] + hs['T'], :]
        g = s_gates(X[:, :, 4], X[:, :, 5], hs)
        d = dates[hs['i0']:hs['i0'] + hs['T']]
        for i in range(150):
            r = pd.Series(X[i, :, 4], index=d); rf = pd.Series(X[i, :, 5], index=d)
            m = bl.metrics(r, rf, BASE)
            y1 = d[0].year; nav = (1 + r).cumprod(); nav1 = float(nav[nav.index.year == y1].iloc[-1])
            nl = m['n_loss_years'] + (1 if (nav1 < 1 and y1 not in m['yearly']) else 0)
            wy = min(m['worst_year'], nav1 - 1) if y1 not in m['yearly'] else m['worst_year']
            if not m['yearly']: wy = nav1 - 1
            Y = len(set(d.year)); ref = [m['cagr'] >= 0.06, m['mdd_monthend'] >= -0.20, nl <= math.floor(3 * Y / 19), wy >= -0.10,
                                         m['pos12_share'] >= 0.80, m['sharpe'] >= 0.8]
            tot += 6; bad += sum(int(bool(a) != bool(b_)) for a, b_ in zip(ref, g[i]))
    print(f'selftest：{tot} 個旗標，與 benchlib.metrics＋7.6 流程不符 {bad} 個'); return bad


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--nsim', type=int, default=20000); ap.add_argument('--proc', type=int, default=3)
    ap.add_argument('--selftest', action='store_true'); ap.add_argument('--out', default='mon7a_results.json')
    a = ap.parse_args()
    dates = build_calendar(); L = len(dates)
    H = {h: horizon_spec(dates, e) for h, e in EVALS.items()}
    # S69 月底位置：nav 索引 0＝2026-11-12 開盤；2026-11～2036-10 共 120 個月
    pos = pd.Series(np.arange(1, L + 1), index=dates)
    s69me = np.concatenate([[0], pos.groupby(dates.to_period('M')).last().loc['2026-11':'2036-10'].to_numpy()])
    assert len(s69me) == 121
    meta = dict(calendar=dict(L=L, days_per_year={int(y): int((dates.year == y).sum()) for y in range(2027, 2037)}),
                horizons={h: {k: (v if not isinstance(v, np.ndarray) else None) for k, v in hs.items() if k in ('T', 'Y', 'allow', 'yrs', 'first', 'last')} for h, hs in H.items()})
    print(json.dumps(meta, ensure_ascii=False))
    data = {}
    for col in ('V_MASK', 'V_BRIDGE'):
        df, info = load(col); data[col] = (df, info); print(col, info)
    if a.selftest:
        sys.exit(1 if selftest(dates, H, data['V_MASK'][0]) else 0)
    jobs = []; ss = np.random.SeedSequence(SEED); k = 0
    scm = scenarios(data['V_MASK'][0]); scb = scenarios(data['V_BRIDGE'][0])
    plan = [('V_MASK', scm, n_, b) for b in (21, 252, 63, 126) for n_ in scm] + [('V_BRIDGE', scb, 'I_full', 21), ('V_BRIDGE', scb, 'I_late', 21)]
    children = ss.spawn(len(plan))
    for (col, sc, name, b), child in zip(plan, children):
        jobs.append((f'{col}|{name}|b{b}', sc[name], b, a.nsim, child, H, s69me, L))
    import multiprocessing as mp
    t0 = time.time()
    with mp.get_context('fork').Pool(a.proc) as p:
        res = p.map(run_one, jobs, chunksize=1)
    for r in res: r['seed'] = f'SeedSequence({SEED}).spawn 第 {res.index(r)} 支'
    out = dict(meta=meta, inputs={c: data[c][1] for c in data}, z={str(k_): zk(k_) for k_ in KS}, seed=SEED, nsim=a.nsim,
               started_utc=dt.datetime.utcfromtimestamp(t0).isoformat(), secs=round(time.time() - t0, 1), runs={r['tag']: r for r in res})
    (HERE / a.out).write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print('done', out['secs'])
