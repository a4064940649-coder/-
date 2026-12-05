#!/usr/bin/env python3
"""S128 恐慌後做多大盤（短線）：共用函式。全部只讀本機既有資料，不連線。
資料：
  跌停家數比：2015 起 raw/tsd_extra/breadth_twse（官方上市漲跌家數）；2007～2014 用 raw/pre2015 asoul 上市日 K 自算
              （收盤 ≤ 跌停價；跌停價＝前收×(1−幅度) 依升降單位無條件進位；幅度 7%，2008-10-13～10-24 為 3.5%）。
  融資金額  ：raw/tsd_extra/marginmkt_twse_market(_early) 的「融資金額(仟元)」balance，2004-02-11 起。
  0050 含息 ：2015 起 raw/e50_tr_official（含息還原收盤）＋ tsd_extra/daily 的 0050 原始開收盤（含息開盤＝含息收盤×開盤÷收盤）；
              2007～2014 只有 jonatw etf_0050.csv 的含息收盤（沒有開盤價）→ 只能做「隔日收盤」版。
  TX        ：/home/user/chijiun/tx-flow-trend-backtest/input/all_contracts.csv（2016-10-05～2026-10-05；讀法與成本同 S117／S126）。
  SURGE     ：xq_scripts/site/navs_official.csv.gz 的 'E0|W10_70'（只讀，只算相關與空頭段描述）。
cut：所有載入函式都接受 cut（'YYYY-MM-DD'），讀入當下丟掉 cut 之後的列——訓練階段一律 cut='2021-12-31'。
"""
import glob, hashlib, math, os, sys
from pathlib import Path
import numpy as np, pandas as pd

REPO = Path('/home/user/-')
RAW = REPO / 'research/tw_stock_selection/raw'
TSD = RAW / 'tsd_extra'
PRE = RAW / 'pre2015/asoul_twse_2007_2015H1.csv.gz'
E50_OFF = RAW / 'e50_tr_official/etf_0050_tr.csv'
E50_OLD = Path('/home/user/jonatw/finlab-txd/data/raw/etf_0050.csv')
TXC = Path('/home/user/chijiun/tx-flow-trend-backtest/input/all_contracts.csv')
TAIEX = REPO / 'research/tw_stock_selection/agents/integrate_o6/data/taiex_twii.csv'
NAV = REPO / 'xq_scripts/site/navs_official.csv.gz'
SURGE_COL = 'E0|W10_70'
ANN = 245

TRAIN = ('2008-01-01', '2021-12-31')
VALID = ('2022-01-01', '2026-10-31')
TRAIN_CUT = '2021-12-31'

# 成本（事前寫死）
E50_BUY = 0.001425 + 0.001           # 手續費＋滑價
E50_SELL = 0.001425 + 0.001 + 0.001  # 手續費＋證交稅（ETF 0.1%）＋滑價
TX_TAX, TX_FEE, TX_MULT = 0.00002, 50.0, 200

# 訊號參數（事前寫死）
WIN = 250
A_Q, A_FLOOR = 0.98, 0.02     # 跌停家數比 ≥ 過去 250 日第 98 百分位 且 ≥ 2%
B_K, B_Q, B_FLOOR = 5, 0.02, -0.03   # 融資金額 5 日變動 ≤ 過去 250 日第 2 百分位 且 ≤ −3%
EPISODE_GAP = 20              # 進場日相隔 ≤ 20 個交易日算同一段恐慌

CELLS = {'G1': ('A', 3), 'G2': ('A', 10), 'G3': ('B', 3), 'G4': ('B', 10), 'G5': ('AB', 3), 'G6': ('AB', 10)}
PANICS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-08-01', '2011-12-31'), '2015': ('2015-06-01', '2016-02-29'),
          '2018': ('2018-10-01', '2018-12-31'), '2020': ('2020-01-01', '2020-04-30')}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _tsd(name, cut=None, columns=None, flt=None):
    files = sorted(glob.glob(str(TSD / name / '[0-9][0-9][0-9][0-9]' / '*.parquet')))
    out = []
    for f in files:
        stem = os.path.basename(f)[:-8]
        if cut and stem > cut[:len(stem)]:
            continue          # 檔名晚於 cut 的分檔不開啟
        d = pd.read_parquet(f, columns=columns)
        if flt is not None:
            d = flt(d)
        out.append(d)
    d = pd.concat(out, ignore_index=True)
    d['date'] = pd.to_datetime(d['date'].astype(str))
    if cut:
        d = d[d['date'] <= pd.Timestamp(cut)]
    return d.sort_values('date').reset_index(drop=True)


