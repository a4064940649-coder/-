#!/usr/bin/env python3
"""S135 SURGE 風險開關：風險高時「個股部位轉現金」或「放空台指期避險」。程式庫。一律 python3 -I -B。

重用 S134（只讀、不改）：s134lib.build_signal（訊號與時點）、metrics、dsr、成本常數。
SURGE 帳戶 X：本資料夾 base_daily.csv.gz（build_base.py＝S134 build_base.py 照抄，只改快取路徑；數值與 S134 逐欄相同）。

避險目的地（只有這兩種）
------------------------
cash：風險高時，把 X 的 h 比例賣出（h＝折扣 0.5 或 1.0）。賣出金額裡「個股那一份」（×X 前一日收盤 stockfrac）變現金 Z（日報酬 0、無利息），
      「0050 那一份」移到 0050 帳戶 Y（同一檔 ETF，不收成本，同 S134）。等於「70% 個股部位的 h 比例改持現金，0050 部位不動」。
      成本：減碼＝個股賣出金額 × C_STOCK_SELL；加碼＝個股買進 × C_STOCK_BUY（另外若現金／0050 不夠對應，交叉部分收 0050 買或賣成本）。
fut ：保留 X 不動，另外放空名目＝h × X 個股市值（stockfrac[t−1] × X 開盤值）的台指期近月（口數可為小數，不取整）。
      期貨損益每日進入現金帳 C（可正可負，0 利率；保證金假設由 30% 0050 部位支應、不另計利息、不模擬追繳）。
      每個 SURGE 換股執行日開盤：先把 C 掃回 X（C>0 買進、C<0 賣出，成本照個股／0050 單邊成本按 stockfrac 加權），再依訊號重設空單口數。
      期貨成本：每口每邊手續費 50 元＋期交稅 0.002%×契約值（契約值＝200 元×指數）；換月＝平舊＋開新＝2 邊；敏感度另加每邊 1 點滑價。
TX 近月：raw/ext_taifex/tables/fut_daily_TX.csv.gz 一般時段、非價差單。持有「最後交易日晚於下一個台股交易日」的最近到期契約，
      也就是在最後交易日的前一個交易日收盤換月（同 S103）。報酬一律用同一契約：隔夜＝前收→今開，盤中＝今開→今收；換月日收盤平舊開新，
      換月價差自然反映在兩個契約各自的價格裡。最後交易日＝該契約一般時段有成交（volume>0）的最後一天（契約規格事先已知，不算偷看）。

頻率
----
M（月頻）：只在 SURGE 換股執行日（訊號日 k 的次一交易日 k+1，開盤）判斷與調整；期初第一天也調整。
D（日頻，只有 D|TWMA_200|fut|1.0 一格）：狀態改變那天開盤進出空單；另外在 SURGE 換股執行日掃 C、重設口數。
訊號時點全部沿用 s134lib.build_signal（t 日開盤前已公開）。
"""
import sys, math, hashlib
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
S134 = HERE.parent / 's134_market_switch'
sys.path.insert(0, str(S134))
import s134lib as L4                        # noqa: E402  只讀重用

TW = HERE.parents[1]
TXF = TW / 'raw/ext_taifex/tables/fut_daily_TX.csv.gz'
BASE = HERE / 'base_daily.csv.gz'
ANN = L4.ANN
C_STOCK_SELL, C_STOCK_BUY, C_E50_BUY, C_E50_SELL = L4.C_STOCK_SELL, L4.C_STOCK_BUY, L4.C_E50_BUY, L4.C_E50_SELL
FUT_TAX = 0.00002                           # 期交稅 0.002%（每邊，契約值）
FUT_FEE_NTD = 50.0                          # 手續費每口每邊 50 元
MULT = 200.0                                # 大台每點 200 元
TRAIN = ('2015-07-02', '2021-12-31')
VALID = ('2022-01-01', '2026-10-31')

metrics, dsr = L4.metrics, L4.dsr
SIGNALS = ['LT_q10', 'LT_q20', 'LT_q30', 'PCR_q10', 'PCR_q20', 'PCR_q30', 'SOXMA_50', 'SOXMA_100', 'SOXMA_200', 'TWMA_200']
FAMILY = {k: k.split('_')[0] for k in SIGNALS}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load_base():
    return pd.read_csv(BASE, parse_dates=['date']).set_index('date')


def build_signal(name, dates):
    return L4.build_signal(name, dates)


