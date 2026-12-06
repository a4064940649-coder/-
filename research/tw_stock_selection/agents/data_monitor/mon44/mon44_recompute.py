#!/usr/bin/env python3
"""MON-44 獨立重算 MIX-01（不 import mixlib／run／任何研究員程式）。python3 -I -B mon44_recompute.py
規則依 agents/mix01/PREREG.txt 文字自寫：日曆聯集＋前值帶、閒置 0050 重建（4.1 式）、本體 r'、6 權重法、月底再平衡、成本、K1～K6、DSR、
相關、風險貢獻、描述格、勘誤敏感度、官方替代版。輸出到 stdout 與本資料夾 *.csv。"""
import math, json, sys
from pathlib import Path
from statistics import NormalDist
import numpy as np
import pandas as pd

AG = Path('/home/user/-/research/tw_stock_selection/agents')
OUT = AG / 'data_monitor' / 'mon44'
ANN = 245
T0 = pd.Timestamp('2007-12-31'); TEND = pd.Timestamp('2026-10-22'); TREND = pd.Timestamp('2019-03-31')
SEG = {'train': ('2008-01-01', '2019-03-31'), 'valid': ('2019-04-01', '2026-10-31'), 'full': ('2008-01-01', '2026-10-31')}

# 成分定義（照 SELECTION 第二節表格自抄）
C = [  # key, dir, col, col2, own0050, kind, cell, cost
    ('S1', 'swing01', 'E_M40', 'E_M40_x2', '0050', 'e50', 'E_M40', 0.006),
    ('S2', 'swing02', 'EI40X', 'EI40X_x2', '0050', 'e50', 'EI40X', 0.006),
    ('N1', 'new01', 'nav_strict', 'nav_x2', 'e50', 'inv', None, 0.0065),
    ('N3', 'new03', 'NDX_K5', 'NDX_K5_x2', '0050', 'e50', 'NDX_K5', 0.006),
    ('N4', 'new04', 'FIRST_H20', 'FIRST_H20_x2', 'e50', 'e50', None, 0.006),
    ('N5', 'new05', 'sel_strict', 'sel_x2', 'e50', 'dep', None, 0.006),
    ('N6', 'new06', 'GAPUP', 'GAPUP__x2', 'E50', 'tim', None, 0.002),
    ('N7', 'new07', 'MULTI_H120', 'MULTI_H120_x2', 'e50', 'e50', None, 0.006),
    ('N9', 'new09', 'sel_strict', 'sel_x2', 'e50', 'e50', None, 0.006),
]
KEYS = [c[0] for c in C]
ALT = {'S2': ('EI40X_cash', 'zero'), 'N4': ('FIRST_H20_cash', 'zero'), 'N7': ('MULTI_H120_cash', 'zero'), 'N9': ('sel_idle_dep', 'dep')}


def rd(p):
    d = pd.read_csv(p); c0 = d.columns[0]
    d[c0] = pd.to_datetime(d[c0]); return d.set_index(c0).sort_index()


raw = {c[0]: rd(AG / c[1] / 'nav_main.csv.gz') for c in C}
ref = rd(AG / 'new09' / 'nav_main.csv.gz')
cal = set(ref.index)
for d in raw.values():
    cal |= set(d.index)
IDX = pd.DatetimeIndex(sorted(x for x in cal if T0 <= x <= TEND))
T = len(IDX)


def onidx(s):
    s = s.dropna()
    return s.reindex(s.index.union(IDX)).ffill().reindex(IDX)


E50 = onidx(ref['e50']); DEP = onidx(ref['cash'])
r50 = E50.pct_change().fillna(0).to_numpy(); rdep = DEP.pct_change().fillna(0).to_numpy()
start = {}; NAV = {}; NAV2 = {}; OWN = {}
for k, d, col, col2, o50, kind, cell, cst in C:
    start[k] = max(raw[k][col].dropna().index[0], T0)
    NAV[k] = onidx(raw[k][col]).where(IDX >= start[k]); NAV2[k] = onidx(raw[k][col2]).where(IDX >= start[k]); OWN[k] = onidx(raw[k][o50])
