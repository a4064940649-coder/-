#!/usr/bin/env python3
"""MIX-05 共用程式庫：月底判環境（前推研究）。一律 python3 -I -B。只讀既有檔；本檔不寫任何檔；不連網、不呼叫 git。規格見 PREREG.txt。
引擎＝mix04lib_copy.py（agents/mix04/mix04lib.py 逐字複製）；本檔只負責「何時看環境」：把每日環境 g_d 轉成「只在判斷日更新」的序列 h，
再原樣交給 mix04lib_copy.simulate（第 t 日用 h[t−1]）。"""
import sys, math
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mix04lib_copy as L  # noqa: E402
MX = L.MX

BULL, RANGE, BEAR = L.BULL, L.RANGE, L.BEAR
CELLS = {'M3': L.CELLS['B3'], 'M4': L.CELLS['B4']}          # 只凍結 2 格
C_SEL = L.C_SEL
SHIFTS = (-3, -2, -1, 1, 2, 3)
SUBS = (('s0812', ('2008-01', '2012-12')), ('s1317', ('2013-01', '2017-12')), ('s1822', ('2018-01', '2022-12')), ('s23', ('2023-01', '2026-10')))
WINS = (('train', L.TRAIN), ('tune', L.TUNE), ('oos', L.OOS), ('full', L.FULL))
FWD_START = pd.Timestamp('2026-12-31')


# ================================================================ 判斷日
def month_end_pos(IDX, t_from=0):
    """市場日曆（IDX）每個月最後一個交易日的位置（≥ t_from）。最後一個月若是資料結尾（月未完）也會被列入——呼叫端自行決定是否使用。"""
    s = pd.Series(np.arange(len(IDX)), index=IDX)
    me = s.groupby(IDX.to_period('M')).max().to_numpy()
    return np.array([int(x) for x in me if x >= t_from], int)


def complete_month_end_pos(IDX, t_from=0):
    """同上但排除資料最後一個月（無法確認是月底）。"""
    me = month_end_pos(IDX, t_from)
    lastp = IDX[-1].to_period('M')
    return np.array([t for t in me if IDX[t].to_period('M') < lastp], int)


def shifted_pos(IDX, k, t_from=0):
    """月底位置 i（完整月）＋k 個交易日（k 可負）。超出資料範圍者捨去。"""
    me = complete_month_end_pos(IDX, 0)
    out = me + k
    out = out[(out >= t_from) & (out < len(IDX))]
    return np.unique(out)


def midmonth_pos(IDX, t_from=0):
    """每月日期 ≤15 日的最後一個交易日。"""
    s = pd.Series(np.arange(len(IDX)), index=IDX)
    s = s[IDX.day <= 15]
    m = s.groupby(s.index.to_period('M')).max().to_numpy()
    return np.array([int(x) for x in m if x >= t_from], int)


def held_regime(g, decide_pos, init=RANGE):
    """h[t]＝g[最近一個 ≤t 的判斷日]；第一個判斷日之前＝init（盤整）。"""
    g = np.asarray(g)
    h = np.full(len(g), init, int)
    dp = np.sort(np.asarray(decide_pos, int))
    cur = init; k = 0
    for t in range(len(g)):
        while k < len(dp) and dp[k] == t:
            cur = int(g[t]); k += 1
        h[t] = cur
    return h


