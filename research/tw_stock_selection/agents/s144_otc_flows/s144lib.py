#!/usr/bin/env python3
"""S144 共用程式庫：上櫃（及上市＋上櫃合併）外資持股比例與法人逐股買賣超當「獨立排序」選股，正式引擎設定。
引擎：沿用 S140 的載入與模擬（agents/s140_sbl_signal/s140lib：正式管線五個開關全開、s10lib.simulate_s10 原函式、W10_70、嚴成本、空位 0050），
      S140 任何檔案都不改。換股日＝正式 A10 換股日（每月一次）；池內訊號排名前 10 買、換股日跌出前 30 才賣（X30）。同 S143。
資料（只讀）：
  - 上櫃外資持股比例逐日：raw/ext_tpex_hist/tables/tpex_qfii_daily_early.parquet（2012-07-09～2017-12-25）＋raw/ext_ownership/derived/tpex_qfii_daily.parquet（2017-12-26～）；foreign_pct（%）。
  - 外資持股比例月底（上市＋上櫃）：raw/ext_ownership/upstream_tsd/data/meta/foreign_holding/foreign_holding_<年>.csv.gz；foreign_pct（%）。
  - 三大法人逐股逐日買賣超（股）：raw/tsd_extra/inst_twse（2012-05～）、inst_tpex（2015-01～）：foreign、trust、dealer_self（不含自營避險）。
  - 發行股數：raw/tsd_extra/daily 的 shares（同 S140）。
時點：T 日資料 T 日盤後公布 → 保守用延遲 1 日（訊號日 k 收盤決定、k＋1 開盤成交，只用列 e＝k−1 以前的資料）；月底表：月底列 ≤ e。
訊號（越高越好）：
  FL      最近一個月底的外資持股比例（%）
  FM1     最近月底 − 前一月底的外資持股比例變化（百分點）
  FD20    上櫃逐日外資持股比例 20 個交易日變化（百分點；列 e − 列 e−20）
  FD60    同上 60 日
  INST20  近 20 個交易日（外資＋投信＋自營商自行買賣）淨買超股數 ÷ 發行股數（至少 15 日有資料）
  TRUST20 近 20 個交易日投信淨買超 ÷ 發行股數
股池：O＝流動性池（60 日均額 ≥ 1,000 萬、收盤 ≥ 10、非創新板；列 k）中上櫃股；M＝流動性池上市＋上櫃；M300＝M ∩ 60 日均成交值前 300 名。
一律 python3 -I -B；暫存放 scratchpad/s144。"""
import sys, gc, glob
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
ROOT = AG.parent
sys.path.insert(0, str(AG / 's140_sbl_signal'))
import s140lib as B                                         # noqa: E402
from s140lib import s10lib, s2lib, stlib, cslib, COSTS, XL   # noqa: E402,F401
SCR = B.SCR.parent / 's144'
SCR.mkdir(parents=True, exist_ok=True)
QF_EARLY = ROOT / 'raw' / 'ext_tpex_hist' / 'tables' / 'tpex_qfii_daily_early.parquet'
QF_LATE = ROOT / 'raw' / 'ext_ownership' / 'derived' / 'tpex_qfii_daily.parquet'
FH = ROOT / 'raw' / 'ext_ownership' / 'upstream_tsd' / 'data' / 'meta' / 'foreign_holding'

CAPS, SHIFTS, SEGMENTS, SEGV, TARGET = B.CAPS, B.SHIFTS, B.SEGMENTS, B.SEGV, B.TARGET
load, signal_rows, fresh_from, seg_dd, top5_share = B.load, B.signal_rows, B.fresh_from, B.seg_dd, B.top5_share
FIRST_MONTH = B.FIRST_MONTH
NPICK, NEXIT, TOPN_BIG, LAG_MAIN = 10, 30, 300, 1
MIN_INST_DAYS = 15

# ---------------------------------------------------------------- 格子（PREREG 登記；之後不得改）
CELLS = ('FL|O', 'FD20|O', 'FD60|O', 'INST20|O', 'TRUST20|O',
         'FL|M', 'FM1|M', 'INST20|M', 'TRUST20|M',
         'FL|M300', 'INST20|M300')
SIGNALS = ('FL', 'FM1', 'FD20', 'FD60', 'INST20', 'TRUST20')


