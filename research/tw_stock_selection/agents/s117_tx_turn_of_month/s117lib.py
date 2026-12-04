#!/usr/bin/env python3
"""S117 台指期月底月初效應：共用函式（資料、交易日曆窗口、逐筆交易、成本、績效）。
資料（全部本機既有，不抓外部）：
  TX 日盤逐契約日行情：/home/user/chijiun/tx-flow-trend-backtest/input/{prices,all_contracts}.csv（2016-10-05～2026-10-05）
  加權指數（20MA 濾網、1999～2016 長歷史描述）：research/tw_stock_selection/agents/integrate_o6/data/taiex_twii.csv
  SURGE 現行正式策略日淨值：xq_scripts/site/navs_official.csv.gz 的 'E0|W10_70'（只算相關與組合描述）
窗口定義（a, b）：月 M 的倒數第 (a+1) 個交易日「收盤」買進，次月第 b 個交易日「收盤」賣出。
  持有的日報酬＝月 M 最後 a 個交易日＋次月前 b 個交易日。例：(1,3)＝倒數第 2 日收盤進、次月第 3 日收盤出。
契約：進場日有交易、且結算日嚴格晚於出場日的最近月份契約（一般＝進場日近月＝次月到期契約），整個窗口用同一契約計價，
  窗口內不換月、不持有到結算。春節使結算日順延到月底的月份（2023-01、2026-02）近月會在窗口內到期，改用次一月份契約。
"""
import hashlib, math
from pathlib import Path
import numpy as np, pandas as pd

REPO = Path('/home/user/-')
TXDIR = Path('/home/user/chijiun/tx-flow-trend-backtest')
TAIEX = REPO / 'research/tw_stock_selection/agents/integrate_o6/data/taiex_twii.csv'
NAV = REPO / 'xq_scripts/site/navs_official.csv.gz'
SURGE_COL = 'E0|W10_70'
ANN = 245

TRAIN = ('2016-10-01', '2021-12-31')
VALID = ('2022-01-01', '2026-10-31')
LONG = ('1999-01-01', '2016-09-30')

MULT = {'TX': 200, 'MTX': 50, 'TMF': 10}
TAX = 0.00002
FEE = 50.0
PRIMARY_SLIP = 2.0

GRIDS = {  # 名稱: (a 月底持有日數, b 月初持有日數, 是否加 20MA 濾網)
    'G1': (1, 3, False), 'G2': (2, 3, False), 'G3': (3, 4, False),
    'G4': (1, 3, True), 'G5': (2, 3, True), 'G6': (3, 4, True),
}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load_tx():
    near = pd.read_csv(TXDIR / 'input/prices.csv', encoding='utf-8-sig', parse_dates=['date']).sort_values('date').reset_index(drop=True)
    allc = pd.read_csv(TXDIR / 'input/all_contracts.csv', encoding='utf-8-sig', parse_dates=['date'])
    return near, allc


def load_taiex(tx_dates=None):
    tw = pd.read_csv(TAIEX, parse_dates=['date']).sort_values('date').drop_duplicates('date')
    tw = tw[tw['close'] > 0]
    if tx_dates is not None:
        # 與 TX 重疊期間，只留 TX 也有交易的日子（剔除 2026-09-20 週日壞列）
        lo, hi = tx_dates.min(), tx_dates.max()
        inside = (tw['date'] >= lo) & (tw['date'] <= hi)
        tw = tw[~inside | tw['date'].isin(set(tx_dates))]
    return tw.set_index('date')


def taiex_above20(tw):
    c = tw['close']
    ma = c.rolling(20).mean()
    return (c > ma).where(ma.notna())


def windows(cal, a, b):
    """cal：交易日序列（已排序）。回傳每個月 M 的窗口：entry（月 M 倒數第 a+1 日）、exit（次月第 b 日）、held（持有日）。
    規則：月 M 必須不是資料最後一個月；M 與 M+1 必須是相鄰日曆月且各有資料；M+1 至少要有 b 個交易日。"""
    cal = pd.DatetimeIndex(sorted(cal))
    per = cal.to_period('M')
    months = per.unique()
    last_m = months[-1]
    out = []
    by = {m: cal[per == m] for m in months}
    for m in months:
        if m == last_m:
            continue
        nm = m + 1
        if nm not in by:
            continue
        dm, dn = by[m], by[nm]
        if len(dm) < a + 1 or len(dn) < b:
            continue
        entry = dm[-(a + 1)]
        held = list(dm[-a:]) + list(dn[:b])
        out.append({'month': str(m), 'entry': entry, 'exit': dn[b - 1], 'held': held})
    return out


