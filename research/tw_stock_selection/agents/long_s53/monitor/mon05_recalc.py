#!/usr/bin/env python3
"""MON-05 監控員自寫重算（不 import longs53lib／longlib／s53lib／s134lib）。python3 -I -B mon05_recalc.py
依 PREREG.txt 第二～七節文字重寫 B 四格 overlay；比對 nav_long_s53.csv.gz；抽 5 個換股日截斷資料重算 σ̂／sat_w（前視檢查）。"""
import json, math, sys
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
TOP = HERE.parent
BASE = TOP.parent / 'long_base_v3'
ANN = 245
FEE = 0.001425 * 0.28  # 0.0399%
C_SB, C_SS = FEE + 0.004, FEE + 0.007          # 0.4399% / 0.7399%
C_EB, C_ES = FEE + 0.0005, FEE + 0.0015        # 0.0899% / 0.1899%
TGT = {60: 0.35038927014175564, 120: 0.36732303410392936}
CELLS = {'B60': (60, 0.10), 'B120': (120, 0.10), 'B60_R': (60, 0.0), 'B120_R': (120, 0.0)}
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
         '2018': ('2018-01-01', '2018-12-31'), '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-07～2025-04': ('2024-07-01', '2025-04-30')}
SEGS = {'訓練2008-01～2018-12': ('2008-01-01', '2018-12-31'), '驗證2019-01～2026-10': ('2019-01-01', '2026-10-31'),
        '2008-01～2015-06': ('2008-01-01', '2015-06-30'), '2015-07～2018-12': ('2015-07-01', '2018-12-31'),
        '全期': ('2008-01-01', '2026-10-31')}


def load(fn):
    d = pd.read_csv(BASE / fn, parse_dates=['date']).set_index('date')
    d['exec_day'] = d['exec_day'].astype(str).str.lower().isin(['true', '1'])
    return d


def proxy_sret(d):
    nC = d['navC'].to_numpy(); e = d['e50C'].to_numpy(); sf = d['stockfrac'].to_numpy(); ex = d['exec_day'].to_numpy()
    out = np.full(len(d), np.nan)
    for t in range(1, len(d)):
        s = sf[t - 1]
        if not np.isfinite(s) or s < 0.05 or ex[t]:
            continue
        out[t] = ((nC[t] / nC[t - 1] - 1) - (1 - s) * (e[t] / e[t - 1] - 1)) / s
    return out


def sigma_at(sr, t, W, i0):
    a = max(t - W, i0)
    x = [v for v in sr[a:t] if np.isfinite(v)]
    if len(x) < W // 3:
        return float('nan')
    m = sum(x) / len(x)
    return math.sqrt(sum((v - m) ** 2 for v in x) / (len(x) - 1)) * math.sqrt(252)


def run(d, W, band, cm=1.0, close_pre=True):
    idx = d.index
    cut = idx[(d['e50O'] != d['e50C']).to_numpy()][0]
    i0 = int(np.where(idx >= pd.Timestamp('2008-01-03'))[0][0])
    nC, nO, sf = d['navC'].to_numpy(), d['navO'].to_numpy(), d['stockfrac'].to_numpy()
    eC, eO, ex = d['e50C'].to_numpy(), d['e50O'].to_numpy(), d['exec_day'].to_numpy()
    sr = proxy_sret(d)
    x, y = 1.0, 0.0
    tot = [1.0]; sat = {}
    for t in range(i0, len(d)):
        atclose = close_pre and idx[t] < cut
        if atclose:
            x *= nC[t] / nC[t - 1]; y *= eC[t] / eC[t - 1]
        else:
            x *= nO[t] / nC[t - 1]; y *= eO[t] / eC[t - 1]
        if ex[t]:
            s = sigma_at(sr, t, W, i0)
            sw = 0.7 if not np.isfinite(s) else (0.9 if s == 0 else min(0.9, max(0.5, 0.7 * TGT[W] / s)))
            sat[idx[t]] = (sw, s)
            ref = sf[t] if atclose else sf[t - 1]
            ref = ref if np.isfinite(ref) else 0.0
            ws = sw / 0.7
            if ref > 0 and ws * ref > 1:
                ws = 1 / ref
            T = x + y; wc = x / T
            trade = (abs(wc - ws) * 0.7 > band + 1e-12) if band > 0 else (abs(wc - ws) > 1e-12)
            if trade:
                dX = ws * T - x
                c = abs(dX) * ref * ((C_SB + C_ES) if dX > 0 else (C_SS + C_EB)) * cm
                x, y = ws * T, T - ws * T
                f = 1 - c / T; x *= f; y *= f
        if not atclose:
            x *= nC[t] / nO[t]; y *= eC[t] / eO[t]
        tot.append(x + y)
    nav = pd.Series(np.array(tot) * 1e6, index=idx[i0 - 1:])
    return nav, sat


def stats(nav, a, b):
    s = nav.loc[:b]
    w = s.loc[a:]
    pre = s[s.index < w.index[0]]
    s2 = pd.concat([pre.iloc[-1:], w]) if len(pre) else w
    n = len(s2) - 1
    g = s2.iloc[-1] / s2.iloc[0]
    cagr = g ** (ANN / n) - 1
    mdd = float((s2 / s2.cummax() - 1).min())
    return cagr, mdd