GW = onidx(raw['N6']['GAPUP__w']).fillna(0).to_numpy()


def recon(k, idxser, cb, cs):
    d = [c for c in C if c[0] == k][0]
    t = pd.read_csv(AG / d[1] / 'trades_main.csv.gz')
    if d[6]:
        t = t[t['cell'] == d[6]]
    nav = NAV[k].to_numpy(); I = idxser.to_numpy()
    ent = IDX.searchsorted(pd.to_datetime(t['ent_date']).values)
    exd = pd.to_datetime(t['exit_date'])
    ex = IDX.searchsorted(exd.fillna(pd.Timestamp('2100-01-01')).values)
    outf = np.zeros(T + 1); inf_ = np.zeros(T + 1); cnt = np.zeros(T + 2)
    for e, x, co, pr in zip(ent, ex, t['cost'].to_numpy(float), t['proceeds'].to_numpy(float)):
        outf[min(e, T)] += co; inf_[min(x, T)] += pr; cnt[min(e, T)] += 1; cnt[min(x, T)] -= 1
    nop = np.cumsum(cnt)[:T]
    f = np.full(T, np.nan); i0 = int(np.flatnonzero(np.isfinite(nav))[0])
    v = nav[i0]
    f[i0] = 1.0 if nop[i0] == 0 else min(1, max(0, 1 - outf[i0] / nav[i0]))
    for i in range(i0 + 1, T):
        R = I[i] / I[i - 1]
        net = inf_[i] - outf[i]
        net = net * (1 - cb) if net > 0 else net * (1 + cs)
        v = v * R + net * math.sqrt(R)
        if nop[i] <= 0:
            v = nav[i]
        v = min(max(v, 0.0), nav[i]); f[i] = v / nav[i]
    info = dict(n_trades=len(t), n_null_exit=int(exd.isna().sum()), ent_not_in_cal=int((~pd.to_datetime(t['ent_date']).isin(IDX)).sum()),
                exit_not_in_cal=int((~exd.dropna().isin(IDX)).sum()))
    return f, info


F = {}; BODY = {}; BODY2 = {}; RINFO = {}; R0 = {}; R02 = {}; RALT = {}
for k, d, col, col2, o50, kind, cell, cst in C:
    r = NAV[k].pct_change().to_numpy(); r2 = NAV2[k].pct_change().to_numpy()
    live = (IDX > start[k])
    r = np.where(live, r, np.nan); r2 = np.where(live, r2, np.nan)
    R0[k] = r; R02[k] = r2
    if kind == 'e50':
        f, RINFO[k] = recon(k, OWN[k], 0.0009, 0.0019)
        ro50 = OWN[k].pct_change().to_numpy()
        fl = np.r_[np.nan, f[:-1]]
        b = r - fl * (ro50 - rdep); b2 = r2 - fl * (ro50 - rdep)
        if k in ALT:
            ra = onidx(raw[k][ALT[k][0]]).pct_change().to_numpy(); ra = np.where(live, ra, np.nan)
            RALT[k] = dict(official=ra, recon=r - fl * (ro50 - (0 if ALT[k][1] == 'zero' else rdep)),
                           sub=(ra + fl * rdep) if ALT[k][1] == 'zero' else ra)
    elif kind == 'inv':
        f = (1 - onidx(raw[k]['invested'])).clip(0, 1).to_numpy(); b, b2 = r, r2
    elif kind == 'dep':
        f, RINFO[k] = recon(k, DEP, 0, 0); b, b2 = r, r2
    else:
        f = np.zeros(T); b, b2 = r, r2
    F[k] = np.where(IDX >= start[k], f, np.nan); BODY[k] = b; BODY2[k] = b2
