#!/usr/bin/env python3
"""S140 共用程式庫：借券賣出餘額當「獨立」選股訊號（上市＋上櫃），正式引擎設定。
引擎：正式管線五個開關全開（EXRIGHT_FIX、DEADLINE_FIX、INS15_MASK、REDUCE_FIX、0050 官方含息；載入寫法同 agents/official_nav/run_official.py
      與 agents/s91_margin_short_interest/s91lib.load）；模擬＝s10lib.simulate_s10 原函式（W10_70：衛星 70%、每檔＝衛星 ÷ 10、最多 10 檔、
      空位與底倉 0050、嚴成本、A10 換股日次日開盤成交、5% 成交值上限、開盤漲停不買、跌停不賣），不做副本。
      本題只換「買進名單 sig／rank」與「出場 X」：SURGE 名單換成借券訊號名單；其餘引擎規則全部不動。
對照 CUR＝同一引擎、名單永遠空白（＝全部放 0050，含 0050 的買賣成本）；同資金、同位移成對比較。
SURGE＝正式 E0（make_signal_s10）在同一個載入裡重建，只用於驗收（2019 起 48.86%）與相關性描述。
借券資料（只讀）：raw/tsd_extra/sbl_twse、sbl_tpex（股；sbl_balance＝借券賣出當日餘額、sbl_limit＝次一營業日可限額）；
      daily（發行股數 shares、成交股數 volume）。同日上市上櫃都有時以上市為準。
時點：訊號日 d（列 k）收盤後決定、d＋1 開盤成交。借券賣出餘額（TWT93U）當晚公布；判定用 LAG＝1（只用 d−1 那天、列 e＝k−1 的資料，保守）。
      凍結格另跑 LAG＝0（描述）。
一律 python3 -I -B；暫存放 scratchpad/s140（面板快取，用完刪）。"""
import sys, gc
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
RAWX = AG.parent / 'raw' / 'tsd_extra'
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s140')
TMP = SCR / 'cache'
TMP.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(AG / 's19_xq_threshold'))
import s19lib                                              # noqa: E402
from s19lib import s10lib, s9lib, s8lib, s7lib, s6lib, s5lib, s4lib, s3lib, s2lib, stlib, cslib, COSTS   # noqa: E402,F401
for _mod, _attr in ((s19lib, 'S19'), (s10lib, 'S10'), (s9lib, 'S9'), (s8lib, 'S8'), (s7lib, 'S7'), (s6lib, 'S6'), (s5lib, 'S5'),
                    (s4lib, 'S4'), (s3lib, 'S3'), (s2lib, 'S2'), (stlib, 'S1'), (cslib, 'TMP')):
    setattr(_mod, _attr, TMP)
sys.path.insert(0, str(RAWX))
import tsd_extra_load as XL                                # noqa: E402

CAPS = (6e5, 8e5, 1e6, 1.5e6, 2e6)
SHIFTS = (0, 1, 2, 3)
SEGMENTS = dict(s19lib.SEGMENTS)
SEGV = ('2022', '2024-07~2025-04')
FIRST_MONTH = pd.Period('2016-01', 'M')                    # 訊號 2016-02 起（同正式引擎的第一個 SURGE 訊號月）
VALID_FIRST_MONTH = pd.Period('2021-12', 'M')              # 驗證期：營收月份 ≥ 2021-12（訊號日 2022-01 起）
TARGET = dict(since2019=0.4886246519182116, full=0.3446294016617564, maxdd=-0.3160938700293674, n_closed=381, n_all=389)
P0 = (2876, 2145, '2026-10-22')                 # S91 時是 2142；面板之後多 3 個代號（驗收看 E0 數字）
LAG_MAIN = 1
NPICK = 10
TOPN_BIG = 300                                             # 大中型池：60 日均成交值前 300 名

# ---------------------------------------------------------------- 格子（PREREG 登記；之後不得改）
SIGNALS = ('LVL', 'D20', 'D60')        # 低者優先：借券賣出餘額占股本最低／近 20 日減最多／近 60 日減最多
POOLS = ('A', 'B')                     # A＝全部可借券賣出股（流動性池、上市＋上櫃、非創新板、sbl_limit>0）；B＝A ∩ 60 日均成交值前 300 名
EXITS = (20, 50)                       # 換股日跌出名次前 20／前 50 就賣
CELLS = tuple(f'{s}|{p}|X{x}' for s in SIGNALS for p in POOLS for x in EXITS)


