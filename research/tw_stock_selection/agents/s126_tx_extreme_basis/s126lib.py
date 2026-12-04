#!/usr/bin/env python3
"""S126 台指期逆價差極端後做多（TX，短抱 2～5 日）：共用函式。
全部只讀本機既有檔案，不連線。執行一律 python3 -I -B。
資料：
  TX 日盤逐契約（期交所原始列，本機既有）：/home/user/chijiun/tx-flow-trend-backtest/source_audits/official_TX_day_original_rows.csv（2016-01-04～2026-10-05）
  同倉庫 input/all_contracts.csv（2016-10-05 起）只用來交叉核對。
  加權指數（價格指數，13:30 收盤）：research/tw_stock_selection/agents/integrate_o6/data/taiex_twii.csv
  除息事件：research/tw_stock_selection/raw/twt49u/twse-exright（TWT49U 封存，上市）
  發行股數、收盤價：research/tw_stock_selection/raw/tsd_extra/daily（2015-01-05 起）
  SURGE 日淨值：xq_scripts/site/navs_official.csv.gz 的 'E0|W10_70'（只算相關與空頭段描述）
所有載入函式都有 cut 參數：訓練階段 cut='2021-12-31'，晚於 cut 的列在讀入當下丟掉（日 K 與 TWT49U 連檔案都不開）。

價差定義（t 日，近月＝結算日嚴格晚於 t 的最近月份契約）：
  原始價差 raw_t ＝ F_t(13:45 收盤) / S_t(13:30 收盤) − 1
  扣股利點價差 adj_t ＝ raw_t ＋ est_t；est_t ＝ 「去年同期」指數除息殖利率合計
      ＝ Σ y_d，d ∈ (t − 364 日, 結算日 − 364 日]，y_d ＝ d 日除息的上市四碼普通股 Σ(每股現金股利 × 發行股數) ÷ 前一交易日上市四碼普通股總市值
      （364 日＝52 週，星期對齊；全部是 t 日之前一年就已發生的事件，訊號日已知。）
  門檻：x_t 在「過去 N 日（t−N…t−1，不含 t）」裡的分位＝比 x_t 小的比例；≤ q 即訊號。N 天都要有值。
成交：t 日 13:45 定訊號 → t+1 日 08:45 開盤買（主）；抱 H 個交易日後開盤賣。另報 t+1 日收盤買、H 日後收盤賣。
契約：進場日有成交、且結算日嚴格晚於出場日的最近月份契約（不碰結算日當天的到期契約、不換月）。
不重疊：前一筆出場日之前（不含出場日）的訊號略過。"""
import hashlib, math
from pathlib import Path
import numpy as np, pandas as pd

REPO = Path('/home/user/-')
RS = REPO / 'research/tw_stock_selection'
HERE = RS / 'agents/s126_tx_extreme_basis'
TX_OFF = Path('/home/user/chijiun/tx-flow-trend-backtest/source_audits/official_TX_day_original_rows.csv')
TX_ALLC = Path('/home/user/chijiun/tx-flow-trend-backtest/input/all_contracts.csv')
TAIEX = RS / 'agents/integrate_o6/data/taiex_twii.csv'
TWT49U = RS / 'raw/twt49u/twse-exright'
DAILY = RS / 'raw/tsd_extra/daily'
NAV = REPO / 'xq_scripts/site/navs_official.csv.gz'
SURGE_COL = 'E0|W10_70'
ANN = 245

TRAIN = ('2016-01-01', '2021-12-31')
VALID = ('2022-01-01', '2026-10-31')
MULT = {'TX': 200, 'MTX': 50, 'TMF': 10}
TAX = 0.00002          # 期交稅每邊
FEE = 50.0             # 手續費每口每邊（元）
PRIMARY_SLIP = 2.0
SLIPS = (1.0, 2.0, 3.0, 5.0)
MARGIN_RATE = 0.15     # 假設：原始保證金＝名目 15%（本機無期交所保證金表）
SHIFT = pd.Timedelta(days=364)

# 事前登記的 6 格：名稱 → (價差版本, 滾動窗 N, 分位門檻 q, 持有 H 日)
GRIDS = {
    'G1': ('adj', 120, 0.10, 3),
    'G2': ('adj', 120, 0.10, 2),
    'G3': ('adj', 120, 0.10, 5),
    'G4': ('adj', 250, 0.10, 3),
    'G5': ('adj', 120, 0.20, 3),
    'G6': ('raw', 120, 0.10, 3),
}
SELECTABLE = ('G1', 'G2', 'G3', 'G4', 'G5')   # 只有扣股利點的格子可以被凍結；G6 是初篩原格（對照）


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def third_wed(y, m):
    d = pd.Timestamp(y, m, 1)
    return d + pd.Timedelta(days=(2 - d.weekday()) % 7) + pd.Timedelta(days=14)