Bdf = pd.DataFrame(BODY, IDX); B2df = pd.DataFrame(BODY2, IDX); Fdf = pd.DataFrame(F, IDX)

# ---------------- 對照研究員 bodies.csv.gz
bo = pd.read_csv(AG / 'mix01' / 'bodies.csv.gz', parse_dates=['date']).set_index('date')
full = {'S1': 'S1_SWING01_E_M40', 'S2': 'S2_SWING02_EI40X', 'N1': 'N1_NEW01_P101_TP120', 'N3': 'N3_NEW03_NDX_K5', 'N4': 'N4_NEW04_FIRST_H20',
        'N5': 'N5_NEW05_A_T20', 'N6': 'N6_NEW06_GAPUP', 'N7': 'N7_NEW07_MULTI_H120', 'N9': 'N9_NEW09_FIRST_H20'}
print('=== 拆分比對 bodies.csv.gz（日曆', T, '日', IDX[0].date(), '～', IDX[-1].date(), '；研究員檔', len(bo), '列；日期相同', bo.index.equals(IDX), '）')
rows = []
for k in KEYS:
    a = bo[f'idle_frac|{full[k]}'].to_numpy(); b = bo[f'body|{full[k]}'].to_numpy(); b2 = bo[f'body_x2|{full[k]}'].to_numpy()
    df = np.nanmax(np.abs(a - F[k])); db = np.nanmax(np.abs(b - BODY[k])); db2 = np.nanmax(np.abs(b2 - BODY2[k]))
    nanm = int((np.isnan(a) != np.isnan(F[k])).sum() + (np.isnan(b) != np.isnan(BODY[k])).sum())
    avgstock = float(np.nanmean(1 - F[k]))
    rows.append(dict(comp=k, max_abs_diff_f=df, max_abs_diff_body=db, max_abs_diff_body_x2=db2, nan_mismatch=nanm, avg_stock_frac=avgstock, **RINFO.get(k, {})))
    print(f'{k} f 差 {df:.2e} 本體差 {db:.2e} ×2 差 {db2:.2e} NaN 不符 {nanm} 平均股票部位 {avgstock*100:.2f}% {RINFO.get(k, "")}')
pd.DataFrame(rows).to_csv(OUT / 'split_compare.csv', index=False)


# ---------------- 成績單
nd = NormalDist()


def dsr(sh, n, N, sk, ku, srv=0.25):
    s = sh / math.sqrt(ANN); v = srv / ANN; g = 0.5772156649
    em = math.sqrt(v) * ((1 - g) * nd.inv_cdf(1 - 1 / N) + g * nd.inv_cdf(1 - 1 / (N * math.e))) if N > 1 else 0
    return nd.cdf((s - em) * math.sqrt(n - 1) / math.sqrt(max(1e-12, 1 - sk * s + (ku - 1) / 4 * s * s)))


def stat(nav, seg, N=4579):
    nav = pd.Series(nav, IDX).dropna() if not isinstance(nav, pd.Series) else nav.dropna()
    a, b = map(pd.Timestamp, SEG[seg] if isinstance(seg, str) else seg)
    w = nav.index[(nav.index >= a) & (nav.index <= b)]
    pre = nav.index[nav.index < w[0]]
    s = nav.loc[(pre[-1] if len(pre) else w[0]):w[-1]]
    r = s.pct_change().iloc[1:]; n = len(r); g = float((1 + r).prod())
    sd = r.std(ddof=1); sh = r.mean() / sd * math.sqrt(ANN)
    return dict(CAGR=g ** (ANN / n) - 1, sharpe=sh, maxDD=float((s / s.cummax() - 1).min()), vol=sd * math.sqrt(ANN), n=n,
                dsr=dsr(sh, n, N, r.skew(), r.kurt() + 3), dsr4590=dsr(sh, n, 4590, r.skew(), r.kurt() + 3))


