#!/usr/bin/env python3
"""MON-52 監控員自寫程式庫（不 import agents/new06、agents/new06r、longlib 任何程式）。一律 python3 -I -B。
依 NEW-06 PREREG 第三～九節與 NEW-06R PREREG 第三節文字自寫：資料讀取、訊號、0050／定存兩資產帳戶（分段向量化）、成績單、DSR、K1～K6。
只讀原始檔，不寫任何被檢查的檔。"""
import math
from pathlib import Path
from statistics import NormalDist
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
CBC = RS / 'raw' / 'ext_macro' / 'cbc'
F_EF15 = CBC / '6024_貨幣總計數' / 'EF15M01.csv.gz'
F_EF17 = CBC / '6024_貨幣總計數' / 'EF17M01.csv.gz'
F_VINT = RS / 'raw' / 'ext_macro_vintage' / 'cbc_m1b_m2_vintage.csv'
F_POL = CBC / '10783_中央銀行利率' / 'EG28D01.csv.gz'
F_DEP = CBC / '10359_五大銀行存放款利率歷史月資料' / 'A13Rate.csv.gz'
F_E50 = RS / 'agents' / 's75_continuous_2008_2026' / 'v2_2026-11-21' / 'e50_spliced.csv'

A = 245
END = pd.Timestamp('2026-10-22')
START = pd.Timestamp('2007-12-31')
WIN = {'train': ('2008-01', '2019-03'), 'valid': ('2019-04', '2026-10'), 'full': ('2008-01', '2026-10')}
FEE = 0.001425 * 0.28; MINF = 20.0; TAX = 0.001; SLIP = 0.001
CELLS = {'GAP0': ('gap0', 0.0), 'GAPUP': ('gapup', 0.0), 'M1BUP': ('m1bup', 0.0), 'EITHER': ('either', 0.0), 'RATE12': ('rate12', 0.0),
         'GAP0_H': ('gap0', 0.5), 'GAPUP_H': ('gapup', 0.5), 'EITHER_H': ('either', 0.5)}
DESC = {'D1_MA200': ('ma200', 0.0)}
MONEY_CELLS = ['GAP0', 'GAPUP', 'M1BUP', 'EITHER', 'GAP0_H', 'GAPUP_H', 'EITHER_H']


# ---------------------------------------------------------------- 資料
def money_csv(path):
    a = pd.read_csv(path, dtype=str, encoding='utf-8-sig')
    c1 = [c for c in a.columns if 'Ｍ１Ｂ' in c and '年增率' in c and 'Ｍ１Ａ' not in c]
    c2 = [c for c in a.columns if 'Ｍ２' in c and '年增率' in c]
    assert len(c1) == 1 and len(c2) == 1, (c1, c2)
    per = [pd.Period(f'{s[:4]}-{s[5:]}', 'M') for s in a.iloc[:, 0]]
    f = lambda c: pd.to_numeric(a[c].str.strip().replace('-', None), errors='coerce').to_numpy(float)
    return pd.DataFrame({'m1b': f(c1[0]), 'm2': f(c2[0])}, index=pd.PeriodIndex(per)).sort_index()


def money_vintage(path=F_VINT):
    a = pd.read_csv(path, dtype=str, encoding='utf-8-sig')
    per = [pd.Period(s, 'M') for s in a['data_month']]
    return pd.DataFrame({'m1b': pd.to_numeric(a['m1b_yoy']).to_numpy(float), 'm2': pd.to_numeric(a['m2_yoy']).to_numpy(float)},
                        index=pd.PeriodIndex(per)).sort_index()


