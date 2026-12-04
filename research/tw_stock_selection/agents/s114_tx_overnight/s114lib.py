#!/usr/bin/env python3
"""S114 台指期隔夜效應：共用函式（資料載入、格子訊號、成本、績效）。
資料（全部本機既有）：
  TX 日盤（交易時段＝一般）逐契約日行情：/home/user/chijiun/tx-flow-trend-backtest/input/{prices,all_contracts}.csv
  加權指數（20MA 用）：research/tw_stock_selection/agents/integrate_o6/data/taiex_twii.csv
  SURGE 現行策略 NAV：research/tw_stock_selection/agents/s102_u1_u2/nav_2008_frozen_vs_current.csv.gz 的 V_BRIDGE|現行
報酬定義：第 t 天的隔夜報酬＝（t 日日盤開盤 − t−1 日日盤收盤）÷ t−1 日收盤，契約固定為 prices.csv 在 t 日的近月契約
（同一契約，避免換月基差）。結算前一天收盤就進下一個月份，所以結算日當天不持有到期契約。
"""
import hashlib, math
from pathlib import Path
import numpy as np, pandas as pd

REPO = Path('/home/user/-')
TXDIR = Path('/home/user/chijiun/tx-flow-trend-backtest')
TAIEX = REPO / 'research/tw_stock_selection/agents/integrate_o6/data/taiex_twii.csv'
SURGE = REPO / 'research/tw_stock_selection/agents/s102_u1_u2/nav_2008_frozen_vs_current.csv.gz'
SURGE_COL = 'V_BRIDGE|現行'
ANN = 245  # 與 tw_rule_edges 一致的年化天數

TRAIN = ('2016-10-01', '2021-12-31')
VALID = ('2022-01-01', '2026-10-31')

MULT = {'TX': 200, 'MTX': 50, 'TMF': 10}   # 每點新台幣
TAX = 0.00002                              # 期交稅 0.002%／邊
FEE = 50.0                                 # 手續費 每口每邊（元）
GRIDS = ['O1', 'O2', 'O3', 'O4']


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load():
    allc = pd.read_csv(TXDIR / 'input/all_contracts.csv', encoding='utf-8-sig', parse_dates=['date'])
    near = pd.read_csv(TXDIR / 'input/prices.csv', encoding='utf-8-sig', parse_dates=['date']).sort_values('date')
    allc = allc.sort_values(['contract', 'date'])
    allc['prev_close'] = allc.groupby('contract')['close'].shift(1)
    allc['prev_open'] = allc.groupby('contract')['open'].shift(1)
    allc['prev_date'] = allc.groupby('contract')['date'].shift(1)
    m = near[['date', 'contract']].merge(allc, on=['date', 'contract'], how='left').set_index('date').sort_index()
    # 前一交易日（全市場）必須等於契約的前一筆，否則代表缺資料
    m['mkt_prev_date'] = pd.Series(m.index, index=m.index).shift(1)
    m = m.iloc[1:].copy()
    m['ok'] = m['prev_close'].notna() & m['open'].notna() & (m['prev_date'] == m['mkt_prev_date'])
    m['on'] = m['open'] / m['prev_close'] - 1            # 隔夜（含夜盤）
    m['cc'] = m['close'] / m['prev_close'] - 1           # 同契約收盤到收盤（買進持有）
    m['prev_day_ret'] = m['prev_close'] / m['prev_open'] - 1  # t−1 日日盤（同契約開→收）
    m['roll'] = m['contract'] != m['contract'].shift(1)   # 這一筆隔夜是新契約的第一晚（前一日收盤換月）
    m.loc[m.index[0], 'roll'] = False
    # 加權指數 20MA（t−1 收盤時已知；加權 13:30 收盤，早於期貨 13:45）
    tw = pd.read_csv(TAIEX, parse_dates=['date']).set_index('date')['close'].sort_index()
    ma20 = tw.rolling(20).mean()
    above = (tw > ma20).astype(float).where(ma20.notna())
    m['taiex_above20_prev'] = above.reindex(m['mkt_prev_date'].values).values
    m['entry_wd'] = pd.DatetimeIndex(m['mkt_prev_date']).weekday  # 進場日星期（0=一）
    m['gap_days'] = (pd.Series(m.index, index=m.index) - m['mkt_prev_date']).dt.days
    return m


def signal(m, g):
    if g == 'O1':
        s = pd.Series(1.0, index=m.index)
    elif g == 'O2':
        s = (m['entry_wd'] <= 3).astype(float)
    elif g == 'O3':
        s = (m['taiex_above20_prev'] == 1).astype(float)
    elif g == 'O4':
        s = (m['prev_day_ret'] < 0).astype(float)
    else:
        raise KeyError(g)
    return s.where(m['ok'], 0.0).fillna(0.0)


def side_cost_pts(price, slip, fee=FEE, mult=200, fee_mult=1.0):
    """單邊成本（點）：期交稅＋手續費＋滑價。"""
    return TAX * price + fee * fee_mult / mult + slip