# ---------------- 權重法
def twin(R, cols):
    st = max(R[c].first_valid_index() for c in cols)
    return R.loc[(R.index > st) & (R.index <= TREND), cols].dropna()


def w_ew(cols, R):
    return pd.Series(1 / len(cols), cols)


def w_iv(cols, R):
    s = twin(R, cols).std(ddof=1); return (1 / s) / (1 / s).sum()


def w_erc(cols, R):
    # 自寫：循環座標法（Griveau-Billion 等）解 x_i (Σx)_i = 1/n，再正規化；與 scipy L-BFGS-B 不同演算法
    S = twin(R, cols).cov().to_numpy() * ANN; n = len(cols); x = 1 / np.sqrt(np.diag(S))
    for _ in range(20000):
        x0 = x.copy()
        for i in range(n):
            c = S[i] @ x - S[i, i] * x[i]
            x[i] = (-c + math.sqrt(c * c + 4 * S[i, i] / n)) / (2 * S[i, i])
        if np.max(np.abs(x - x0)) < 1e-15:
            break
    return pd.Series(x / x.sum(), cols)


def w_mv(cols, R, cap=0.4):
    # 自寫：投影梯度（單純形∩上限）求最小變異
    S = twin(R, cols).cov().to_numpy() * ANN; n = len(cols); cap = max(cap, 1 / n)
    def proj(y):
        lo, hi = y.min() - cap - 1, y.max() + 1
        for _ in range(200):
            m = (lo + hi) / 2
            if np.clip(y - m, 0, cap).sum() > 1:
                lo = m
            else:
                hi = m
        return np.clip(y - (lo + hi) / 2, 0, cap)
    w = np.full(n, 1 / n); L = np.linalg.eigvalsh(S).max() * 2
    for _ in range(200000):
        w2 = proj(w - 2 * S @ w / L)
        if np.max(np.abs(w2 - w)) < 1e-14:
            w = w2; break
        w = w2
    return pd.Series(w, cols)


METH = {'W1_EW': (w_ew, None), 'W2_INVVOL': (w_iv, None), 'W3_ERC': (w_erc, None), 'W4_MINVAR40': (w_mv, None),
        'W5_EW_IDLE_GAPUP': (w_ew, 'g'), 'W6_EW_IDLE_0050': (w_ew, 'one')}
RB = np.zeros(T, bool)
mon = IDX.to_period('M')
for i in range(T):
    RB[i] = (i == T - 1) or (mon[i] != mon[i + 1])
RB[0] = True


def wtab(meth, cols, R, st):
    fn = METH[meth][0]; out = {}
    for s in sorted({st[c] for c in cols}):
        cs = [c for c in cols if st[c] <= s]; out[s] = fn(cs, R)
    return out


def sim(R, Fd, cols, tab, cost, st, ov=None, cm=1.0):
    K = len(cols)
    Rv = np.nan_to_num(R[cols].to_numpy(float)); Fv = np.nan_to_num(Fd[cols].to_numpy(float))
    cr = np.array([cost[c] for c in cols]); n6 = np.array([c == 'N6' for c in cols])
    g = GW if ov == 'g' else (np.ones(T) if ov == 'one' else np.zeros(T))
    ex = (r50 - rdep) if ov else np.zeros(T)
    keys = sorted(tab)
    def tg(i):
        k = [s for s in keys if s <= IDX[i]][-1]; w = tab[k]
        return np.array([w.get(c, 0.0) for c in cols])
    nav = np.empty(T); nav[0] = 1e7; a = tg(0); H = g[0] * a @ Fv[0]
    A = np.zeros((T, K)); A[0] = a; con = np.zeros((T, K)); rbc = np.zeros(T); ovc = np.zeros(T); tov = np.zeros(T)
    for i in range(1, T):
        re = Rv[i] + g[i - 1] * Fv[i - 1] * ex[i]
        p = a @ re; con[i] = a * re
        nav[i] = nav[i - 1] * (1 + p); a = a * (1 + re) / (1 + p)
        Hn = g[i] * a @ Fv[i]
        if ov:
            c = 0.002 * cm * abs(Hn - H); ovc[i] = c; nav[i] *= 1 - c
        H = Hn
        if RB[i]:
            t = tg(i); ce = np.where(n6, 0.002 * GW[i], cr * (1 - Fv[i]))
            c = cm * np.abs(t - a) @ ce; rbc[i] = c; tov[i] = np.abs(t - a).sum(); nav[i] *= 1 - c; a = t
            H = g[i] * a @ Fv[i]
        A[i] = a
    return dict(nav=pd.Series(nav, IDX), A=pd.DataFrame(A, IDX, cols), con=pd.DataFrame(con, IDX, cols), rbc=rbc, ovc=ovc, tov=tov)


