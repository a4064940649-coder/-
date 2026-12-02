#!/usr/bin/env python3
"""S109 純函式（正式引擎與 2008 起連續引擎共用）：格的定義、新鮮度訊號（make_signal_s10 的 E0 部分逐行複製＋首次／連續分類）、描述統計。
s10lib／cslib 在呼叫時才從 sys.modules 取（兩種引擎載入路徑不同，但都是同一個模組）。
定義（事前固定，見 PREREG.json）：
  訊號列 k 的現行名單 tgt＝季線上 SURGE 前 10 名（o_ma[:10]）中近 20 日漲幅 > 10% 者。
  「連續」＝該股在上一個訊號列（同一位移路徑）的季線上 SURGE 前 20 名（prev o_ma[:20]）；
  「首次」＝不在上一期季線上前 20 名（含上一期不在季線上、不在股池、SURGE 無值）。
  第一個訊號列沒有上一期 → 全部記為「首次」（只影響 2015-07／2008-01 起跑的第一個月，不在訓練／驗證窗內）。
格：F1 只買首次（連續且未持有者不列入名單，空位照引擎留給 0050）；F2 只買連續；F3 名單不變、買進順序首次在前（rank＝SURGE；連續 rank＝SURGE − 1e6）。
出場 X 三格都不動（照現行 E0：訊號列不在季線上前 20 名就次日開盤賣）。"""
import math
import numpy as np, pandas as pd

CELLS = {
    'F1': dict(mode='F1', desc='只買首次'),
    'F2': dict(mode='F2', desc='只買連續'),
    'F3': dict(mode='F3', desc='名單不變，首次者買進順序優先'),
}
OFFSET = 1e6


def make_signal_f(P, univ, RT, shift=0, mode=None, depth=10, mom_lo=0.10, nsel=10):
    """s10lib.make_signal_s10 的 E0 部分逐行複製（mode=None 時 sig／rank／X／info／RQ／sigrows 與原函式相同，step0 驗收 A2）；
    另附 FR[k]＝{j: True（首次）/False（連續）}（現行名單 tgt 內每檔）。"""
    import s10lib
    cslib = s10lib.cslib
    S, av = RT['S'], RT['av']
    sig = np.zeros((P.T, P.N), bool); rank = np.full((P.T, P.N), np.nan); X = np.zeros((P.T, P.N), bool)
    info = []; RQ = {}; FR = {}; prev20 = None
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
        fr = {int(j): (prev20 is None or int(j) not in prev20) for j in tgt}
        FR[k] = fr
        if mode == 'F1':
            buy = np.array([j for j in tgt if fr[int(j)]], dtype=int)
        elif mode == 'F2':
            buy = np.array([j for j in tgt if not fr[int(j)]], dtype=int)
        else:
            buy = tgt
        sig[k, buy] = True; rank[k, buy] = s[buy]
        if mode == 'F3':
            cont = np.array([j for j in tgt if not fr[int(j)]], dtype=int)
            if len(cont):
                rank[k, cont] = s[cont] - OFFSET
        RQ[k] = set(int(j) for j in buy)
        X[k, :] = True; X[k, o_ma[:20]] = False
        info.append(dict(month=str(m), k=int(k), sig_date=str(P.IDX[k].date()), n_ma=int(ok_ma.sum()), n_tgt=int(len(buy)), n_orig=int(len(tgt)),
                         n_fresh=int(sum(fr.values())), targets=[str(P.COLS[j]) for j in buy]))
        prev20 = set(int(j) for j in o_ma[:20])
    sigrows = np.zeros(P.T, bool); sigrows[[x['k'] for x in info]] = True
    return dict(sig=sig, rank=rank, X=X, XV={'E0': X}, SD=None, max_hold=None, info=info, RQ=RQ, sigrows=sigrows, FR=FR)


def fresh_flag(lg, S):
    """每筆交易的進場訊號是否為「首次」（True）／連續（False）。"""
    FR = S['FR']
    return np.array([bool(FR.get(int(k), {}).get(int(j), True)) for j, k in zip(lg['j'], lg['sig_t'])], bool)


def scaled_current(nav_cur, bench, lam, a, b):
    """R2 對照（同 S100／S102）：窗內每日報酬＝lam × 現行日報酬 ＋ (1 − lam) × 0050 日報酬（每日再平衡、不另計成本）。回傳窗內淨值（起點 1）。"""
    rc = nav_cur.loc[a:b].pct_change().iloc[1:]; rb = bench.reindex(nav_cur.index).loc[a:b].pct_change().iloc[1:]
    r = lam * rc + (1.0 - lam) * rb
    return pd.concat([pd.Series([1.0], index=[nav_cur.loc[a:b].index[0]]), (1.0 + r).cumprod()])


def roll_sr_neg(nav, win=252):
    """滾動一年 SR < 0 的比例（S101 第 7 項口徑；只算滿窗）。"""
    r = nav.dropna().pct_change().dropna()
    m = r.rolling(win).mean().dropna()
    return float((m < 0).mean()) if len(m) else float('nan')


def top5_share(lg, top_frac=0.05):
    """逐筆集中度（S99／S101 口徑）：報酬率前 5% 交易（ceil）的損益 ÷ 全部交易損益（含期末未出場）。"""
    r = lg['ret'].to_numpy(float); pnl = lg['pnl'].to_numpy(float); n = len(r); m = int(math.ceil(n * top_frac)); o = np.argsort(-r, kind='stable')[:m]
    return dict(n_all=int(n), n_top=m, share_of_trade_pnl=float(pnl[o].sum() / pnl.sum()), rest_mean_ret=float(np.delete(r, o).mean()), mean_ret=float(r.mean()),
                median_ret=float(np.median(r)), win=float((r > 0).mean()), pnl_sum=float(pnl.sum()))
