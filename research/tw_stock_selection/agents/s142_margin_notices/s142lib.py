#!/usr/bin/env python3
"""S142 共用程式庫：上市「調整融資比率／融券保證金成數」公告（強制降槓桿）當選股（買進家族）或避開（避開家族）訊號。
引擎：沿用 S140 的載入（agents/s140_sbl_signal/s140lib.load＝正式管線五個開關全開）與模擬（s10lib.simulate_s10 原函式、W10_70、嚴成本、空位 0050）；
      S140／S141 的任何檔案都不改。
資料（只讀）：raw/tsd_extra/marginratio_notices_twse（每日公告名單快照；同一檔同一天多列＝各原因一列＋合計一列）。
  catalog：「公告日即資料日；生效日在公告之後，用公告日的次一交易日」。實測新進名單者各原因 adjust_from（調整起日）99% ＝ 公告日的次一交易日。
  數值欄（margin_cut 等）在原檔解析錯位，不用；只用「在不在名單」與 adjust_from。
事件與時點（公告時間不可得 → 一律視為盤後公告，隔一個交易日開盤才能用）：
  ENT（新進名單）：快照日 d（列 d）名單有、前一個交易日快照沒有，且至少一個原因的 adjust_from > d（新的一次調整，排除舊調整重新出現）。
      可交易列 a＝d＋1（＝生效日，開盤買／賣）。
  RST（解除，出名單）：列 r 的快照沒有、列 r−1 的快照有 → 列 r 收盤後才知道 → 可交易列 a＝r＋1。
  ON[t]：列 t 快照在名單上（列 t 收盤後可知）。缺快照的交易日沿用前一日（data_check 回報缺幾天）。
買進家族：名單換成事件名單（股池＝正式上市流動性池 UT，與 SURGE 同；最多 10 檔、每檔＝衛星 ÷ 10），固定持有 H 個交易日（引擎 max_hold），
          底倉拉回照正式 A10 換股日。對照 CUR_B＝同引擎全 0050。
避開家族：正式 SURGE（E0，只上市）買進名單剔除條件股（不遞補、錢照引擎放 0050），或持有中遇 ENT 就在生效日開盤賣。對照 CUR_A＝正式 E0。
一律 python3 -I -B。"""
import sys, gc, glob
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
sys.path.insert(0, str(AG / 's140_sbl_signal'))
import s140lib as B                                         # noqa: E402  載入、seg_dd、fresh_from、signal_rows（未改動 S140 任何檔案）
from s140lib import s10lib, s2lib, stlib, cslib, COSTS     # noqa: E402,F401
SRC = AG.parent / 'raw' / 'tsd_extra' / 'marginratio_notices_twse'
SCR = B.SCR.parent / 's142'
SCR.mkdir(parents=True, exist_ok=True)

CAPS, SHIFTS, SEGMENTS, SEGV, TARGET = B.CAPS, B.SHIFTS, B.SEGMENTS, B.SEGV, B.TARGET
REASONS = ('股價波動過度劇烈', '成交量過度異常', '股權過度集中', '監視第二次處置')
DROP = -0.10                                               # DN：生效後 5 個交易日（d 收盤 → a+4 收盤，含息）跌幅 ≤ −10%
NSLOT = 10

# ---------------------------------------------------------------- 格子（PREREG 登記；之後不得改）
BUY = {   # id: (事件, 延後交易日, 條件, 持有日)；買進列＝a＋延後（開盤）
    'ENT_H5': ('ENT', 0, 'all', 5), 'ENT_H20': ('ENT', 0, 'all', 20),
    'D5_H10': ('ENT', 5, 'all', 10), 'D5_H20': ('ENT', 5, 'all', 20), 'DN_H10': ('ENT', 5, 'drop', 10),
    'RST_H10': ('RST', 0, 'all', 10), 'RST_H20': ('RST', 0, 'all', 20)}
AVOID = {  # id: (條件, 動作, 回看交易日)
    'SKIP_ON': ('ON', 'skip', 0), 'SKIP_NEW20': ('ENT', 'skip', 20), 'SKIP_NEW5': ('ENT', 'skip', 5), 'EXIT_ENT': ('ENT', 'exit', 0)}
