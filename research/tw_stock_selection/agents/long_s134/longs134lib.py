#!/usr/bin/env python3
"""LONG-S134 程式庫：把 S134 的部位層開關（s134lib.overlay）一般化成「開盤／收盤成交」兩種，搬到 2008～2026 長期基底。
一律 python3 -I -B。只讀 import ../s134_market_switch/s134lib.py（訊號、成本常數、格子）與 ../long_base_v3/longlib.py（基底、成績單）。

規則（PREREG.txt 第二、四、五節；監控員重算用）
  帳戶 X＝SURGE 帳戶（base navC／navO），帳戶 Y＝0050 含息（e50C／e50O）。組合＝w·X＋(1−w)·Y。
  目標權重 tgt[t]＝disc（risk[t]＝1）或 1（risk[t]＝0 或 NaN）；risk[t] 由 s134lib.build_signal 給（t 開盤前已公開資料）。
  換倉日：mode 'M'＝SURGE 換股執行日 exec_day[t] 或起跑第一天；mode 'D'＝tgt[t]≠目前權重 或起跑第一天。
  每日 t（i0＝第一個 overlay 日，從 100% X 起）：
    exec_close[t]＝False（開盤成交，原 S134）：
      VX*=navO[t]/navC[t−1]；VY*=e50O[t]/e50C[t−1]；若換倉：dX＝w·tot−VX，成本 c＝|dX|×stockfrac[t−1]×(賣個股＋買0050 或 賣0050＋買個股)×cost_mult，
      兩帳戶按比例扣 c；VX*=navC[t]/navO[t]；VY*=e50C[t]/e50O[t]。
    exec_close[t]＝True（2015-01-05 前的主口徑）：
      VX*=navC[t]/navC[t−1]；VY*=e50C[t]/e50C[t−1]；若換倉：同上，但成本用 stockfrac[t]（收盤個股比例）。
  日報酬＝(VX+VY)/前一日(VX+VY)−1；第一天 i0 的前一日總值＝1。
  n_switch＝目標權重改變的換倉次數；cost_sum＝每次成本占當時總資產比例加總。
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
sys.path.insert(0, str(AG / 's134_market_switch'))
sys.path.insert(0, str(AG / 'long_base_v3'))
import s134lib as L      # noqa: E402
import longlib as LB     # noqa: E402

C_DOWN = L.C_STOCK_SELL + L.C_E50_BUY        # 減碼：賣個股、買 0050
C_UP = L.C_E50_SELL + L.C_STOCK_BUY          # 加碼：賣 0050、買個股
FROZEN = 'M|PCR_q20|0.0'
N_TRIALS = 4191 + len(L.grid())              # 4,224
START = '2008-01-03'
END = '2026-10-22'


def cut_date(base):
    """基底中 0050 開盤價第一次不等於收盤價的日子（2015-01-05）。"""
    ne = base.index[(base['e50O'] != base['e50C']).values]
    return ne[0]


def exec_close_flags(base, how):
    """how：'close_pre2015'（主口徑）｜'open'（全期開盤；E1、E2、對帳）。"""
    if how == 'open':
        return np.zeros(len(base), bool)
    return (base.index < cut_date(base))


def tx_proxy_base(base):
    """E1：2015-01-05 前用台指期同一契約盤中比例推回 0050 開盤，並修正 X 的開盤值（PREREG 第五節）。只在本機讀期交所資料。"""
    sys.path.insert(0, str(AG / 's135_hedge_switch'))
    import s135lib as S5
    tx = S5.tx_frame(base.index)
    b = base.copy()
    pre = b.index < cut_date(base)
    ratio = (tx['po'] / tx['pc']).values
    ok = pre & np.isfinite(ratio)
    ratio = np.where(ok, ratio, 1.0)
    e50C = b['e50C'].values
    e50O_new = np.where(ok, e50C * ratio, b['e50O'].values)
    sf_prev = np.r_[np.nan, b['stockfrac'].values[:-1]]
    navC_prev = np.r_[np.nan, b['navC'].values[:-1]]
    e50_prev = np.r_[np.nan, e50C[:-1]]
    adj = (1 - sf_prev) * navC_prev * (e50C / e50_prev) * (1 - ratio)
    navO_new = np.where(ok & np.isfinite(adj), b['navO'].values - adj, b['navO'].values)
    b['e50O'] = e50O_new; b['navO'] = navO_new
    info = dict(pre_days=int(pre.sum()), proxied_days=int(ok.sum()), open_fill_days=int((tx['open_fill'].values & pre).sum()),
                mean_abs_intraday=float(np.nanmean(np.abs(ratio[ok] - 1))))
    return b, info


def overlay(base, risk, mode, disc, start=START, end=END, cost_mult=1.0, exec_close=None):
    b = base.loc[:end]
    idx = b.index
    i0 = max(int(np.searchsorted(idx.values, np.datetime64(pd.Timestamp(start)), side='left')), 1)
    i1 = len(idx)
    navC, navO, sf = b['navC'].values, b['navO'].values, b['stockfrac'].values
    eC, eO, ex = b['e50C'].values, b['e50O'].values, b['exec_day'].values.astype(bool)
    xc = np.zeros(i1, bool) if exec_close is None else np.asarray(exec_close)[:i1]
    rk = risk.reindex(idx).fillna(0.0).values > 0.5
    tgt = np.where(rk, disc, 1.0)
    VX, VY = 1.0, 0.0
    out_r = np.full(i1, np.nan); W = np.full(i1, np.nan); cost_day = np.zeros(i1)
    n_sw = 0; cur = 1.0; prev_tot = 1.0
    for t in range(i0, i1):
        close_mode = bool(xc[t])
        if close_mode:
            VX *= navC[t] / navC[t - 1]; VY *= eC[t] / eC[t - 1]
        else:
            VX *= navO[t] / navC[t - 1]; VY *= eO[t] / eC[t - 1]
        tot = VX + VY
        do = (bool(ex[t]) or t == i0) if mode == 'M' else ((tgt[t] != cur) or t == i0)
        if do:
            w_t = tgt[t]
            dX = w_t * tot - VX
            sfx = sf[t] if close_mode else sf[t - 1]
            sfx = sfx if np.isfinite(sfx) else 0.0
            if abs(dX) > 1e-12:
                c = abs(dX) * sfx * (C_DOWN if dX < 0 else C_UP) * cost_mult
                if w_t != cur:
                    n_sw += 1
                VX += dX; VY -= dX
                fct = 1.0 - c / tot
                VX *= fct; VY *= fct
                cost_day[t] = c / tot
            cur = w_t
        if not close_mode:
            VX *= navC[t] / navO[t]; VY *= eC[t] / eO[t]
        newtot = VX + VY
        out_r[t] = newtot / prev_tot - 1
        prev_tot = newtot
        W[t] = VX / newtot if newtot > 0 else np.nan
    r = pd.Series(out_r[i0:], index=idx[i0:])
    return dict(ret=r, w=pd.Series(W[i0:], index=idx[i0:]), n_switch=int(n_sw), cost_sum=float(cost_day[i0:].sum()),
                risk_frac=float(rk[i0:].mean()), mean_w=float(np.nanmean(W[i0:])))


def nav_of(ret, base):
    """日報酬 → 淨值（以基底第一天 2008-01-02 為 100 萬，與原版基底同起點）。"""
    return LB.nav_from_returns(ret, 1e6, base.index)


def placebo_M(base, risk, disc, exec_close, n=500, seed=134, start=START, end=END):
    """B3：月頻「風險高」換股月份隨機重排（同月數；同 s134lib.placebo 的 M 寫法），回傳每次的逐日報酬（生成器）。"""
    rng = np.random.default_rng(seed)
    b = base.loc[start:end]
    idx = b.index
    rk = risk.reindex(idx).fillna(0.0).values > 0.5
    exd = np.flatnonzero(b['exec_day'].values.astype(bool))
    if len(exd) == 0 or exd[0] != 0:
        exd = np.r_[0, exd]
    seg_state = rk[exd]
    bounds = list(exd) + [len(idx)]
    for _ in range(n):
        st = rng.permutation(seg_state)
        f = np.zeros(len(idx))
        for j in range(len(exd)):
            f[bounds[j]:bounds[j + 1]] = st[j]
        yield overlay(base, pd.Series(f, index=idx), 'M', disc, start, end, exec_close=exec_close)['ret']


def judge(m, bm, mdd_pp=0.05, cagr_pp=0.03):
    return dict(mdd=bool((m['maxDD'] - bm['maxDD']) >= mdd_pp - 1e-12), cagr=bool(m['CAGR'] >= bm['CAGR'] - cagr_pp),
                calmar=bool(m['calmar'] > bm['calmar']))
