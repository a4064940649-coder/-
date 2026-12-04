#!/usr/bin/env python3
"""S112 共用函式：外資台指期淨未平倉訊號 → 隔日開盤進出 TX（A）或 0050（B）。
資料（只讀、不上網）：
  - CJ/institutional.csv：期交所三大法人「臺股期貨」部位（2018-06-05～2026-10-05），只用 外資及陸資 的
    多空未平倉口數淨額（OI）、多空交易口數淨額（FLOW）。
  - CJ/all_contracts.csv、contract_inventory.csv：TX 每個實際月契約日盤 OHLC（2016-10-05～2026-10-05）。
  - e50_ohlc.csv（build_e50.py 產生）：0050 官方日 K 開收盤＋正式含息還原倍數。
  - xq_scripts/site/navs_official.csv.gz 的 'E0|W10_70'：現行正式 SURGE 策略日淨值（只算相關與組合描述）。
時點（寫死）：訊號日 t 的法人資料 15:00 後公布 → 只能在 t 之後第一個交易日（日盤）開盤成交。
  實作：交易日 d 的目標部位 = 嚴格早於 d 的最後一個法人資料日的訊號（merge_asof, allow_exact_matches=False）。"""
import math
from pathlib import Path
import numpy as np, pandas as pd

CJ = Path('/home/user/chijiun/tx-flow-trend-backtest/input')
HERE = Path(__file__).resolve().parent
NAV = Path('/home/user/-/xq_scripts/site/navs_official.csv.gz')
SURGE_COL = 'E0|W10_70'
SIGNALS = ['D1', 'D5', 'F20', 'L60']
SIG_DESC = {'D1': '外資淨未平倉 日變化 > 0（OI_t − OI_{t−1}）',
            'D5': '外資淨未平倉 5 日變化 > 0（OI_t − OI_{t−5}）',
            'F20': '外資 20 日淨流量 > 0（多空交易口數淨額 20 日加總）',
            'L60': '外資淨未平倉水準 > 60 日平均（含當日的 60 日簡單平均）'}
TX_MULT = 200.0


def load_inst():
    i = pd.read_csv(CJ / 'institutional.csv', encoding='utf-8-sig')
    i = i[(i['身份別'] == '外資及陸資') & (i['商品名稱'] == '臺股期貨')].copy()
    i['date'] = pd.to_datetime(i['日期'])
    i = i.set_index('date').sort_index()
    return pd.DataFrame({'OI': i['多空未平倉口數淨額'].astype(float), 'FLOW': i['多空交易口數淨額'].astype(float)})


def signals(inst):
    oi, fl = inst['OI'], inst['FLOW']
    s = pd.DataFrame(index=inst.index)
    s['D1'] = oi.diff() > 0
    s['D5'] = oi.diff(5) > 0
    s['F20'] = fl.rolling(20).sum() > 0
    s['L60'] = oi > oi.rolling(60).mean()
    valid = pd.DataFrame({'D1': oi.diff().notna(), 'D5': oi.diff(5).notna(), 'F20': fl.rolling(20).count() == 20, 'L60': oi.rolling(60).count() == 60})
    return s.where(valid), valid.all(axis=1)


def align_targets(sig, days):
    """交易日 days 的目標部位 = 嚴格早於該日的最後一個訊號日的值；回傳 (target DataFrame, 使用的訊號日 Series)。"""
    left = pd.DataFrame({'d': days})
    right = sig.copy(); right['sigdate'] = right.index
    right = right.reset_index(drop=True)
    right['k'] = sig.index
    m = pd.merge_asof(left, right.sort_values('k'), left_on='d', right_on='k', allow_exact_matches=False, direction='backward')
    m.index = days
    return m[SIGNALS], m['sigdate']