def grid():
    cells = []
    for nm in SIGNALS:
        for dest in ('cash', 'fut'):
            for h in (0.5, 1.0):
                cells.append(dict(cell=f'M|{nm}|{dest}|{h}', mode='M', sig=nm, dest=dest, h=h))
    cells.append(dict(cell='D|TWMA_200|fut|1.0', mode='D', sig='TWMA_200', dest='fut', h=1.0))
    return cells


# ====================================================================== TX 近月
def tx_frame(dates):
    """回傳以台股交易日為索引的 DataFrame：held（當日收盤後持有的契約）、pcp（前一日持有契約在前一日的收盤）、
    po／pc（前一日持有契約在今日的開盤／收盤）、pn（今日收盤後持有契約的今日收盤）、roll（今日收盤換月）。"""
    d = pd.read_csv(TXF, parse_dates=['date'], dtype={'expiry': str})
    d = d[(d['session'] == 'regular') & (d['is_spread'] == 0)].copy()
    d['pxc'] = d['close'].fillna(d['settle'])
    last = d[d['volume'] > 0].groupby('expiry')['date'].max()
    C = d.pivot_table(index='date', columns='expiry', values='pxc', aggfunc='last')
    O = d.pivot_table(index='date', columns='expiry', values='open', aggfunc='last')
    exps = sorted(last.index)
    cal = pd.DatetimeIndex(dates)
    held = []
    for i, t in enumerate(cal):
        nxt = cal[i + 1] if i + 1 < len(cal) else t + pd.Timedelta(days=1)
        h = None
        for e in exps:
            if last[e] > nxt and t in C.index and e in C.columns and np.isfinite(C.at[t, e]):
                h = e
                break
        held.append(h)
    held = pd.Series(held, index=cal)
    n = len(cal)
    pcp = np.full(n, np.nan); po = np.full(n, np.nan); pc = np.full(n, np.nan); pn = np.full(n, np.nan)
    roll = np.zeros(n, bool); open_fill = np.zeros(n, bool)
    for i in range(n):
        t = cal[i]
        if held.iloc[i] is not None:
            pn[i] = C.at[t, held.iloc[i]]
        if i == 0 or held.iloc[i - 1] is None:
            continue
        e = held.iloc[i - 1]
        pcp[i] = C.at[cal[i - 1], e]
        pc[i] = C.at[t, e] if t in C.index else np.nan
        o = O.at[t, e] if t in O.index else np.nan
        if not np.isfinite(o):
            o = pcp[i]; open_fill[i] = True                 # 沒有開盤價（極少）：視為隔夜不動
        po[i] = o
        roll[i] = held.iloc[i] != e
    return pd.DataFrame(dict(held=held, pcp=pcp, po=po, pc=pc, pn=pn, roll=roll, open_fill=open_fill), index=cal)


