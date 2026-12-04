#!/usr/bin/env python3
"""S123 台指期結算日／結算週效應：共用函式。
資料（全部本機既有，不連線）：
  TX 日盤逐契約日行情：/home/user/chijiun/tx-flow-trend-backtest/input/{prices,all_contracts}.csv（2016-10-05～2026-10-05）
  期交所原始列（含成交量、結算價欄、最後最佳買賣價；只做資料檢查）：同倉庫 source_audits/official_TX_day_original_rows.csv
  加權指數（1999 起長歷史描述）：research/tw_stock_selection/agents/integrate_o6/data/taiex_twii.csv
  SURGE 現行正式策略日淨值：xq_scripts/site/navs_official.csv.gz 的 'E0|W10_70'
記號：S＝某月份契約的最後交易日（結算日）；S−k／S+k＝往前／往後第 k 個交易日。
契約：每一筆都只用「次近月」N＝S 當天有交易、且自己的結算日晚於 S 的最近月份契約；整筆同一契約，
  不碰到期契約、不換月、不持有到結算（N 的結算日在約一個月後）。
"""
import hashlib, math
from pathlib import Path
import numpy as np, pandas as pd

REPO = Path('/home/user/-')
TXDIR = Path('/home/user/chijiun/tx-flow-trend-backtest')
RAW = TXDIR / 'source_audits/official_TX_day_original_rows.csv'
TAIEX = REPO / 'research/tw_stock_selection/agents/integrate_o6/data/taiex_twii.csv'
NAV = REPO / 'xq_scripts/site/navs_official.csv.gz'
SURGE_COL = 'E0|W10_70'
ANN = 245

TRAIN = ('2016-10-01', '2021-12-31')
VALID = ('2022-01-01', '2026-10-31')
LONG = ('1999-01-01', '2016-09-30')
BEARS = {'2022 全年': ('2022-01-01', '2022-12-31'), '2024-07～2025-04': ('2024-07-01', '2025-04-30')}

MULT = {'TX': 200, 'MTX': 50, 'TMF': 10}
TAX = 0.00002
FEE = 50.0
PRIMARY_SLIP = 2.0
MARGIN_RATE = 0.15

# 格：(進場偏移, 進場價, 出場偏移, 出場價, 方向)。偏移以結算日 S 為 0。方向 'long'＝做多；'rev'＝與結算日日內（N 契約開→收）反向。
GRIDS = {
    'G1': (0, 'open', 0, 'close', 'long'),    # 結算日開盤進、收盤出
    'G2': (-1, 'close', 0, 'close', 'long'),  # 結算前一日收盤進、結算日收盤出
    'G3': (-3, 'close', 0, 'open', 'long'),   # 結算前 3 日收盤進、結算日開盤出
    'G4': (-4, 'close', 0, 'close', 'long'),  # 結算週：前 4 日收盤進、結算日收盤出
    'G5': (0, 'close', 1, 'open', 'rev'),     # 結算日收盤進、次日開盤出，方向與結算日日內相反
    'G6': (0, 'close', 1, 'close', 'rev'),    # 結算日收盤進、次日收盤出，方向與結算日日內相反
}
GRID_DESC = {
    'G1': '結算日開盤進→結算日收盤出，做多', 'G2': '結算前 1 日收盤進→結算日收盤出，做多',
    'G3': '結算前 3 日收盤進→結算日開盤出，做多', 'G4': '結算前 4 日收盤進→結算日收盤出，做多（結算週）',
    'G5': '結算日收盤進→次日開盤出，與結算日日內方向相反', 'G6': '結算日收盤進→次日收盤出，與結算日日內方向相反',
}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load_tx():
    near = pd.read_csv(TXDIR / 'input/prices.csv', encoding='utf-8-sig', parse_dates=['date']).sort_values('date').reset_index(drop=True)
    allc = pd.read_csv(TXDIR / 'input/all_contracts.csv', encoding='utf-8-sig', parse_dates=['date'])
    return near, allc


def load_raw():
    r = pd.read_csv(RAW, encoding='utf-8-sig', low_memory=False)
    r['date'] = pd.to_datetime(r['交易日期'])
    r['contract'] = 'TX' + r['到期月份(週別)'].astype(str)
    for c in ['開盤價', '最高價', '最低價', '收盤價', '最後最佳買價', '最後最佳賣價']:
        r[c] = pd.to_numeric(r[c], errors='coerce')
    return r


def load_taiex(tx_dates=None):
    tw = pd.read_csv(TAIEX, parse_dates=['date']).sort_values('date').drop_duplicates('date')
    tw = tw[tw['close'] > 0]
    if tx_dates is not None:
        lo, hi = tx_dates.min(), tx_dates.max()
        inside = (tw['date'] >= lo) & (tw['date'] <= hi)
        tw = tw[~inside | tw['date'].isin(set(tx_dates))]
    return tw.set_index('date')


