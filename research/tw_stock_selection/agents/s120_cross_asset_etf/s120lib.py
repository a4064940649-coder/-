#!/usr/bin/env python3
"""S120 跨資產 ETF 月頻配置：資料、含息還原、模擬、統計。只讀本機資料（prep.py 產出的 etf_daily.parquet／etf_events.csv）。"""
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
NAV = REPO / 'xq_scripts/site/navs_official.csv.gz'
SURGE_COL = 'E0|W10_70'
E50_TR = HERE.parents[1] / 'raw/e50_tr_official/etf_0050_tr.csv'
DATA_END = '2026-10-30'
SPLITS = {('0050', '2025-06-18'): 4.0}          # 新價＝舊價／4（由資料偵測並對 raw/e50_tr_official 事件檔核對）
FEE = 0.001425 * 0.28; TAX = 0.001; SLIP = 0.001
ASSETS = ['0050', '00646', '00662', '00679B', '00635U']
CLASS = {'0050': '台股', '00646': '美股S&P500', '00662': '美股NASDAQ100', '00679B': '美債20年', '00635U': '黃金', 'CASH': '現金'}


def load_panel(codes=ASSETS, end=DATA_END):
    d = pd.read_parquet(HERE / 'etf_daily.parquet'); d = d[d.date <= end]
    cal = pd.DatetimeIndex(sorted(d.date.unique()))
    ev = pd.read_csv(HERE / 'etf_events.csv', dtype={'code': str}, parse_dates=['date'])
    out = {}
    for c in codes:
        x = d[d.code == c].set_index('date').sort_index()
        first = x.index[x.close.notna()][0]
        idx = cal[cal >= first]
        x = x.reindex(idx)
        traded = x.close.notna()
        close = x.close.ffill(); opn = x.open.where(traded, close)      # 無成交日：沿用前收、報酬 0
        div = ev[ev.code == c].groupby('date')['value'].sum().reindex(idx).fillna(0.0)
        fac = pd.Series(1.0, index=idx)
        for (cc, dt), f in SPLITS.items():
            if cc == c and pd.Timestamp(dt) in idx: fac[pd.Timestamp(dt)] = f
        prev = close.shift(1)
        r_cc = (close * fac + div) / prev - 1          # 含息日報酬（除息日把配息加回；分割日乘回倍數）
        r_on = (opn * fac + div) / prev - 1            # 前收→今開（含息）
        r_id = close / opn - 1                         # 今開→今收
        out[c] = pd.DataFrame({'close': close, 'open': opn, 'div': div, 'fac': fac, 'r_cc': r_cc, 'r_on': r_on, 'r_id': r_id, 'traded': traded})
    return cal, out


def matrices(cal, pan, codes):
    R = pd.DataFrame({c: pan[c].r_cc for c in codes}).reindex(cal)
    RON = pd.DataFrame({c: pan[c].r_on for c in codes}).reindex(cal)
    RID = pd.DataFrame({c: pan[c].r_id for c in codes}).reindex(cal)
    TR = (1 + R.fillna(0)).cumprod().where(R.notna() | R.shift(-1).notna())   # 上市首日＝1 起算
    return R, RON, RID, TR


def month_ends(cal):
    s = pd.Series(cal, index=cal)
    return pd.DatetimeIndex(s.groupby([cal.year, cal.month]).last().values)


def target_weights(grid, sig_date, cal, R, TR, state):
    """回傳 dict code->權重（其餘為現金）；None＝本月不動。只用 sig_date（含）以前的資料。"""
    k = grid['kind']
    me = month_ends(cal); me = me[me <= sig_date]
    if k == 'dual':
        L, N = grid['lookback_m'], grid['top_n']
        if len(me) <= L: return {}
        base = me[-1 - L]
        mom = {}
        for c in grid['pool']:
            a, b = TR[c].get(sig_date), TR[c].get(base)
            if pd.notna(a) and pd.notna(b): mom[c] = a / b - 1
        rank = sorted(mom, key=lambda c: (-mom[c], c))[:N]
        return {c: 1.0 / N for c in rank if mom[c] > 0}
    if k == 'fixed':
        nxt = cal[cal > sig_date]
        if len(nxt) == 0 or nxt[0].month not in (1, 4, 7, 10): return None if state.get('started') else _avail(grid['weights'], TR, sig_date, state)
        return _avail(grid['weights'], TR, sig_date, state)
    if k == 'riskparity':
        W = grid['vol_days']
        iv = {}
        for c in grid['pool']:
            r = R[c].loc[:sig_date].dropna()
            if len(r) >= W:
                s = r.iloc[-W:].std()
                if s > 0: iv[c] = 1 / s
        tot = sum(iv.values())
        return {c: v / tot for c, v in iv.items()} if iv else {}
    raise ValueError(k)


