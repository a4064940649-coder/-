#!/usr/bin/env python3
"""BENCH-01 對 GOV-02 互審的輔助計算（不是定版規格的一部分；不改 benchlib v1.2 任何行為，只 import 使用）。
一律 python3 -I -B benchmark/review_gov02_aux.py。只寫 benchmark/out/review/。只用 0050、現金利率與合成資料；不看任何候選策略報酬。
產出：
  bvol_grid_daily.csv.gz／bvol_grid_monthly.csv  σ*＝3%～30%（每 1%）B-VOL 與 B-0050 的日／月報酬（GOV-02 Q1、Q2 競爭者近似基準用）
  excess_full_calendar_example.csv               全日曆版 excess 格式示範（GOV-02 Q3）
  lw_size_power.csv、lw_mde.csv                   W1（Ledoit–Wolf HAC）水準、檢定力、最小可偵測差（C6、Q5）
  branch_trigger_rates.csv                        以 0050 衍生假想策略估 S／H1／H2／L 觸發率（C5）
  l_branch_joint.csv                              L／S／H1 分支三條件聯合通過率（GOV-02 疑點 Q2）
  checks.json                                     C2 截斷無前視、C3 成本×0/1/2、C9 敏感度（L42、週調整、2015 起次日開盤成交）、現金利率缺月影響
"""
import sys, json, math, time, glob
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import benchlib_v12 as B  # noqa: E402  （互審在 v1.2 下完成；v1.3 起固定用 v1.2 凍結程式以可重現）
sys.path.insert(0, str(HERE.parent / 'governance'))
import mtlib  # noqa: E402  （只讀 import：optimal_block_length）

OUT = HERE / 'out' / 'review'
OUT.mkdir(parents=True, exist_ok=True)
LOG = []


def log(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); LOG.append(s)


def r6(x):
    return None if x is None or (isinstance(x, float) and not math.isfinite(x)) else round(float(x), 6)


# ================================================================ 1. σ* 網格（Q1、Q2）
def grid(D, rf):
    cols = {'B0050': B.b_0050(D)['ret']}
    for s in range(3, 31):
        cols[f'BVOL{s:02d}'] = B.b_vol(D, s / 100)['ret']
    G = pd.DataFrame(cols).iloc[1:]
    G.insert(0, 'rf', rf.reindex(G.index))
    G.index.name = 'date'
    G.to_csv(OUT / 'bvol_grid_daily.csv.gz', float_format='%.10g', compression='gzip')
    M = (1 + G).groupby(G.index.to_period('M')).prod() - 1
    M.index = M.index.astype(str); M.index.name = 'month'
    M.to_csv(OUT / 'bvol_grid_monthly.csv', float_format='%.10g')
    rv = {c: r6(G[c].std(ddof=1) * math.sqrt(252)) for c in G.columns if c != 'rf'}
    log('網格：日', G.shape, '月', M.shape, '；實現年化波動', {k: rv[k] for k in ('B0050', 'BVOL05', 'BVOL10', 'BVOL15', 'BVOL18', 'BVOL20', 'BVOL25', 'BVOL30')})
    return G, rv


def excess_full_calendar(strategy_ret, bench_ret, rf, calendar, start, end):
    """全日曆版（GOV-02 Q3 提案）：市場日曆 [start,end] 每一日一列；策略缺值日 excess＝0、strategy_present＝0。
    不取代 4.5 的交集版；SPA 族群對齊用。"""
    idx = calendar[(calendar >= pd.Timestamp(start)) & (calendar <= pd.Timestamp(end))]
    s = strategy_ret.reindex(idx); b = bench_ret.reindex(idx)
    df = pd.DataFrame({'strategy_ret': s, 'benchmark_ret': b}, index=idx)
    df['strategy_present'] = s.notna().astype(int)
    df['excess'] = (s - b).where(s.notna(), 0.0)
    df['rf'] = rf.reindex(idx)
    df.index.name = 'date'
    return df