# ---------------------------------------------------------------- 載入
def load_tx(cut=None):
    a = pd.read_csv(TX_OFF, encoding='utf-8-sig', low_memory=False,
                    usecols=['交易日期', '契約', '到期月份(週別)', '開盤價', '收盤價', '成交量', '交易時段'])
    a['date'] = pd.to_datetime(a['交易日期'])
    if cut is not None:
        a = a[a['date'] <= pd.Timestamp(cut)]
    a['ym'] = a['到期月份(週別)'].astype(str).str.strip()
    a = a[(a['契約'] == 'TX') & a['ym'].str.fullmatch(r'\d{6}') & (a['交易時段'].isna() | (a['交易時段'] == '一般'))]
    a['open'] = pd.to_numeric(a['開盤價'], errors='coerce')
    a['close'] = pd.to_numeric(a['收盤價'], errors='coerce')
    a['volume'] = pd.to_numeric(a['成交量'], errors='coerce')
    a['contract'] = 'TX' + a['ym']
    a = a[['date', 'contract', 'ym', 'open', 'close', 'volume']].drop_duplicates(['date', 'contract']).sort_values(['date', 'contract']).reset_index(drop=True)
    return a


def expiry_table(a, data_end=None):
    """每個契約的結算日。規則日＝第三個週三；資料內最後交易日晚於規則日（遇假日順延）就用資料的。
    規則日是事前公開的日曆資訊；順延（春節）也是事前公告的。尚未到期（最後交易日＝資料尾）的契約用規則日。"""
    end = a['date'].max() if data_end is None else pd.Timestamp(data_end)
    ld = a.groupby('contract')['date'].max()
    out = {}
    for c, last in ld.items():
        rule = third_wed(int(c[2:6]), int(c[6:8]))
        out[c] = last if last < end else max(rule, last)
    return pd.Series(out)


def load_spot(cut=None, tx_dates=None):
    s = pd.read_csv(TAIEX, parse_dates=['date']).sort_values('date').drop_duplicates('date')
    s = s[s['close'] > 0]
    if cut is not None:
        s = s[s['date'] <= pd.Timestamp(cut)]
    s = s.set_index('date')
    if tx_dates is not None:
        s = s[s.index.isin(set(tx_dates))]
    return s


def build_div_yield(cut=None):
    """每日「指數除息殖利率」y_d（只算 TWT49U 種類＝息 的現金股利；權息另算上界）。逐年讀檔，記憶體小。
    回傳 DataFrame(index=date; y＝息、y_mix＝權息列把 value 全當現金的上界增量、n＝家數、cap＝前一交易日總市值)。"""
    cut_ts = pd.Timestamp(cut) if cut is not None else pd.Timestamp('2099-12-31')
    years = sorted(int(p.name) for p in DAILY.iterdir() if p.name.isdigit() and int(p.name) <= cut_ts.year)
    rows = []
    prev_tail = None
    for y in years:
        fs = sorted((DAILY / str(y)).glob('*.parquet'))
        d = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'market', 'close', 'last_price', 'shares']) for f in fs], ignore_index=True)
        d = d[(d['market'] == 'twse') & d['code'].str.fullmatch(r'[1-9]\d{3}')]
        d['date'] = pd.to_datetime(d['date'])
        d = d[d['date'] <= cut_ts].drop_duplicates(['date', 'code'], keep='last')
        d['px'] = d['close'].where(d['close'] > 0, d['last_price'])
        d = d[['date', 'code', 'px', 'shares']]
        if prev_tail is not None:
            d = pd.concat([prev_tail, d], ignore_index=True)
        dates = np.sort(d['date'].unique())
        prev_of = dict(zip(dates[1:], dates[:-1]))
        d['cap'] = d['px'] * d['shares']
        cap = d.groupby('date')['cap'].sum()
        ev = [pd.read_csv(f, dtype={'code': str}) for f in sorted((TWT49U / str(y)).glob('*.csv.gz'))] if (TWT49U / str(y)).exists() else []
        if ev:
            e = pd.concat(ev, ignore_index=True)
            e['date'] = pd.to_datetime(e['date'])
            e = e[e['code'].str.fullmatch(r'[1-9]\d{3}') & (e['date'] <= cut_ts)].drop_duplicates(['date', 'code'], keep='last')
            e['pd'] = e['date'].map(prev_of)
            e = e.dropna(subset=['pd'])
            sh = d.set_index(['date', 'code'])['shares']
            e['sh'] = [sh.get((p, c), np.nan) for p, c in zip(e['pd'], e['code'])]
            e['capprev'] = e['pd'].map(cap)
            e['w'] = pd.to_numeric(e['value'], errors='coerce') * e['sh'] / e['capprev']
            for dt, g in e.groupby('date'):
                rows.append({'date': dt, 'y': float(g.loc[g['type'] == '息', 'w'].sum()), 'y_mix': float(g.loc[g['type'] == '權息', 'w'].sum()),
                             'n': int((g['type'] == '息').sum()), 'n_mix': int((g['type'] == '權息').sum()),
                             'n_noshares': int(g.loc[g['type'].isin(['息', '權息']), 'sh'].isna().sum()), 'cap': float(g['capprev'].iloc[0])})
        last = dates[-1]
        prev_tail = d[d['date'] == last][['date', 'code', 'px', 'shares']]
        del d
    dv = pd.DataFrame(rows).set_index('date').sort_index()
    return dv[dv.index >= pd.Timestamp('2015-01-06')]