def _tick(x):
    return np.select([x < 10, x < 50, x < 100, x < 500, x < 1000], [0.01, 0.05, 0.1, 0.5, 1.0], 5.0)


def load_ld_ratio(cut=None):
    """每日跌停家數比（跌停家數÷當日家數）。回傳 DataFrame(index=date; ld, n, ratio, src)。"""
    p = pd.read_csv(PRE, dtype={'code': str})
    p = p[p['date'] <= '2014-12-31']
    p['prev'] = p['close'] - p['change']
    p = p[(p['close'] > 0) & (p['prev'] > 0)]
    lim = np.where((p['date'] >= '2008-10-13') & (p['date'] <= '2008-10-24'), 0.035, 0.07)
    raw = p['prev'].values * (1 - lim)
    tk = _tick(raw)
    ldp = np.ceil(raw / tk - 1e-6) * tk
    p['ld'] = (p['close'].values <= ldp + 1e-6) & (p['xflag'].values == 0)
    a = p.groupby('date').agg(ld=('ld', 'sum'), n=('code', 'size'))
    a.index = pd.to_datetime(a.index)
    a['src'] = 'asoul_self'
    b = _tsd('breadth_twse', cut).set_index('date')
    b = pd.DataFrame({'ld': b['limit_down'], 'n': b['up'] + b['down'] + b['flat'], 'src': 'official'})
    r = pd.concat([a, b]).sort_index()
    if cut:
        r = r[r.index <= pd.Timestamp(cut)]
    r['ratio'] = r['ld'] / r['n']
    return r


def load_margin(cut=None):
    m = pd.concat([_tsd('marginmkt_twse_market_early', cut), _tsd('marginmkt_twse_market', cut)])
    m = m[m['item'] == '融資金額(仟元)'].drop_duplicates('date').set_index('date').sort_index()
    return m['balance'].astype(float)


def load_e50(cut=None):
    """0050 含息。回傳 DataFrame(index=date; adj（含息收盤）, adjo（含息開盤，2015 前為 NaN）)。"""
    off = pd.read_csv(E50_OFF, parse_dates=['date']).set_index('date')['adj']
    old = pd.read_csv(E50_OLD, parse_dates=['date']).set_index('date')['adj']
    old = old[(old.index >= '2007-01-01') & (old.index <= off.index[0])]
    old = old * (off.iloc[0] / old.iloc[-1])
    adj = pd.concat([old.iloc[:-1], off]).sort_index()
    d = _tsd('daily', cut, columns=['date', 'code', 'market', 'open', 'close'], flt=lambda x: x[(x['code'] == '0050') & (x['market'] == 'twse')])
    d = d.set_index('date')
    d = d[(d['open'] > 0) & (d['close'] > 0)]
    e = pd.DataFrame({'adj': adj})
    e['adjo'] = e['adj'] * (d['open'] / d['close']).reindex(e.index)
    e['raw_open'] = d['open'].reindex(e.index); e['raw_close'] = d['close'].reindex(e.index)
    if cut:
        e = e[e.index <= pd.Timestamp(cut)]
    return e


def load_taiex(cut=None):
    t = pd.read_csv(TAIEX, parse_dates=['date']).sort_values('date').drop_duplicates('date')
    t = t[(t['close'] > 0) & (t['date'].dt.dayofweek < 5)]
    if cut:
        t = t[t['date'] <= pd.Timestamp(cut)]
    return t.set_index('date')


def load_tx(cut=None):
    a = pd.read_csv(TXC, encoding='utf-8-sig', parse_dates=['date'])
    if cut:
        a = a[a['date'] <= pd.Timestamp(cut)]
    return a