# ================================================================ 2. LW 水準／檢定力（C6、Q5）
def gen_pair(T, rho, sr_b, sr_s, vol_b, vol_s, scen, rng):
    """日報酬對 (r_s, r_b)，年化 Sharpe sr_s、sr_b（以 rf＝0 合成，故輸入即超額報酬）。"""
    n = T + 200
    z1 = rng.standard_normal(n); z2 = rho * z1 + math.sqrt(1 - rho ** 2) * rng.standard_normal(n)
    if scen == 't4':
        w = np.sqrt(rng.chisquare(4, n) / 4); z1, z2 = z1 / w / math.sqrt(2), z2 / w / math.sqrt(2)   # 共同尺度 t(4)，單位變異
    elif scen == 'ar1':
        for z in (z1, z2):
            for t in range(1, n):
                z[t] += 0.1 * z[t - 1]
        z1 /= math.sqrt(1 / (1 - 0.01)); z2 /= math.sqrt(1 / (1 - 0.01))
    elif scen == 'garch':
        h = np.empty(n); h[0] = 1.0; e = z1.copy()
        om, al, be = 0.02, 0.08, 0.90
        for t in range(1, n):
            h[t] = om + al * e[t - 1] ** 2 + be * h[t - 1]
            e[t] = math.sqrt(h[t]) * z1[t]
        s = np.sqrt(h); z1, z2 = z1 * s, z2 * s
    z1, z2 = z1[200:], z2[200:]
    mb = sr_b / math.sqrt(252) * vol_b; ms = sr_s / math.sqrt(252) * vol_s
    return ms + vol_s * z2, mb + vol_b * z1


def lw_with_lag(a, b, q):
    return B.sharpe_diff_lw(a, b, q=q)


def size_power(reps=1000, seed=7):
    rng = np.random.default_rng(seed); rows = []
    vb = 0.15 / math.sqrt(252)
    for scen in ('iid', 't4', 'ar1', 'garch'):
        for T in (1000, 1900, 4500):
            for rho in (0.7, 0.9):
                for dsr in (0.0, 0.2, 0.5):
                    rej_nw = rej_pw = 0; diffs = []; ses = []; qs = []
                    for _ in range(reps):
                        rs, rb = gen_pair(T, rho, 0.6, 0.6 + dsr, vb, vb, scen, rng)
                        r = B.sharpe_diff_lw(rs, rb)
                        rej_nw += r['p_one'] < 0.05; diffs.append(r['diff']); ses.append(r['se'])
                        if dsr == 0.0 and rho == 0.7:
                            m1, m2 = rs.mean(), rb.mean()
                            Y = np.column_stack([rs - m1, rb - m2, rs * rs - (rs * rs).mean(), rb * rb - (rb * rb).mean()])
                            q = int(math.ceil(np.median([mtlib.optimal_block_length(Y[:, j]) for j in range(4)])))
                            qs.append(q); rej_pw += lw_with_lag(rs, rb, q)['p_one'] < 0.05
                    row = dict(scenario=scen, T=T, rho=rho, true_sr_diff_ann=dsr, reps=reps, reject_rate_nw=rej_nw / reps,
                               mean_se_ann=float(np.mean(ses)) * math.sqrt(252), sd_diff_ann=float(np.std(diffs)) * math.sqrt(252),
                               nw_lag=B.nw_lag(T))
                    if qs:
                        row.update(reject_rate_pwlag=rej_pw / reps, pw_lag_median=float(np.median(qs)))
                    rows.append(row)
        log('LW 模擬完成', scen)
    df = pd.DataFrame(rows); df.to_csv(OUT / 'lw_size_power.csv', index=False, float_format='%.5f')
    return df


def mde_table(N_total=4922, n_saved=3803):
    """iid 常態漸近（Memmel 式）年化 SE 與最小可偵測年化 Sharpe 差（檢定力 80%）。p_bonf 情境：p_raw < 0.05／N_missing。"""
    from statistics import NormalDist
    nd = NormalDist(); rows = []
    n_miss = N_total - n_saved
    for T in (1000, 1900, 4500):
        for rho in (0.5, 0.7, 0.9):
            sr = 0.6 / math.sqrt(252)
            v = (2 - 2 * rho + 0.5 * (2 * sr * sr - 2 * sr * sr * rho * rho)) / T
            se = math.sqrt(v) * math.sqrt(252)
            for lab, a in (('W1 單一 α＝0.05', 0.05), (f'p_bonf 下 p_raw<0.05/{n_miss}', 0.05 / n_miss)):
                z = nd.inv_cdf(1 - a)
                rows.append(dict(T=T, rho=rho, se_ann=se, alpha_effective=a, z_crit=z, mde_ann_power80=(z + nd.inv_cdf(0.8)) * se, rule=lab))
    df = pd.DataFrame(rows); df.to_csv(OUT / 'lw_mde.csv', index=False, float_format='%.6g')
    return df