# ---------------------------------------------------------------- TX
def tx_panel():
    a = pd.read_csv(CJ / 'all_contracts.csv', encoding='utf-8-sig', parse_dates=['date'])
    inv = pd.read_csv(CJ / 'contract_inventory.csv', encoding='utf-8-sig', parse_dates=['first_observed_date', 'last_observed_date'])
    O = a.pivot_table(index='date', columns='contract', values='open', aggfunc='last').sort_index()
    C = a.pivot_table(index='date', columns='contract', values='close', aggfunc='last').sort_index()
    exp = {r.contract: (r.last_observed_date if r.expired_within_download else pd.Timestamp('2099-12-31')) for r in inv.itertuples()}
    days = C.index
    cons = sorted(C.columns, key=lambda c: c[2:])
    held = []
    for d in days:
        h = None
        for c in cons:
            if exp.get(c, pd.Timestamp('2099-12-31')) > d and np.isfinite(C.at[d, c]):
                h = c; break
        held.append(h)
    held = pd.Series(held, index=days)
    # 持有契約：最後交易日（到期日）不再持有舊契約 → 在到期前一交易日收盤換月
    c_now = np.array([C.at[d, h] for d, h in held.items()])
    o_now = np.array([O.at[d, h] for d, h in held.items()])
    c_prev = np.full(len(days), np.nan)       # 今天持有的契約在前一交易日的收盤
    c_prev_old = np.full(len(days), np.nan)   # 前一交易日持有的契約在前一交易日的收盤（換月賣出價）
    for k in range(1, len(days)):
        c_prev[k] = C.at[days[k - 1], held.iloc[k]]
        c_prev_old[k] = C.at[days[k - 1], held.iloc[k - 1]]
    roll = held.ne(held.shift(1)); roll.iloc[0] = False
    return pd.DataFrame(dict(held=held, O=o_now, C=c_now, Cprev=c_prev, Cprev_old=c_prev_old, roll=roll), index=days)


def tx_side_cost(px, fee=50.0, slip_pt=1.0, tax=0.00002):
    return tax + fee / (TX_MULT * px) + slip_pt / px


def run_tx(pos, P, fee=50.0, slip_pt=1.0):
    """pos：交易日目標部位（0/1，已是可成交時點）。回傳 DataFrame(net, gross, cost, pos)。
    同契約計算；換月日（今天持有契約≠昨天）若昨天收盤持有 → 前一日收盤換月，兩腿成本以前一日收盤計。"""
    p1 = pos.astype(float).to_numpy(); p0 = np.r_[0.0, p1[:-1]]
    O, C, Cp, Cpo, roll = P['O'].to_numpy(), P['C'].to_numpy(), P['Cprev'].to_numpy(), P['Cprev_old'].to_numpy(), P['roll'].to_numpy()
    gross = np.zeros(len(p1)); cost = np.zeros(len(p1))
    for k in range(len(p1)):
        if p0[k] == 1 and p1[k] == 1:
            gross[k] = C[k] / Cp[k] - 1
        elif p0[k] == 0 and p1[k] == 1:
            gross[k] = C[k] / O[k] - 1; cost[k] += tx_side_cost(O[k], fee, slip_pt)
        elif p0[k] == 1 and p1[k] == 0:
            gross[k] = O[k] / Cp[k] - 1; cost[k] += tx_side_cost(O[k], fee, slip_pt)
        if p0[k] == 1 and roll[k] and k > 0:
            cost[k] += tx_side_cost(Cpo[k], fee, slip_pt) + tx_side_cost(Cp[k], fee, slip_pt)
    return pd.DataFrame(dict(net=gross - cost, gross=gross, cost=cost, pos=p1), index=pos.index)


# ---------------------------------------------------------------- 0050
E50_BUY = 0.001425 * 0.28 + 0.001           # 手續費 2.8 折 + 滑價 0.1%
E50_SELL = 0.001425 * 0.28 + 0.001 + 0.001  # 手續費 + ETF 證交稅 0.1% + 滑價 0.1%


def e50_panel():
    e = pd.read_csv(HERE / 'e50_ohlc.csv', parse_dates=['date'], index_col='date')
    out = pd.DataFrame(dict(O=e['adj_open'], C=e['adj_close']))
    out['Cprev'] = out['C'].shift(1)
    return out