def surge_returns():
    n = pd.read_csv(NAV, index_col=0, parse_dates=True)[SURGE_COL].dropna()
    return n.pct_change().dropna()


# ---------------------------------------------------------------- 訊號
def build_signals(cut=None):
    """回傳 DataFrame(index=市場交易日；ratio, a_thr, A, chg5, b_thr, B, AB, defined)。
    門檻只用當日以前 250 個交易日（shift(1)，不含當日）。"""
    ld = load_ld_ratio(cut)
    mg = load_margin(cut)
    idx = ld.index.union(mg.index[mg.index >= ld.index[0]])
    s = pd.DataFrame(index=idx)
    s['ratio'] = ld['ratio']
    s['a_thr'] = s['ratio'].shift(1).rolling(WIN, min_periods=WIN).quantile(A_Q)
    s['A'] = (s['ratio'] >= s['a_thr']) & (s['ratio'] >= A_FLOOR)
    chg = mg / mg.shift(B_K) - 1
    thr = chg.shift(1).rolling(WIN, min_periods=WIN).quantile(B_Q)
    s['chg5'] = chg.reindex(idx); s['b_thr'] = thr.reindex(idx)
    s['B'] = (s['chg5'] <= s['b_thr']) & (s['chg5'] <= B_FLOOR)
    s['AB'] = s['A'] & s['B']
    s['defined'] = s['a_thr'].notna() & s['b_thr'].notna() & s['ratio'].notna() & s['chg5'].notna()
    for c in ('A', 'B', 'AB'):
        s[c] = s[c] & s['defined']
    return s


# ---------------------------------------------------------------- 交易
class E50:
    def __init__(self, e):
        self.e = e
        self.days = e.index
        self.adj = e['adj'].values
        self.adjo = e['adjo'].values

    def trade(self, t, H, entry='open'):
        """訊號日 t（當日收盤後／晚間資料）→ 嚴格晚於 t 的第一個 0050 交易日進場，H 個交易日後出場。
        entry='open'：開盤→開盤；'close'：收盤→收盤。"""
        i = int(self.days.searchsorted(t, side='right'))
        if i + H >= len(self.days):
            return None
        px = self.adjo if entry == 'open' else self.adj
        pe, pxx = px[i], px[i + H]
        if not (pe > 0 and pxx > 0):
            return None
        de, dx = self.days[i], self.days[i + H]
        gross = pxx / pe - 1
        net = pxx * (1 - E50_SELL) / (pe * (1 + E50_BUY)) - 1
        # 持有期間最深浮虧（以含息收盤對進場價；接刀風險）
        seg = self.adj[i:i + H] if entry == 'open' else self.adj[i + 1:i + H + 1]
        mae = float(seg.min() / pe - 1) if len(seg) else 0.0
        return {'sig': t, 'entry': de, 'exit': dx, 'i': i, 'H': H, 'gross': gross, 'net': net, 'mae': min(mae, 0.0),
                'ym': de.strftime('%Y-%m'), 'yr': int(de.year)}


class TX:
    def __init__(self, a):
        self.days = pd.DatetimeIndex(sorted(a['date'].unique()))
        end = a['date'].max()
        ld = a.groupby('contract')['date'].max()
        self.exp = ld.where(ld < end, pd.Timestamp('2099-12-31')).to_dict()
        self.px = {(d, c): (o, cl) for d, c, o, cl in zip(a['date'], a['contract'], a['open'], a['close'])}
        self.live = a.groupby('date')['contract'].apply(lambda x: sorted(x)).to_dict()

    def trade(self, t, H, entry='open'):
        i = int(self.days.searchsorted(t, side='right'))
        if i + H >= len(self.days) or t < self.days[0]:
            return None
        de, dx = self.days[i], self.days[i + H]
        c = next((c for c in self.live.get(de, []) if self.exp[c] > dx and (dx, c) in self.px), None)
        if c is None:
            return None
        k = 0 if entry == 'open' else 1
        pe, pxx = self.px[(de, c)][k], self.px[(dx, c)][k]
        if not (pe > 0 and pxx > 0):
            return None
        o = {'sig': t, 'entry': de, 'exit': dx, 'i': i, 'H': H, 'contract': c, 'p_entry': pe, 'p_exit': pxx, 'gross': pxx / pe - 1,
             'ym': de.strftime('%Y-%m'), 'yr': int(de.year)}
        o['net'] = tx_net(pe, pxx, 2.0)
        return o