# ================================================================ 3. 分支觸發率（C5）
def branch_rates(D, rf, seed=11):
    """假想策略只由 0050 構成（不涉候選）：k×0050（k 0.4、0.7、1.0、1.3；1.3 為合成高 β，非可投資）＋ 獨立特有雜訊（年化 0、8%、15%）。
    訓練段 2008-01～(Y−1)-12，樣本外 Y～2026-11，Y＝2012…2021。"""
    rng = np.random.default_rng(seed)
    e = pd.Series(D.C, index=D.IDX).pct_change().fillna(0.0).iloc[D.t0 + 1:]
    rfs = rf.reindex(e.index)
    rows = []
    for Y in range(2012, 2022):
        tr_end = pd.Timestamp(f'{Y - 1}-12-31')
        s0050 = B.sigma_0050(D, D.IDX[D.t0], tr_end)
        for k in (0.4, 0.7, 1.0, 1.3):
            for idio in (0.0, 0.08, 0.15):
                for rep in range(3 if idio > 0 else 1):
                    noise = rng.normal(0, idio / math.sqrt(252), len(e)) if idio > 0 else 0.0
                    s = k * e + (1 - k) * rfs + noise
                    sig = float(s[s.index <= tr_end].std(ddof=1) * math.sqrt(252))
                    bv = B.b_vol(D, sig)['ret'].iloc[1:]
                    oo = s.index > tr_end
                    vr = float(s[oo].std(ddof=1) / bv[oo].std(ddof=1))
                    br = B.choose_branch(vr, sig, s0050)[0]
                    rows.append(dict(split_year=Y, k=k, idio=idio, rep=rep, sigma_star=sig, sigma_0050_train=s0050, vr_oos=vr, branch=br))
    df = pd.DataFrame(rows); df.to_csv(OUT / 'branch_trigger_rates.csv', index=False, float_format='%.5f')
    tab = df.groupby(['k', 'idio'])['branch'].value_counts(normalize=True).unstack(fill_value=0).round(3)
    log('分支觸發率（按 k、特有波動）\n' + tab.to_string())
    return df, tab


# ================================================================ 4. 三條件聯合通過率（GOV-02 疑點 Q2）
def joint_rates(reps=400, seed=3):
    rng = np.random.default_rng(seed); rows = []
    T = 1900; idx = pd.bdate_range('2019-01-01', periods=T); base = idx[0] - pd.Timedelta(days=3)
    rf = pd.Series(0.0, index=idx)
    cases = [('L', 0.08, 0.15), ('S', 0.15, 0.15), ('H1', 0.25, 0.15)]   # (分支示意, 策略年化波動, 基準年化波動)
    for lab, vs, vb in cases:
        for dsr in (0.0, 0.3, 0.6):
            for rho in (0.7,):
                c = dict(w1=0, w2=0, w3=0, joint=0)
                for _ in range(reps):
                    rs, rb = gen_pair(T, rho, 0.6, 0.6 + dsr, vb / math.sqrt(252), vs / math.sqrt(252), 'garch', rng)
                    out = B.compare(pd.Series(rs, idx), pd.Series(rb, idx), rf, base)
                    c['w1'] += out['cond_sharpe']; c['w2'] += out['cond_cagr']; c['w3'] += out['cond_mdd']; c['joint'] += out['beat']
                rows.append(dict(case=lab, vol_s=vs, vol_b=vb, true_sr_diff_ann=dsr, rho=rho, T=T, reps=reps, **{k: v / reps for k, v in c.items()}))
    df = pd.DataFrame(rows); df.to_csv(OUT / 'l_branch_joint.csv', index=False, float_format='%.4f')
    log('三條件通過率\n' + df.to_string(index=False))
    return df