cost = {c[0]: c[7] for c in C}
NM = pd.read_csv(AG / 'mix01' / 'nav_mix.csv.gz', parse_dates=['date']).set_index('date')
RES = json.load(open(AG / 'mix01' / 'results.json'))
bench = {s: stat(E50, s) for s in SEG}
print('\n=== 0050 含息（new09 e50）：', {s: (round(v['CAGR'] * 100, 4), round(v['sharpe'], 4), round(v['maxDD'] * 100, 3)) for s, v in bench.items()})
sims = {}; rows = []
yrs = (IDX[-1] - IDX[0]).days / 365.25
for m in METH:
    tab = wtab(m, KEYS, Bdf, start)
    s1 = sim(Bdf, Fdf, KEYS, tab, cost, start, METH[m][1]); s2 = sim(B2df, Fdf, KEYS, tab, cost, start, METH[m][1], 2.0)
    sims[m] = (s1, s2, tab)
    d1 = np.max(np.abs(s1['nav'].to_numpy() / NM[m].to_numpy() - 1)); d2 = np.max(np.abs(s2['nav'].to_numpy() / NM[m + '_x2'].to_numpy() - 1))
    st = {s: stat(s1['nav'], s) for s in SEG}; st2 = stat(s2['nav'], 'valid')
    # 研究員 weights
    wr = RES['methods'][m]['weights']; wdiff = 0.0
    for d, ws in wr.items():
        for kk, vv in ws.items():
            short = kk.split('_')[0]
            wdiff = max(wdiff, abs(tab[pd.Timestamp(d)][short] - vv))
    v = st['valid']; b = bench['valid']
    K = dict(K1=v['sharpe'] > b['sharpe'], K2=v['maxDD'] >= b['maxDD'] + 0.10, K3=v['CAGR'] >= b['CAGR'] - 0.05)
    K['K4'] = st2['sharpe'] > b['sharpe'] and st2['maxDD'] >= b['maxDD'] + 0.10 and st2['CAGR'] >= b['CAGR'] - 0.05
    rows.append(dict(method=m, nav_max_rel_diff=d1, nav_x2_max_rel_diff=d2, weight_max_abs_diff=wdiff,
                     train_cagr=st['train']['CAGR'], train_sh=st['train']['sharpe'], train_mdd=st['train']['maxDD'],
                     valid_cagr=v['CAGR'], valid_sh=v['sharpe'], valid_mdd=v['maxDD'], valid_vol=v['vol'], valid_dsr=v['dsr'], valid_dsr4590=v['dsr4590'],
                     full_cagr=st['full']['CAGR'], x2_valid_cagr=st2['CAGR'], x2_valid_sh=st2['sharpe'], x2_valid_mdd=st2['maxDD'],
                     reb_cost_per_yr=s1['rbc'].sum() / yrs, ov_cost_per_yr=s1['ovc'].sum() / yrs, turnover_per_yr=s1['tov'].sum() / yrs, **K))
    print(f"{m:17s} 淨值差 {d1:.2e} ×2 差 {d2:.2e} 權重差 {wdiff:.1e} | 訓 {st['train']['CAGR']*100:6.2f}% Sh {st['train']['sharpe']:.4f} | 驗 {v['CAGR']*100:6.2f}% "
          f"Sh {v['sharpe']:.4f} MDD {v['maxDD']*100:6.2f}% DSR {v['dsr']:.4f}/{v['dsr4590']:.4f} | ×2 {st2['CAGR']*100:5.2f}% Sh {st2['sharpe']:.3f} MDD {st2['maxDD']*100:.2f}% "
          f"| 全 {st['full']['CAGR']*100:5.2f}% | 換手 {s1['tov'].sum()/yrs:.3f} 再平衡 {s1['rbc'].sum()/yrs*100:.3f}% overlay {s1['ovc'].sum()/yrs*100:.3f}% | {K}")
