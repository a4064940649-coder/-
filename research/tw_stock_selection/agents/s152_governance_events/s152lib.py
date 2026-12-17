#!/usr/bin/env python3
"""S152 共用程式庫：公司治理事件——(1) 董事長變更公告後避開（避開家族，套在正式 SURGE 上）；(2) 全額交割／變更交易方法解除後買進（買進家族）。
引擎：沿用 S140 的載入（agents/s140_sbl_signal/s140lib.load＝正式管線五個開關全開）與模擬（s10lib.simulate_s10 原函式、W10_70、嚴成本、空位 0050）；
      寫法照 agents/s141_mops_events/s141lib.py（事件題範本），S140／S141 檔案都不動。
  買進家族 FD：名單＝解除事件；每天都可能買；最多 10 檔、每檔＝衛星 ÷ 10；固定持有 H 個交易日（引擎 max_hold），沒有其他出場；
            底倉拉回照正式 A10 換股日。對照 CUR_B＝同引擎全 0050。股池兩種：U＝正式流動性池 UA（60 日均額 ≥ 1,000 萬、收盤 ≥ 10、上市＋上櫃、非創新板）；
            L＝寬鬆池 UL（60 日均額 ≥ 300 萬、收盤 ≥ 5，其餘同 UA）。低於 UL 的一律不交易。
  避開家族 CH：正式 SURGE（E0，只上市）買進名單剔除近 W 個交易日有董事長變更公告的股票（不遞補、錢照引擎放 0050），或持有中遇公告就賣。對照 CUR_A＝正式 E0。
資料（只讀）：
  raw/ext_events/events/ev_news_keyword.csv.gz（category＝chairman_change／director_election；avail_date＝可交易日：交易日 09:00 前發布 → 當天開盤可用；
      盤中、盤後、假日 → 次一交易日開盤）。只用 market ∈ {sii, otc}、repeat30＝0。
  raw/tsd_extra/fulldelivery_twse（上市全額交割股每日名單）、chtm_tpex（上櫃每日名單，取 changed＝1「變更交易方法」）。
時點：
  董事長變更：事件可交易列 a＝avail_date 在日 K 日曆中的列（不在日曆 → 往後第一個交易日）。SKIP 用 (k−W, k] 內可得的事件（訊號日 k 收盤已知）；EXIT 在列 a−1 標記 → a 日開盤賣。
  解除：列 d＝前一個交易日（d−1）在名單、d 日不在名單，且 d 日有收盤價、仍掛牌。d 日的每日名單最晚 d 日收盤後已知 → 訊號列 k＝d、d＋1 開盤買（保守；
      交易所實際在生效日前就公告，本機沒有公告日，不往前用）。
一律 python3 -I -B。"""
import sys, gc
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
sys.path.insert(0, str(AG / 's140_sbl_signal'))
import s140lib as B                                         # noqa: E402  載入、sim、seg_dd、fresh_from（未改動 S140 任何檔案）
from s140lib import s10lib, s4lib, s2lib, stlib, cslib, COSTS, XL     # noqa: E402,F401
EVF = AG.parent / 'raw' / 'ext_events' / 'events' / 'ev_news_keyword.csv.gz'
SCR = B.SCR.parent / 's152'
SCR.mkdir(parents=True, exist_ok=True)

CAPS, SHIFTS, SEGMENTS, SEGV, TARGET = B.CAPS, B.SHIFTS, B.SEGMENTS, B.SEGV, B.TARGET
NSLOT = 10
# 董事長變更：非例行（CHX）＝主旨含下列字且不含排除字，且同代號在公告日前 30 個日曆天內沒有「董事選任／改選」公告（改選後選任董事長屬例行）
CHX_PAT = '異動|變動|變更|辭|解任|補選|代理|逝世|更換|改派'
CH_EXCL = '續任|連任|代.{2,24}公司|場地|地點|經濟部|登記'      # 續任、金控代子公司公告、授權董事長變更開會地點、變更登記核准（舊聞）
ELECT_DAYS = 30
# 寬鬆池
UL_MINVAL, UL_MINPX = 3e6, 5.0
# 最低樣本數（PREREG 第五節；看任何事件數之前定下）
MIN_FD_TRAIN_EVENTS = 100      # FD：訓練窗池內解除事件數（該格的股池）
MIN_FD_VALID_EVENTS = 60       # FD：驗證窗池內解除事件數
MIN_FD_TRAIN_TRADES = 60       # FD：訓練窗實際成交筆數（20 條路徑中位數）
MIN_CH_TRAIN_CHANGED = 30      # CH：訓練窗主跑（位移 0）被擋掉的 SURGE 買進筆數（SKIP）或被提前賣出的筆數（EXIT）
MIN_CH_VALID_CHANGED = 20      # CH：驗證窗同上