class FLOW:
    def __init__(self, P):
        self.P = P
        idx = pd.DatetimeIndex(P.IDX); T, N = P.T, P.N
        dmap = {d: i for i, d in enumerate(idx.strftime('%Y-%m-%d'))}
        cmap = {str(c): j for j, c in enumerate(P.COLS)}
        a, b = str(idx[0].date()), str(idx[-1].date())
        self.rows = {}

        def put(M, df, dcol, ccol, vcol):
            ti = df[dcol].map(dmap); cj = df[ccol].map(cmap)
            ok = (ti.notna() & cj.notna()).to_numpy()
            M[ti.to_numpy()[ok].astype(int), cj.to_numpy()[ok].astype(int)] = df[vcol].to_numpy()[ok].astype(np.float64)
            return int(ok.sum())
        # 上櫃逐日外資持股比例
        FPD = np.full((T, N), np.nan, np.float32)
        for f in (QF_EARLY, QF_LATE):
            q = pd.read_parquet(f, columns=['date', 'code', 'foreign_pct'])
            q['d'] = pd.to_datetime(q['date']).dt.strftime('%Y-%m-%d')
            self.rows[f.name] = put(FPD, q, 'd', 'code', 'foreign_pct')
            del q
        self.FPD = FPD
        # 月底外資持股比例（上市＋上櫃）：值放在月底那一列
        FME = np.full((T, N), np.nan, np.float32)
        n = 0
        for f in sorted(glob.glob(str(FH / 'foreign_holding_*.csv.gz'))):
            y = int(Path(f).name[16:20])
            if y < idx[0].year - 1 or y > idx[-1].year:
                continue
            q = pd.read_csv(f, dtype=str, usecols=['date', 'market', 'stock_id', 'foreign_pct'])
            q = q[q['market'].isin(['twse', 'tpex'])]
            q['foreign_pct'] = pd.to_numeric(q['foreign_pct'], errors='coerce')
            n += put(FME, q, 'date', 'stock_id', 'foreign_pct')
            del q
        self.rows['foreign_holding'] = n
        self.me_rows = np.flatnonzero(np.isfinite(FME).any(axis=1))
        self.me_off_cal = None
        self.FME = FME
        # 法人買賣超（股）
        INS = np.zeros((T, N), np.float64); TRU = np.zeros((T, N), np.float64); HAS = np.zeros((T, N), bool)
        for nm in ('inst_tpex', 'inst_twse'):                  # 後讀蓋先讀：同日兩邊都有時以上市為準
            m = 0
            for y in range(idx[0].year, idx[-1].year + 1):
                d = XL.load(nm, max(a, f'{y}-01-01'), min(b, f'{y}-12-31'), columns=['date', 'code', 'foreign', 'trust', 'dealer_self'])
                d = d[d['code'].isin(cmap)]
                d['d'] = d['date'].astype(str)
                ti = d['d'].map(dmap); ok = ti.notna().to_numpy()
                t = ti.to_numpy()[ok].astype(int); j = d['code'].map(cmap).to_numpy()[ok].astype(int)
                f_ = d['foreign'].to_numpy()[ok].astype(np.float64); tr = d['trust'].to_numpy()[ok].astype(np.float64)
                ds = d['dealer_self'].to_numpy()[ok].astype(np.float64)
                INS[t, j] = np.nan_to_num(f_) + np.nan_to_num(tr) + np.nan_to_num(ds); TRU[t, j] = np.nan_to_num(tr); HAS[t, j] = True
                m += int(ok.sum())
                del d
            self.rows[nm] = m
        self.cINS = np.cumsum(INS, axis=0); self.cTRU = np.cumsum(TRU, axis=0); self.cHAS = np.cumsum(HAS, axis=0, dtype=np.int32)
        del INS, TRU, HAS
        SHR = np.full((T, N), np.nan, np.float64)
        for y in range(idx[0].year, idx[-1].year + 1):
            d = XL.load('daily', max(a, f'{y}-01-01'), min(b, f'{y}-12-31'), columns=['date', 'code', 'market', 'shares'])
            d = d[d['market'].isin(['twse', 'tpex']) & d['code'].isin(cmap)].drop_duplicates(['date', 'code'], keep='last')
            ti = d['date'].astype(str).map(dmap); ok = ti.notna().to_numpy()
            SHR[ti.to_numpy()[ok].astype(int), d['code'].map(cmap).to_numpy()[ok].astype(int)] = d['shares'].to_numpy()[ok].astype(float)
            del d
        SHR[SHR <= 0] = np.nan
        self.SHR = pd.DataFrame(SHR).ffill(limit=5).to_numpy(np.float32)
        del SHR
        gc.collect()
        self._c = {}

    def feats(self, k, lag=LAG_MAIN):
        key = (int(k), int(lag))
        if key in self._c:
            return self._c[key]
        e = k - lag
        mer = self.me_rows[self.me_rows <= e]
        f64 = lambda x: np.asarray(x, np.float64)
        FL = f64(self.FME[mer[-1]]) if len(mer) else np.full(self.P.N, np.nan)
        FL0 = f64(self.FME[mer[-2]]) if len(mer) > 1 else np.full(self.P.N, np.nan)
        shr = f64(self.SHR[e])
        w = lambda c: c[e] - (c[e - 20] if e - 20 >= 0 else 0)
        nd = w(self.cHAS)
        with np.errstate(invalid='ignore', divide='ignore'):
            F = dict(FL=FL, FM1=FL - FL0, FD20=f64(self.FPD[e]) - f64(self.FPD[e - 20]), FD60=f64(self.FPD[e]) - f64(self.FPD[e - 60]),
                     INST20=np.where(nd >= MIN_INST_DAYS, w(self.cINS) / shr, np.nan), TRUST20=np.where(nd >= MIN_INST_DAYS, w(self.cTRU) / shr, np.nan))
        F = {c: np.where(np.isfinite(v), v, np.nan) for c, v in F.items()}
        self._c[key] = F
        return F