pd.DataFrame(rows).to_csv(OUT / 'methods_recompute.csv', index=False)
sel = max(rows, key=lambda x: x['train_sh'])['method']
print('選中（訓練 Sharpe 最高）：', sel)

# ---------------- K6
s1 = sims[sel][0]
vm = (IDX >= pd.Timestamp(SEG['valid'][0])) & (IDX <= pd.Timestamp(SEG['valid'][1]))
cb = s1['con'].loc[vm].sum().sort_values(ascending=False)
print('驗證段報酬貢獻（Σ a(t−1)×r）：', ' '.join(f'{k} {v*100:+.3f}%' for k, v in cb.items()))
for drop in cb.index[:2]:
    cols = [c for c in KEYS if c != drop]
    tab = wtab(sel, cols, Bdf, start); d1 = sim(Bdf, Fdf, cols, tab, cost, start, METH[sel][1]); d2 = sim(B2df, Fdf, cols, tab, cost, start, METH[sel][1], 2.0)
    v = stat(d1['nav'], 'valid'); v2 = stat(d2['nav'], 'valid')
    print(f'K6 拿掉 {drop}：驗證 {v["CAGR"]*100:.2f}% Sh {v["sharpe"]:.3f} MDD {v["maxDD"]*100:.2f}% | ×2 {v2["CAGR"]*100:.2f}%')

# ---------------- 風險貢獻、報酬貢獻
for m in ('W3_ERC', 'W1_EW'):
    s = sims[m][0]
    for seg in ('train', 'valid'):
        msk = (IDX >= pd.Timestamp(SEG[seg][0])) & (IDX <= pd.Timestamp(SEG[seg][1]))
        w = s['A'].loc[msk, KEYS].mean().to_numpy(); S = Bdf.loc[msk, KEYS].fillna(0).cov().to_numpy()
        rc = w * (S @ w) / (w @ S @ w); rr = s['con'].loc[msk].sum()
        print(f'{m} {seg} 風險貢獻 ' + ' '.join(f'{k} {x*100:.1f}%' for k, x in zip(KEYS, rc)) + ' | 報酬貢獻 ' + ' '.join(f'{k} {rr[k]*100:+.2f}%' for k in KEYS))

# ---------------- 相關
Rall = Bdf.copy(); Rall['0050'] = r50
sg = rd(AG / 'long_base_v3' / 'base_daily_v3.csv.gz')['navC']
sgi = sg.reindex(sg.index.union(IDX)).bfill(limit=1).reindex(IDX).ffill()
Rall['SURGE'] = sgi.pct_change().where(IDX > pd.Timestamp('2008-01-02'))
for seg in ('train', 'valid'):
    msk = (IDX >= pd.Timestamp(SEG[seg][0])) & (IDX <= pd.Timestamp(SEG[seg][1]))
    cm = Rall.loc[msk].corr(min_periods=60)
    cm.round(4).to_csv(OUT / f'corr_{seg}.csv')
    ro = pd.DataFrame({k: R0[k] for k in KEYS}, IDX).loc[msk].corrwith(pd.Series(r50, IDX).loc[msk])
    print(f'{seg} 本體 vs 0050：' + ' '.join(f'{k} {cm.loc[k, "0050"]:.2f}' for k in KEYS) + ' | 原淨值 vs 0050：' + ' '.join(f'{k} {ro[k]:.2f}' for k in KEYS))
    print(f'   S1–S2 {cm.loc["S1","S2"]:.2f} N3–N7 {cm.loc["N3","N7"]:.2f} N3–SURGE {cm.loc["N3","SURGE"]:.2f} N7–SURGE {cm.loc["N7","SURGE"]:.2f}')
