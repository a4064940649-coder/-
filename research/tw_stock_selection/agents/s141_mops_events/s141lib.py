#!/usr/bin/env python3
"""S141 共用程式庫：重大訊息「法說會公告」與「澄清媒體報導」事件當選股（買進家族）或避開（避開家族）訊號。
引擎：沿用 S140 的載入（agents/s140_sbl_signal/s140lib.load＝正式管線五個開關全開）與模擬（s10lib.simulate_s10 原函式、W10_70、嚴成本、空位 0050）。
  買進家族：名單換成事件名單（每天都可能有買進；最多 10 檔、每檔＝衛星 ÷ 10），固定持有 H 個交易日（引擎 max_hold），沒有其他出場；
            底倉拉回照正式 A10 換股日（info 放正式換股日）。對照 CUR_B＝同引擎全 0050。股池＝上市＋上櫃流動性池、非創新板（同 S140 的 UA）。
  避開家族：正式 SURGE（E0，只上市）買進名單剔除有事件的股票（不遞補、錢照引擎放 0050），或持有中遇事件就賣。對照 CUR_A＝正式 E0。
資料（只讀）：raw/ext_events/news_subjects/news_<年>.csv.gz（公開資訊觀測站重大訊息主旨；avail_date＝可交易日：
  交易日 09:00 前發布 → 當天開盤可用；盤中、盤後、假日 → 次一交易日開盤）。只用 market ∈ {sii, otc}。
事件時點：事件可交易列 a＝avail_date 在日 K 日曆中的列；引擎在 t 日開盤買 sig[t−1] 的名單 → 買進訊號放在列 a−1（＝a 日開盤買）。
一律 python3 -I -B。"""
import sys, gc, re
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
sys.path.insert(0, str(AG / 's140_sbl_signal'))
import s140lib as B                                         # noqa: E402  載入、sim、seg_dd、fresh_from（未改動 S140 任何檔案）
from s140lib import s10lib, s2lib, stlib, cslib, COSTS     # noqa: E402,F401
NEWS = AG.parent / 'raw' / 'ext_events' / 'news_subjects'
SCR = B.SCR.parent / 's141'
SCR.mkdir(parents=True, exist_ok=True)

CAPS, SHIFTS, SEGMENTS, SEGV, TARGET = B.CAPS, B.SHIFTS, B.SEGMENTS, B.SEGV, B.TARGET
IR_PAT = '法人說明會|法說會'
IR_EXCL = '更正|補充|取消|延期|摘要|簡報|英文'            # 更正／補充／取消／延期、會後摘要與簡報、同場英文版：不算新事件
SELF_PAT = '召開|自辦'
INVITED_PAT = '受邀|參加|參與|應邀|邀請'
IR_DEDUP = 10                                              # 同代號 10 個交易日內的法說公告只留第一則
CLR_DROP = -0.05                                           # 澄清前 5 日（a−6 收盤 → a−1 收盤，含息）跌幅 ≤ −5%
NSLOT = 10

# ---------------------------------------------------------------- 格子（PREREG 登記；之後不得改）
BUY = {   # id: (事件, 條件, 持有日)
    'IR_H5': ('IR', 'all', 5), 'IR_H10': ('IR', 'all', 10), 'IR_H20': ('IR', 'all', 20), 'IRSELF_H10': ('IR', 'self', 10),
    'CLRDN_H5': ('CLR', 'drop', 5), 'CLRDN_H10': ('CLR', 'drop', 10), 'CLR_H10': ('CLR', 'all', 10)}
AVOID = {  # id: (事件, 動作, 回看交易日)
    'SKIP_CLR20': ('CLR', 'skip', 20), 'SKIP_CLR5': ('CLR', 'skip', 5), 'EXIT_CLR': ('CLR', 'exit', 0), 'SKIP_IR20': ('IR', 'skip', 20)}
CELLS = tuple(BUY) + tuple(AVOID)


