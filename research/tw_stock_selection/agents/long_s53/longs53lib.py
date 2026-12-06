#!/usr/bin/env python3
"""LONG-S53 程式庫：S53 組合層衛星波動目標（B60、B120、B60_R、B120_R）規則不改，以帳戶層 overlay 搬到 2008～2026 長期基底。
一律 python3 -I -B。只讀 import ../long_base_v3/longlib.py（基底、成績單）、../long_s134/longs134lib.py（cut_date、tx_proxy_base、成本常數來源 s134lib）、
../s53_vol_managed_sizing/s53lib.py 不 import（它會載入正式引擎面板）；S53 的參數在下面逐字抄錄並由 run 檢查與 SPEC.json 相同。

規則（PREREG.txt 第二～五節；監控員重算用）
  X＝SURGE 帳戶（基底 navC／navO／stockfrac），Y＝0050 含息（e50C／e50O）或現金（敏感度 cash）。組合＝VX＋VY。
  衛星日報酬代理 sret[t]＝(navC[t]/navC[t−1]−1 −(1−sf[t−1])×(e50C[t]/e50C[t−1]−1)) ÷ sf[t−1]；sf[t−1]<0.05 或 exec_day[t] → NaN。
  換股執行日 t（exec_day[t]）：
    σ̂＝sret[max(t−win, i0) .. t−1] 有效值的標準差(ddof=1)×√252；有效值數 ≥ win//3 才算，否則 sat_w＝0.70；σ̂＝0 → sat_w＝0.90；
    sat_w＝clip(0.70×target÷σ̂, 0.50, 0.90)；目標 X 權重 w*＝sat_w÷0.70；不借錢：w*≤1/sref（sref＝成交時點的 sf）。
    現在權重 w_cur＝VX/(VX+VY)；|w_cur−w*|×0.70 > band 才成交（band＝0.10 或 0；band 0 時差 >1e−12 就成交）。
  成交時點：exec_close[t]＝True（2015-01-05 前）→ t 日收盤；否則 t 日開盤（原 S53 換股日開盤）。
  成本：成交前後「個股＝sref×VX、0050＝(1−sref)×VX＋VY(0050)、現金＝VY(現金)」三項的變動 × 個股買 0.4399%／賣 0.7399%、0050 買 0.0899%／賣 0.1899%（× cost_mult），
        兩帳戶按比例扣。Y 為 0050 時這等於 s134lib.overlay 的 |dX|×sf×(個股＋0050) 成本式。
  Y＝cash 敏感度：w*≤1 時釋出的錢放現金（報酬 0）；w*>1 時多出的衛星由 X 內的 0050 出（Y＝負的 0050）。
  日報酬＝(VX+VY)/前一日(VX+VY)−1；起跑 i0 前一日總值＝1，從 100% X 起。
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
sys.path.insert(0, str(AG / 'long_s134'))
sys.path.insert(0, str(AG / 'long_base_v3'))
import longs134lib as K   # noqa: E402
import longlib as LB      # noqa: E402
S134 = K.L
C_SS, C_SB, C_ES, C_EB = S134.C_STOCK_SELL, S134.C_STOCK_BUY, S134.C_E50_SELL, S134.C_E50_BUY

# ---- S53 原參數（逐字抄自 ../s53_vol_managed_sizing/s53lib.py 與 SPEC.json；run 會核對）
VT_BASE, VT_LO, VT_HI = 0.7, 0.5, 0.9
TARGETS = {60: 0.35038927014175564, 120: 0.36732303410392936}
CELLS = {'B60': dict(win=60, band=0.10), 'B120': dict(win=120, band=0.10),
         'B60_R': dict(win=60, band=0.0), 'B120_R': dict(win=120, band=0.0)}
PRIMARY = 'B120'
N_TRIALS = 4239 + len(CELLS)          # 4,243
START = '2008-01-03'
END = '2026-10-22'
SF_MIN = 0.05


def sret_proxy(base):
    navC, eC, sf = base['navC'], base['e50C'], base['stockfrac']
    s = sf.shift(1)
    r = (navC.pct_change() - (1 - s) * eC.pct_change()) / s
    bad = (s < SF_MIN) | s.isna() | base['exec_day'].astype(bool)
    return r.where(~bad)


def sig_hat(sr, t, win, i0):
    w = sr[max(t - win, i0):t]
    w = w[np.isfinite(w)]
    if len(w) < win // 3:
        return np.nan, len(w)
    return float(np.std(w, ddof=1) * np.sqrt(252.0)), len(w)


def roll_sig(base, win, start=START):
    """每天 t 的 σ̂（同 sig_hat；只描述與算目標敏感度用）。"""
    idx = base.index
    i0 = max(int(np.searchsorted(idx.values, np.datetime64(pd.Timestamp(start)), side='left')), 1)
    sr = sret_proxy(base).values
    out = np.full(len(idx), np.nan)
    for t in range(i0 + 1, len(idx)):
        out[t] = sig_hat(sr, t, win, i0)[0]
    return pd.Series(out, index=idx)


def _costs(st0, e0, c0, st1, e1, c1, cm):
    ds, de = st1 - st0, e1 - e0
    return (abs(ds) * (C_SB if ds > 0 else C_SS) + abs(de) * (C_EB if de > 0 else C_ES)) * cm


def overlay(base, win, band, target, start=START, end=END, cost_mult=1.0, exec_close=None, ymode='e50', force=None):
    """force：None＝S53 規則；或 ndarray（每日 w*，只在 exec_day 用，band 照給）— 只給自我檢查用。"""
    b = base.loc[:end]
    idx = b.index
    i0 = max(int(np.searchsorted(idx.values, np.datetime64(pd.Timestamp(start)), side='left')), 1)
    i1 = len(idx)
    navC, navO, sf = b['navC'].values, b['navO'].values, b['stockfrac'].values
    eC, eO, ex = b['e50C'].values, b['e50O'].values, b['exec_day'].values.astype(bool)
    xc = np.zeros(i1, bool) if exec_close is None else np.asarray(exec_close)[:i1]
    sr = sret_proxy(b).values
    VX, VY, ytype = 1.0, 0.0, 'e50'
    out_r = np.full(i1, np.nan); W = np.full(i1, np.nan); EFF = np.full(i1, np.nan); cost_day = np.zeros(i1)
    sat = np.full(i1, np.nan); sig = np.full(i1, np.nan)
    n_tr = n_up = n_dn = n_cap = 0
    prev_tot = 1.0
    for t in range(i0, i1):
        cm_ = bool(xc[t])
        if cm_:
            VX *= navC[t] / navC[t - 1]
            if ytype == 'e50':
                VY *= eC[t] / eC[t - 1]
        else:
            VX *= navO[t] / navC[t - 1]
            if ytype == 'e50':
                VY *= eO[t] / eC[t - 1]
        tot = VX + VY
        if ex[t]:
            sref = sf[t] if cm_ else sf[t - 1]
            sref = float(sref) if np.isfinite(sref) else 0.0
            if force is None:
                sh, _ = sig_hat(sr, t, win, i0)
                sig[t] = sh
                if not np.isfinite(sh):
                    sw = VT_BASE
                elif sh > 0:
                    sw = min(max(VT_BASE * target / sh, VT_LO), VT_HI)
                else:
                    sw = VT_HI
                sat[t] = sw
                ws = sw / VT_BASE
            else:
                ws = float(force[t])
            if sref > 0 and ws * sref > 1.0:
                ws = 1.0 / sref; n_cap += 1
            wc = VX / tot
            do = (abs(wc - ws) * VT_BASE > band + 1e-12) if band > 0 else (abs(wc - ws) > 1e-12)
            if do:
                nVX = ws * tot; nVY = tot - nVX
                nyt = 'cash' if (ymode == 'cash' and nVY >= 0) else 'e50'
                st0 = sref * VX; e0 = (1 - sref) * VX + (VY if ytype == 'e50' else 0.0); c0 = VY if ytype == 'cash' else 0.0
                st1 = sref * nVX; e1 = (1 - sref) * nVX + (nVY if nyt == 'e50' else 0.0); c1 = nVY if nyt == 'cash' else 0.0
                c = _costs(st0, e0, c0, st1, e1, c1, cost_mult)
                n_tr += 1; n_up += int(ws > wc); n_dn += int(ws < wc)
                VX, VY, ytype = nVX, nVY, nyt
                f = 1.0 - c / tot
                VX *= f; VY *= f
                cost_day[t] = c / tot
        if not cm_:
            VX *= navC[t] / navO[t]
            if ytype == 'e50':
                VY *= eC[t] / eO[t]
        nt = VX + VY
        out_r[t] = nt / prev_tot - 1
        prev_tot = nt
        W[t] = VX / nt
        EFF[t] = W[t] * sf[t] if np.isfinite(sf[t]) else np.nan
    sl = slice(i0, i1)
    ss = pd.Series(sat[sl], index=idx[sl]).dropna()
    return dict(ret=pd.Series(out_r[sl], index=idx[sl]), w=pd.Series(W[sl], index=idx[sl]), eff_stock=pd.Series(EFF[sl], index=idx[sl]),
                sat=pd.Series(sat[sl], index=idx[sl]), sig=pd.Series(sig[sl], index=idx[sl]),
                n_trade=int(n_tr), n_up=int(n_up), n_down=int(n_dn), n_cap=int(n_cap), cost_sum=float(cost_day[sl].sum()),
                mean_w=float(np.nanmean(W[sl])), max_eff_stock=float(np.nanmax(EFF[sl])),
                sat_stats=(dict(n=int(len(ss)), mean=float(ss.mean()), median=float(ss.median()),
                                frac_lo=float((ss <= VT_LO + 1e-9).mean()), frac_hi=float((ss >= VT_HI - 1e-9).mean()),
                                frac_base_fallback=float((pd.Series(sig[sl], index=idx[sl]).loc[ss.index].isna()).mean()),
                                by_year={int(y): float(v) for y, v in ss.groupby(ss.index.year).mean().items()}) if len(ss) else None))


def nav_of(ret, base):
    return LB.nav_from_returns(ret, 1e6, base.index)


def labels(m, bm):
    """原 S53 決策規則的單一路徑版（m、bm＝longlib.window 結果）：差＝格−原版。"""
    dr = (m['CAGR'] - bm['CAGR']) * 100
    dd = (m['maxDD'] - bm['maxDD']) * 100
    dc = m['calmar'] - bm['calmar']
    cl = 'Calmar 較好' if dc >= 0.10 else ('Calmar 較差' if dc <= -0.10 else 'Calmar 差不多')
    rl = '報酬較好' if dr >= 2 else ('報酬較差' if dr <= -2 else '報酬差不多')
    dl = '回撤較深' if dd <= -2 else ('回撤較淺' if dd >= 2 else '回撤相近')
    goal = bool(dr >= 1 and dd >= -0.5)
    cand = bool(cl == 'Calmar 較好' and rl != '報酬較差' and dd > -1)
    return dict(cagr_pp=dr, maxdd_pp=dd, calmar_diff=dc, calmar_label=cl, return_label=rl, dd_label=dl,
                goal='達成' if goal else '未達成', followup_candidate=cand)


def family_verdict(lbls):
    c = [k for k, v in lbls.items() if v['followup_candidate']]
    g = [k for k, v in lbls.items() if v['goal'] == '達成']
    v = ('(a) 波動調整有值得驗證的候選' if c else ('(b) 有加碼好處但 Calmar 沒明顯改善，屬風險偏好' if g else '(c) 波動調整在本策略沒有改善風險調整報酬，不採用'))
    return dict(candidates=c, goal=g, verdict=v)
