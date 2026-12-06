#!/usr/bin/env python3
"""LONG-S119 共用：把本機期交所 TX 逐契約日盤行情整理成 S119 原程式（s119lib）吃的格式，規則一律沿用 s119lib（只讀 import，不改原檔）。
一律 python3 -I -B。期交所原始價格只在記憶體使用，不寫進任何輸出檔。

資料
  TX：research/tw_stock_selection/raw/ext_taifex/tables/fut_daily_TX.csv.gz（session＝regular 日盤、is_spread＝0 單式契約；1998-07 起）
  最後結算日（只核對用）：raw/ext_taifex/tables/fsp_index_futures.csv.gz（月契約）的 final_settlement_date
  加權指數：agents/integrate_o6/data/taiex_twii.csv（同原研究，價格指數，1999-01 起）
交易日曆：加權指數與 TX 日盤都有資料的日子（2007-01-02 起，到 2026-10-22＝長期基底最後一天）。
持有契約與換月：完全照 s119lib.held_contracts／Market（最後交易日嚴格晚於 d 的最近月份契約）。
  最後交易日＝契約最後一筆日盤資料日（與原研究 s119lib.expiry_map 相同）；data_check 對期交所最後結算日核對：
  2008-12 起兩者同日，2007-01～2008-11 最後結算日是最後交易日（週三）的次一營業日（當時制度），不影響換月規則。
價格缺值退路（事前寫在 PREREG）：持有契約當天日盤收盤缺 → 用當天結算價；開盤缺 → 用前一日收盤（＝當天不跳空）；高低缺 → 用開收。
"""
import sys, hashlib
from pathlib import Path
import numpy as np, pandas as pd

REPO = Path('/home/user/-')
RS = REPO / 'research/tw_stock_selection'
AG = RS / 'agents'
sys.path.insert(0, str(AG / 's119_tx_trend_filter'))
sys.path.insert(0, str(AG / 'long_base_v3'))
import s119lib as L      # noqa: E402  原研究函式（只讀）
import longlib as LB     # noqa: E402

TXF = RS / 'raw/ext_taifex/tables/fut_daily_TX.csv.gz'
FSP = RS / 'raw/ext_taifex/tables/fsp_index_futures.csv.gz'
START_CAL = '2007-01-01'
END = '2026-10-22'
SIM_START = '2008-01-02'     # 2008-01-02 收盤淨值 1（基底日）；第一個區間 2008-01-03
OPEN_SWITCH = '2015-01-05'   # 0050 第一個有開盤價的日子（long_base_v3 e50O≠e50C 的第一天）；此日起 open 版用 TX 開盤


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load_tx_long():
    d = pd.read_csv(TXF, dtype={'expiry': str}, usecols=['date', 'expiry', 'session', 'is_spread', 'open', 'high', 'low', 'close', 'settle'])
    d = d[(d['session'] == 'regular') & (d['is_spread'] == 0)].copy()
    d['date'] = pd.to_datetime(d['date'])
    d = d[(d['date'] >= pd.Timestamp(START_CAL)) & (d['date'] <= pd.Timestamp(END))]
    d['contract'] = 'TX' + d['expiry']
    return d[['date', 'contract', 'open', 'high', 'low', 'close', 'settle']].reset_index(drop=True)


def fsp_expiry():
    f = pd.read_csv(FSP, dtype=str)
    f = f[f['contract_month'].str.fullmatch(r'\d{6}')]
    return pd.Series(pd.to_datetime(f['final_settlement_date']).values, index='TX' + f['contract_month']).sort_index()


def calendar(tx):
    tw = pd.read_csv(L.TAIEX, parse_dates=['date']).sort_values('date').drop_duplicates('date')
    tw = tw[(tw['close'] > 0) & (tw['date'] >= pd.Timestamp(START_CAL)) & (tw['date'] <= pd.Timestamp(END))]
    days = sorted(set(tw['date']) & set(tx['date']))
    return pd.DatetimeIndex(days), tw.set_index('date')


class MarketLong(L.Market):
    """和 s119lib.Market 相同的陣列（pc、o、c、hi、lo、roll、H），差別只在資料來源與缺值退路；另記退路次數。"""

    def __init__(self, tx, days):
        # 最後交易日＝契約最後一筆日盤資料日（同 s119lib.expiry_map）；到 END 仍在交易的契約 → 2099
        ld = tx.groupby('contract')['date'].max()
        ex = ld.where(ld < pd.Timestamp(END), pd.Timestamp('2099-12-31'))
        tx = tx[tx['date'].isin(set(days))].copy()
        names = sorted(ex.index)
        self.expiry = ex
        order = sorted(range(len(names)), key=lambda i: (ex.iloc[i], names[i]))
        nm = [names[i] for i in order]; ev = np.array([ex.iloc[i] for i in order], dtype='datetime64[ns]')
        self.dates = pd.DatetimeIndex(days)
        self.H = [nm[int(np.searchsorted(ev, d, side='right'))] for d in self.dates.values]
        px = tx.set_index(['contract', 'date']).sort_index()
        n = len(self.dates)
        self.pc = np.full(n, np.nan); self.o = np.full(n, np.nan); self.c = np.full(n, np.nan)
        self.hi = np.full(n, np.nan); self.lo = np.full(n, np.nan)
        self.fallback = {'prev_close_settle': [], 'close_settle': [], 'open_prevclose': [], 'hl_fill': [], 'missing_row': []}
        for i in range(1, n):
            h = self.H[i]
            try:
                a = px.loc[(h, self.dates[i - 1])]; b = px.loc[(h, self.dates[i])]
            except KeyError:
                self.fallback['missing_row'].append(str(self.dates[i].date()))
                continue
            pc = a['close']
            if not np.isfinite(pc):
                pc = a['settle']; self.fallback['prev_close_settle'].append(str(self.dates[i].date()))
            c = b['close']
            if not np.isfinite(c):
                c = b['settle']; self.fallback['close_settle'].append(str(self.dates[i].date()))
            o = b['open']
            if not np.isfinite(o):
                o = pc; self.fallback['open_prevclose'].append(str(self.dates[i].date()))
            hi, lo = b['high'], b['low']
            if not (np.isfinite(hi) and np.isfinite(lo)):
                hi, lo = max(o, c), min(o, c); self.fallback['hl_fill'].append(str(self.dates[i].date()))
            self.pc[i], self.o[i], self.c[i], self.hi[i], self.lo[i] = pc, o, c, hi, lo
        self.roll = np.array([False] + [self.H[i] != self.H[i - 1] for i in range(1, n)])