def load():
    e = pd.read_csv(F_E50, parse_dates=['date']).set_index('date')['adj'].sort_index()
    e = e[e.index <= END]
    idx = e.index
    d = pd.read_csv(F_DEP, encoding='utf-8-sig')
    d = d[d['銀行'] == '第一銀行'][['年月', '定存利率-一個月-機動']].dropna()
    dm = pd.Series(d['定存利率-一個月-機動'].to_numpy(float),
                   index=pd.PeriodIndex([pd.Period(year=int(x) // 100 + 1911, month=int(x) % 100, freq='M') for x in d['年月']])).sort_index()
    mi = pd.PeriodIndex(idx, freq='M')
    allm = pd.period_range(min(dm.index.min(), mi.min()), max(dm.index.max(), mi.max()), freq='M')
    rm = dm.reindex(allm).ffill()
    rd = (1 + rm.reindex(mi).to_numpy() / 100) ** (1 / A) - 1
    p = pd.read_csv(F_POL, dtype=str, encoding='utf-8-sig')
    pol = pd.DataFrame({'d': pd.to_datetime(p.iloc[:, 0], format='%Y%m%d'), 'r': pd.to_numeric(p.iloc[:, 1])}).sort_values('d')
    hikes = list(pol['d'][pol['r'].diff() > 0])
    t0 = int(np.where(idx <= START)[0][-1])
    ex = [t0]
    for m, g in pd.Series(np.arange(len(idx)), index=idx).groupby(mi):
        g = g[g > t0]
        if len(g) >= 2:
            ex.append(int(g.iloc[1]))
    ex = sorted(set(ex))
    return dict(idx=idx, P=e.to_numpy(float), R=rd, t0=t0, ex=ex, hikes=hikes,
                EF15=money_csv(F_EF15), EF17=money_csv(F_EF17), VINT=money_vintage())


# ---------------------------------------------------------------- 訊號
def sig_money(M, kind, month):
    L = month - 2
    def v(p, c):
        return float(M.at[p, c]) if p in M.index else float('nan')
    gap = lambda p: v(p, 'm1b') - v(p, 'm2')
    if kind == 'gap0':
        x = gap(L); return None if math.isnan(x) else int(x > 0)
    if kind == 'gapup':
        x, y = gap(L), gap(L - 3); return None if (math.isnan(x) or math.isnan(y)) else int(x > y)
    if kind == 'm1bup':
        x, y = v(L, 'm1b'), v(L - 3, 'm1b'); return None if (math.isnan(x) or math.isnan(y)) else int(x > y)
    if kind == 'either':
        a, b = sig_money(M, 'gap0', month), sig_money(M, 'gapup', month)
        return None if (a is None or b is None) else int(a == 1 or b == 1)
    raise KeyError(kind)


def margin_gapup(M, month):
    L = month - 2
    g = lambda p: float(M.at[p, 'm1b'] - M.at[p, 'm2'])
    return g(L) - g(L - 3)


def target_map(D, kind, offw, M):
    idx = D['idx']; out = {}
    for t in D['ex']:
        day = idx[t]
        if kind == 'rate12':
            s = int(not any((h < day) and (h >= day - pd.Timedelta(days=365)) for h in D['hikes']))
        elif kind == 'ma200':
            s = None if t < 200 else int(D['P'][t - 1] > D['P'][t - 200:t].mean())
        else:
            s = sig_money(M, kind, pd.Period(day, 'M'))
        out[t] = 1.0 if (s is None or s == 1) else offw
    return out


# ---------------------------------------------------------------- 引擎（分段向量化；與研究員逐日迴圈寫法不同）
def run(D, tg, k=1.0, cap=1e7):
    idx, P, R, t0 = D['idx'], D['P'], D['R'], D['t0']
    T = len(idx)
    cf = np.ones(T); cf[t0 + 1:] = np.cumprod(1 + R[t0 + 1:])   # 現金累積因子
    nav = np.full(T, np.nan); wd = np.full(T, np.nan)
    units, cash = 0.0, cap; last = None; trades = []
    keys = sorted(tg)
    # 交易日：目標改變的執行日
    tr_days = []
    for t in keys:
        if last is None or abs(tg[t] - last) > 1e-12:
            tr_days.append(t); last = tg[t]
    last = None; prev_t = t0
    bounds = tr_days + [T]
    for i, t in enumerate(tr_days):
        # 由 prev_t 推進到 t（現金計息、部位估值）
        cash = cash * cf[t] / cf[prev_t]
        V = units * P[t] + cash
        w = tg[t]; tradev = w * V - units * P[t]
        c = 0.0; x = 0.0
        if tradev > 1e-9:
            x = tradev
            cost = lambda q: k * max(FEE * q, MINF) + k * SLIP * q
            if x + cost(x) > cash:
                x = cash / (1 + k * (FEE + SLIP))
                if FEE * x < MINF:
                    x = (cash - k * MINF) / (1 + k * SLIP)
                x = max(0.0, x)
            c = cost(x) if x > 0 else 0.0
            units += x / P[t]; cash -= x + c
        elif tradev < -1e-9:
            x = -tradev
            c = k * max(FEE * x, MINF) + k * (TAX + SLIP) * x
            units -= x / P[t]; cash += x - c
        trades.append(dict(date=idx[t], target=w, prev=last, amount=x, cost=c))
        last = w
        nxt = bounds[i + 1]
        seg = np.arange(t, nxt)
        nav[seg] = units * P[seg] + cash * cf[seg] / cf[t]
        wd[seg] = w
        prev_t = t   # 下一次交易時現金由 cf[t] 起算
    s = pd.Series(nav[t0:], index=idx[t0:]); w = pd.Series(wd[t0:], index=idx[t0:])
    return s, w, pd.DataFrame(trades)


# ---------------------------------------------------------------- 成績
def wbounds(index, a, b):
    lo = pd.Period(a, 'M').start_time; hi = pd.Period(b, 'M').end_time
    inw = index[(index >= lo) & (index <= hi)]
    before = index[index < inw[0]]
    return (before[-1] if len(before) else inw[0]), inw[0], inw[-1]


def dsr(sh_ann, n, N, sk, ku, srv=0.25):
    nd = NormalDist(); sr = sh_ann / math.sqrt(A)
    em = 0.0 if N <= 1 else math.sqrt(srv / A) * ((1 - 0.5772156649) * nd.inv_cdf(1 - 1 / N) + 0.5772156649 * nd.inv_cdf(1 - 1 / (N * math.e)))
    return nd.cdf((sr - em) * math.sqrt(n - 1) / math.sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4 * sr * sr)))


def stats(nav, a, b, Ns=()):
    d0, w0, w1 = wbounds(nav.index, a, b)
    s = nav.loc[d0:w1]; r = s.pct_change().iloc[1:]; n = len(r)
    g = float(np.prod(1 + r.to_numpy()))
    dd = s / s.cummax() - 1; tr = dd.idxmin(); pk = s.loc[:tr].idxmax()
    sd = r.std(ddof=1); sh = r.mean() / sd * math.sqrt(A)
    o = dict(n=n, CAGR=g ** (A / n) - 1, MDD=float(dd.min()), pk=pk.date(), tr=tr.date(), Sharpe=float(sh), skew=float(r.skew()), kurt=float(r.kurt() + 3))
    for N in Ns:
        o[f'DSR{N}'] = dsr(sh, n, N, o['skew'], o['kurt'])
    return o


def nswitch(trades, a, b):
    if len(trades) == 0:
        return 0
    lo = pd.Period(a, 'M').start_time; hi = pd.Period(b, 'M').end_time
    t = trades[trades['prev'].notna()]
    return int(((t['date'] >= lo) & (t['date'] <= hi)).sum())


def episodes_valid(w, a, b):
    """空手段落：第 t 日報酬歸屬 t−1 收盤後權重；段＝w(t−1)<1 的連續 t；截在窗內。"""
    pw = w.shift(1); m = (pw < 1 - 1e-12).to_numpy(); ix = w.index
    eps = []; st = None
    for i in range(len(ix)):
        if m[i] and st is None:
            st = ix[i]
        if (not m[i]) and st is not None:
            eps.append((st, ix[i - 1])); st = None
    if st is not None:
        eps.append((st, ix[-1]))
    if a is None:
        return eps
    _, w0, w1 = wbounds(ix, a, b)
    return [(max(s, w0), min(e, w1)) for s, e in eps if e >= w0 and s <= w1]


def contrib(nav, e50, eps):
    rs = np.log1p(nav.pct_change()); re = np.log1p(e50.pct_change())
    return [float(rs.loc[s:e].sum() - re.loc[s:e].sum()) for s, e in eps]


def neutral(nav, e50, eps):
    rs = nav.pct_change().copy(); re = e50.pct_change()
    for s, e in eps:
        rs.loc[s:e] = re.loc[s:e]
    rs.iloc[0] = 0.0
    return nav.iloc[0] * (1 + rs).cumprod()


def yearly(nav):
    ye = nav.groupby(nav.index.year).last(); prev = nav.iloc[0]; o = {}
    for y, v in ye.items():
        o[int(y)] = v / prev - 1; prev = v
    return o