def surge_returns():
    n = pd.read_csv(NAV, index_col=0, parse_dates=True)[SURGE_COL].dropna()
    return n.pct_change().dropna()


# ---------------------------------------------------------------- 價差與訊號
class Mkt:
    pass


def build_market(cut=None):
    a = load_tx(cut)
    exp = expiry_table(a)
    days = pd.DatetimeIndex(np.sort(a['date'].unique()))
    spot = load_spot(cut, days)
    dv = build_div_yield(cut)
    m = Mkt()
    m.a, m.exp, m.days, m.spot, m.dv, m.cut = a, exp, days, spot, dv, cut
    m.pos = {d: i for i, d in enumerate(days)}
    m.px = {(d, c): (o, cl, v) for d, c, o, cl, v in zip(a['date'], a['contract'], a['open'], a['close'], a['volume'])}
    m.live = {d: sorted(g, key=lambda c: exp[c]) for d, g in a.groupby('date')['contract']}
    a2 = a.assign(exp=a['contract'].map(exp))
    f = a2[a2['exp'] > a2['date']].sort_values(['date', 'exp']).groupby('date').first()
    b = pd.DataFrame({'contract': f['contract'], 'fut': f['close'], 'exp': f['exp']}).join(spot['close'].rename('spot'), how='inner')
    b = b[b['fut'].notna() & b['spot'].notna()]
    b['dte'] = (b['exp'] - b.index).dt.days
    b['raw'] = b['fut'] / b['spot'] - 1
    ydates = dv.index.values
    ycum = np.concatenate([[0.0], np.cumsum(dv['y'].values)])

    def ysum(lo, hi):   # Σ y_d, d ∈ (lo, hi]
        i = np.searchsorted(ydates, np.datetime64(lo), side='right'); j = np.searchsorted(ydates, np.datetime64(hi), side='right')
        return float(ycum[j] - ycum[i])
    b['est'] = [ysum(t - SHIFT, e - SHIFT) for t, e in zip(b.index, b['exp'])]
    b['est_last_src_date'] = [e - SHIFT for e in b['exp']]
    b['act'] = [ysum(t, e) for t, e in zip(b.index, b['exp'])]      # 事後實際值（非 PIT，只給診斷用；資料尾附近不完整）
    b['adj'] = b['raw'] + b['est']
    b['adjact'] = b['raw'] + b['act']
    m.b = b
    return m


def rolling_pct(x, n):
    """x_t 在過去 n 日（不含當日）裡的分位＝嚴格小於 x_t 的比例；n 日都要有值。"""
    v = x.values.astype(float); out = np.full(len(v), np.nan)
    for i in range(n, len(v)):
        w = v[i - n:i]
        if np.isfinite(v[i]) and np.isfinite(w).all():
            out[i] = (w < v[i]).mean()
    return pd.Series(out, index=x.index)


def pick_contract(m, de, dx):
    for c in m.live.get(de, []):
        if m.exp[c] > dx and (dx, c) in m.px:
            return c
    return None


def side_pts(price, slip, mult=200):
    return TAX * price + FEE / mult + slip