low = []
for k in KEYS:
    msk = (IDX > start[k]) & (IDX <= TREND)
    x = pd.concat([Bdf[k], pd.Series(r50, IDX)], axis=1).loc[msk].dropna()
    if x.iloc[:, 0].corr(x.iloc[:, 1]) < 0.5:
        low.append(k)
print('低相關子集合：', low)
for m in METH:
    s = sims[m][0]['nav'].pct_change()
    print(f'{m} vs SURGE 相關 訓練 {s.loc[(IDX>=pd.Timestamp(SEG["train"][0]))&(IDX<=TREND)].corr(Rall["SURGE"]):.2f} 驗證 {s.loc[vm].corr(Rall["SURGE"]):.2f}')

# ---------------- 描述格
BS = Bdf.copy(); BS['SURGE'] = Rall['SURGE']; BS2 = B2df.copy(); BS2['SURGE'] = Rall['SURGE']; FS = Fdf.copy(); FS['SURGE'] = 0.0
stS = dict(start); stS['SURGE'] = T0; cS = dict(cost); cS['SURGE'] = 0.006
for nm, (R1, R2, Fx, cols, stx, cx, meth) in {
        'D1_main_plus_SURGE': (BS, BS2, FS, KEYS + ['SURGE'], stS, cS, sel),
        'D2_low_corr_subset': (Bdf, B2df, Fdf, low, start, cost, sel),
        'D3_unsplit_EW': (pd.DataFrame(R0, IDX), pd.DataFrame(R02, IDX), Fdf, KEYS, start, cost, 'W1_EW')}.items():
    tab = wtab(meth, cols, R1, stx)
    x1 = sim(R1, Fx, cols, tab, cx, stx); x2 = sim(R2, Fx, cols, tab, cx, stx, None, 2.0)
    d = np.max(np.abs(x1['nav'].to_numpy() / NM[nm].to_numpy() - 1))
    a = {s: stat(x1['nav'], s) for s in SEG}; v2 = stat(x2['nav'], 'valid')
    print(f'{nm} 淨值差 {d:.2e} | 訓 {a["train"]["CAGR"]*100:.2f}% 驗 {a["valid"]["CAGR"]*100:.2f}% Sh {a["valid"]["sharpe"]:.3f} MDD {a["valid"]["maxDD"]*100:.2f}% 全 {a["full"]["CAGR"]*100:.2f}% ×2 驗 {v2["CAGR"]*100:.2f}%')

# ---------------- 勘誤敏感度（分段常數漂移）
ED = {'N1': {'train': 0.08, 'valid': -0.37}, 'N5': {'train': -0.24, 'valid': -0.05}, 'N9': {'train': 0.0, 'valid': 0.12}}


def errata(B):
    B = B.copy()
    for k, dl in ED.items():
        for seg in ('train', 'valid'):
            if dl[seg] == 0:
                continue
            msk = (IDX >= pd.Timestamp(SEG[seg][0])) & (IDX <= pd.Timestamp(SEG[seg][1]))
            r = B.loc[msk, k]; n = r.notna().sum(); cg = float((1 + r.fillna(0)).prod()) ** (ANN / n) - 1
            adj = ((1 + cg + dl[seg] / 100) / (1 + cg)) ** (1 / ANN) - 1
            B.loc[msk, k] = (1 + r) * (1 + adj) - 1
    return B