def _avail(w, TR, sig_date, state):
    state['started'] = True
    return {c: v for c, v in w.items() if pd.notna(TR[c].get(sig_date))}      # 尚未上市的資產，其比例留現金


def simulate(grid, cal, R, RON, RID, TR, start_signal, end, exec_mode='close', tax_bond=TAX, cost_mult=1.0):
    """月底訊號 → 次一交易日（close：收盤；open：開盤）成交。回傳日報酬、每日權重、交易紀錄。"""
    codes = list(R.columns); me = month_ends(cal)
    sigs = [d for d in me if pd.Timestamp(start_signal) <= d]
    trade_on = {}
    for s in sigs:
        nxt = cal[cal > s]
        if len(nxt): trade_on[nxt[0]] = s
    days = cal[(cal > pd.Timestamp(start_signal)) & (cal <= pd.Timestamp(end))]
    w = pd.Series(0.0, index=codes); state = {}
    rets, wts, trades = [], [], []
    for d in days:
        r = R.loc[d].fillna(0.0); cost = 0.0
        tgt = None
        if d in trade_on:
            t = target_weights(grid, trade_on[d], cal, R, TR, state)
            if t is not None: tgt = pd.Series(t, dtype=float).reindex(codes).fillna(0.0)
        if tgt is not None and exec_mode == 'open':
            g = float((w * RON.loc[d].fillna(0.0)).sum()); w = w * (1 + RON.loc[d].fillna(0.0)) / (1 + g)
            cost, to = _cost(w, tgt, tax_bond, cost_mult); w = tgt.copy()
            g2 = float((w * RID.loc[d].fillna(0.0)).sum()); w = w * (1 + RID.loc[d].fillna(0.0)) / (1 + g2)
            ret = (1 + g) * (1 - cost) * (1 + g2) - 1
            trades.append((d, to, cost))
        else:
            g = float((w * r).sum()); w = w * (1 + r) / (1 + g)
            if tgt is not None:
                cost, to = _cost(w, tgt, tax_bond, cost_mult); w = tgt.copy(); trades.append((d, to, cost))
            ret = (1 + g) * (1 - cost) - 1
        rets.append(ret); wts.append(w.values.copy())
    return (pd.Series(rets, index=days), pd.DataFrame(wts, index=days, columns=codes),
            pd.DataFrame(trades, columns=['date', 'turnover_one_way', 'cost']).set_index('date'))


def _cost(w, tgt, tax_bond, mult):
    dlt = tgt - w
    buy = dlt.clip(lower=0); sell = (-dlt).clip(lower=0)
    tax = sum(sell[c] * (tax_bond if c.endswith('B') else TAX) for c in sell.index)
    cost = (buy.sum() + sell.sum()) * (FEE + SLIP) + tax
    return float(cost * mult), float(max(buy.sum(), sell.sum()))


def stats(r):
    r = r.dropna(); n = len(r)
    if n < 2: return {}
    nav = (1 + r).cumprod(); yrs = n / 252.0
    dd = nav / nav.cummax().clip(lower=1.0) - 1
    sd = r.std()
    return {'n_days': int(n), 'cagr_pct': round(100 * (nav.iloc[-1] ** (1 / yrs) - 1), 2), 'vol_pct': round(100 * sd * np.sqrt(252), 2),
            'sharpe': round(float(r.mean() / sd * np.sqrt(252)), 3) if sd > 0 else None, 'mdd_pct': round(100 * float(dd.min()), 2),
            'total_pct': round(100 * (nav.iloc[-1] - 1), 2)}


def yearly(r):
    return {str(y): round(100 * ((1 + x).prod() - 1), 2) for y, x in r.groupby(r.index.year)}


def monthly(r):
    return (1 + r).groupby([r.index.year, r.index.month]).prod() - 1


def surge_returns():
    n = pd.read_csv(NAV, index_col=0, parse_dates=True)[SURGE_COL].dropna()
    return n.pct_change().dropna()