def one_trade(m, t, H, entry='open', slip=PRIMARY_SLIP):
    """訊號日 t → t+1 進、t+1+H 出。entry='open'：開盤→開盤；'close'：收盤→收盤。回傳 dict 或 None。"""
    i = m.pos[t] + 1
    if i + H >= len(m.days):
        return None
    de, dx = m.days[i], m.days[i + H]
    c = pick_contract(m, de, dx)
    if c is None:
        return None
    k = 0 if entry == 'open' else 1
    pe, pxx = m.px[(de, c)][k], m.px[(dx, c)][k]
    if not (pe > 0 and pxx > 0):
        return None
    ce, cx = side_pts(pe, slip), side_pts(pxx, slip)
    gross = pxx / pe - 1
    front = m.b['contract'].get(t)
    return {'sig': t, 'entry': de, 'exit': dx, 'contract': c, 'next_month': bool(c != front), 'vol_entry': m.px[(de, c)][2],
            'p_entry': pe, 'p_exit': pxx, 'gross': gross, 'net': (pxx - pe - ce - cx) / pe, 'ym': de.strftime('%Y-%m'), 'yr': int(de.year), 'mon': int(de.month)}


def net_at(tr, slip):
    """同一批交易換滑價重算淨報酬。"""
    pe, px_ = tr['p_entry'].values, tr['p_exit'].values
    return (px_ - pe - side_pts(pe, slip) - side_pts(px_, slip)) / pe


def signal_days(m, ver, n, q, side='low'):
    pct = rolling_pct(m.b[ver], n)
    sel = pct[pct <= q].index if side == 'low' else pct[pct >= 1 - q].index
    return pct, sel


def run_cell(m, ver, n, q, H, period, entry='open', side='low'):
    """回傳（不重疊交易 DataFrame、任意日同抱法 DataFrame（含 sig 欄位 D）、pct 序列）。period 以進場日起、出場日迄。"""
    lo, hi = pd.Timestamp(period[0]), pd.Timestamp(period[1])
    pct, sel = signal_days(m, ver, n, q, side)
    selset = set(sel)
    allr = []
    for t in pct.dropna().index:
        x = one_trade(m, t, H, entry)
        if x and x['entry'] >= lo and x['exit'] <= hi:
            x['is_sig'] = t in selset
            allr.append(x)
    allr = pd.DataFrame(allr)
    trs = []; busy = None
    for _, x in allr[allr['is_sig']].iterrows() if len(allr) else []:
        if busy is not None and x['sig'] < busy:
            continue
        trs.append(x); busy = x['exit']
    tr = pd.DataFrame(trs).reset_index(drop=True) if trs else pd.DataFrame(columns=allr.columns)
    allr['taken'] = allr['sig'].isin(set(tr['sig'])) if len(allr) else False
    return tr, allr, pct


# ---------------------------------------------------------------- 統計
def cluster_t(x, g):
    """常數項的叢集穩健 t（叢集＝進場月）。se＝sqrt(G/(G−1)·Σ_g(Σe)²)/n。"""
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
    """y = a + b·d 的 b 與其叢集穩健 t（叢集＝進場月）。d＝是否為實際成交的訊號日。"""
    y = np.asarray(y, float); d = np.asarray(d, float); g = np.asarray(g)
    X = np.column_stack([np.ones(len(y)), d])
    XtX_inv = np.linalg.inv(X.T @ X)
    beta = XtX_inv @ X.T @ y
    u = y - X @ beta
    df = pd.DataFrame({'g': g, 's0': X[:, 0] * u, 's1': X[:, 1] * u}).groupby('g')[['s0', 's1']].sum().values
    G = df.shape[0]; n = len(y)
    meat = df.T @ df * (G / (G - 1)) * ((n - 1) / (n - 2))
    V = XtX_inv @ meat @ XtX_inv
    return float(beta[1]), float(beta[1] / math.sqrt(V[1, 1])) if V[1, 1] > 0 else None