def load():
    """逐行照 official_nav/run_official.py 的載入（同 s91lib.load）。回傳 P, UA（上市＋上櫃流動性池、非創新板）, UT（只上市，E0 用）, RT。"""
    assert cslib.EXRIGHT_FIX is False and cslib.DEADLINE_FIX is False and cslib.INS15_MASK is False
    assert cslib.REDUCE_FIX is False and cslib.E50_SOURCE is None
    cslib.EXRIGHT_FIX = True; cslib.DEADLINE_FIX = True; cslib.INS15_MASK = True
    cslib.REDUCE_FIX = True; cslib.E50_SOURCE = cslib.E50_OFFICIAL_CSV
    P = s19lib.load()
    assert P.exright_fix and P.reduce_fix and P.e50_source == str(cslib.E50_OFFICIAL_CSV)
    print('P0', P.T, P.N, str(P.IDX[-1].date()), flush=True)
    assert (P.T, P.N, str(P.IDX[-1].date())) == P0, 'P0 失敗'
    s19lib.e50_fix_suspension(P)
    INNOV, _ = s4lib.innov_panel(P)
    UT = stlib.universe(P, 'twse') & ~INNOV
    UA = stlib.universe(P, 'all') & ~INNOV
    del INNOV
    S, _ = s19lib.rev_std(P)
    avA = s19lib.a10_rows(P, list(S.index))
    V60 = np.array(P.V60, dtype=np.float32, copy=True)
    for a in ('H', 'L', 'VOL', 'CHG', 'HF', 'VOLF', 'adjH', 'HI240', 'MA60', 'nbar', 'F_HI', 'IDXC', 'listed', 'NEARHI', 'V60', 'liq', 'has'):
        if hasattr(P, a):
            delattr(P, a)
    P.V60s = V60
    gc.collect()
    return P, UA, UT, dict(S=S, av=avA)


class SBL:
    """借券賣出餘額面板（T×N float32；沒有資料列＝NaN）＋發行股數、20 日均量。"""
    def __init__(self, P):
        idx = pd.DatetimeIndex(P.IDX); codes = [str(c) for c in P.COLS]
        a, b = str(idx[0].date()), str(idx[-1].date())
        self.T, self.N = len(idx), len(codes)
        dmap = {str(d.date()): i for i, d in enumerate(idx)}
        cmap = {c: j for j, c in enumerate(codes)}
        self.BAL = np.full((self.T, self.N), np.nan, np.float32)
        self.LIM = np.full((self.T, self.N), np.nan, np.float32)
        self.rows = {}
        for nm in ('sbl_tpex', 'sbl_twse'):                  # 後讀蓋先讀：同日兩邊都有時以上市為準
            n = 0
            for y in range(idx[0].year, idx[-1].year + 1):
                df = XL.load(nm, max(a, f'{y}-01-01'), min(b, f'{y}-12-31'), columns=['date', 'code', 'sbl_balance', 'sbl_limit'])
                df = df[df['code'].isin(cmap)]
                ti = df['date'].astype(str).map(dmap); ok = ti.notna().to_numpy()
                t = ti.to_numpy()[ok].astype(int); j = df['code'].map(cmap).to_numpy()[ok]
                self.BAL[t, j] = df['sbl_balance'].to_numpy()[ok].astype(np.float32)
                self.LIM[t, j] = df['sbl_limit'].to_numpy()[ok].astype(np.float32)
                n += int(ok.sum())
                del df
            self.rows[nm] = n
        SHR = np.full((self.T, self.N), np.nan, np.float64); V = np.full((self.T, self.N), np.nan, np.float64)
        for y in range(idx[0].year, idx[-1].year + 1):
            d = XL.load('daily', max(a, f'{y}-01-01'), min(b, f'{y}-12-31'), columns=['date', 'code', 'market', 'shares', 'volume'])
            d = d[d['market'].isin(['twse', 'tpex']) & d['code'].isin(cmap)].drop_duplicates(['date', 'code'], keep='last')
            ti = d['date'].astype(str).map(dmap); ok = ti.notna().to_numpy()
            t = ti.to_numpy()[ok].astype(int); j = d['code'].map(cmap).to_numpy()[ok]
            SHR[t, j] = d['shares'].to_numpy()[ok].astype(float); V[t, j] = d['volume'].to_numpy()[ok].astype(float)
            del d
        SHR[SHR <= 0] = np.nan
        self.SHR = SHR.astype(np.float32); del SHR
        av = np.array(pd.DataFrame(V).rolling(20, min_periods=10).mean().to_numpy(), dtype=np.float64, copy=True)
        av[av <= 0] = np.nan
        self.AV20 = av.astype(np.float32); del V, av
        gc.collect()
        self._c = {}

    def feats(self, k, lag=LAG_MAIN):
        """訊號列 k、延遲 lag：LVL＝餘額 ÷ 股數；D20／D60＝近 20／60 個交易日餘額增減 ÷ 股數；DTC＝餘額 ÷ 20 日均量；LIM＝可限額（>0＝可借券賣出）。"""
        key = (int(k), int(lag))
        if key in self._c:
            return self._c[key]
        e = k - lag
        f = lambda x: np.asarray(x, np.float64)
        bal, shr = f(self.BAL[e]), f(self.SHR[e])
        with np.errstate(invalid='ignore', divide='ignore'):
            F = dict(LVL=bal / shr, D20=(bal - f(self.BAL[e - 20])) / shr, D60=(bal - f(self.BAL[e - 60])) / shr, DTC=bal / f(self.AV20[e]),
                     LIM=f(self.LIM[e]), BAL=bal)
        F = {c: np.where(np.isfinite(v), v, np.nan) for c, v in F.items()}
        self._c[key] = F
        return F