# ================================================================ 5. 規格檢查（C2、C3、C5、C9、現金利率缺月）
def e50_open(D):
    fs = sorted(glob.glob(str(B.ROOT / 'raw/tsd_extra/daily/*/*.parquet')))
    d = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'open', 'close']) for f in fs])
    d = d[d['code'] == '0050']; d['date'] = pd.to_datetime(d['date'])
    d = d.drop_duplicates('date').set_index('date').sort_index()
    ratio = (d['open'] / d['close']).reindex(D.IDX)
    return (pd.Series(D.C, index=D.IDX) * ratio).to_numpy(float)


def simulate_open(D, targets, t0, O):
    """敏感度用：判斷日 d → d+1 開盤成交（停牌順延）。成交日：前收→開盤用舊權重，開盤調整後→收盤用新權重；現金整日計息。"""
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
    NAV, x = float(B.CAPITAL), 0.0; nav = [NAV]
    for t in range(t0 + 1, T):
        if t in ex:
            g1 = O[t] / C[t - 1]; g2 = C[t] / O[t]
            E = NAV * x * g1; K = NAV * (1 - x) * (1 + rf[t]); NAV = E + K; x = E / NAV
            w = ex[t]; V = abs(w - x) * NAV; NAV -= B.etf_trade_cost(V, 1 if w > x else -1); x = w
            E = NAV * x * g2; K = NAV * (1 - x); NAV = E + K; x = E / NAV
        else:
            E = NAV * x * (C[t] / C[t - 1]); K = NAV * (1 - x) * (1 + rf[t]); NAV = E + K; x = E / NAV
        nav.append(NAV)
    return pd.Series(nav, index=IDX[t0:]).pct_change().iloc[1:]


def risk_match(s, b):
    """C5 建議增報：波動比、下行波動比、β、最大回撤比。"""
    dn = lambda x: math.sqrt(np.mean(np.minimum(x, 0) ** 2)) * math.sqrt(252)
    nav = lambda x: pd.Series(1 + np.asarray(x, float)).cumprod()
    mdd = lambda x: float((nav(x) / nav(x).cummax() - 1).min())
    beta = float(np.cov(s, b)[0, 1] / np.var(b, ddof=1))
    return dict(vol_ratio=float(s.std() / b.std()), downside_vol_ratio=dn(s) / dn(b), beta=beta, mdd_ratio=mdd(s) / mdd(b))


