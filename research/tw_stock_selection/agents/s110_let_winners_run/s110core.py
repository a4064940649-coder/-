#!/usr/bin/env python3
"""S110 純函式（正式引擎與 2008 起連續引擎共用）：格的定義、訊號（make_signal_s10 的 E0 部分逐行複製，另附每個訊號列的三種「放寬續抱」名單）、
執行包裝、描述統計。s10lib／cslib 在呼叫時才從 sys.modules 取（兩種引擎載入路徑不同，但都是同一個模組）。"""
import math
import numpy as np, pandas as pd

# 事前固定（見 PREREG.json）
CELLS = {
    'G1': dict(thr=0.30, mode='ma60', text='浮盈 ≥ 30%：訊號日只看季線（股池內、SURGE 有值、還原收盤 > 60 日均線即續抱，不看排名）'),
    'G2': dict(thr=0.50, mode='ma60', text='浮盈 ≥ 50%：同 G1'),
    'G3': dict(thr=0.30, mode='top40', text='浮盈 ≥ 30%：排名門檻放寬為季線上 SURGE 前 40 名'),
    'G4': dict(thr=0.50, mode='ma20', text='浮盈 ≥ 50%：改用 20 日均線出場（股池內、SURGE 有值、還原收盤 > 20 日均線即續抱；不看排名、不看季線；只在訊號日檢查）'),
}


def add_ma20(P):
    """F_MA20＝還原收盤 > 20 日簡單均線（stlib.rmean，min_periods＝20；NaN 比較為 False；同 S48 的寫法）。"""
    import s10lib
    stlib = s10lib.stlib
    with np.errstate(invalid='ignore'):
        P.F_MA20 = P.G > stlib.rmean(P.G, 20)


def make_signal(P, univ, RT, shift=0, depth=10, mom_lo=0.10, nsel=10):
    """s10lib.make_signal_s10 的 E0 部分逐行複製（sig／rank／X／info／RQ／sigrows 同原函式；step0 驗收 A2）；
    另附 keep_ma60[k]＝fin & F_MA60[k]、keep_top40[k]＝o_ma[:40]、keep_ma20[k]＝fin & F_MA20[k]（S110 掛鉤用）、score[k]／fin[k]。"""
    import s10lib
    cslib = s10lib.cslib
    S, av = RT['S'], RT['av']
    sig = np.zeros((P.T, P.N), bool); rank = np.full((P.T, P.N), np.nan); X = np.zeros((P.T, P.N), bool)
    info = []; RQ = {}; SC = {}; FN = {}; K60 = {}; K40 = {}; K20 = {}
    for m in S.index:
        k0 = av[m]
        if k0 >= P.T or k0 < 61:
            continue
        s = S.loc[m].to_numpy()
        if int((univ[k0] & np.isfinite(s)).sum()) < 50:
            continue
        k = k0 + shift
        if k >= P.T:
            continue
        s = cslib.ins15_mask_row(P, m, k, s)
        fin = univ[k] & np.isfinite(s)
        ok_ma = fin & P.F_MA60[k]
        o_ma = np.flatnonzero(ok_ma)[np.argsort(-s[ok_ma], kind='stable')]
        r20 = P.RET20[k]
        pool = o_ma[:depth]
        okr = r20[pool] > mom_lo
        tgt = pool[okr][:nsel]
        sig[k, tgt] = True; rank[k, tgt] = s[tgt]
        RQ[k] = set(int(j) for j in tgt)
        X[k, :] = True; X[k, o_ma[:20]] = False
        SC[k] = s; FN[k] = fin
        K60[k] = ok_ma.copy()
        k40 = np.zeros(P.N, bool); k40[o_ma[:40]] = True; K40[k] = k40
        K20[k] = fin & P.F_MA20[k]
        info.append(dict(month=str(m), k=int(k), sig_date=str(P.IDX[k].date()), n_ma=int(ok_ma.sum()), n_tgt=int(len(tgt)), targets=[str(P.COLS[j]) for j in tgt]))
    sigrows = np.zeros(P.T, bool); sigrows[[x['k'] for x in info]] = True
    return dict(sig=sig, rank=rank, X=X, XV={'E0': X}, SD=None, max_hold=None, info=info, RQ=RQ, sigrows=sigrows, score=SC, fin=FN,
                keep_ma60=K60, keep_top40=K40, keep_ma20=K20)


def wr_of(cell):
    return None if cell == 'CUR' else dict(thr=CELLS[cell]['thr'], mode=CELLS[cell]['mode'])


def hold_periods(lg, sigrows):
    """每筆持有期數＝(進場日, 出場日] 之間的訊號列數（不含期末未出場）；回傳平均、中位數、≥2 期比例。"""
    cs = np.cumsum(sigrows.astype(int))
    x = lg[lg['why'] != 'open_end']
    if not len(x):
        return dict(mean=float('nan'), median=float('nan'), ge2=float('nan'), n=0)
    n = cs[x['exit_t'].to_numpy() - 1] - cs[x['ent_t'].to_numpy()]
    return dict(mean=float(n.mean()), median=float(np.median(n)), ge2=float((n >= 2).mean()), n=int(len(n)), mean_days=float(x['hold_days'].mean()))


def scaled_current(nav_cur, bench, lam, a, b):
    """R2 對照（同 S100／S102）：窗內每日報酬＝lam × 現行日報酬 ＋ (1 − lam) × 0050 日報酬（每日再平衡、不另計成本）。回傳窗內淨值（起點 1）。"""
    rc = nav_cur.loc[a:b].pct_change().iloc[1:]; rb = bench.reindex(nav_cur.index).loc[a:b].pct_change().iloc[1:]
    r = lam * rc + (1.0 - lam) * rb
    return pd.concat([pd.Series([1.0], index=[nav_cur.loc[a:b].index[0]]), (1.0 + r).cumprod()])


def roll_sr_neg(nav, win=252):
    r = nav.dropna().pct_change().dropna()
    m = r.rolling(win).mean().dropna()
    return float((m < 0).mean()) if len(m) else float('nan')


def top5_share(lg, top_frac=0.05):
    """逐筆集中度（S99／S101／S102 口徑）：報酬率前 5% 交易（ceil）的損益 ÷ 全部交易損益（含期末未出場）。"""
    r = lg['ret'].to_numpy(float); pnl = lg['pnl'].to_numpy(float); n = len(r)
    if n == 0:
        return dict(n_all=0)
    m = int(math.ceil(n * top_frac)); o = np.argsort(-r, kind='stable')[:m]
    return dict(n_all=int(n), n_top=m, share_of_trade_pnl=float(pnl[o].sum() / pnl.sum()), rest_mean_ret=float(np.delete(r, o).mean()), mean_ret=float(r.mean()),
                median_ret=float(np.median(r)), win=float((r > 0).mean()), pnl_sum=float(pnl.sum()))