CELLS = tuple(BUY) + tuple(AVOID)


class Events:
    def __init__(self, P):
        idx = pd.DatetimeIndex(P.IDX)
        dmap = {str(d.date()): i for i, d in enumerate(idx)}
        cmap = {str(c): j for j, c in enumerate(P.COLS)}
        d = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'reason', 'adjust_from']) for f in sorted(glob.glob(str(SRC / '*' / '*.parquet')))],
                      ignore_index=True)
        d['date'] = d['date'].astype(str)
        snap = sorted(d['date'].unique())
        self.n_snap = len(snap)
        self.snap_off_cal = [s for s in snap if s not in dmap and s <= str(idx[-1].date())]
        srow = sorted(dmap[s] for s in snap if s in dmap)
        t_first = srow[0]
        self.t_first = t_first
        self.missing_rows = [int(t) for t in range(t_first, len(idx)) if t not in set(srow)]
        d = d[d['date'].isin(dmap) & d['code'].isin(cmap)].copy()
        d['t'] = d['date'].map(dmap).astype(int); d['j'] = d['code'].map(cmap).astype(int)
        ON = np.zeros((P.T, P.N), bool)
        tot = d[d['reason'] == ''][['t', 'j']].drop_duplicates()
        ON[tot['t'].to_numpy(), tot['j'].to_numpy()] = True
        have = np.zeros(P.T, bool); have[srow] = True
        for t in range(t_first + 1, P.T):                    # 缺快照的交易日沿用前一日
            if not have[t]:
                ON[t] = ON[t - 1]
        ON[:t_first] = False
        self.ON = ON
        # 新的一次調整：該日至少一個原因 adjust_from > 快照日
        r = d[d['reason'].isin(REASONS) & (d['adjust_from'] != '')]
        newadj = r[r['adjust_from'] > r['date']][['t', 'j']].drop_duplicates()
        NEW = np.zeros((P.T, P.N), bool); NEW[newadj['t'].to_numpy(), newadj['j'].to_numpy()] = True
        sec = r[(r['reason'] == '監視第二次處置') & (r['adjust_from'] > r['date'])][['t', 'j']].drop_duplicates()
        SEC = np.zeros((P.T, P.N), bool); SEC[sec['t'].to_numpy(), sec['j'].to_numpy()] = True
        ent = ON.copy(); ent[1:] &= ~ON[:-1]; ent[:t_first + 1] = False
        ent &= have[:, None]
        self.n_ent_raw = int(ent.sum())
        ent &= NEW
        rst = ~ON; rst[1:] &= ON[:-1]; rst[:t_first + 1] = False
        rst &= have[:, None]
        dd, jj = np.nonzero(ent)
        e = pd.DataFrame(dict(ev='ENT', d=dd, a=dd + 1, j=jj, sec=SEC[dd, jj]))
        rr, jr = np.nonzero(rst)
        x = pd.DataFrame(dict(ev='RST', d=rr, a=rr + 1, j=jr, sec=False))
        df = pd.concat([e, x], ignore_index=True)
        df = df[(df['a'] >= 70) & (df['a'] < P.T)].reset_index(drop=True)
        G = P.G
        a, j = df['a'].to_numpy(), df['j'].to_numpy()
        with np.errstate(invalid='ignore', divide='ignore'):
            ok = a + 4 < P.T
            r5 = np.full(len(df), np.nan)
            r5[ok] = G[a[ok] + 4, j[ok]] / G[a[ok] - 1, j[ok]] - 1    # d 收盤 → a+4 收盤
        df['r5post'] = r5
        df['code'] = [str(P.COLS[k]) for k in j]
        df['date'] = [str(idx[k].date()) for k in df['d'].to_numpy()]
        self.df = df
        self.idx = idx
        del d, tot, r, NEW, SEC, ent, rst
        gc.collect()

    def select(self, ev, cond='all'):
        x = self.df[self.df['ev'] == ev]
        if cond == 'drop':
            x = x[x['r5post'] <= DROP]
        return x