def pools(P, UA, F, k):
    """訊號列 k 的兩個股池（布林長度 N）。A＝UA[k] 且（列 e）有借券資料列、可限額 > 0、股數有值；B＝A 且 60 日均成交值在 UA[k] 內前 300 名。"""
    A = UA[k] & np.isfinite(F['LIM']) & (F['LIM'] > 0) & np.isfinite(F['LVL'])
    v = np.where(UA[k], np.nan_to_num(P.V60s[k].astype(np.float64), nan=-1.0), -np.inf)
    top = np.zeros(P.N, bool)
    top[np.argsort(-v, kind='stable')[:TOPN_BIG]] = True
    return dict(A=A, B=A & top & UA[k])


def signal_rows(P, RT, shift=0, first=FIRST_MONTH):
    """換股日＝正式 A10 換股日（含期限例外表），營收月份 first 起。回傳 [(月份, 列 k)]。"""
    out = []
    for m in RT['S'].index:
        if m < first:
            continue
        k0 = RT['av'][m]
        if k0 >= P.T or k0 < 61:
            continue
        k = k0 + shift
        if k < P.T:
            out.append((m, int(k)))
    return out


def order_cell(P, UA, F, k, cell):
    """回傳依訊號排序（好→差）的股池索引與分數（分數越大越好＝負的訊號值）。同值依 60 日均成交值大者優先。"""
    sgn, pool, _ = cell.split('|')
    ok = pools(P, UA, F, k)[pool] & np.isfinite(F[sgn])
    idx = np.flatnonzero(ok)
    sc = -F[sgn][idx]
    v60 = np.nan_to_num(P.V60s[k][idx].astype(np.float64), nan=0.0)
    o = idx[np.lexsort((-v60, -sc))]
    score = np.full(P.N, np.nan); score[idx] = -F[sgn][idx]
    return o, score


def make_signal(P, UA, SB, RT, cell, shift=0, lag=LAG_MAIN, first=FIRST_MONTH, rng=None):
    """cell → simulate_s10 要的 S。'CUR'＝名單永遠空白（全 0050）。rng 不為 None＝隨機對照（同股池、同出場緩衝，名次隨機）。"""
    sig = np.zeros((P.T, P.N), bool); rank = np.full((P.T, P.N), np.nan); X = np.zeros((P.T, P.N), bool)
    info = []
    for m, k in signal_rows(P, RT, shift, first):
        if cell == 'CUR':
            continue
        F = SB.feats(k, lag)
        o, score = order_cell(P, UA, F, k, cell)
        if rng is not None:
            o = rng.permutation(o); score = np.full(P.N, np.nan); score[o] = -np.arange(len(o), dtype=float)
        nx = int(cell.split('|')[2][1:])
        tgt = o[:NPICK]
        sig[k, tgt] = True; rank[k, tgt] = score[tgt] if rng is None else -np.arange(len(tgt), dtype=float)
        X[k, :] = True; X[k, o[:nx]] = False
        info.append(dict(month=str(m), k=int(k), sig_date=str(P.IDX[k].date()), n_pool=int(len(o)), n_tgt=int(len(tgt)), targets=[str(P.COLS[j]) for j in tgt]))
    sigrows = np.zeros(P.T, bool)
    if info:
        sigrows[[x['k'] for x in info]] = True
    return dict(sig=sig, rank=rank, X=X, SD=None, max_hold=None, info=info, sigrows=sigrows)


def fresh_from(S, first_month=VALID_FIRST_MONTH):
    """只保留營收月份 ≥ first_month 的進場訊號（出場 X 不動；同 s91lib.fresh_from）。"""
    S2 = dict(S)
    sig = S['sig'].copy(); rank = S['rank'].copy()
    for x in S['info']:
        if pd.Period(x['month'], 'M') < first_month:
            sig[x['k'], :] = False; rank[x['k'], :] = np.nan
    S2['sig'] = sig; S2['rank'] = rank
    return S2


def sim(P, S, U, cap=1e6, cost='strict', block=None, fresh=False):
    """W10_70、嚴成本、空位 0050；原引擎 s10lib.simulate_s10（寫法同 run_official.py 的 sim('E0', …)）。"""
    S1 = fresh_from(S) if fresh else S
    return s10lib.simulate_s10(P, S1, U, sat_w=0.7, sizing='W10', lock=False, cost=COSTS[cost], capital=cap, block=block)


def seg_dd(nav, keys=tuple(SEGMENTS)):
    o = {}
    for k in keys:
        a, b = SEGMENTS[k]
        s = nav.loc[a:b].dropna()
        o[k] = float((s / s.cummax() - 1).min()) if len(s) > 2 else float('nan')
    return o


def top5_share(lg, nav, cap):
    x = lg[lg['why'] != 'open_end'].sort_values('pnl', ascending=False).head(5)
    return float(x['pnl'].sum() / (nav.iloc[-1] - cap))