def third_wed(y, m):
    x = pd.Timestamp(y, m, 1)
    return x + pd.Timedelta(days=(2 - x.weekday()) % 7 + 14)


def rule_settle(cal, y, m):
    """規則：該月第三個週三；若不是交易日，順延到之後第一個交易日。cal＝已排序交易日。"""
    t = third_wed(y, m)
    k = int(np.searchsorted(cal.values, np.datetime64(t), side='left'))
    return cal[k] if k < len(cal) else None


def expiry_table(near, allc):
    """逐契約：資料裡的最後交易日（＝結算日）；最後一筆若是資料最後一天，視為尚未到期。"""
    ld = allc.groupby('contract')['date'].max()
    end = allc['date'].max()
    return ld.where(ld < end, pd.Timestamp('2099-12-31'))


def settlements(near, allc):
    """回傳 list：每個「近月」契約的結算日 S 與次近月 N。只取 prices.csv 曾當過近月、且已到期的月份契約。"""
    exp = expiry_table(near, allc)
    cal = pd.DatetimeIndex(near['date'])
    out = []
    for c in sorted(near['contract'].unique()):
        S = exp[c]
        if S.year == 2099:
            continue
        live = sorted(allc.loc[allc['date'] == S, 'contract'], key=lambda z: (exp[z], z))
        N = next((z for z in live if exp[z] > S), None)
        out.append({'contract': c, 'S': S, 'N': N, 'i': int(cal.get_loc(S))})
    return out


def side_pts(price, slip, mult=200, fee_mult=1.0):
    return TAX * price + FEE * fee_mult / mult + slip


def build_trades(near, allc, grid, slip=PRIMARY_SLIP, mult=200, fee_mult=1.0, anchors=None):
    """逐筆交易。anchors=None 用真正的結算日；否則傳入 [(i, N)]（對照組：以任意交易日 i 為錨）。
    回傳 (trades DataFrame, daily DataFrame[net, gross])。"""
    eo, ep, xo, xp, direction = GRIDS[grid]
    cal = pd.DatetimeIndex(near['date'])
    px = allc.set_index(['contract', 'date']).sort_index()
    if anchors is None:
        anchors = [(s['i'], s['N'], s['contract']) for s in settlements(near, allc)]
    rows, daily = [], []
    for i, N, tag in anchors:
        ie, ix = i + eo, i + xo
        if ie < 0 or ix >= len(cal) or N is None:
            continue
        dts = cal[ie:ix + 1]
        try:
            sub = px.loc[N].reindex(dts)
            s0 = px.loc[N].reindex([cal[i]]).iloc[0]
        except KeyError:
            continue
        if sub[['open', 'close']].isna().any().any() or pd.isna(s0['open']) or pd.isna(s0['close']):
            rows.append({'expiring': tag, 'S': cal[i], 'N': N, 'entry': cal[ie], 'exit': cal[ix], 'ok': False})
            continue
        pe = float(sub[ep].iloc[0]); pxit = float(sub[xp].iloc[-1])
        if direction == 'long':
            d = 1.0
        else:
            m = s0['close'] / s0['open'] - 1
            d = -1.0 if m > 0 else (1.0 if m < 0 else 0.0)
        gross = d * (pxit / pe - 1)
        ce, cx = side_pts(pe, slip, mult, fee_mult), side_pts(pxit, slip, mult, fee_mult)
        cost = (ce + cx) / pe if d != 0 else 0.0
        # 逐日分攤（對前一個標記價的報酬；成本記在成交那天）
        marks = [pe]; mdays = []
        for k, dt in enumerate(dts):
            first, last = k == 0, k == len(dts) - 1
            if first and ep == 'close':
                continue  # 進場日收盤才進，當天沒有部位損益
            p_end = pxit if last else float(sub['close'].iloc[k])
            mdays.append(dt); marks.append(p_end)
        for k, dt in enumerate(mdays):
            g = d * (marks[k + 1] / marks[k] - 1)
            c_k = 0.0
            if d != 0:
                if k == 0:
                    c_k += ce / pe
                if k == len(mdays) - 1:
                    c_k += cx / marks[k]
            daily.append((dt, g - c_k, g))
        rows.append({'expiring': tag, 'S': cal[i], 'N': N, 'entry': cal[ie], 'exit': cal[ix], 'ok': True, 'dir': d,
                     'p_entry': pe, 'p_exit': pxit, 'gross': gross, 'cost': cost, 'net': gross - cost, 'days': len(mdays)})
    t = pd.DataFrame(rows)
    dd = pd.DataFrame(daily, columns=['date', 'net', 'gross']).set_index('date') if daily else pd.DataFrame(columns=['net', 'gross'])
    return t, dd


