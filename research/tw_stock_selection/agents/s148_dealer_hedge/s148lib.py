#!/usr/bin/env python3
"""S148 共用程式庫：自營商避險買賣超（權證等避險部位）當散戶情緒「反指標」選股，正式引擎設定。
引擎：沿用 S140 的載入與模擬（agents/s140_sbl_signal/s140lib：正式管線五個開關全開、s10lib.simulate_s10 原函式、W10_70、嚴成本、空位 0050），
      S140 任何檔案都不改。換股日＝正式 A10 換股日（每月一次）；池內訊號排名前 10 買、換股日跌出前 30 才賣（X30）。同 S143、S144、S146。
資料（只讀）：raw/tsd_extra/inst_twse、inst_tpex 的 dealer_hedge（自營商避險買賣超，股；2015-01-05 起）；daily 的 shares（發行股數）、volume（成交股數）。
      某日某股沒有資料列＝當日三大法人都沒有買賣該股 → 避險買賣超當 0。同日上市上櫃都有時以上市為準。
時點（必守）：T 日法人買賣超 T 日收盤後公布。訊號日 k 收盤決定、k＋1 開盤成交；判定用延遲 1 日（只用列 e＝k−1 以前的資料，保守，同 S140、S144）。
      延遲 0 版（用到列 k，當晚公布、隔日開盤可用，仍不偷看）只作描述。
訊號（n＝5、20、60 個交易日；列 e−n+1～e 合計）：
  H{n}  ＝ 避險淨買超股數 ÷ 列 e 發行股數
  HV{n} ＝ 避險淨買超股數 ÷ 同期間成交股數
方向（事前假說：反指標）：值越低（避險賣超越多＝散戶賣認購／買認售越多）越好；買進門檻＝值 < 0（真的是淨賣超）才買。出場名次（前 30）不看門檻。
股池（列 k）：W＝流動性池（60 日均額 ≥ 1,000 萬、收盤 ≥ 10、非創新板）上市＋上櫃，且近 20 個交易日（列 e−19～e）避險買賣超不為 0 的天數 ≥ 10（＝有活躍避險部位的標的）、訊號有值；
              W300＝W ∩ 60 日均成交值前 300 名。
一律 python3 -I -B；暫存放 scratchpad/s148。"""
import sys, gc
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
ROOT = AG.parent
sys.path.insert(0, str(AG / 's140_sbl_signal'))
import s140lib as B                                         # noqa: E402
from s140lib import s10lib, s2lib, stlib, cslib, COSTS, XL   # noqa: E402,F401
SCR = B.SCR.parent / 's148'
SCR.mkdir(parents=True, exist_ok=True)

CAPS, SHIFTS, SEGMENTS, SEGV, TARGET = B.CAPS, B.SHIFTS, B.SEGMENTS, B.SEGV, B.TARGET
load, signal_rows, fresh_from, seg_dd, top5_share = B.load, B.signal_rows, B.fresh_from, B.seg_dd, B.top5_share
FIRST_MONTH = B.FIRST_MONTH
NPICK, NEXIT, TOPN_BIG, LAG_MAIN = 10, 30, 300, 1
ACT_WIN, ACT_MIN = 20, 10

# ---------------------------------------------------------------- 格子（PREREG 登記；之後不得改）
WINDOWS = (5, 20, 60)
SIGNALS = tuple(f'{a}{n}' for a in ('H', 'HV') for n in WINDOWS)        # H5 H20 H60 HV5 HV20 HV60
POOLS = ('W', 'W300')
CELLS = tuple(f'{s}|{p}' for s in SIGNALS for p in POOLS)
MAIN_CANDIDATE = 'HV20|W'