def pools(P, UA, F, k, sgn):
    base = UA[k] & np.isfinite(F[sgn])
    v = np.where(UA[k], np.nan_to_num(P.V60s[k].astype(np.float64), nan=-1.0), -np.inf)
    top = np.zeros(P.N, bool); top[np.argsort(-v, kind='stable')[:TOPN_BIG]] = True
    return dict(O=base & (P.MK[k] == 2), M=base, M300=base & top)


def score(F, sgn, mask=None):
    return F[sgn]


def order_cell(P, UA, F, k, cell):
    sgn, pool = cell.split('|')
    ok = pools(P, UA, F, k, sgn)[pool]
    sc = score(F, sgn)
    idx = np.flatnonzero(ok & np.isfinite(sc))
    v60 = np.nan_to_num(P.V60s[k][idx].astype(np.float64), nan=0.0)
    o = idx[np.lexsort((-v60, -sc[idx]))]
    s = np.full(P.N, np.nan); s[idx] = sc[idx]
    return o, s


def make_signal(P, UA, FU, RT, cell, shift=0, lag=LAG_MAIN, first=FIRST_MONTH, rng=None):
    sig = np.zeros((P.T, P.N), bool); rank = np.full((P.T, P.N), np.nan); X = np.zeros((P.T, P.N), bool)
    info = []
    for m, k in signal_rows(P, RT, shift, first):
        if cell == 'CUR':
            info.append(dict(month=str(m), k=int(k), n_tgt=NPICK))
            continue
        F = FU.feats(k, lag)
        o, sc = order_cell(P, UA, F, k, cell)
        if rng is not None:
            o = rng.permutation(o)
        tgt = o[:NPICK]
        sig[k, tgt] = True; rank[k, tgt] = -np.arange(len(tgt), dtype=float)
        X[k, :] = True; X[k, o[:NEXIT]] = False
        info.append(dict(month=str(m), k=int(k), sig_date=str(P.IDX[k].date()), n_pool=int(len(o)), n_tgt=int(len(tgt)), targets=[str(P.COLS[j]) for j in tgt]))
    sigrows = np.zeros(P.T, bool)
    if info:
        sigrows[[x['k'] for x in info]] = True
    return dict(sig=sig, rank=rank, X=X, SD=None, max_hold=None, info=info, sigrows=sigrows)


def sim(P, S, U, cap=1e6, cost='strict', block=None, fresh=False):
    S1 = fresh_from(S) if fresh else S
    return s10lib.simulate_s10(P, S1, U, sat_w=0.7, sizing='W10', lock=False, cost=COSTS[cost], capital=cap, block=block)