# ================================================================ 落後（描述）
def lag_swing_decide(e, g, h, decide_pos, t_from, thr=0.20):
    """事後 zigzag 波段（L.zigzag）：低點 T→高點 P。
    日判：T 之後第一個 g 為多頭的收盤日（同 MIX-04 lag_by_swing）。月底判：T 之後第一個「判斷日且 g 為多頭」的日子（＝h 從該日起為多頭）。
    出場：P 當天 h 為多頭 → P 之後第一個判斷日且 g 非多頭；P 當天 h 已非多頭 → 負值（往回找最後一個 h 為多頭日＋1）。"""
    e = np.asarray(e, float); g = np.asarray(g); h = np.asarray(h)
    dset = set(int(x) for x in decide_pos)
    piv = [(i + t_from, k) for i, k in L.zigzag(e[t_from:], thr)]
    rows = []
    for a, b in zip(piv[:-1], piv[1:]):
        if a[1] != 'T' or b[1] != 'P':
            continue
        T_, P_ = a[0], b[0]
        rise = math.log(e[P_] / e[T_])
        row = dict(thr=thr, trough=T_, peak=P_, rise=e[P_] / e[T_] - 1)
        for nm, ser, need_dec in (('d', g, False), ('m', h, True)):
            if need_dec:
                d = next((t for t in range(T_, P_ + 1) if t in dset and g[t] == BULL), None)
            else:
                d = next((t for t in range(T_, P_ + 1) if g[t] == BULL), None)
            row[f'{nm}_detect'] = d
            row[f'{nm}_entry_lag'] = (d - T_) if d is not None else None
            row[f'{nm}_missed'] = (e[d] / e[T_] - 1) if d is not None else None
            row[f'{nm}_missed_share'] = (math.log(e[d] / e[T_]) / rise) if (d is not None and rise > 0) else None
            if ser[P_] == BULL:
                if need_dec:
                    x = next((t for t in range(P_, len(e)) if t in dset and g[t] != BULL), None)
                else:
                    x = next((t for t in range(P_, len(e)) if g[t] != BULL), None)
            else:
                lb = next((t for t in range(P_, T_ - 1, -1) if ser[t] == BULL), None)
                x = lb + 1 if lb is not None else None
            row[f'{nm}_exit'] = x
            row[f'{nm}_exit_lag'] = (x - P_) if x is not None else None
            row[f'{nm}_giveback'] = (e[x] / e[P_] - 1) if x is not None else None
        rows.append(row)
    return pd.DataFrame(rows)


def staleness(g, h, a, b):
    """[a, b] 內 g≠h 的交易日比例；日判改變後月底序列跟上的交易日數（g 在 t 改變為 v 且 h[t]≠v；第一個 s≥t 使 h[s]==v 且期間 g 一直＝v；中途 g 又變＝未反映；
    g 改變後剛好與 h 一致（翻回）另計 n_restored）。"""
    g = np.asarray(g); h = np.asarray(h)
    frac = float((g[a:b + 1] != h[a:b + 1]).mean())
    lags, never, restored = [], 0, 0
    for t in range(max(a, 1), b + 1):
        if g[t] != g[t - 1]:
            v = g[t]; s = t
            if h[t] == v:                 # 日判翻回、與月底序列恢復一致：不算一次「需要跟上」的改變
                restored += 1
                continue
            while s < len(g) and g[s] == v and h[s] != v:
                s += 1
            if s < len(g) and h[s] == v and g[s] == v:
                lags.append(s - t)
            else:
                never += 1
    return dict(frac_diff=frac, n_changes=len(lags) + never, n_reflected=len(lags), n_never=never, n_restored=restored,
                lag_mean=float(np.mean(lags)) if lags else None, lag_median=float(np.median(lags)) if lags else None)


# ================================================================ 前推：0050 含息檔直接算月底環境（monthly_check 與 D8 共用）
def regime_on_rows(adj):
    """以 0050 含息檔本身的列（不向前帶到市場日曆）計算每日環境；回傳 (g, ma200, ret60)。式同 L.regime_daily(ma=200, rl=60)。"""
    e = np.asarray(adj, float)
    m = pd.Series(e).rolling(200, min_periods=200).mean().to_numpy()
    r = e / np.r_[np.full(60, np.nan), e[:-60]] - 1
    g = L.regime_daily(e, 200, 60)
    return g, m, r


def target(cell, g):
    ws, we = CELLS[cell][int(g)]
    return ws, we, max(0.0, 1 - ws - we)


# ================================================================ 前推淨值（forward_eval 用；只改帳戶起點日）
def simulate_from(D, P, SC, W, h, start=FWD_START, cost_k=1.0, cap_pct=None, ban=None):
    """以凍結引擎在 start 收盤起算（全現金 1,000 萬）；只暫時改 MX.T0，其餘不動；結束後還原。"""
    old = MX.T0
    try:
        MX.T0 = pd.Timestamp(start)
        return L.simulate(D, P, SC, W, h, cost_k=cost_k, cap_pct=cap_pct, ban=ban)
    finally:
        MX.T0 = old