def a10_info(P, RT, shift=0):
    return [dict(month=str(m), k=int(k), n_tgt=NSLOT) for m, k in B.signal_rows(P, RT, shift)]


def buy_rows(EV, cell, shift=0):
    """回傳 (訊號列 k, 欄 j, 排序分數)。訊號列 k＝買進列 − 1；買進列＝a＋延後＋位移。"""
    ev, delay, cond, H = BUY[cell]
    x = EV.select(ev, cond)
    k = x['a'].to_numpy() - 1 + delay + shift
    return k, x['j'].to_numpy(), x


def buy_signal(P, U, RT, EV, cell, shift=0):
    ev, delay, cond, H = BUY[cell]
    k, j, x = buy_rows(EV, cell, shift)
    ok = (k >= 1) & (k < P.T - 1)
    k, j = k[ok], j[ok]
    sig = np.zeros((P.T, P.N), bool); rank = np.full((P.T, P.N), np.nan)
    if cond == 'drop':
        sc = -x['r5post'].to_numpy()[ok]                    # 跌越多越優先
    else:
        sc = np.nan_to_num(P.V60s[k, j].astype(np.float64), nan=0.0)   # 60 日均成交值大者優先
    sig[k, j] = True; rank[k, j] = sc
    return dict(sig=sig, rank=rank, X=np.zeros((P.T, P.N), bool), SD=None, max_hold=H, info=a10_info(P, RT, shift),
                sigrows=np.zeros(P.T, bool), kind='buy')


def avoid_signal(P, UT, RT, EV, cell, shift=0, S0=None):
    cond, act, W = AVOID[cell]
    S0 = S0 if S0 is not None else s10lib.make_signal_s10(P, UT, RT, shift=shift)
    S2 = dict(S0); rec = []
    if act == 'skip':
        if cond == 'ON':
            M = EV.ON
            hitf = lambda k, t: bool(M[k, t])
        else:
            x = EV.select('ENT')
            E = np.zeros((P.T, P.N), bool); E[x['d'].to_numpy(), x['j'].to_numpy()] = True   # 列 d 收盤後已知
            cs = np.cumsum(E, axis=0, dtype=np.int32)
            hitf = lambda k, t: cs[k, t] - (cs[k - W, t] if k - W >= 0 else 0) > 0             # 公告在 (k−W, k]
        sig = S0['sig'].copy(); rank = S0['rank'].copy()
        for inf in S0['info']:
            k = inf['k']
            tgt = np.flatnonzero(S0['sig'][k])
            hit = [int(t) for t in tgt if hitf(k, t)]
            if hit:
                sig[k, hit] = False; rank[k, hit] = np.nan
            rec.append(dict(month=inf['month'], k=int(k), n=int(len(tgt)), removed=[str(P.COLS[t]) for t in hit]))
        S2['sig'] = sig; S2['rank'] = rank
    else:                                                   # exit：列 d 標記 → 生效日 a＝d＋1 開盤賣
        x = EV.select('ENT')
        X = S0['X'].copy()
        X[x['d'].to_numpy(), x['j'].to_numpy()] = True
        S2['X'] = X
    S2['kind'] = 'avoid'; S2['rec'] = rec
    return S2


def fresh(S, P, TBi):
    if S.get('kind') == 'buy':
        S2 = dict(S); sig = S['sig'].copy(); rank = S['rank'].copy()
        sig[:TBi] = False; rank[:TBi] = np.nan
        S2['sig'] = sig; S2['rank'] = rank
        return S2
    return B.fresh_from(S)


def sim(P, S, U, cap=1e6, cost='strict', block=None, TBi=None):
    S1 = fresh(S, P, TBi) if TBi is not None else S
    return s10lib.simulate_s10(P, S1, U, sat_w=0.7, sizing='W10', lock=False, cost=COSTS[cost], capital=cap, block=block)


def cur_signal(P, RT, shift=0):
    return dict(sig=np.zeros((P.T, P.N), bool), rank=np.full((P.T, P.N), np.nan), X=np.zeros((P.T, P.N), bool), SD=None, max_hold=None,
                info=a10_info(P, RT, shift), sigrows=np.zeros(P.T, bool), kind='buy')
