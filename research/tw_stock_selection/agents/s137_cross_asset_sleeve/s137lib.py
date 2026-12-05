#!/usr/bin/env python3
"""S137 程式庫：SURGE 30% 0050 底倉換成跨資產 ETF 的部位層模擬（規則見 PREREG.txt）。python3 -I -B。"""
import hashlib, math, sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
AG = HERE.parent
sys.path.insert(0, str(AG / 's134_market_switch'))
import s134lib as L  # noqa: E402  只用 metrics、dsr
BASE = AG / 's135_hedge_switch/base_daily.csv.gz'
ETF = HERE / 'etf_tr.csv.gz'
FEE = 0.001425 * 0.28; TAX = 0.001; SLIP = 0.001
C_BUY = FEE + SLIP; C_SELL = FEE + TAX + SLIP
TRAIN = ('2017-01-18', '2021-12-31')
VALID = ('2022-01-03', '2026-10-22')
N_TRIALS = 4179 + 6
SR_VAR = 0.25; SR_VAR_EMP = 0.1952
GRID = {
    'G1_B30': {'00679B': 0.30},
    'G2_G30': {'00635U': 0.30},
    'G3_BG30': {'00679B': 0.15, '00635U': 0.15},
    'G4_B15': {'00679B': 0.15},
    'G5_G15': {'00635U': 0.15},
    'G6_BG15': {'00679B': 0.075, '00635U': 0.075},
}
CONTROLS = {'C30_cash': {'CASH': 0.30}, 'C15_cash': {'CASH': 0.15}}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load(end):
    b = pd.read_csv(BASE, parse_dates=['date']).set_index('date')
    b = b.loc[:end]
    e = pd.read_csv(ETF, parse_dates=['date'])
    e = e[e.date <= end]
    R = {}
    for c in ['00679B', '00635U']:
        x = e[e.code == c].set_index('date').reindex(b.index)
        R[c] = x
    return b, R


def simulate(b, R, wts, start, end, cost_mult=1.0):
    """回傳 dict(ret=日報酬 Series, cost=累計成本占比, n_reb=再平衡次數, short_days=A 的 0050 比例 < w 的天數比例)。"""
    idx = b.index
    d = b.loc[start:end].index
    i0 = idx.get_loc(d[0])
    prev_day = idx[i0 - 1]
    navC = b['navC'].values; navO = b['navO'].values; eC = b['e50C'].values; eO = b['e50O'].values
    sf = b['stockfrac'].values; exd = b['exec_day'].values
    codes = list(wts)
    w_tot = sum(wts.values())
    ron = {c: (R[c]['r_on'].values if c != 'CASH' else np.zeros(len(idx))) for c in codes}
    rid = {c: (R[c]['r_id'].values if c != 'CASH' else np.zeros(len(idx))) for c in codes}
    A, B = 1.0, 0.0; X = {c: 0.0 for c in codes}
    out = []; cost_sum = 0.0; nreb = 0; short = 0
    for k in range(i0, i0 + len(d)):
        A *= navO[k] / navC[k - 1]; B *= eO[k] / eC[k - 1]
        for c in codes:
            r = ron[c][k]
            if not np.isfinite(r): raise ValueError(f'缺 {c} {idx[k]}')
            X[c] *= 1 + r
        if k == i0 or exd[k]:
            V = A - B + sum(X.values())
            dX = {c: wts[c] * V - X[c] for c in codes}
            cst = 0.0
            for c in codes:
                if c != 'CASH':
                    cst += abs(dX[c]) * (C_BUY if dX[c] > 0 else C_SELL)
            net = sum(dX.values())          # 替代部位淨買 → 賣同額 0050
            cst += abs(net) * (C_SELL if net > 0 else C_BUY)
            cst *= cost_mult
            V2 = V - cst; cost_sum += cst / V; nreb += 1
            for c in codes: X[c] = wts[c] * V2
            B = w_tot * V2; A = V2
        A *= navC[k] / navO[k]; B *= eC[k] / eO[k]
        for c in codes: X[c] *= 1 + rid[c][k]
        out.append(A - B + sum(X.values()))
        if (1 - sf[k]) * A < B - 1e-12: short += 1
    nav = pd.Series([1.0] + out, index=[prev_day] + list(d))
    return dict(ret=nav.pct_change().iloc[1:], cost=cost_sum, n_reb=nreb, short_days=short / len(d))


def base_ret(b, start, end):
    r = b['navC'].pct_change()
    return r.loc[start:end]


def met(r):
    m = L.metrics(r)
    m['dsr'] = L.dsr(m['sharpe'], m['n_days'], N_TRIALS, m['skew'], m['kurt'], SR_VAR)
    m['dsr_emp'] = L.dsr(m['sharpe'], m['n_days'], N_TRIALS, m['skew'], m['kurt'], SR_VAR_EMP)
    return m


def gates(m, mb):
    return dict(mdd_5pp=bool(m['maxDD'] - mb['maxDD'] >= 0.05), cagr_m3=bool(m['CAGR'] >= mb['CAGR'] - 0.03),
                calmar_up=bool(m['calmar'] > mb['calmar']))


def stock_part(b, start, end):
    r = b['navC'].pct_change(); r50 = b['e50C'].pct_change(); sfp = b['stockfrac'].shift(1)
    rs = (r - (1 - sfp) * r50) / sfp
    ok = (sfp >= 0.2) & (~b['exec_day'])
    return rs.where(ok).loc[start:end].dropna()


def asset_ret(b, R, c):
    if c == '0050': return b['e50C'].pct_change()
    return R[c]['r_cc']


def sleeve_ret(b, R, wts):
    """30% 底倉本身的日報酬（含留下的 0050；格內固定比例近似）。"""
    w0 = 0.30 - sum(wts.values())
    s = w0 * asset_ret(b, R, '0050')
    for c, w in wts.items():
        s = s + w * (asset_ret(b, R, c) if c != 'CASH' else 0.0)
    return s / 0.30


def yearly(r):
    return {int(y): float((1 + x).prod() - 1) for y, x in r.groupby(r.index.year)}


def seg(r, a, z):
    x = r.loc[a:z]; eq = (1 + x).cumprod()
    return dict(ret=float(eq.iloc[-1] - 1), mdd=float((eq / eq.cummax() - 1).min()))