class Events:
    """事件表：每一列＝(a 可交易列, j 代號欄, 類別, 子類, r5 澄清前 5 日報酬)。"""
    def __init__(self, P):
        idx = pd.DatetimeIndex(P.IDX)
        cmap = {str(c): j for j, c in enumerate(P.COLS)}
        fr = []
        for y in range(2015, idx[-1].year + 1):
            d = pd.read_csv(NEWS / f'news_{y}.csv.gz', dtype=str, usecols=['stock_id', 'date', 'time', 'market', 'subject', 'avail_date', 'kw_class'])
            fr.append(d[d['market'].isin(['sii', 'otc'])])
        d = pd.concat(fr, ignore_index=True); del fr
        d['subject'] = d['subject'].fillna('')
        isir = d['subject'].str.contains(IR_PAT) & ~d['subject'].str.contains(IR_EXCL)
        isclr = d['kw_class'].fillna('').str.contains('clarification')
        d = d[isir | isclr].copy()
        d['ev'] = np.where(isir.loc[d.index], 'IR', 'CLR')
        d['self'] = d['subject'].str.contains(SELF_PAT) & ~d['subject'].str.contains(INVITED_PAT)
        d = d[d['stock_id'].isin(cmap)]
        av = pd.to_datetime(d['avail_date'])
        a = np.searchsorted(idx.values, av.values.astype('datetime64[ns]'), side='left')
        d['a'] = a; d['j'] = d['stock_id'].map(cmap).astype(int)
        d['on_cal'] = (a < len(idx)) & (idx.values[np.minimum(a, len(idx) - 1)] == av.values.astype('datetime64[ns]'))
        self.n_off_calendar = int((~d['on_cal']).sum())
        d = d[(d['a'] >= 70) & (d['a'] < len(idx))]
        d = d.sort_values(['ev', 'j', 'a', 'date', 'time'])
        d = d.drop_duplicates(['ev', 'j', 'a'], keep='first')
        keep = []                                           # IR：同代號 10 個交易日內只留第一則
        last = {}
        for ev, j, a in zip(d['ev'], d['j'], d['a']):
            if ev == 'IR':
                ok = (j not in last) or (a - last[j] > IR_DEDUP)
                if ok:
                    last[j] = a
                keep.append(ok)
            else:
                keep.append(True)
        d = d[np.array(keep)]
        G = P.G
        aa, jj = d['a'].to_numpy(), d['j'].to_numpy()
        with np.errstate(invalid='ignore', divide='ignore'):
            d['r5'] = G[aa - 1, jj] / G[aa - 6, jj] - 1
        self.df = d[['stock_id', 'date', 'time', 'subject', 'ev', 'self', 'a', 'j', 'r5']].reset_index(drop=True)
        self.idx = idx

    def select(self, ev, cond):
        x = self.df[self.df['ev'] == ev]
        if cond == 'self':
            x = x[x['self']]
        elif cond == 'drop':
            x = x[x['r5'] <= CLR_DROP]
        return x


def a10_info(P, RT, shift=0):
    """正式 A10 換股日（用於底倉拉回的 exec_days；買進家族不在這些日子另外買賣）。"""
    return [dict(month=str(m), k=int(k), n_tgt=NSLOT) for m, k in B.signal_rows(P, RT, shift)]


def buy_signal(P, UA, RT, EV, cell, shift=0):
    ev, cond, H = BUY[cell]
    x = EV.select(ev, cond)
    sig = np.zeros((P.T, P.N), bool); rank = np.full((P.T, P.N), np.nan)
    k = x['a'].to_numpy() - 1 + shift; j = x['j'].to_numpy()
    ok = (k >= 1) & (k < P.T - 1)
    k, j = k[ok], j[ok]
    if cond == 'drop':
        sc = -x['r5'].to_numpy()[ok]                        # 跌越多越優先
    else:
        sc = np.nan_to_num(P.V60s[k, j].astype(np.float64), nan=0.0)   # 60 日均成交值大者優先
    sig[k, j] = True; rank[k, j] = sc
    info = a10_info(P, RT, shift)
    sigrows = np.zeros(P.T, bool)
    return dict(sig=sig, rank=rank, X=np.zeros((P.T, P.N), bool), SD=None, max_hold=H, info=info, sigrows=sigrows, kind='buy')


def avoid_signal(P, UT, RT, EV, cell, shift=0, S0=None):
    ev, act, W = AVOID[cell]
    S0 = S0 if S0 is not None else s10lib.make_signal_s10(P, UT, RT, shift=shift)
    x = EV.select(ev, 'all')
    E = np.zeros((P.T, P.N), bool)
    E[x['a'].to_numpy(), x['j'].to_numpy()] = True         # 列 a：該日開盤前已可得
    S2 = dict(S0)
    rec = []
    if act == 'skip':
        cs = np.cumsum(E, axis=0, dtype=np.int32)          # 事件在 (k−W, k] 可得 → 訊號日 k 收盤已知
        sig = S0['sig'].copy(); rank = S0['rank'].copy()
        for inf in S0['info']:
            k = inf['k']
            tgt = np.flatnonzero(S0['sig'][k])
            hit = [int(t) for t in tgt if cs[k, t] - (cs[k - W, t] if k - W >= 0 else 0) > 0]
            if hit:
                sig[k, hit] = False; rank[k, hit] = np.nan
            rec.append(dict(month=inf['month'], k=int(k), n=int(len(tgt)), removed=[str(P.COLS[t]) for t in hit]))
        S2['sig'] = sig; S2['rank'] = rank
        del cs
    else:                                                   # exit：列 a−1 標記 → a 日開盤賣
        X = S0['X'].copy()
        a, j = np.nonzero(E)
        ok = a >= 1
        X[a[ok] - 1, j[ok]] = True
        S2['X'] = X
    S2['kind'] = 'avoid'; S2['rec'] = rec
    return S2


def fresh(S, P, TBi):
    """重新起跑：買進家族＝只保留訊號列 ≥ TBi 的買進；避開家族＝同 s140lib.fresh_from（營收月份 ≥ 2021-12）。"""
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
    """CUR_B：名單永遠空白（全 0050），底倉拉回照正式換股日。"""
    return dict(sig=np.zeros((P.T, P.N), bool), rank=np.full((P.T, P.N), np.nan), X=np.zeros((P.T, P.N), bool), SD=None, max_hold=None,
                info=a10_info(P, RT, shift), sigrows=np.zeros(P.T, bool), kind='buy')