def build():
    tx = load_tx_long()
    days, tw = calendar(tx)
    mk = MarketLong(tx, days)
    return tx, tw, mk


def pos_array(tw, mk, g):
    ma, below = L.GRIDS[g]
    return L.target_pos(tw['close'], ma, below).reindex(mk.dates).values


def simulate_long(mk, p, mode, slip=L.PRIMARY_SLIP, cost_mult=1.0, lev=1.0, mult=200, fee_mult=1.0, start=None, end=None):
    """mode：
      'close'      原樣：d 收盤訊號、d 的 TX 收盤成交（＝s119lib.simulate close）。
      'open_tx'    原樣 open：d+1 的 TX 開盤成交，全期（＝s119lib.simulate open；章程的「台指期開盤替代」敏感度）。
      'open_chart' 章程預設：OPEN_SWITCH 以前 d+1 的 TX 收盤成交（訊號晚一天、收盤價成交），OPEN_SWITCH 起 d+1 的 TX 開盤成交。
    start／end：預設 SIM_START～資料最後一天（只有 verify_orig.py 用 start＝原研究首日做對帳）。
    起始部位 0；SIM_START 收盤以前的區間不計（部位在 SIM_START 收盤依該日訊號建立；open 系列在下一個交易日成交）。
    回傳同 s119lib.simulate 的 DataFrame（index＝SIM_START 之後的交易日）。"""
    i0 = int(np.searchsorted(mk.dates.values, np.datetime64(pd.Timestamp(start or SIM_START))))
    n = len(mk.dates) if end is None else int(np.searchsorted(mk.dates.values, np.datetime64(pd.Timestamp(end)), side='right'))
    p = np.asarray(p, dtype=float).copy()
    p[:i0] = 0.0                                    # SIM_START 以前沒有部位（不偷看、也不帶入暖機部位）
    isw = int(np.searchsorted(mk.dates.values, np.datetime64(pd.Timestamp(OPEN_SWITCH))))
    rows = []
    for i in range(i0 + 1, n):
        pc, o, c = mk.pc[i], mk.o[i], mk.c[i]
        sp_c = L.side_pts(pc, slip, mult, fee_mult) * cost_mult / pc
        m = mode
        if mode == 'open_chart':
            m = 'close_lag' if i < isw else 'open_tx'
        if m in ('close', 'close_lag'):
            q = p if m == 'close' else np.concatenate([[0.0], p[:-1]])   # close_lag：i−1 收盤成交的是 i−2 的訊號
            p1 = q[i - 1]; p2 = q[i - 2]
            gross = p1 * (c / pc - 1)
            sides = (abs(p2) + abs(p1)) if mk.roll[i] else abs(p1 - p2)
            cost = sides * sp_c
            pon, pday = p1, p1
        else:
            p1 = p[i - 1]; p2 = p[i - 2]
            sp_o = L.side_pts(o, slip, mult, fee_mult) * cost_mult / pc
            gross = (1 + p2 * (o / pc - 1)) * (1 + p1 * (c / o - 1)) - 1
            s_roll = 2 * abs(p2) if mk.roll[i] else 0.0
            s_open = abs(p1 - p2)
            cost = s_roll * sp_c + s_open * sp_o
            sides = s_roll + s_open
            if mode == 'open_chart' and i == isw:      # 切換日：前一日收盤（close_lag 規則）成交的那一筆，成本記在這天
                s_tr = abs(p[i - 2] - p[i - 3])
                cost += s_tr * sp_c; sides += s_tr
            pon, pday = p2, p1
        rows.append((lev * (gross - cost), lev * gross, lev * cost, pon, pday, sides))
    return pd.DataFrame(rows, index=mk.dates[i0 + 1:n], columns=['net', 'gross', 'cost', 'pos_on', 'pos_day', 'sides'])


def nav_of(sim, start_value=1e6):
    return LB.nav_from_returns(sim['net'], start_value, index=pd.DatetimeIndex([pd.Timestamp(SIM_START)]).append(sim.index))