_EXP = {}


def expiry_map(allc):
    """契約最後交易日（＝結算日）；若最後一筆就是資料最後一天，視為尚未到期（設為無限遠）。"""
    k = id(allc)
    if k not in _EXP:
        ld = allc.groupby('contract')['date'].max()
        end = allc['date'].max()
        _EXP[k] = ld.where(ld < end, pd.Timestamp('2099-12-31'))
    return _EXP[k]


def pick_contract(allc, entry, exit_):
    """進場日有交易、且結算日嚴格晚於出場日的最近月份契約。
    一般就是進場日的近月；但遇到春節把結算日延到月底（2023-01、2026-02），近月會在窗口內到期，這時改用次一個月份。"""
    exp = expiry_map(allc)
    live = sorted(allc.loc[allc['date'] == entry, 'contract'])
    for c in live:
        if exp[c] > exit_:
            return c
    return None


def side_pts(price, slip, mult=200, fee_mult=1.0):
    return TAX * price + FEE * fee_mult / mult + slip


def tx_trades(near, allc, tw_above, a, b, use_filter, slip=PRIMARY_SLIP, mult=200, cost_mult=1.0, fee_mult=1.0):
    """逐筆交易（TX 同契約收盤→收盤）。回傳 DataFrame 與逐日報酬 dict。"""
    px = allc.set_index(['contract', 'date']).sort_index()
    rows, daily = [], []
    for w in windows(near['date'], a, b):
        e, x = w['entry'], w['exit']
        c = pick_contract(allc, e, x)
        flt = tw_above.get(e, np.nan)
        if use_filter and not (flt == 1):
            continue
        dts = [e] + w['held']
        try:
            sub = px.loc[c].reindex(dts)
        except KeyError:
            sub = None
        ok = sub is not None and sub['close'].notna().all() and sub['open'].iloc[1:].notna().all()
        if not ok:
            rows.append({'month': w['month'], 'entry': e, 'exit': x, 'contract': c, 'ok': False})
            continue
        cl = sub['close'].values; op = sub['open'].values
        pe, pxit = cl[0], cl[-1]
        gross = pxit / pe - 1
        ce, cx = side_pts(pe, slip, mult, fee_mult) * cost_mult, side_pts(pxit, slip, mult, fee_mult) * cost_mult
        cost = (ce + cx) / pe
        on = np.prod(op[1:] / cl[:-1]) - 1
        intra = np.prod(cl[1:] / op[1:]) - 1
        dr = cl[1:] / cl[:-1] - 1
        for k, d in enumerate(w['held']):
            c_k = (ce / pe if k == 0 else 0.0) + (cx / cl[-2] if k == len(w['held']) - 1 else 0.0)
            daily.append((d, dr[k] - c_k, dr[k]))
        rows.append({'month': w['month'], 'entry': e, 'exit': x, 'contract': c, 'ok': True, 'p_entry': pe, 'p_exit': pxit,
                     'gross': gross, 'cost': cost, 'net': gross - cost, 'overnight': on, 'intraday': intra,
                     'filter_above20': flt, 'days': len(w['held'])})
    t = pd.DataFrame(rows)
    dd = pd.DataFrame(daily, columns=['date', 'net', 'gross']).set_index('date') if daily else pd.DataFrame(columns=['net', 'gross'])
    return t, dd


def index_trades(tw, tw_above, a, b, use_filter):
    """加權指數版（不扣成本，只描述）：收盤→收盤。"""
    c = tw['close']
    rows = []
    for w in windows(tw.index, a, b):
        e, x = w['entry'], w['exit']
        flt = tw_above.get(e, np.nan)
        if use_filter and not (flt == 1):
            continue
        rows.append({'month': w['month'], 'entry': e, 'exit': x, 'gross': c[x] / c[e] - 1, 'held': w['held']})
    return pd.DataFrame(rows)


