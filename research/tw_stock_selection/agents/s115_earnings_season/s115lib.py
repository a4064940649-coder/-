#!/usr/bin/env python3
"""S115 共用程式庫：財報季效應——財報法定截止日後窗口的營收強勢股（events/ev3_earnings.py 的「post 窗 Q5」做成可交易策略）。

原定義（events/ev3_earnings.py A 部分）：截止日 D 之後 20 個交易日，持有「當時已公告的最新月營收年增率」最高 1/5 的流動性合格上市股（等權）。
本題做法（事前寫死，見 PREREG.json）：
* 截止日：3/31（年報）、5/15（Q1）、8/14（Q2）、11/14（Q3）；遇非交易日順延到下一個交易日（D＝第一個 ≥ 法定日的交易日）。
* 股池（D 收盤）：正式面板（data_panel/panel）上市股、D 有成交、原始收盤 ≥ 10、60 日平均成交值 ≥ 1,000 萬（60 日內至少 50 日有值；ev3 是 60/60，但面板 2018-01-13 只有 46 檔有值，會讓 2018-03-31 窗口股池只剩 20 檔）、排除 91 開頭（TDR）。
* 訊號：D 收盤時已可用的最新月營收月份 M*（月份 m 可用列＝次月 10 日（遇假日順延；主管機關全體延長的例外月份用延後日）當天或之後第一個交易日的「下一個」交易日，
  同正式引擎 cslib.rev_avail_days(pit=True, DEADLINE_FIX)）；年增率＝當月營收 ÷ 去年當月營收 − 1（兩者 > 0），
  營收來源＝raw/tsd_extra/revenue_raw 的 mops/revenue_hist（首見版、上市 twse）。只用 M* 那一月（沒申報 M* 的股票不入選）。
* 選股：Q5＝股池內年增率百分位 > 0.8；TopN＝年增率最高 N 檔；MA60＝另要 D 還原收盤 > 60 日均線。
* 執行：D＋1 開盤買（開盤 ≥ 漲停價＝買不到，該檔不買，其餘等權）；持有 H 個交易日，D＋1＋H 開盤賣（開盤 ≤ 跌停價或無成交＝賣不掉，順延到下一個交易日開盤；
  之後再也沒有成交（下市）就用最後收盤賣）。
* 成本（嚴）：手續費 0.1425%×0.28（買賣各）、證交稅 0.3%（賣）、滑價每邊 0.3%＋半個跳動點（以成交價計）。
* 基準：0050 含息（raw/e50_tr_official/etf_0050_tr.csv），D 收盤 → D＋H 收盤（同樣 H 個交易日；0050 開盤價在 2025 年前沒有本機資料）。
不修改任何既有檔。一律 python3 -I -B。"""
import glob, io, math, sys
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
ROOT = AG.parent
PANEL = ROOT / 'data_panel' / 'panel'
TSD = ROOT / 'raw' / 'tsd_extra'
E50 = ROOT / 'raw' / 'e50_tr_official' / 'etf_0050_tr.csv'
DLX = ROOT / 'raw' / 'rev_deadline_exceptions' / 'deadline_exceptions.csv'
SURGE_TRADES = AG / 'official_nav' / 'out_v2' / 'trades_E0.csv'
SURGE_NAV = AG / 'official_nav' / 'out_v2' / 'navs_official_v2.csv.gz'
sys.path.insert(0, str(TSD))
from tsd_extra_load import load_revenue_file   # noqa: E402

COMM = 0.001425 * 0.28
TAX = 0.003
SLIP = 0.003
DEADLINES = [(3, 31, 4), (5, 15, 1), (8, 14, 2), (11, 14, 3)]   # (月, 日, 對應財報季別；3/31＝前一年 Q4)
TRAIN = (2015, 2020)
VALID = (2021, 2026)
CELLS = {
    'G1': dict(sel='Q5', H=20, ma=False, text='原定義：Q5（年增率前 1/5）、持有 20 日、不看季線'),
    'G2': dict(sel='Q5', H=10, ma=False, text='Q5、持有 10 日'),
    'G3': dict(sel='Q5', H=40, ma=False, text='Q5、持有 40 日'),
    'G4': dict(sel=20, H=20, ma=False, text='年增率前 20 檔、持有 20 日'),
    'G5': dict(sel=10, H=20, ma=False, text='年增率前 10 檔、持有 20 日'),
    'G6': dict(sel=20, H=20, ma=True, text='年增率前 20 檔、持有 20 日、要求站上季線（還原收盤 > 60 日均線）'),
}