# ---------------------------------------------------------------- 格子（PREREG 登記；之後不得改）
BUY = {   # id: (股池, 持有日)
    'FD_U_H20': ('U', 20), 'FD_U_H60': ('U', 60), 'FD_L_H20': ('L', 20), 'FD_L_H60': ('L', 60)}
AVOID = {  # id: (事件, 動作, 回看交易日)
    'SKIP_CHX60': ('CHX', 'skip', 60), 'SKIP_CHX20': ('CHX', 'skip', 20), 'SKIP_CHX120': ('CHX', 'skip', 120), 'EXIT_CHX': ('CHX', 'exit', 0),
    'SKIP_CHALL60': ('CHALL', 'skip', 60)}
CELLS = tuple(BUY) + tuple(AVOID)
PRIMARY = 'SKIP_CHX60'
FAMS = dict(BUY=tuple(BUY), AVOID=tuple(AVOID))
BASE = dict(BUY='CUR_B', AVOID='CUR_A')


def loose_pool(P, UA):
    """UL：60 日均額 ≥ 300 萬、收盤 ≥ 5、有收盤價、非 91 開頭、上市或上櫃、非創新板。UA ⊂ UL。"""
    INNOV, _ = s4lib.innov_panel(P)
    with np.errstate(invalid='ignore'):
        UL = (P.V60s >= UL_MINVAL) & (P.C >= UL_MINPX) & np.isfinite(P.C) & P.not91[None, :] & (P.MK > 0) & ~INNOV
    del INNOV
    assert not (UA & ~UL).any(), 'UA 應為 UL 的子集'
    return UL


class Events:
    """chair：董事長變更事件表（a 可交易列, j 欄, chx 是否非例行）；fd：解除事件表（d 解除列, j 欄, days_on 解除前連續在名單的交易日數, mkt）。"""
    def __init__(self, P):
        idx = self.idx = pd.DatetimeIndex(P.IDX)
        cmap = {str(c): j for j, c in enumerate(P.COLS)}
        T, N = P.T, P.N
        # ---- 董事長變更
        e = pd.read_csv(EVF, dtype=str, usecols=['stock_id', 'date', 'time', 'market', 'category', 'subject', 'avail_date', 'repeat30'])
        e = e[e['market'].isin(['sii', 'otc']) & (e['date'] >= '2014-11-01')]
        el = e[e['category'] == 'director_election'][['stock_id', 'date']].copy()
        el['dt'] = pd.to_datetime(el['date'])
        c = e[(e['category'] == 'chairman_change') & (e['repeat30'] == '0')].copy()
        c['subject'] = c['subject'].fillna('')
        c = c[~c['subject'].str.contains(CH_EXCL)]
        c['dt'] = pd.to_datetime(c['date'])
        eld = {k: np.sort(v.values) for k, v in el.groupby('stock_id')['dt']}
        near = []
        for sid, dt in zip(c['stock_id'], c['dt'].values):
            v = eld.get(sid)
            if v is None:
                near.append(False); continue
            i = np.searchsorted(v, dt, side='right') - 1
            near.append(bool(i >= 0 and (dt - v[i]) <= np.timedelta64(ELECT_DAYS, 'D')))
        c['after_election'] = near
        c['chx'] = c['subject'].str.contains(CHX_PAT) & ~c['after_election']
        c = c[c['stock_id'].isin(cmap)]
        av = pd.to_datetime(c['avail_date']).values.astype('datetime64[ns]')
        a = np.searchsorted(idx.values, av, side='left')
        c['a'] = a; c['j'] = c['stock_id'].map(cmap).astype(int)
        self.n_off_calendar = int(((a < T) & (idx.values[np.minimum(a, T - 1)] != av)).sum())
        c = c[(c['a'] >= 70) & (c['a'] < T)].sort_values(['j', 'a', 'date', 'time'])
        c = c.sort_values('chx', ascending=False, kind='stable').drop_duplicates(['j', 'a'], keep='first').sort_values(['a', 'j'])
        self.chair = c[['stock_id', 'date', 'time', 'subject', 'after_election', 'chx', 'a', 'j']].reset_index(drop=True)
        # ---- 全額交割／變更交易方法 每日名單
        dmap = {d: i for i, d in enumerate(idx.strftime('%Y-%m-%d'))}
        ON = np.zeros((T, N), bool)
        f = XL.load('fulldelivery_twse', columns=['date', 'code'])
        h = XL.load('chtm_tpex', columns=['date', 'code', 'changed'])
        h = h[h['changed'] == 1][['date', 'code']]
        self.list_days = {}
        for nm, d in (('twse', f), ('tpex', h)):
            d = d.copy(); d['d'] = d['date'].astype(str)
            self.list_days[nm] = sorted(set(d['d']) & set(dmap))
            d = d[d['code'].isin(cmap) & d['d'].isin(dmap)]
            ON[d['d'].map(dmap).to_numpy().astype(int), d['code'].map(cmap).to_numpy().astype(int)] = True
        self.ON = ON
        rel = ON[:-1] & ~ON[1:]
        dd, jj = np.nonzero(rel); dd = dd + 1                    # dd＝第一個不在名單的交易日
        ok = np.isfinite(P.C[dd, jj]) & (P.MK[dd, jj] > 0)
        dd, jj = dd[ok], jj[ok]
        run = np.zeros(len(dd), int)
        for i, (d, j) in enumerate(zip(dd, jj)):
            t = d - 1
            while t >= 0 and ON[t, j]:
                t -= 1
            run[i] = d - 1 - t
        self.fd = pd.DataFrame(dict(d=dd, j=jj, days_on=run, mkt=np.where(P.MK[dd, jj] == 1, 'twse', 'tpex'),
                                    stock_id=[str(P.COLS[j]) for j in jj], date=idx[dd].strftime('%Y-%m-%d'))).sort_values(['d', 'j']).reset_index(drop=True)

    def chair_sel(self, ev):
        return self.chair[self.chair['chx']] if ev == 'CHX' else self.chair