def run_e50(pos, P, slip=0.001):
    buy = 0.001425 * 0.28 + slip; sell = 0.001425 * 0.28 + 0.001 + slip
    p1 = pos.astype(float).to_numpy(); p0 = np.r_[0.0, p1[:-1]]
    O, C, Cp = P['O'].to_numpy(), P['C'].to_numpy(), P['Cprev'].to_numpy()
    gross = np.zeros(len(p1)); cost = np.zeros(len(p1))
    for k in range(len(p1)):
        if p0[k] == 1 and p1[k] == 1:
            gross[k] = C[k] / Cp[k] - 1
        elif p0[k] == 0 and p1[k] == 1:
            gross[k] = C[k] / O[k] - 1; cost[k] = buy
        elif p0[k] == 1 and p1[k] == 0:
            gross[k] = O[k] / Cp[k] - 1; cost[k] = sell * (1 + gross[k])
    return pd.DataFrame(dict(net=gross - cost, gross=gross, cost=cost, pos=p1), index=pos.index)


# ---------------------------------------------------------------- 指標
def stats(r, pos=None, cost=None, gross=None):
    r = r.dropna(); n = len(r)
    if n < 2:
        return None
    eq = (1 + r).cumprod()
    cagr = eq.iloc[-1] ** (252.0 / n) - 1
    sd = r.std(ddof=1)
    o = dict(CAGR=round(float(cagr), 4), vol=round(float(sd * math.sqrt(252)), 4),
             sharpe=round(float(r.mean() / sd * math.sqrt(252)), 3) if sd > 0 else None,
             MDD=round(float((eq / eq.cummax() - 1).min()), 4), n_days=int(n), start=str(r.index[0].date()), end=str(r.index[-1].date()))
    if pos is not None:
        p = pos.reindex(r.index)
        pprev = pos.shift(1).reindex(r.index).fillna(0)
        o['in_market'] = round(float(p.mean()), 3)
        o['n_entries'] = int(((p == 1) & (pprev == 0)).sum())
        o['n_exits'] = int(((p == 0) & (pprev == 1)).sum())
    if cost is not None:
        c = cost.reindex(r.index); g = gross.reindex(r.index)
        o['cost_pp_per_year'] = round(float(c.sum() * 252 / n * 100), 2)
        o['cost_share_of_gross'] = round(float(c.sum() / g.sum()), 3) if g.sum() > 0 else None
    return o


def yearly(r):
    return {int(y): round(float((1 + g).prod() - 1), 4) for y, g in r.groupby(r.index.year)}


def corr(a, b):
    j = pd.concat([a, b], axis=1).dropna()
    return round(float(j.iloc[:, 0].corr(j.iloc[:, 1])), 3) if len(j) > 20 else None


def block_boot_sharpe_diff(a, b, reps=2000, block=20, seed=112):
    """成對循環區塊 bootstrap：Sharpe(a) − Sharpe(b)。回傳 2.5/50/97.5 分位與 >0 比例（描述用）。"""
    j = pd.concat([a, b], axis=1).dropna().to_numpy(); n = len(j)
    rng = np.random.default_rng(seed); out = np.empty(reps)
    nb = int(np.ceil(n / block))
    for i in range(reps):
        st = rng.integers(0, n, nb)
        idx = (st[:, None] + np.arange(block)[None, :]).ravel()[:n] % n
        x = j[idx]
        s = x.mean(0) / x.std(0, ddof=1) * math.sqrt(252)
        out[i] = s[0] - s[1]
    return dict(p2_5=round(float(np.quantile(out, .025)), 3), p50=round(float(np.quantile(out, .5)), 3),
                p97_5=round(float(np.quantile(out, .975)), 3), share_gt0=round(float((out > 0).mean()), 3), reps=reps, block=block)


def surge_returns():
    nav = pd.read_csv(NAV, index_col=0, parse_dates=True)[SURGE_COL]
    return nav.pct_change().dropna()