def tx_net(pe, px_, slip):
    side = lambda p: TX_TAX * p + TX_FEE / TX_MULT + slip
    return (px_ - pe - side(pe) - side(px_)) / pe


def run_cell(inst, sig, col, H, period, entry='open'):
    """回傳（不重疊交易、任意日同抱法（含 is_sig、taken））。period：進場日 ≥ 起、出場日 ≤ 迄。"""
    lo, hi = pd.Timestamp(period[0]), pd.Timestamp(period[1])
    rows = []
    for t in sig.index[sig['defined'].values]:
        if t < lo - pd.Timedelta(days=10) or t > hi:
            continue
        x = inst.trade(t, H, entry)
        if x and x['entry'] >= lo and x['exit'] <= hi:
            x['is_sig'] = bool(sig.at[t, col]); rows.append(x)
    allr = pd.DataFrame(rows)
    if not len(allr):
        return allr, allr
    trs, busy = [], None
    for _, x in allr[allr['is_sig']].iterrows():
        if busy is not None and x['sig'] < busy:
            continue          # 前一筆還沒出場就不再進場（不重疊）
        trs.append(x); busy = x['exit']
    tr = pd.DataFrame(trs).reset_index(drop=True) if trs else allr.iloc[0:0].copy()
    if len(tr):
        ep = [0]
        for a, b in zip(tr['i'].values[:-1], tr['i'].values[1:]):
            ep.append(ep[-1] + (1 if b - a > EPISODE_GAP else 0))
        tr['episode'] = ep
    allr['taken'] = allr['sig'].isin(set(tr['sig'])) if len(tr) else False
    return tr, allr


# ---------------------------------------------------------------- 統計
def cluster_t(x, g):
    """常數項的叢集穩健 t。se＝sqrt(G/(G−1)·Σ_g(Σe)²)/n。叢集少於 3 個回傳 None。"""
    x = np.asarray(x, float); g = np.asarray(g)
    n = len(x)
    if n < 3:
        return None
    e = x - x.mean()
    s = pd.Series(e).groupby(g).sum().values
    G = len(s)
    if G < 3:
        return None
    se = math.sqrt(G / (G - 1) * float((s ** 2).sum())) / n
    return float(x.mean() / se) if se > 0 else None


def cluster_diff(y, d, g):
    """y = a + b·d 的 b 與叢集穩健 t（叢集＝進場月）。d＝是否為實際成交的訊號日。"""
    y = np.asarray(y, float); d = np.asarray(d, float); g = np.asarray(g)
    if d.sum() < 2 or len(y) - d.sum() < 2:
        return None, None
    X = np.column_stack([np.ones(len(y)), d])
    XtX_inv = np.linalg.inv(X.T @ X)
    beta = XtX_inv @ X.T @ y
    u = y - X @ beta
    df = pd.DataFrame({'g': g, 's0': X[:, 0] * u, 's1': X[:, 1] * u}).groupby('g')[['s0', 's1']].sum().values
    G = df.shape[0]; n = len(y)
    meat = df.T @ df * (G / (G - 1)) * ((n - 1) / (n - 2))
    V = XtX_inv @ meat @ XtX_inv
    return float(beta[1]), (float(beta[1] / math.sqrt(V[1, 1])) if V[1, 1] > 0 else None)