class HF:
    """自營商避險買賣超面板的累計和（T×N）。"""
    def __init__(self, P):
        self.P = P
        idx = pd.DatetimeIndex(P.IDX); T, N = P.T, P.N
        dmap = {d: i for i, d in enumerate(idx.strftime('%Y-%m-%d'))}
        cmap = {str(c): j for j, c in enumerate(P.COLS)}
        a, b = str(idx[0].date()), str(idx[-1].date())
        self.rows = {}
        HED = np.zeros((T, N), np.float64)
        for nm in ('inst_tpex', 'inst_twse'):                  # 後讀蓋先讀：同日兩邊都有時以上市為準
            m = 0
            for y in range(idx[0].year, idx[-1].year + 1):
                d = XL.load(nm, max(a, f'{y}-01-01'), min(b, f'{y}-12-31'), columns=['date', 'code', 'dealer_hedge'])
                d = d[d['code'].isin(cmap)]
                ti = d['date'].astype(str).map(dmap); ok = ti.notna().to_numpy()
                t = ti.to_numpy()[ok].astype(int); j = d['code'].map(cmap).to_numpy()[ok].astype(int)
                HED[t, j] = np.nan_to_num(d['dealer_hedge'].to_numpy()[ok].astype(np.float64))
                m += int(ok.sum())
                del d
            self.rows[nm] = m
        self.nz_per_day = (HED != 0).sum(axis=1)
        self.cH = np.cumsum(HED, axis=0)
        self.cNZ = np.cumsum(HED != 0, axis=0, dtype=np.int32)
        del HED
        SHR = np.full((T, N), np.nan, np.float64); V = np.zeros((T, N), np.float64)
        for y in range(idx[0].year, idx[-1].year + 1):
            d = XL.load('daily', max(a, f'{y}-01-01'), min(b, f'{y}-12-31'), columns=['date', 'code', 'market', 'shares', 'volume'])
            d = d[d['market'].isin(['twse', 'tpex']) & d['code'].isin(cmap)].drop_duplicates(['date', 'code'], keep='last')
            ti = d['date'].astype(str).map(dmap); ok = ti.notna().to_numpy()
            t = ti.to_numpy()[ok].astype(int); j = d['code'].map(cmap).to_numpy()[ok].astype(int)
            SHR[t, j] = d['shares'].to_numpy()[ok].astype(float); V[t, j] = np.nan_to_num(d['volume'].to_numpy()[ok].astype(float))
            del d
        SHR[SHR <= 0] = np.nan
        self.SHR = pd.DataFrame(SHR).ffill(limit=5).to_numpy(np.float32)
        self.cV = np.cumsum(V, axis=0)
        del SHR, V
        gc.collect()
        self._c = {}

    def feats(self, k, lag=LAG_MAIN):
        key = (int(k), int(lag))
        if key in self._c:
            return self._c[key]
        e = k - lag
        shr = np.asarray(self.SHR[e], np.float64)
        F = {}
        with np.errstate(invalid='ignore', divide='ignore'):
            for n in WINDOWS:
                if e - n < 0:
                    F[f'H{n}'] = np.full(self.P.N, np.nan); F[f'HV{n}'] = np.full(self.P.N, np.nan)
                    continue
                s = self.cH[e] - self.cH[e - n]; v = self.cV[e] - self.cV[e - n]
                F[f'H{n}'] = s / shr
                F[f'HV{n}'] = np.where(v > 0, s / v, np.nan)
        F = {c: np.where(np.isfinite(x), x, np.nan) for c, x in F.items()}
        F['ACT'] = (self.cNZ[e] - self.cNZ[e - ACT_WIN]) >= ACT_MIN if e - ACT_WIN >= 0 else np.zeros(self.P.N, bool)
        self._c[key] = F
        return F


def pools(P, UA, F, k, sgn):
    base = UA[k] & F['ACT'] & np.isfinite(F[sgn])
    v = np.where(UA[k], np.nan_to_num(P.V60s[k].astype(np.float64), nan=-1.0), -np.inf)
    top = np.zeros(P.N, bool); top[np.argsort(-v, kind='stable')[:TOPN_BIG]] = True
    return dict(W=base, W300=base & top)


def order_cell(P, UA, F, k, cell):
    """回傳依訊號排序（好→差＝避險賣超最多→買超最多）的股池索引、分數（＝負的訊號值，越大越好）、達買進門檻（訊號 < 0）的布林。同分依 60 日均成交值大者優先。"""
    sgn, pool = cell.split('|')
    ok = pools(P, UA, F, k, sgn)[pool]
    sc = -F[sgn]
    idx = np.flatnonzero(ok)
    v60 = np.nan_to_num(P.V60s[k][idx].astype(np.float64), nan=0.0)
    o = idx[np.lexsort((-v60, -sc[idx]))]
    return o, sc, sc[o] > 0


def make_signal(P, UA, FU, RT, cell, shift=0, lag=LAG_MAIN, first=FIRST_MONTH, rng=None):
    """cell → simulate_s10 要的 S。'CUR'＝名單永遠空白（全 0050）。rng 不為 None＝隨機對照（同股池、同檔數、同出場緩衝，名次隨機）。"""
    sig = np.zeros((P.T, P.N), bool); rank = np.full((P.T, P.N), np.nan); X = np.zeros((P.T, P.N), bool)
    info = []
    for m, k in signal_rows(P, RT, shift, first):
        if cell == 'CUR':
            info.append(dict(month=str(m), k=int(k), n_tgt=NPICK))
            continue
        F = FU.feats(k, lag)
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