def bear(nav, a, b):
    s = nav.loc[a:b]
    return float((s / s.cummax() - 1).min())


def main():
    out = {}
    v3 = load('base_daily_v3.csv.gz')
    nav_f = pd.read_csv(TOP / 'nav_long_s53.csv.gz', parse_dates=['date']).set_index('date')
    base_nav = v3['navC']
    sr = proxy_sret(v3)
    res = {}
    for cell, (W, band) in CELLS.items():
        nav, sat = run(v3, W, band)
        theirs = nav_f[f'{cell}|main_v3_strict'].dropna()
        com = nav.index.intersection(theirs.index)
        rel = float((nav.loc[com] / theirs.loc[com] - 1).abs().max())
        r = dict(max_rel_nav_diff=rel)
        for k, (a, b) in SEGS.items():
            c1, m1 = stats(nav, a, b); c0, m0 = stats(base_nav, a, b); ct, mt = stats(theirs, a, b)
            r[k] = dict(mine_cagr=c1 * 100, mine_mdd=m1 * 100, theirs_cagr=ct * 100, theirs_mdd=mt * 100,
                        base_cagr=c0 * 100, base_mdd=m0 * 100, d_cagr_pp=(c1 - c0) * 100, d_mdd_pp=(m1 - m0) * 100,
                        d_calmar=c1 / abs(m1) - c0 / abs(m0))
            dc = r[k]['d_calmar']; dr = r[k]['d_cagr_pp']; dd = r[k]['d_mdd_pp']
            r[k]['candidate'] = bool(dc >= 0.10 and dr > -2 and dd > -1)
            r[k]['goal'] = bool(dr >= 1 and dd >= -0.5)
        r['bears'] = {k: dict(mine=bear(nav, a, b) * 100, theirs=bear(theirs, a, b) * 100, base=bear(base_nav, a, b) * 100)
                      for k, (a, b) in BEARS.items()}
        # sat_w 對照
        sw_t = nav_f[f'{cell}_sat_w']; sg_t = nav_f[f'{cell}_sigma_hat']
        dsat = max(abs(sat[k][0] - sw_t.loc[k]) for k in sat)
        r['max_abs_sat_diff_all_exec'] = float(dsat)
        r['n_exec'] = len(sat)
        res[cell] = r
    out['cells'] = res
    fam = {}
    for k in SEGS:
        c = [x for x in CELLS if res[x][k]['candidate']]; g = [x for x in CELLS if res[x][k]['goal']]
        fam[k] = '(a)' if c else ('(b)' if g else '(c)')
    out['family'] = fam
    # 前視抽查：5 個換股日，只用 t−1 以前的列（截斷檔）重算 σ̂、sat_w
    ex_days = v3.index[v3['exec_day'].to_numpy() & (v3.index >= '2008-06-01')]
    picks = [ex_days[i] for i in np.linspace(0, len(ex_days) - 1, 5).astype(int)]
    picks = list(picks)
    chk = []
    for dte in picks:
        t = v3.index.get_loc(dte)
        trunc = v3.iloc[:t].copy()           # 只到 t−1
        srt = proxy_sret(trunc)
        i0 = int(np.where(trunc.index >= pd.Timestamp('2008-01-03'))[0][0])
        row = dict(date=str(dte.date()))
        for W in (60, 120):
            # 用截斷資料，窗 = [t−W, t−1]
            a = max(t - W, i0)
            x = srt[a:t]; x = x[np.isfinite(x)]
            s = float(np.std(x, ddof=1) * np.sqrt(252)) if len(x) >= W // 3 else float('nan')
            sw = 0.7 if not np.isfinite(s) else min(0.9, max(0.5, 0.7 * TGT[W] / s))
            cell = 'B60' if W == 60 else 'B120'
            row[f'W{W}'] = dict(n_obs=int(len(x)), sigma_mine=s, sigma_theirs=float(nav_f[f'{cell}_sigma_hat'].loc[dte]),
                                sat_mine=sw, sat_theirs=float(nav_f[f'{cell}_sat_w'].loc[dte]))
        # 擾動測試：把 t 日以後的 navC／e50C 改掉，σ̂ 不應變
        pert = v3.copy(); pert.iloc[t:, pert.columns.get_loc('navC')] *= 1.5
        srp = proxy_sret(pert)
        row['sigma120_after_future_perturb_equal'] = bool(abs(sigma_at(srp, t, 120, i0) - sigma_at(sr, t, 120, i0)) < 1e-15)
        chk.append(row)
    out['lookahead_spot'] = chk
    # sret 代理：t 日值只依 navC[t]、e50C[t]、sf[t−1]（逐行檢驗：改 sf[t] 不影響 sret[t]）
    pert = v3.copy(); pert['stockfrac'] = pert['stockfrac'].shift(0) * 1.0
    k = 2000; pert.iloc[k, pert.columns.get_loc('stockfrac')] *= 0.5
    srp = proxy_sret(pert)
    out['sret_t_independent_of_sf_t'] = bool(np.isclose(srp[k], sr[k], equal_nan=True))
    print(json.dumps(out, ensure_ascii=False, indent=1))
    json.dump(out, open(HERE / 'mon05_recalc.json', 'w'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