def strat_returns(m, g, slip=2.0, cost_mult=1.0, fee_mult=1.0, mult=200):
    """名目曝險＝淨值×1，每天重設；在場那天扣一趟來回成本。cost_mult 把全部成本（稅、費、滑價）乘倍。"""
    s = signal(m, g)
    gross = m['on'].fillna(0.0) * s
    rt = 2 * side_cost_pts(m['prev_close'], slip, mult=mult, fee_mult=fee_mult) * cost_mult / m['prev_close']
    cost = rt.fillna(0.0) * s
    return gross - cost, gross, cost, s


def bh_returns(m, slip=2.0, mult=200):
    """買進持有：同契約收盤到收盤，換月（結算前一天收盤）扣兩邊成本。"""
    r = m['cc'].where(m['ok'], 0.0).fillna(0.0)
    c = (2 * side_cost_pts(m['prev_close'], slip, mult=mult) / m['prev_close']).where(m['roll'], 0.0).fillna(0.0)
    return r - c


def tstat(x):
    x = pd.Series(x).dropna()
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))) if len(x) > 2 else float('nan')


def metrics(r, s=None, gross=None, cost=None):
    r = r.dropna()
    eq = (1 + r).cumprod()
    yrs = len(r) / ANN
    dd = eq / eq.cummax() - 1
    out = {'n_days': int(len(r)), 'CAGR': float(eq.iloc[-1] ** (1 / yrs) - 1), 'vol': float(r.std() * math.sqrt(ANN)),
           'sharpe': float(r.mean() / r.std() * math.sqrt(ANN)) if r.std() > 0 else float('nan'),
           'maxDD': float(dd.min()), 'maxDD_trough': str(dd.idxmin().date()), 'worst_day': float(r.min()),
           'worst_day_date': str(r.idxmin().date()), 'best_day': float(r.max())}
    if s is not None:
        on = s.reindex(r.index) > 0
        rin = r[on]
        out.update({'in_market': float(on.mean()), 'n_nights': int(on.sum()),
                    'mean_net_bps_in_market': float(rin.mean() * 1e4), 't_in_market': tstat(rin),
                    'mean_net_bps_all_days': float(r.mean() * 1e4), 't_all_days': tstat(r)})
    if gross is not None and cost is not None:
        g = gross.reindex(r.index).sum(); c = cost.reindex(r.index).sum()
        out.update({'gross_mean_bps_in_market': float(gross.reindex(r.index)[s.reindex(r.index) > 0].mean() * 1e4),
                    'cost_share_of_gross': float(c / g) if g > 0 else float('nan'),
                    'avg_cost_bps_per_night': float(cost.reindex(r.index)[s.reindex(r.index) > 0].mean() * 1e4)})
    yr = (1 + r).groupby(r.index.year).prod() - 1
    out['yearly'] = {str(k): round(float(v), 4) for k, v in yr.items()}
    return out


def surge_returns():
    n = pd.read_csv(SURGE, parse_dates=['date']).set_index('date')[SURGE_COL]
    return n.pct_change().dropna()


def corr_with_surge(r, s):
    sr = surge_returns()
    j = pd.concat([r.rename('x'), sr.rename('surge'), sr.shift(1).rename('surge_prev')], axis=1).dropna()
    on = s.reindex(j.index) > 0
    return {'corr_same_date': float(j['x'].corr(j['surge'])),
            'corr_with_surge_entry_day': float(j['x'].corr(j['surge_prev'])),
            'corr_same_date_in_market_only': float(j.loc[on, 'x'].corr(j.loc[on, 'surge'])) if on.sum() > 10 else None,
            'n': int(len(j))}


def rnd(o, k=4):
    if isinstance(o, dict):
        return {a: rnd(b, k) for a, b in o.items()}
    if isinstance(o, list):
        return [rnd(b, k) for b in o]
    if isinstance(o, float):
        return round(o, k) if math.isfinite(o) else None
    if isinstance(o, (np.floating,)):
        return rnd(float(o), k)
    if isinstance(o, (np.integer,)):
        return int(o)
    return o


def close_exec(m):
    """t−1 日收盤進場時，該契約收盤最後最佳賣價 − 收盤價（點，下限 0），以 t 日為索引。來源：期交所原始行情列。"""
    off = pd.read_csv(TXDIR / 'source_audits/official_TX_day_original_rows.csv', encoding='utf-8-sig', low_memory=False, dtype=str)
    off = off[off['交易時段'].fillna('一般') == '一般'].copy()
    off['odate'] = pd.to_datetime(off['交易日期'].str.strip(), format='%Y/%m/%d')
    off['contract'] = 'TX' + off['到期月份(週別)'].str.strip()
    for c in ['收盤價', '最後最佳賣價']:
        off[c] = pd.to_numeric(off[c].str.strip().replace({'-': np.nan}), errors='coerce')
    off['ask_minus_close'] = (off['最後最佳賣價'] - off['收盤價']).clip(lower=0)
    k = pd.DataFrame({'odate': m['mkt_prev_date'].values, 'contract': m['contract'].values}, index=m.index)
    x = k.reset_index().merge(off[['odate', 'contract', 'ask_minus_close']], on=['odate', 'contract'], how='left').set_index('date')
    return x['ask_minus_close'].reindex(m.index)