def a10_info(P, RT, shift=0):
    """正式 A10 換股日（底倉拉回的 exec_days；買進家族不在這些日子另外買賣）。"""
    return [dict(month=str(m), k=int(k), n_tgt=NSLOT) for m, k in B.signal_rows(P, RT, shift)]


def buy_signal(P, POOLS, RT, EV, cell, shift=0):
    """解除事件 → 訊號列 k＝d＋shift（d＋1＋shift 開盤買）；同日多檔依 60 日均成交值大者優先。回傳 (S, 股池)。"""
    pool, H = BUY[cell]
    x = EV.fd
    sig = np.zeros((P.T, P.N), bool); rank = np.full((P.T, P.N), np.nan)
    k = x['d'].to_numpy() + shift; j = x['j'].to_numpy()
    ok = (k >= 1) & (k < P.T - 1)
    k, j = k[ok], j[ok]
    sig[k, j] = True; rank[k, j] = np.nan_to_num(P.V60s[k, j].astype(np.float64), nan=0.0)
    return dict(sig=sig, rank=rank, X=np.zeros((P.T, P.N), bool), SD=None, max_hold=H, info=a10_info(P, RT, shift), sigrows=np.zeros(P.T, bool), kind='buy'), POOLS[pool]


def avoid_signal(P, UT, RT, EV, cell, shift=0, S0=None):
    ev, act, W = AVOID[cell]
    S0 = S0 if S0 is not None else s10lib.make_signal_s10(P, UT, RT, shift=shift)
    x = EV.chair_sel(ev)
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


def changed_trades(lg0, lg1):
    """避開格對 SURGE 的差異筆數：SURGE 有、避開格沒有的（代號, 進場日）＝被擋掉；兩邊都有但出場日不同＝被提前賣（或排程改變）。"""
    k0 = {(str(r.code), r.ent_date): r.exit_date for r in lg0.itertuples()}
    k1 = {(str(r.code), r.ent_date): r.exit_date for r in lg1.itertuples()}
    return dict(removed=[k for k in k0 if k not in k1], added=[k for k in k1 if k not in k0], exit_changed=[k for k in k0 if k in k1 and k0[k] != k1[k]])
