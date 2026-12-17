#!/usr/bin/env python3
"""S146 共用程式庫：財報公告時點（比過去同季提早／延後）當「獨立排序」選股，正式引擎設定。
引擎：沿用 S140 的載入與模擬（agents/s140_sbl_signal/s140lib：正式管線五個開關全開、s10lib.simulate_s10 原函式、W10_70、嚴成本、空位 0050），
      S140 任何檔案都不改。換股日＝正式 A10 換股日（每月一次）；池內訊號排名前 10 買、換股日跌出前 30 才賣（X30）。同 S143、S144。
資料（只讀）：raw/tsd_extra/filing_dates（財報電子檔實際上傳時戳，2013Q1～）；一家一季取各文件 uploaded_at 最小值的日期＝F。
時點（必守）：訊號日 k 收盤決定、k＋1 開盤成交；只用 F ≤ 列 k−1 日期（＝上傳日在訊號日之前）的財報。延遲 0 版（F ≤ 列 k 日期）只作描述。
定義（季 q；QE＝季底、DL＝一般業法定期限 Q1 5/15、Q2 8/14、Q3 11/14、Q4 隔年 3/31）：
  LAG(q)＝F − QE（日曆天）；有效申報＝F ≤ DL＋45 天（更晚的是補傳或上市前回溯上傳，不算訊號）。
  ADV1＝LAG(q−4) − LAG(q)                     比去年同季提早幾天（兩季都要有效）
  ADV2＝min(LAG(q−4), LAG(q−8)) − LAG(q)      比前兩年同季「都」提早幾天（三季都要有效）
  EARLY＝DL(q) − F(q)                          比法定期限提早幾天（水準）
  ADV1、ADV2 截尾在 ±30 天（極端值多為去年延誤，不是今年提早）。
個股目前用哪一季：F ≤ 截止日的最新一季 q*；且 q* 不得比「法定期限已過的最新一季」舊（否則＝該交未交，沒有訊號）。
C（沿用）：用 q* 的訊號直到下一季公告。N（新公告）：只有 F(q*) 落在「上一個換股日的截止日之後」的股票才在池內（買了抱到下一個換股日就不在池內 → 賣出換回 0050）。
買進門檻：ADV1、ADV2 需 ≥ +3 天才買（差 1～2 天多半是星期幾位移）；EARLY 無門檻。出場名次（前 30）不看門檻。
股池（列 k）：M＝流動性池（60 日均額 ≥ 1,000 萬、收盤 ≥ 10、非創新板）上市＋上櫃且訊號有值；M300＝M ∩ 60 日均成交值前 300 名。
一律 python3 -I -B；暫存放 scratchpad/s146。"""
import sys, gc
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
ROOT = AG.parent
sys.path.insert(0, str(AG / 's140_sbl_signal'))
import s140lib as B                                         # noqa: E402
from s140lib import s10lib, s2lib, stlib, cslib, COSTS, XL   # noqa: E402,F401
SCR = B.SCR.parent / 's146'
SCR.mkdir(parents=True, exist_ok=True)

CAPS, SHIFTS, SEGMENTS, SEGV, TARGET = B.CAPS, B.SHIFTS, B.SEGMENTS, B.SEGV, B.TARGET
load, signal_rows, fresh_from, seg_dd, top5_share = B.load, B.signal_rows, B.fresh_from, B.seg_dd, B.top5_share
FIRST_MONTH = B.FIRST_MONTH
NPICK, NEXIT, TOPN_BIG, LAG_MAIN = 10, 30, 300, 1
VALID_SLACK, CAP_DAYS, ADV_MIN, FIRST_NEW_DAYS = 45, 30.0, 3.0, 31

# ---------------------------------------------------------------- 格子（PREREG 登記；之後不得改）
SIGNALS = ('ADV1', 'ADV2', 'EARLY')
POOLS = ('M', 'M300')
MODES = ('C', 'N')
CELLS = tuple(f'{s}|{p}|{m}' for s in SIGNALS for p in POOLS for m in MODES)
MAIN_CANDIDATE = 'ADV2|M|N'
THRESH = dict(ADV1=ADV_MIN, ADV2=ADV_MIN, EARLY=-np.inf)


def deadline(kq):
    y, q = kq // 4, kq % 4 + 1
    return {1: pd.Timestamp(y, 5, 15), 2: pd.Timestamp(y, 8, 14), 3: pd.Timestamp(y, 11, 14), 4: pd.Timestamp(y + 1, 3, 31)}[q]