def checks(D, rf):
    out = {}
    base = D.IDX[D.t0]
    # C2 截斷：每個判斷日只給到 d 的資料，重算 σ̂ 與 w
    full = B.realized_vol(D.IDX, D.e50)
    mx = 0.0
    for d in D.dec:
        e_tr = D.e50[D.e50.index <= D.IDX[d]]
        v = B.realized_vol(D.IDX[:d + 1], e_tr)[d]
        mx = max(mx, abs(v - full[d]))
    out['C2_truncation_max_abs_diff_sigma'] = mx
    out['C2_n_decisions'] = int(len(D.dec))
    # C3 成本 ×0／×1／×2
    c3 = {}
    for nm, f in (('BVOL15', lambda m: B.b_vol(D, 0.15, cost_mult=m)), ('B0050', lambda m: B.b_0050(D, cost_mult=m))):
        r = {m: f(m) for m in (0.0, 1.0, 2.0)}
        cg = {m: B.metrics(r[m]['ret'].iloc[1:], rf, base)['cagr'] for m in r}
        c3[nm] = dict(cagr_x0=cg[0.0], cagr_x1=cg[1.0], cagr_x2=cg[2.0], drag_x1=cg[0.0] - cg[1.0], drag_x2_minus_x1=cg[1.0] - cg[2.0],
                      total_cost_x1=float(r[1.0]['cost'].sum()), total_cost_x2=float(r[2.0]['cost'].sum()))
    out['C3_cost_scaling'] = c3
    # C9 敏感度（只報告）：L42、週調整、2015 起次日開盤成交
    c9 = {}
    for tv in (0.10, 0.15, 0.20):
        nm = f'BVOL{int(tv * 100)}'
        c9[f'{nm}_L42'] = B.metrics(B.b_vol(D, tv, L=42)['ret'].iloc[1:], rf, base)
        vol = B.realized_vol(D.IDX, D.e50)
        s = pd.Series(np.arange(len(D.IDX)), index=D.IDX)
        wk = s.groupby(D.IDX.to_period('W-FRI')).max().to_numpy()
        wk = np.array([int(x) for x in wk if x >= D.t0 and x < len(D.IDX) - 1])
        w = B.vol_target_weights(vol, np.unique(np.r_[D.t0, wk]), tv)
        c9[f'{nm}_weekly'] = B.metrics(B.simulate(D.IDX, D.C, D.TRADED, D.rf, w, t0=D.t0)['ret'].iloc[1:], rf, base)
    O = e50_open(D)
    t15 = int(np.searchsorted(D.IDX.values, np.datetime64('2014-12-31'), 'left'))
    D15 = B.Data(D.IDX[t15])
    for tv in (0.10, 0.15, 0.20):
        nm = f'BVOL{int(tv * 100)}'
        w = B.vol_target_weights(B.realized_vol(D15.IDX, D15.e50), D15.dec, tv)
        r_open = simulate_open(D15, w, D15.t0, O)
        r_close = B.simulate(D15.IDX, D15.C, D15.TRADED, D15.rf, w, t0=D15.t0)['ret'].iloc[1:]
        c9[f'{nm}_from2015_close_t1'] = B.metrics(r_close, rf, D15.IDX[D15.t0])
        c9[f'{nm}_from2015_open_t1'] = B.metrics(r_open, rf, D15.IDX[D15.t0])
    out['C9_sensitivity'] = {k: {kk: r6(vv) for kk, vv in v.items() if kk != 'yearly'} for k, v in c9.items()}
    # C5 風險匹配增報（示範：B-0050 vs B-VOL15、B-STATIC15 vs B-VOL15）
    b15 = B.b_vol(D, 0.15)['ret'].iloc[1:]
    out['C5_risk_match_demo'] = {
        'B0050_vs_BVOL15': risk_match(B.b_0050(D)['ret'].iloc[1:].to_numpy(), b15.to_numpy()),
        'BSTATIC15_vs_BVOL15': risk_match(B.b_static(D, B.b_static_match(D, 0.15))['ret'].iloc[1:].to_numpy(), b15.to_numpy())}
    # 現金利率缺月（2025-12 起沿用 2025-11）影響
    o = B.b_vol(D, 0.15); m = (o.index >= '2025-12-01')
    cash_w = float((1 - o['x'][m]).mean())
    out['rf_gap'] = dict(window='2025-12-01～2026-11-20', rate_used=float(D.rm.iloc[-1]), mean_cash_weight_BVOL15=cash_w,
                         impact_pp_per_year_if_true_rate_off_by_25bp=cash_w * 0.25, impact_pp_per_year_if_off_by_50bp=cash_w * 0.5,
                         land_bank_note='GOV-01 G05：土地銀行同欄 2025-12～2026-11 一年期機動 1.70 不變，與沿用值相同')
    return out


def main():
    t0 = time.time()
    D = B.Data(); rf = pd.Series(D.rf, index=D.IDX)
    log('BENCH-01 互審輔助計算', time.strftime('%Y-%m-%d %H:%M:%S'), 'benchlib v1.2（未改動）')
    G, rv = grid(D, rf)
    ex = excess_full_calendar(G['B0050'][G.index >= '2015-01-05'], G['BVOL15'], rf, D.IDX, '2014-12-01', '2015-01-31')
    ex.to_csv(OUT / 'excess_full_calendar_example.csv', float_format='%.10g')
    ck = checks(D, rf); log('checks', json.dumps(ck, ensure_ascii=False)[:2000])
    br, tab = branch_rates(D, rf)
    jr = joint_rates()
    mde = mde_table(); log('MDE\n' + mde.to_string(index=False))
    sp = size_power(); log('LW 水準／檢定力\n' + sp.to_string(index=False))
    summary = dict(grid_realized_vol=rv, checks=ck, branch_rates=tab.reset_index().to_dict(orient='records'))
    json.dump(summary, open(OUT / 'checks.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=float)
    log(f'完成 {time.time() - t0:.0f}s')
    (OUT / 'run_log.txt').write_text('\n'.join(LOG) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
