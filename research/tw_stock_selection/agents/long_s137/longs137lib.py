#!/usr/bin/env python3
"""LONG-S137 程式庫：S137（SURGE 30% 0050 底倉換美債／黃金）規則不改，搬到 2008～2026 長期基底。python3 -I -B。
規則見 PREREG.txt。部位層替換同 ../s137_cross_asset_sleeve/s137lib.simulate（成本常數、格子、再平衡日完全相同），
只多一個「收盤成交」模式給 2017-01-18 之前（代理序列沒有台股盤中價格；2015 前 0050 也沒有開盤價）。
"""
import hashlib
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
PROXY = HERE / 'proxy_tr.csv.gz'
FEE = 0.001425 * 0.28; TAX = 0.001; SLIP = 0.001
C_BUY = FEE + SLIP; C_SELL = FEE + TAX + SLIP          # 與 s137lib 相同：買 0.1399%、賣 0.2399%
GRID = {
    'G1_B30': {'00679B': 0.30},
    'G2_G30': {'00635U': 0.30},
    'G3_BG30': {'00679B': 0.15, '00635U': 0.15},
    'G4_B15': {'00679B': 0.15},
    'G5_G15': {'00635U': 0.15},
    'G6_BG15': {'00679B': 0.075, '00635U': 0.075},
}
CONTROLS = {'C30_cash': {'CASH': 0.30}, 'C15_cash': {'CASH': 0.15}}
FROZEN = 'G3_BG30'
SEAM = {'00679B': '2017-01-18', '00635U': '2015-04-16'}   # 實際 ETF 第一個可算含息報酬日
CUT = '2017-01-18'                                       # 之前收盤成交、之後開盤成交（原 S137）
N_TRIALS = 4239 + 10 + 6


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load_proxy():
    return pd.read_csv(PROXY, parse_dates=['date']).set_index('date')


def build_R(idx, P, bond='BND_P', gold='GLD_P', seam=True, gold_extra_fee=0.0):
    """各替代資產在基底日曆上的 r_cc／r_on／r_id。seam=True：上市後用實際 ETF，之前用代理；False：全期代理（r_on/r_id 為 NaN）。"""
    P = P.reindex(idx)
    R = {}
    for c, px in [('00679B', P[bond]), ('00635U', P[gold] - gold_extra_fee / 245)]:
        a = P[f'A{c}_cc']
        if seam:
            use_a = idx >= pd.Timestamp(SEAM[c])
            rcc = pd.Series(np.where(use_a, a, px), index=idx)
            ron = P[f'A{c}_on'].where(use_a); rid = P[f'A{c}_id'].where(use_a)
        else:
            rcc = px.copy(); ron = pd.Series(np.nan, index=idx); rid = pd.Series(np.nan, index=idx)
        R[c] = pd.DataFrame({'r_cc': rcc.values, 'r_on': ron.values, 'r_id': rid.values}, index=idx)
    return R


def simulate(b, R, wts, start, end, cut=CUT, cost_mult=1.0, init='close'):
    """回傳 dict(nav=Series(起始 1.0), cost, n_reb, short_days)。
    k < cut：收盤成交（整天舊部位：A×navC/navC前、B×e50C/e50C前、X×(1+r_cc)；換股執行日收盤再平衡）。
    k ≥ cut：開盤成交（同 s137lib.simulate：隔夜舊部位 → 執行日開盤再平衡 → 盤中新部位）。
    init='close'：第一天收盤（未交易）記 1.0、當天收盤換倉，成本落在第二天報酬；init='s137'：前一天記 1.0、第一天開盤換倉（原 S137）。"""
    idx = b.index
    d = b.loc[start:end].index
    i0 = idx.get_loc(d[0]); i1 = idx.get_loc(d[-1])
    navC = b['navC'].values; navO = b['navO'].values; eC = b['e50C'].values; eO = b['e50O'].values
    sf = b['stockfrac'].values; exd = b['exec_day'].values
    kc = int(np.searchsorted(idx.values, np.datetime64(pd.Timestamp(cut))))
    codes = list(wts); w_tot = sum(wts.values())
    z = np.zeros(len(idx))
    rcc = {c: (R[c]['r_cc'].values if c != 'CASH' else z) for c in codes}
    ron = {c: (R[c]['r_on'].values if c != 'CASH' else z) for c in codes}
    rid = {c: (R[c]['r_id'].values if c != 'CASH' else z) for c in codes}
    st = dict(A=1.0, B=0.0, X={c: 0.0 for c in codes}, cost=0.0, nreb=0)

    def reb():
        A, B, X = st['A'], st['B'], st['X']
        V = A - B + sum(X.values())
        dX = {c: wts[c] * V - X[c] for c in codes}
        cst = 0.0
        for c in codes:
            if c != 'CASH':
                cst += abs(dX[c]) * (C_BUY if dX[c] > 0 else C_SELL)
        net = sum(dX.values())
        cst += abs(net) * (C_SELL if net > 0 else C_BUY)
        cst *= cost_mult
        V2 = V - cst
        st['cost'] += cst / V; st['nreb'] += 1
        st['X'] = {c: wts[c] * V2 for c in codes}; st['B'] = w_tot * V2; st['A'] = V2

    def chk(v, c, k):
        if not np.isfinite(v): raise ValueError(f'缺 {c} {idx[k].date()}')
        return v

    out_idx, out = [], []; short = 0
    if init == 'close':
        out_idx.append(idx[i0]); out.append(1.0)
        if i0 >= kc: raise ValueError('init=close 只用在 cut 之前')
        reb(); k_from = i0 + 1
    else:
        out_idx.append(idx[i0 - 1]); out.append(1.0); k_from = i0
    for k in range(k_from, i1 + 1):
        X = st['X']
        if k < kc:
            st['A'] *= navC[k] / navC[k - 1]; st['B'] *= eC[k] / eC[k - 1]
            for c in codes: X[c] *= 1 + chk(rcc[c][k], c, k)
            if exd[k]: reb()
        else:
            st['A'] *= navO[k] / navC[k - 1]; st['B'] *= eO[k] / eC[k - 1]
            for c in codes: X[c] *= 1 + chk(ron[c][k], c, k)
            if (init == 's137' and k == i0) or exd[k]: reb()
            X = st['X']
            st['A'] *= navC[k] / navO[k]; st['B'] *= eC[k] / eO[k]
            for c in codes: X[c] *= 1 + chk(rid[c][k], c, k)
        V = st['A'] - st['B'] + sum(st['X'].values())
        out_idx.append(idx[k]); out.append(V)
        if (1 - sf[k]) * st['A'] < st['B'] - 1e-12: short += 1
    nav = pd.Series(out, index=pd.DatetimeIndex(out_idx))
    return dict(nav=nav, cost=st['cost'], n_reb=st['nreb'], short_days=short / max(1, len(out) - 1))


def asset_nav(R, c, idx):
    r = R[c]['r_cc'].reindex(idx).fillna(0.0)
    return (1 + r).cumprod()