def stats(tr, allr, col='net'):
    if not len(tr):
        return {'n': 0}
    v = tr[col].astype(float)
    srt = v.sort_values(ascending=False)
    w = tr.loc[v.idxmin()]
    epm = tr.groupby('episode')[col].mean()
    o = {'n': int(len(v)), 'episodes': int(tr['episode'].nunique()), 'months': int(tr['ym'].nunique()),
         'net_mean_pct': float(v.mean() * 100), 'net_median_pct': float(v.median() * 100), 'gross_mean_pct': float(tr['gross'].mean() * 100),
         'win_rate': float((v > 0).mean()), 't_episode_cluster': cluster_t(v, tr['episode']), 't_month_cluster': cluster_t(v, tr['ym']),
         't_plain': float(v.mean() / (v.std(ddof=1) / math.sqrt(len(v)))) if len(v) > 2 and v.std(ddof=1) > 0 else None,
         'episode_mean_of_means_pct': float(epm.mean() * 100), 'episode_sd_of_means_pct': float(epm.std(ddof=1) * 100) if len(epm) > 1 else None,
         'episodes_positive': int((tr.groupby('episode')[col].sum() > 0).sum()),
         'net_ex_top5_pct': float(srt.iloc[5:].mean() * 100) if len(v) > 5 else None,
         'sum_net_pct': float(v.sum() * 100), 'worst_pct': float(v.min() * 100), 'worst_entry': str(pd.Timestamp(w['entry']).date()),
         'best_pct': float(v.max() * 100), 'sd_pct': float(v.std(ddof=1) * 100) if len(v) > 1 else None}
    if 'mae' in tr:
        o['worst_mae_pct'] = float(tr['mae'].min() * 100); o['worst_mae_entry'] = str(pd.Timestamp(tr.loc[tr['mae'].idxmin(), 'entry']).date())
    o['by_year'] = {str(k): {'n': int(len(g)), 'net_mean_pct': round(float(g.mean() * 100), 3), 'sum_pct': round(float(g.sum() * 100), 2)}
                    for k, g in tr.groupby('yr')[col]}
    if allr is not None and len(allr):
        o['anyday_n'] = int(len(allr)); o['anyday_net_mean_pct'] = float(allr[col].mean() * 100)
        b, t = cluster_diff(allr[col].values, allr['taken'].values, allr['ym'].values)
        o['diff_vs_other_days_pct'] = None if b is None else b * 100; o['diff_t_month_cluster'] = t
        o['diff_vs_anyday_mean_pct'] = o['net_mean_pct'] - o['anyday_net_mean_pct']
    return o


def panic_table(tr, col='net'):
    out = {}
    for k, (a, b) in PANICS.items():
        s = tr[(tr['entry'] >= a) & (tr['entry'] <= b)] if len(tr) else tr
        out[k] = {'n': int(len(s)), 'net_mean_pct': float(s[col].mean() * 100) if len(s) else None, 'sum_pct': float(s[col].sum() * 100) if len(s) else None,
                  'worst_pct': float(s[col].min() * 100) if len(s) else None}
    return out


def daily_mtm_e50(e50, tr, entry='open'):
    """逐日（收盤對收盤）淨報酬序列；進場日＝收盤÷進場價、出場日＝出場價÷前收，成本記在進出場當日。"""
    r = {}
    adj, adjo, days = e50.adj, e50.adjo, e50.days
    for _, x in tr.iterrows():
        i, H = int(x['i']), int(x['H'])
        if entry == 'open':
            r[days[i]] = r.get(days[i], 0) + adj[i] / (adjo[i] * (1 + E50_BUY)) - 1
            for k in range(i + 1, i + H):
                r[days[k]] = r.get(days[k], 0) + adj[k] / adj[k - 1] - 1
            r[days[i + H]] = r.get(days[i + H], 0) + adjo[i + H] * (1 - E50_SELL) / adj[i + H - 1] - 1
        else:
            for k in range(i + 1, i + H + 1):
                c = (1 / (1 + E50_BUY) if k == i + 1 else 1.0) * ((1 - E50_SELL) if k == i + H else 1.0)
                r[days[k]] = r.get(days[k], 0) + adj[k] * c / adj[k - 1] - 1
    return pd.Series(r).sort_index() if r else pd.Series(dtype=float)


def rnd(o, k=4):
    if isinstance(o, dict):
        return {str(a): rnd(b, k) for a, b in o.items()}
    if isinstance(o, (list, tuple)):
        return [rnd(b, k) for b in o]
    if isinstance(o, (np.floating, float)):
        o = float(o)
        return round(o, k) if math.isfinite(o) else None
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, pd.Timestamp):
        return str(o.date())
    return o