def trade_stats(tr, allr=None):
    if len(tr) == 0:
        return {'n': 0}
    v = tr['net'].values.astype(float)
    srt = np.sort(v)
    o = {'n': int(len(v)), 'months': int(tr['ym'].nunique()), 'net_mean_pct': float(v.mean() * 100), 'net_median_pct': float(np.median(v) * 100),
         'gross_mean_pct': float(tr['gross'].mean() * 100), 'win_rate': float((v > 0).mean()), 't_month_cluster': cluster_t(v, tr['ym']),
         't_plain': float(v.mean() / (v.std(ddof=1) / math.sqrt(len(v)))) if len(v) > 2 and v.std(ddof=1) > 0 else None,
         'net_sum_pct': float(v.sum() * 100), 'net_ex_top5_mean_pct': float(srt[:-5].mean() * 100) if len(v) > 5 else None,
         'worst_pct': float(v.min() * 100), 'worst_entry': str(tr.loc[int(np.argmin(v)), 'entry'].date()), 'best_pct': float(v.max() * 100),
         'n_next_month_contract': int(tr['next_month'].sum()), 'min_entry_volume': float(tr['vol_entry'].min())}
    for s in SLIPS:
        o[f'net_mean_pct_slip{int(s)}'] = float(net_at(tr, s).mean() * 100)
    ns = tr[~tr['mon'].isin([6, 7, 8, 9])]; ds = tr[tr['mon'].isin([6, 7, 8, 9])]
    o['non_div_season_OctMay'] = {'n': int(len(ns)), 'net_mean_pct': float(ns['net'].mean() * 100) if len(ns) else None, 't_month_cluster': cluster_t(ns['net'], ns['ym']) if len(ns) > 2 else None}
    o['div_season_JunSep'] = {'n': int(len(ds)), 'net_mean_pct': float(ds['net'].mean() * 100) if len(ds) else None, 't_month_cluster': cluster_t(ds['net'], ds['ym']) if len(ds) > 2 else None}
    o['by_year'] = {str(k): {'n': int(len(g)), 'net_mean_pct': round(float(g['net'].mean() * 100), 3), 'net_sum_pct': round(float(g['net'].sum() * 100), 2), 'win': round(float((g['net'] > 0).mean()), 2)}
                    for k, g in tr.groupby('yr')}
    o['by_entry_month_n'] = {str(k): int(v_) for k, v_ in tr.groupby('mon').size().items()}
    if allr is not None and len(allr):
        u = allr['net'].values.astype(float)
        o['uncond_n'] = int(len(u)); o['uncond_net_mean_pct'] = float(u.mean() * 100)
        o['diff_vs_uncond_pct'] = float((v.mean() - u.mean()) * 100)
        b, t = cluster_diff(u, allr['taken'].values, allr['ym'].values)
        o['diff_taken_vs_other_days_pct'] = b * 100; o['diff_t_month_cluster'] = t
    return o


def daily_mtm(m, tr, entry='open', slip=PRIMARY_SLIP):
    """逐日損益（1 倍名目）。開盤版：進場日＝開→收、中間日＝收→收、出場日＝前收→開。收盤版：進場日隔天起收→收。"""
    rows = []
    for _, x in tr.iterrows():
        i, j = m.pos[x['entry']], m.pos[x['exit']]; c = x['contract']
        ce, cx = side_pts(x['p_entry'], slip) / x['p_entry'], side_pts(x['p_exit'], slip) / x['p_entry']
        prev = x['p_entry']
        for k in range(i, j + 1):
            d = m.days[k]
            o_, cl, _ = m.px.get((d, c), (np.nan, np.nan, np.nan))
            if entry == 'open':
                p = x['p_exit'] if k == j else cl
            else:
                if k == i:
                    continue
                p = cl
            if not (p > 0):
                p = prev
            r = p / prev - 1 - (ce if (k == i or (entry == 'close' and k == i + 1)) else 0.0) - (cx if k == j else 0.0)
            rows.append((d, r)); prev = p
    if not rows:
        return pd.Series(dtype=float)
    return pd.DataFrame(rows, columns=['date', 'r']).groupby('date')['r'].sum()


def bh_series(m):
    """買進持有近月（描述用，不扣換月成本）：d 日報酬＝（d−1 日時結算日晚於 d−1 的最近月）契約的 收盤/前收。"""
    out = {}
    for k in range(1, len(m.days)):
        d0, d1 = m.days[k - 1], m.days[k]
        for c in m.live.get(d0, []):
            if m.exp[c] > d0 and (d1, c) in m.px:
                p0, p1 = m.px[(d0, c)][1], m.px[(d1, c)][1]
                if p0 > 0 and p1 > 0:
                    out[d1] = p1 / p0 - 1
                break
    return pd.Series(out).sort_index()


def series_metrics(r):
    r = r.dropna()
    if len(r) < 5:
        return {'n_days': int(len(r))}
    eq = (1 + r).cumprod(); yrs = len(r) / ANN; dd = eq / eq.cummax() - 1
    return {'n_days': int(len(r)), 'total_return': float(eq.iloc[-1] - 1), 'CAGR': float(eq.iloc[-1] ** (1 / yrs) - 1), 'vol': float(r.std() * math.sqrt(ANN)),
            'sharpe': float(r.mean() / r.std() * math.sqrt(ANN)) if r.std() > 0 else None, 'maxDD': float(dd.min())}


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