# ====================================================================== 開關模擬
def overlay2(base, tx, risk, dest, mode, h, start, end, cost_mult=1.0, slip_pts=0.0):
    """base：load_base()；tx：tx_frame(base.index)；risk：交易日索引的 0/1/NaN（NaN＝0）；dest 'cash'／'fut'；mode 'M'／'D'；
    h＝風險高時的避險比例（0.5／1.0，可為任意 0～1，供同曝險對照）。
    回傳 dict(ret［成本後日報酬］, hedge［每日收盤後避險比例：cash＝現金占總資產；fut＝空單名目占總資產］, n_switch, cost_sum, risk_frac,
    mean_hedge, minC［fut 現金帳最低值占總資產］)。"""
    b = base.loc[:end]
    idx = b.index
    i0 = max(int(np.searchsorted(idx.values, np.datetime64(pd.Timestamp(start)), side='left')), 1)
    i1 = len(idx)
    navC, navO, sf = b['navC'].values, b['navO'].values, b['stockfrac'].values
    eC, eO, ex = b['e50C'].values, b['e50O'].values, b['exec_day'].values.astype(bool)
    t_ = tx.reindex(idx)
    pcp, po, pc, pn, roll = t_['pcp'].values, t_['po'].values, t_['pc'].values, t_['pn'].values, t_['roll'].fillna(False).values.astype(bool)
    rk = risk.reindex(idx).fillna(0.0).values > 0.5
    tgt = np.where(rk, h, 0.0)
    X, Y, Z, Cc, U = 1.0, 0.0, 0.0, 0.0, 0.0
    cur = 0.0; prev = 1.0; n_sw = 0
    out_r = np.full(i1, np.nan); HED = np.full(i1, np.nan); cday = np.zeros(i1); minC = 0.0
    side = lambda units, px: units * (FUT_FEE_NTD / MULT + FUT_TAX * px + slip_pts)     # 每邊成本（總資產單位）；units＝空單指數單位
    for t in range(i0, i1):
        X *= navO[t] / navC[t - 1]; Y *= eO[t] / eC[t - 1]
        if dest == 'fut' and U != 0.0:
            Cc -= U * (po[t] - pcp[t])
        if mode == 'M':
            do = bool(ex[t]) or t == i0
        else:
            do = (tgt[t] != cur) or t == i0 or bool(ex[t])
        cost = 0.0
        if do:
            ht = tgt[t]
            sfp = sf[t - 1] if np.isfinite(sf[t - 1]) else 0.0
            if dest == 'cash':
                tot = X + Y + Z
                dX = (1.0 - ht) * tot - X
                if dX < -1e-12:
                    a = -dX
                    X -= a; Z += a * sfp; Y += a * (1 - sfp)
                    cost = a * sfp * C_STOCK_SELL
                elif dX > 1e-12:
                    s = dX * sfp; e = dX - s
                    fz = min(s, Z); shs = s - fz
                    fy = min(e, Y); she = e - fy
                    cost = s * C_STOCK_BUY + shs * C_E50_SELL + she * C_E50_BUY
                    Z -= fz + she; Y -= fy + shs; X += dX
            else:
                if ex[t] and abs(Cc) > 1e-12:          # 換股日把期貨現金帳掃回 SURGE 帳戶
                    if Cc > 0:
                        cost += Cc * (sfp * C_STOCK_BUY + (1 - sfp) * C_E50_BUY)
                    else:
                        cost += -Cc * (sfp * C_STOCK_SELL + (1 - sfp) * C_E50_SELL)
                    X += Cc; Cc = 0.0
                Ut = ht * sfp * X / po[t] if ht > 0 else 0.0
                dU = Ut - U
                if abs(dU) > 1e-15:
                    cost += side(abs(dU), po[t])
                U = Ut
            if ht != cur:
                n_sw += 1
            cur = ht
        if cost > 0:
            cost *= cost_mult
            tot = X + Y + Z + Cc
            cday[t] = cost / tot
            if dest == 'cash':
                f = 1.0 - cost / tot; X *= f; Y *= f; Z *= f
            else:
                Cc -= cost
        X *= navC[t] / navO[t]; Y *= eC[t] / eO[t]
        if dest == 'fut' and U != 0.0:
            Cc -= U * (pc[t] - po[t])
            if roll[t]:
                cr = 2 * side(U, pc[t]) * cost_mult
                Cc -= cr
                cday[t] += cr / (X + Cc)
        tot = X + Y + Z + Cc
        out_r[t] = tot / prev - 1; prev = tot
        if dest == 'cash':
            HED[t] = Z / tot
        else:
            HED[t] = U * (pn[t] if roll[t] else pc[t]) / tot
            minC = min(minC, Cc / tot)
    r = pd.Series(out_r[i0:], index=idx[i0:])
    return dict(ret=r, hedge=pd.Series(HED[i0:], index=idx[i0:]), n_switch=int(n_sw), cost_sum=float(cday[i0:].sum()),
                risk_frac=float(rk[i0:].mean()), mean_hedge=float(np.nanmean(HED[i0:])), minC=float(minC))


def placebo(base, tx, risk, dest, mode, h, start, end, n=500, seed=135):
    """隨機時點對照（同 S134）：M＝把「風險高」的換股月份隨機重排（同月數）；D＝每日狀態序列隨機循環位移。回傳 (CAGR, MDD, Calmar) 陣列。"""
    rng = np.random.default_rng(seed)
    b = base.loc[start:end]
    idx = b.index
    rk = risk.reindex(idx).fillna(0.0).values > 0.5
    res = []
    if mode == 'M':
        exd = np.flatnonzero(b['exec_day'].values)
        if len(exd) == 0 or exd[0] != 0:
            exd = np.r_[0, exd]
        seg = rk[exd]; bounds = list(exd) + [len(idx)]
    for _ in range(n):
        if mode == 'M':
            st = rng.permutation(seg); f = np.zeros(len(idx))
            for j in range(len(exd)):
                f[bounds[j]:bounds[j + 1]] = st[j]
        else:
            f = np.roll(rk.astype(float), int(rng.integers(20, len(idx) - 20)))
        o = overlay2(base, tx, pd.Series(f, index=idx), dest, mode, h, start, end)
        m = metrics(o['ret'])
        res.append((m['CAGR'], m['maxDD'], m['calmar']))
    return np.array(res)