def qend(kq):
    return pd.Timestamp(kq // 4, 3 * (kq % 4 + 1), 1) + pd.offsets.MonthEnd(0)


class FT:
    def __init__(self, P):
        self.P = P
        codes = [str(c) for c in P.COLS]
        fd = XL.load('filing_dates', columns=['code', 'year', 'season', 'uploaded_at'])
        fd = fd[fd['code'].isin(set(codes))].copy()
        fd['kq'] = fd['year'] * 4 + fd['season'] - 1
        self.n_rows = int(len(fd))
        g = fd.groupby(['code', 'kq'])['uploaded_at'].min().reset_index(); g['F'] = g['uploaded_at'].dt.normalize()
        ks = np.arange(int(g['kq'].min()), int(g['kq'].max()) + 1)
        self.ks = ks
        FD = g.pivot(index='code', columns='kq', values='F').reindex(index=codes, columns=ks).to_numpy('datetime64[D]')
        DL = np.array([np.datetime64(deadline(int(k)).date(), 'D') for k in ks])
        QE = np.array([np.datetime64(qend(int(k)).date(), 'D') for k in ks])
        has = ~np.isnat(FD)
        lag = np.where(has, (FD - QE[None, :]).astype('timedelta64[D]').astype(float), np.nan)
        early = np.where(has, (DL[None, :] - FD).astype('timedelta64[D]').astype(float), np.nan)
        valid = has & (early >= -VALID_SLACK)
        lagv = np.where(valid, lag, np.nan)
        sh = lambda a, n: np.concatenate([np.full((a.shape[0], n), np.nan), a[:, :-n]], axis=1)
        l4, l8 = sh(lagv, 4), sh(lagv, 8)
        with np.errstate(invalid='ignore'):
            adv1 = np.clip(l4 - lagv, -CAP_DAYS, CAP_DAYS)
            adv2 = np.clip(np.where(np.isfinite(l4) & np.isfinite(l8), np.minimum(l4, l8), np.nan) - lagv, -CAP_DAYS, CAP_DAYS)
        self.FD, self.DL, self.QE, self.has, self.valid = FD, DL, QE, has, valid
        self.SIG = dict(ADV1=adv1, ADV2=adv2, EARLY=np.where(valid, early, np.nan))
        self._c = {}
        del fd, g
        gc.collect()

    def feats(self, k, lag=LAG_MAIN, kprev=None):
        """列 k 的訊號。截止日 dc＝列 k−lag 的日期；新公告窗＝(上一個換股日的截止日, dc]（第一個換股日用 dc−31 天）。"""
        key = (int(k), int(lag), -1 if kprev is None else int(kprev))
        if key in self._c:
            return self._c[key]
        idx = self.P.IDX
        dc = np.datetime64(idx[k - lag].date(), 'D')
        dp = np.datetime64(idx[kprev - lag].date(), 'D') if kprev is not None else dc - np.timedelta64(FIRST_NEW_DAYS, 'D')
        avail = self.has & (self.FD <= dc)                                     # N×K
        K = len(self.ks)
        last = np.where(avail.any(axis=1), K - 1 - np.argmax(avail[:, ::-1], axis=1), -1)
        due = np.flatnonzero(self.DL < dc)
        due_i = int(due[-1]) if len(due) else -1
        ok = (last >= 0) & (last >= due_i)
        rows = np.arange(self.P.N); li = np.clip(last, 0, K - 1)
        F = {s: np.where(ok, M[rows, li], np.nan) for s, M in self.SIG.items()}
        fdl = self.FD[rows, li]
        F['NEW'] = ok & (fdl > dp)
        F['kq'] = np.where(ok, self.ks[li], -1)
        F['dc'], F['dp'] = dc, dp
        self._c[key] = F
        return F


def pools(P, UA, F, k, sgn, mode):
    base = UA[k] & np.isfinite(F[sgn])
    if mode == 'N':
        base = base & F['NEW']
    v = np.where(UA[k], np.nan_to_num(P.V60s[k].astype(np.float64), nan=-1.0), -np.inf)
    top = np.zeros(P.N, bool); top[np.argsort(-v, kind='stable')[:TOPN_BIG]] = True
    return dict(M=base, M300=base & top)


def order_cell(P, UA, F, k, cell):
    """回傳依訊號排序（好→差）的股池索引、分數、達買進門檻的布林（與索引同序）。同分依 60 日均成交值大者優先。"""
    sgn, pool, mode = cell.split('|')
    ok = pools(P, UA, F, k, sgn, mode)[pool]
    sc = F[sgn]
    idx = np.flatnonzero(ok)
    v60 = np.nan_to_num(P.V60s[k][idx].astype(np.float64), nan=0.0)
    o = idx[np.lexsort((-v60, -sc[idx]))]
    return o, sc, sc[o] >= THRESH[sgn]


def make_signal(P, UA, FU, RT, cell, shift=0, lag=LAG_MAIN, first=FIRST_MONTH, rng=None):
    """cell → simulate_s10 要的 S。'CUR'＝名單永遠空白（全 0050）。rng 不為 None＝隨機對照（同股池、同檔數、同出場緩衝，名次隨機）。"""
    sig = np.zeros((P.T, P.N), bool); rank = np.full((P.T, P.N), np.nan); X = np.zeros((P.T, P.N), bool)
    info = []; kprev = None
    for m, k in signal_rows(P, RT, shift, first):
        if cell == 'CUR':
            info.append(dict(month=str(m), k=int(k), n_tgt=NPICK))
            continue
        F = FU.feats(k, lag, kprev)
        kprev = k
        o, sc, okbuy = order_cell(P, UA, F, k, cell)
        ntg = int(min(NPICK, okbuy.sum()))                     # 達門檻者一定排在前面（分數由高到低）
        if rng is not None:
            o = rng.permutation(o)
        tgt = o[:ntg]
        sig[k, tgt] = True; rank[k, tgt] = -np.arange(len(tgt), dtype=float)
        X[k, :] = True; X[k, o[:NEXIT]] = False
        info.append(dict(month=str(m), k=int(k), sig_date=str(P.IDX[k].date()), n_pool=int(len(o)), n_ok=int(okbuy.sum()), n_tgt=int(len(tgt)),
                         targets=[str(P.COLS[j]) for j in tgt], scores=[float(sc[j]) for j in tgt]))
    sigrows = np.zeros(P.T, bool)
    if info:
        sigrows[[x['k'] for x in info]] = True
    return dict(sig=sig, rank=rank, X=X, SD=None, max_hold=None, info=info, sigrows=sigrows)


def sim(P, S, U, cap=1e6, cost='strict', block=None, fresh=False):
    S1 = fresh_from(S) if fresh else S
    return s10lib.simulate_s10(P, S1, U, sat_w=0.7, sizing='W10', lock=False, cost=COSTS[cost], capital=cap, block=block)