def placebo_anchors(near, allc, grid):
    """對照組：所有「不是結算日」的交易日 i 當錨，套同一格的進出場規則。
    契約用「錨日有交易、結算日晚於出場日」的最近月份契約（流動性最好的那一個，且窗口內不到期）。"""
    xo = GRIDS[grid][2]
    exp = expiry_table(near, allc)
    cal = pd.DatetimeIndex(near['date'])
    sset = {s['i'] for s in settlements(near, allc)}
    by = allc.groupby('date')['contract'].apply(list)
    out = []
    for i, d in enumerate(cal):
        if i in sset or i + xo >= len(cal):
            continue
        live = sorted(by[d], key=lambda z: (exp[z], z))
        live = [z for z in live if exp[z] > cal[i + xo]]
        if live:
            out.append((i, live[0], 'placebo'))
    return out


def in_period(t, lo, hi):
    t = t[t['ok']] if 'ok' in t else t
    return t[(t['entry'] >= pd.Timestamp(lo)) & (t['exit'] <= pd.Timestamp(hi))]


def tstat(x):
    x = pd.Series(x, dtype=float).dropna()
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))) if len(x) > 2 and x.std(ddof=1) > 0 else float('nan')


def welch(a, b):
    a = pd.Series(a, dtype=float).dropna(); b = pd.Series(b, dtype=float).dropna()
    if len(a) < 3 or len(b) < 3:
        return {'diff_pct': None, 't': None}
    se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    return {'event_mean_pct': float(a.mean() * 100), 'placebo_mean_pct': float(b.mean() * 100), 'n_placebo': int(len(b)),
            'diff_pct': float((a.mean() - b.mean()) * 100), 't': float((a.mean() - b.mean()) / se) if se > 0 else None}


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
           'worst_pct': float(v.min() * 100), 'worst_S': str(pd.Timestamp(w['S']).date()), 'best_pct': float(v.max() * 100)}
    yr = t.groupby(pd.to_datetime(t['S']).dt.year)[col]
    out['by_year'] = {str(k): {'n': int(g.size), 'mean_pct': round(float(g.mean() * 100), 3), 'sum_pct': round(float(g.sum() * 100), 2)} for k, g in yr}
    return out


def power(std_pct, n, true_pct):
    """t≥2 門檻下的近似檢定力（常態近似）與 80% 檢定力所需的真實每筆效應。"""
    se = std_pct / math.sqrt(n)
    z = true_pct / se - 2.0
    p = 0.5 * (1 + math.erf(z / math.sqrt(2)))
    return {'se_pct': se, 'power_at_true': p, 'true_effect_assumed_pct': true_pct, 'effect_needed_for_80pct_power_pct': (2.0 + 0.8416) * se,
            'trades_needed_for_80pct_power_at_true': (int(math.ceil(((2.0 + 0.8416) * std_pct / true_pct) ** 2)) if true_pct > 0 else None)}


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


def daily_series(dd, cal, lo, hi):
    idx = pd.DatetimeIndex([d for d in cal if pd.Timestamp(lo) <= d <= pd.Timestamp(hi)])
    s = dd['net'].groupby(level=0).sum().reindex(idx).fillna(0.0) if len(dd) else pd.Series(0.0, index=idx)
    inm = pd.Series(idx.isin(dd.index), index=idx)
    return s, inm


def surge_returns():
    n = pd.read_csv(NAV, index_col=0, parse_dates=True)[SURGE_COL].dropna()
    return n.pct_change().dropna()


def s117_days(cal, a, b):
    """S117 窗口 (a,b) 的持有日集合：每月最後 a 個交易日＋次月前 b 個交易日。"""
    cal = pd.DatetimeIndex(cal); per = cal.to_period('M'); out = set()
    for m in per.unique():
        d = cal[per == m]
        out |= set(d[-a:]) | set(d[:b])
    return out


def index_trades(tw, grid, lo, hi):
    """加權指數版（不扣成本，只描述）。結算日用規則推算（第三個週三，非交易日順延）。"""
    eo, ep, xo, xp, direction = GRIDS[grid]
    cal = tw.index
    rows = []
    for per in pd.period_range(lo, hi, freq='M'):
        S = rule_settle(cal, per.year, per.month)
        if S is None or S.to_period('M') != per and (S - third_wed(per.year, per.month)).days > 20:
            continue
        i = int(cal.get_loc(S)); ie, ix = i + eo, i + xo
        if ie < 0 or ix >= len(cal) or cal[ie] < pd.Timestamp(lo) or cal[ix] > pd.Timestamp(hi):
            continue
        pe = tw[ep].iloc[ie]; pxit = tw[xp].iloc[ix]
        if direction == 'long':
            d = 1.0
        else:
            m = tw['close'].iloc[i] / tw['open'].iloc[i] - 1
            d = -1.0 if m > 0 else (1.0 if m < 0 else 0.0)
        rows.append({'S': S, 'entry': cal[ie], 'exit': cal[ix], 'gross': d * (pxit / pe - 1), 'shifted': S != third_wed(per.year, per.month)})
    return pd.DataFrame(rows)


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