def bh_daily(near, allc, slip=PRIMARY_SLIP, mult=200):
    """買進持有 TX 近月：同契約收盤→收盤；prices.csv 的近月在結算日後一天換成次月，等於結算日收盤換月，換月日扣兩邊成本。"""
    px = allc.set_index(['contract', 'date'])['close']
    n = near.copy()
    n['prev_date'] = n['date'].shift(1)
    pc = [px.get((c, d), np.nan) for c, d in zip(n['contract'], n['prev_date'])]
    n['pc'] = pc
    n['r'] = n['close'] / n['pc'] - 1
    roll = n['contract'] != n['contract'].shift(1)
    roll.iloc[0] = False
    n['r'] = n['r'] - np.where(roll, 2 * side_pts(n['pc'], slip, mult) / n['pc'], 0.0)
    return n.set_index('date')['r'].iloc[1:].fillna(0.0), int(roll.sum())


def tstat(x):
    x = pd.Series(x, dtype=float).dropna()
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))) if len(x) > 2 and x.std(ddof=1) > 0 else float('nan')


def series_metrics(r):
    r = r.dropna()
    if len(r) < 5:
        return {'n_days': int(len(r))}
    eq = (1 + r).cumprod()
    yrs = len(r) / ANN
    dd = eq / eq.cummax() - 1
    return {'n_days': int(len(r)), 'CAGR': float(eq.iloc[-1] ** (1 / yrs) - 1), 'vol': float(r.std() * math.sqrt(ANN)),
            'sharpe': float(r.mean() / r.std() * math.sqrt(ANN)) if r.std() > 0 else float('nan'),
            'maxDD': float(dd.min()), 'maxDD_trough': str(dd.idxmin().date()),
            'yearly': {str(k): round(float(v), 4) for k, v in ((1 + r).groupby(r.index.year).prod() - 1).items()}}


def trade_stats(t, col='net'):
    t = t[t['ok']] if 'ok' in t else t
    v = t[col]
    if len(v) == 0:
        return {'n': 0}
    srt = v.sort_values(ascending=False)
    w = t.loc[v.idxmin()]
    out = {'n': int(len(v)), 'mean_pct': float(v.mean() * 100), 'median_pct': float(v.median() * 100),
           'std_pct': float(v.std(ddof=1) * 100), 't': tstat(v), 'win_rate': float((v > 0).mean()),
           'sum_pct': float(v.sum() * 100), 'mean_ex_top5_pct': float(srt.iloc[5:].mean() * 100) if len(v) > 6 else None,
           'worst_pct': float(v.min() * 100), 'worst_entry': str(pd.Timestamp(w['entry']).date()),
           'best_pct': float(v.max() * 100)}
    yr = t.groupby(pd.to_datetime(t['entry']).dt.year)[col]
    out['by_entry_year'] = {str(k): {'n': int(g.size), 'mean_pct': round(float(g.mean() * 100), 3), 'sum_pct': round(float(g.sum() * 100), 2)} for k, g in yr}
    return out


def daily_series(dd, cal, lo, hi):
    """策略逐日（1 倍名目，窗口外 0），限定 [lo, hi] 的交易日。"""
    idx = pd.DatetimeIndex([d for d in cal if pd.Timestamp(lo) <= d <= pd.Timestamp(hi)])
    s = dd['net'].groupby(level=0).sum().reindex(idx).fillna(0.0) if len(dd) else pd.Series(0.0, index=idx)
    inm = pd.Series(idx.isin(dd.index), index=idx)
    return s, inm


def surge_returns():
    n = pd.read_csv(NAV, index_col=0, parse_dates=True)[SURGE_COL].dropna()
    return n.pct_change().dropna()


def rnd(o, k=4):
    if isinstance(o, dict):
        return {str(a): rnd(b, k) for a, b in o.items()}
    if isinstance(o, (list, tuple)):
        return [rnd(b, k) for b in o]
    if isinstance(o, (np.floating, float)):
        o = float(o)
        return round(o, k) if math.isfinite(o) else None
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, pd.Timestamp):
        return str(o.date())
    return o