def tick(p):
    p = np.asarray(p, float)
    return np.select([p < 10, p < 50, p < 100, p < 500, p < 1000], [0.01, 0.05, 0.1, 0.5, 1.0], 5.0)


def lim_rate(ts):
    return 0.07 if ts < pd.Timestamp('2015-06-01') else 0.10


def load_panel():
    D = {k: pd.read_parquet(PANEL / f'{k}.parquet') for k in ('adj', 'close_raw', 'open', 'value')}
    idx = D['adj'].index
    cols = [c for c in D['adj'].columns if not str(c).startswith('91')]
    for k in D:
        D[k] = D[k][cols]
    D['idx'] = idx; D['cols'] = cols
    D['liq'] = (D['value'].rolling(60, min_periods=50).mean() >= 1e7) & (D['close_raw'] >= 10)   # min_periods 50：面板 2018-01-13 等稀疏日會讓 60/60 整段失效（data_check）
    D['ma60'] = D['adj'].rolling(60, min_periods=60).mean()
    e = pd.read_csv(E50, parse_dates=['date']).set_index('date')['adj']
    D['e50'] = e.reindex(idx.union(e.index)).ffill().reindex(idx)
    return D


def load_revenue():
    """mops/revenue_hist 首見版（上市 twse）→ DataFrame(month Period, code, rev, rev_ly, yoy)。"""
    rows = []
    srcs = []
    with open(TSD / 'revenue_raw' / '_index.tsv', encoding='utf-8') as f:
        for ln in f:
            if ln.startswith('data/mops/revenue_hist/') and ln.split('\t')[0].endswith('_twse.csv'):
                srcs.append(ln.split('\t')[0])
    for s in sorted(srcs):
        t = pd.read_csv(io.StringIO(load_revenue_file(s)), dtype={'stock_id': str})
        t = t.rename(columns={'stock_id': 'code', '當月營收': 'rev', '去年當月營收': 'rev_ly', '去年同月增減(%)': 'yoy_rep'})
        t['month'] = pd.Period(s.split('/')[-1][:7], 'M')
        rows.append(t[['code', 'month', 'rev', 'rev_ly', 'yoy_rep']])
    r = pd.concat(rows, ignore_index=True)
    for c in ('rev', 'rev_ly', 'yoy_rep'):
        r[c] = pd.to_numeric(r[c], errors='coerce')
    r = r.drop_duplicates(['month', 'code'], keep='first')
    ok = (r['rev'] > 0) & (r['rev_ly'] > 0)
    r['yoy'] = np.where(ok, r['rev'] / r['rev_ly'].where(ok) - 1, np.nan)
    return r


def deadline_exceptions():
    d = pd.read_csv(DLX, dtype=str)
    d = d[d['apply'] == '1']
    return {pd.Period(m, 'M'): pd.Timestamp(x) for m, x in zip(d['rev_month'], d['actual_deadline'])}


def rev_avail_row(idx, m, ext):
    """同 cslib.rev_avail_days(pit=True, DEADLINE_FIX=True)：期限日（含順延）當天或之後第一個交易日的下一個交易日。"""
    d10 = (m + 1).to_timestamp() + pd.Timedelta(days=9)
    if m in ext:
        d10 = max(d10, ext[m])
    k = int(np.searchsorted(idx.values, np.datetime64(d10), side='left'))
    return k + 1


def windows(idx):
    """[(label, year, deadline Timestamp, D 列號, 財報年, 季別)]。D＝第一個 ≥ 法定日的交易日（遇假日順延）。"""
    out = []
    for y in range(2015, 2027):
        for mo, dd, q in DEADLINES:
            t = pd.Timestamp(y, mo, dd)
            i = int(np.searchsorted(idx.values, np.datetime64(t), side='left'))
            if i >= len(idx):
                continue
            fy = y - 1 if q == 4 else y
            out.append(dict(label=f'{y}-{mo:02d}-{dd:02d}', year=y, deadline=t, d=i, D=idx[i], fy=fy, q=q))
    return out