BE = errata(Bdf); BE2 = errata(B2df)
for m in ('W3_ERC', 'W1_EW'):
    tab = wtab(m, KEYS, BE, start); e1 = sim(BE, Fdf, KEYS, tab, cost, start, METH[m][1])
    a = stat(e1['nav'], 'valid'); t = stat(e1['nav'], 'train')
    print(f'勘誤後 {m}：訓 {t["CAGR"]*100:.2f}% 驗 {a["CAGR"]*100:.2f}% Sh {a["sharpe"]:.3f} MDD {a["maxDD"]*100:.2f}%；權重 ' +
          ' '.join(f'{k}:{v:.3f}' for k, v in tab[max(tab)].items()))
    # 各成分本體分段年化變動
for k in ED:
    for seg in ('train', 'valid'):
        a0 = stat((1 + Bdf[k].fillna(0)).cumprod().where(IDX >= start[k]), seg)['CAGR']; a1 = stat((1 + BE[k].fillna(0)).cumprod().where(IDX >= start[k]), seg)['CAGR']
        print(f'   勘誤漂移 {k} {seg} {a0*100:.3f}→{a1*100:.3f}（{(a1-a0)*100:+.3f}）')

# ---------------- 官方替代版
BA = Bdf.copy()
for k, v in RALT.items():
    BA[k] = v['sub']
    nr = pd.Series(1 + np.nan_to_num(v['recon']), IDX).cumprod(); no = pd.Series(1 + np.nan_to_num(v['official']), IDX).cumprod()
    print(f'官方替代 {k}：重建 訓 {stat(nr.where(IDX>=start[k]),"train")["CAGR"]*100:.2f}% 驗 {stat(nr,"valid")["CAGR"]*100:.2f}% | 官方 訓 '
          f'{stat(no.where(IDX>=start[k]),"train")["CAGR"]*100:.2f}% 驗 {stat(no,"valid")["CAGR"]*100:.2f}% | 日相關 {pd.Series(v["recon"]).corr(pd.Series(v["official"])):.3f}')
for m in ('W3_ERC', 'W1_EW'):
    tab = wtab(m, KEYS, BA, start); a1 = sim(BA, Fdf, KEYS, tab, cost, start)
    a = stat(a1['nav'], 'valid'); t = stat(a1['nav'], 'train')
    print(f'官方替代版 {m}：訓 {t["CAGR"]*100:.2f}% 驗 {a["CAGR"]*100:.2f}% Sh {a["sharpe"]:.3f} MDD {a["maxDD"]*100:.2f}%')

# ---------------- 成分本體／原淨值成績
print('\n=== 成分本體／原淨值')
for k in KEYS:
    nb = pd.Series(1 + np.nan_to_num(BODY[k]), IDX).cumprod().where(IDX >= start[k]); no = NAV[k]
    if start[k] > pd.Timestamp('2008-01-02'):
        segs = {'train': ('2014-05-01', '2019-03-31'), 'valid': SEG['valid'], 'full': ('2014-05-01', '2026-10-31')}
    else:
        segs = SEG
    sb = {s: stat(nb, segs[s]) for s in segs}; so = {s: stat(no, segs[s]) for s in segs}
    print(f'{k} 本體 {sb["train"]["CAGR"]*100:6.2f}/{sb["valid"]["CAGR"]*100:6.2f}/{sb["full"]["CAGR"]*100:6.2f}（驗 Sh {sb["valid"]["sharpe"]:.2f} MDD {sb["valid"]["maxDD"]*100:.1f}%）'
          f' 原 {so["train"]["CAGR"]*100:6.2f}/{so["valid"]["CAGR"]*100:6.2f}/{so["full"]["CAGR"]*100:6.2f}')
pd.DataFrame({'date': IDX, **{f'f_{k}': F[k] for k in KEYS}, **{f'body_{k}': BODY[k] for k in KEYS}}).to_csv(OUT / 'recon_bodies_mon44.csv', index=False, float_format='%.10g')