def signal_at(D, R, ext, d):
    """D 收盤可用的最新營收月份 M* 與股池內的年增率 Series（index＝code）。"""
    idx = D['idx']
    months = sorted(R['month'].unique())
    avail = [m for m in months if rev_avail_row(idx, m, ext) <= d]
    M = max(avail)
    y = R[R['month'] == M].set_index('code')['yoy']
    pool = D['liq'].iloc[d]
    pool = pool[pool].index
    traded = D['close_raw'].iloc[d].reindex(pool).notna()
    pool = pool[traded.to_numpy()]
    y = y.reindex(pool).dropna()
    return M, y, pool


def pick(D, y, d, sel, ma):
    if sel == 'Q5':
        rk = y.rank(pct=True)
        s = y[rk > 0.8]
    else:
        s = y.sort_values(ascending=False, kind='stable')
        if ma:
            a = D['adj'].iloc[d].reindex(s.index); m = D['ma60'].iloc[d].reindex(s.index)
            s = s[(a > m).to_numpy()]
        s = s.iloc[:sel]
        return list(s.index)
    if ma:
        a = D['adj'].iloc[d].reindex(s.index); m = D['ma60'].iloc[d].reindex(s.index)
        s = s[(a > m).to_numpy()]
    return list(s.index)


def _ref(D, code, r):
    """r 列的漲跌停參考價（前一成交日原始收盤 × 除權息調整）。"""
    C = D['close_raw'][code].to_numpy(); A = D['adj'][code].to_numpy()
    p = r - 1
    while p >= 0 and not np.isfinite(C[p]):
        p -= 1
    if p < 0:
        return np.nan
    f = 1.0
    if np.isfinite(C[r]) and np.isfinite(A[r]) and A[p] > 0 and C[p] > 0:
        f = (C[r] / C[p]) / (A[r] / A[p])
        if not (0.3 < f <= 1.0 + 1e-9):
            f = 1.0
    return C[p] * f


def limit_up_open(D, code, r):
    O = D['open'][code].iloc[r]
    ref = _ref(D, code, r)
    if not (np.isfinite(O) and np.isfinite(ref)):
        return False
    up = math.floor(round(ref * (1 + lim_rate(D['idx'][r])) / float(tick(ref * 1.1)), 6)) * float(tick(ref * 1.1))
    return O >= up - 1e-9


def limit_down_open(D, code, r):
    O = D['open'][code].iloc[r]
    ref = _ref(D, code, r)
    if not (np.isfinite(O) and np.isfinite(ref)):
        return False
    t = float(tick(ref * 0.9))
    dn = math.ceil(round(ref * (1 - lim_rate(D['idx'][r])) / t, 6)) * t
    return O <= dn + 1e-9


def trade(D, code, e, x):
    """e 列開盤買、x 列開盤賣（賣不掉順延）。回傳 dict 或 None（買不到）。"""
    O = D['open'][code].to_numpy(); C = D['close_raw'][code].to_numpy(); A = D['adj'][code].to_numpy()
    n = len(O)
    if not (np.isfinite(O[e]) and O[e] > 0 and np.isfinite(C[e]) and np.isfinite(A[e])):
        return dict(code=code, status='no_open')
    if limit_up_open(D, code, e):
        return dict(code=code, status='limit_up')
    adjO_e = O[e] * A[e] / C[e]
    buyf = 1 + COMM + SLIP + 0.5 * float(tick(O[e])) / O[e]
    xr = x; delayed = 0; how = 'open'
    while True:
        if xr >= n:
            how = 'panel_end'; break
        if np.isfinite(O[xr]) and O[xr] > 0 and np.isfinite(C[xr]) and not limit_down_open(D, code, xr):
            break
        if np.isfinite(O[xr]) and limit_down_open(D, code, xr):
            delayed += 1
        if not np.isfinite(C[xr:]).any():
            how = 'delisted'; break
        xr += 1
    if how == 'open':
        px = O[xr]; adjX = O[xr] * A[xr] / C[xr]
    else:   # 最後收盤賣
        last = np.flatnonzero(np.isfinite(C[:min(xr, n)]))[-1]
        px = C[last]; adjX = A[last]; xr = int(last)
    sellf = 1 - COMM - TAX - SLIP - 0.5 * float(tick(px)) / px
    gross = adjX / adjO_e
    return dict(code=code, status='ok', e=e, x=int(xr), how=how, ld_delay=delayed, gross=gross - 1, net=gross * sellf / buyf - 1)


def e50_ret(D, a, b):
    E = D['e50'].to_numpy()
    return E[b] / E[a] - 1


def tstat(x):
    x = pd.Series(x, dtype=float).dropna()
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))) if len(x) > 2 and x.std() > 0 else None


def run_cell(D, R, ext, wins, cell, years):
    """回傳 (逐窗 list, 逐筆 DataFrame)。"""
    c = CELLS[cell]; H = c['H']; n = len(D['idx'])
    W, T = [], []
    for w in wins:
        if not (years[0] <= w['year'] <= years[1]):
            continue
        d = w['d']; e = d + 1; x = e + H
        if x >= n:            # 出場日超出面板（2026-10-22）→ 窗口不完整，不計
            continue
        M, y, pool = signal_at(D, R, ext, d)
        codes = pick(D, y, d, c['sel'], c['ma'])
        tr = [trade(D, k, e, x) for k in codes]
        ok = [t for t in tr if t['status'] == 'ok']
        for t in ok:
            T.append(dict(window=w['label'], year=w['year'], code=t['code'], entry=str(D['idx'][e].date()), exit=str(D['idx'][t['x']].date()),
                          how=t['how'], ld_delay=t['ld_delay'], gross=t['gross'], net=t['net']))
        port = float(np.mean([t['net'] for t in ok])) if ok else 0.0
        portg = float(np.mean([t['gross'] for t in ok])) if ok else 0.0
        b = e50_ret(D, d, d + H)
        W.append(dict(window=w['label'], year=w['year'], D=str(w['D'].date()), rev_month=str(M), n_pool=int(len(pool)), n_signal=int(len(y)),
                      n_pick=len(codes), n_bought=len(ok), n_limit_up=sum(t['status'] == 'limit_up' for t in tr),
                      n_no_open=sum(t['status'] == 'no_open' for t in tr), n_ld_delayed=sum(t.get('ld_delay', 0) > 0 for t in ok),
                      port_net=port, port_gross=portg, e50=b, excess_net=port - b, excess_gross=portg - b))
    return W, pd.DataFrame(T)


def summarize(W, T=None):
    w = pd.DataFrame(W)
    if w.empty:
        return {}
    ex = w['excess_net']
    o = dict(n_windows=int(len(w)), mean_excess_net=float(ex.mean()), median_excess_net=float(ex.median()), hit=float((ex > 0).mean()),
             t=tstat(ex), mean_excess_gross=float(w['excess_gross'].mean()), mean_port_net=float(w['port_net'].mean()),
             mean_e50=float(w['e50'].mean()), mean_n_bought=float(w['n_bought'].mean()),
             worst_window=float(ex.min()), best_window=float(ex.max()))
    if T is not None and len(T):
        o['n_trades'] = int(len(T)); o['trade_mean_net'] = float(T['net'].mean()); o['trade_hit_net'] = float((T['net'] > 0).mean())
        # 拿掉最賺 5 筆（逐筆淨報酬最高 5 筆）後重算逐窗等權
        drop = set(T['net'].nlargest(5).index)
        T2 = T.drop(index=list(drop))
        m = T2.groupby('window')['net'].mean()
        w2 = w.set_index('window')
        p2 = m.reindex(w2.index).fillna(0.0)
        o['drop_top5_mean_excess_net'] = float((p2 - w2['e50']).mean())
        o['drop_top5_codes'] = [f"{T.loc[i, 'window']}:{T.loc[i, 'code']}:{T.loc[i, 'net']:.3f}" for i in T['net'].nlargest(5).index]
    by = {}
    for yv, g in w.groupby('year'):
        by[int(yv)] = dict(n=int(len(g)), mean_excess_net=float(g['excess_net'].mean()), hit=float((g['excess_net'] > 0).mean()))
    o['by_year'] = by
    return o
