#!/usr/bin/env python3
"""S116 共用程式庫：融券強制回補軋空（停券前做多高券資比股）。

事件：融資融券日報 note 欄出現 X 的連續 4 日區段（股東會／除權息停券）。資料顯示：
  區段第 1 日（D0）仍有 29% 事件有融券賣出、第 2 日（D1）融券賣出全為 0、融券餘額在 D1 收盤幾乎歸零
  → D1＝實際「最後回補日」，D0 的 X 是「次日起停止融券賣出」的註記（D0 盤後才看得到）。
時點（事前可得）：本機沒有交易所停券預告表、股東會日期或除權息預告表，無法證明「D0 在 D0−10 已公開」。
  因此正式策略不用實際 D0 決定進場，改用事前可得的近似：
  D0_hat＝該股「去年」同一事件的 X 區段首日 + 364 天（同星期幾），落在非交易日則取下一個交易日。
  （364 天是在 data_check 只看「預測日與實際日的誤差」選的，沒有看報酬。）
  進場：D0_hat 前 L 個交易日（E）開盤買；條件只用 E−1 盤後已公布的資料（融資融券餘額、20 日成交值）。
  出場：E 之後第一次觀察到 X 區段（首日 s*，其日報 s* 盤後公布）→ s*+1（＝最後回補日）收盤賣（收盤集合競價）。
        若到 D0_hat+10 個交易日都沒看到 X → D0_hat+10 收盤賣（時間停損）。
  出場時點只用 s* 盤後已公布的 X 註記，完全事前可得。
價格：raw/tsd_extra daily（上市＋上櫃、未還原）；除權息參考價用 TWT49U／otc_exright，減資用 twse_reduce／otc_reduce。
成本（嚴）：手續費 0.1425%×0.28（買賣各）、證交稅 0.3%（賣）、滑價每邊 0.3%＋半個跳動點。
可成交性：開盤 ≥ 漲停價＝買不到（不交易）；收盤賣出日收盤 ≤ 跌停價＝賣不掉（鎖跌停），順延到下一交易日開盤，
  開盤 ≤ 跌停價再順延；開盤賣出不受影響。
基準：0050 含息（raw/e50_tr_official），E−1 收盤 → 出場日收盤（0050 開盤價本機 2025 前沒有）。
"""
import glob, json, math, sys, hashlib
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
ROOT = AG.parent
TSD = ROOT / 'raw' / 'tsd_extra'
E50 = ROOT / 'raw' / 'e50_tr_official' / 'etf_0050_tr.csv'
SURGE_TRADES = AG / 'official_nav' / 'out_v2' / 'trades_E0.csv'
SURGE_NAV = AG / 'official_nav' / 'out_v2' / 'navs_official_v2.csv.gz'
sys.path.insert(0, str(TSD))
from tsd_extra_load import load  # noqa: E402

COMM = 0.001425 * 0.28
TAX = 0.003
SLIP = 0.003
PROXY_DAYS = 364
STALE = 40          # E−1 往前 40 個交易日內已出現過 X 區段 → 本季事件已過，不進場
TIME_STOP = 10      # D0_hat 後 10 個交易日仍無 X → 收盤出場
MIN_SB = 300        # 融券餘額 ≥ 300 張
MIN_ADV = 1e7       # 20 日均成交值 ≥ 1,000 萬
CAP = 0.20          # 組合：每檔權重上限 20%（= 1/max(5, 同時持有檔數)）
TRAIN = ('2016-01-01', '2021-12-31')
VALID = ('2022-01-01', '2026-10-31')
CELLS = {
    'C1': dict(L=7, thr=0.10), 'C2': dict(L=10, thr=0.10), 'C3': dict(L=13, thr=0.10),
    'C4': dict(L=7, thr=0.20), 'C5': dict(L=10, thr=0.20), 'C6': dict(L=13, thr=0.20),
}
NEIGHBORS = {'C1': ['C2', 'C4'], 'C2': ['C1', 'C3', 'C5'], 'C3': ['C2', 'C6'],
             'C4': ['C5', 'C1'], 'C5': ['C4', 'C6', 'C2'], 'C6': ['C5', 'C3']}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def tick(p):
    p = np.asarray(p, float)
    return np.select([p < 10, p < 50, p < 100, p < 500, p < 1000], [0.01, 0.05, 0.1, 0.5, 1.0], 5.0)


def up_price(ref):
    t = float(tick(ref * 1.1))
    return math.floor(round(ref * 1.1 / t, 6)) * t


def dn_price(ref):
    t = float(tick(ref * 0.9))
    return math.ceil(round(ref * 0.9 / t, 6)) * t


def load_all(start='2015-01-01', end='2026-12-31'):
    """回傳 dict：dates、codes、O、C、AMT、REF（漲跌停與報酬參考價）、SB、MB、X（bool）、xstart（各股 X 區段首日列號）、run4（4 日區段首日列號）。"""
    d = load('daily', start, end, columns=['date', 'code', 'market', 'open', 'close', 'amount'])
    d = d[d.code.str.match(r'^[1-9]\d{3}$') & d.market.isin(['twse', 'tpex'])].copy()
    d['date'] = pd.to_datetime(d['date'])
    d.loc[~(d.close > 0), ['open', 'close']] = np.nan
    d.loc[~(d.open > 0), 'open'] = np.nan
    mkt = d.drop_duplicates('code', keep='last').set_index('code').market
    dates = pd.DatetimeIndex(sorted(d.date.unique()))
    O = d.pivot_table(index='date', columns='code', values='open').reindex(dates)
    codes = O.columns
    C = d.pivot_table(index='date', columns='code', values='close').reindex(index=dates, columns=codes)
    AMT = d.pivot_table(index='date', columns='code', values='amount').reindex(index=dates, columns=codes)
    del d
    # 參考價：除權息／減資當日用官方參考價，否則用最近一次成交收盤
    ex_tw = pd.concat([pd.read_csv(f, dtype={'code': str}) for f in glob.glob(str(ROOT / 'raw/twt49u/twse-exright/*/*.csv.gz'))])
    ex_otc = load('otc_exright', '2015', '2026', columns=['date', 'code', 'ref_price'])
    red_tw = pd.read_csv(ROOT / 'raw/twse_reduce/twse_reduce_events.csv', dtype={'code': str})
    red_otc = load('otc_reduce', columns=['date', 'code', 'ref_price'])
    ev = pd.concat([ex_tw[['date', 'code', 'ref_price']], ex_otc, red_tw[['date', 'code', 'ref_price']], red_otc])
    ev['date'] = pd.to_datetime(ev['date']); ev['code'] = ev['code'].astype(str)
    ev['ref_price'] = pd.to_numeric(ev['ref_price'], errors='coerce')
    ev = ev[ev.ref_price > 0].drop_duplicates(['date', 'code'], keep='last')
    ev = ev[ev.code.isin(codes) & ev.date.isin(dates)]
    REF = C.ffill().shift(1)
    EVR = ev.pivot_table(index='date', columns='code', values='ref_price').reindex(index=dates, columns=codes)
    REF = EVR.combine_first(REF)
    # 融資融券
    cols = ['date', 'code', 'note', 's_balance', 'm_balance']
    mg = pd.concat([load('margin_twse', start, end, columns=cols), load('margin_tpex', start, end, columns=cols)])
    mg = mg[mg.code.str.match(r'^[1-9]\d{3}$')].copy()
    mg['date'] = pd.to_datetime(mg['date'])
    mg['x'] = mg.note.fillna('').str.contains('X').astype(float)
    mg = mg.drop_duplicates(['date', 'code'], keep='last')
    SB = mg.pivot(index='date', columns='code', values='s_balance').reindex(index=dates, columns=codes)
    MB = mg.pivot(index='date', columns='code', values='m_balance').reindex(index=dates, columns=codes)
    X = mg.pivot(index='date', columns='code', values='x').reindex(index=dates, columns=codes).fillna(0).astype(bool)
    del mg
    Xv = X.to_numpy()
    prev = np.vstack([np.zeros((1, Xv.shape[1]), bool), Xv[:-1]])
    st = Xv & ~prev
    xstart, run4 = {}, {}
    for j, c in enumerate(codes):
        s = np.flatnonzero(st[:, j])
        if not len(s):
            continue
        xstart[c] = s
        ends = []
        for i in s:
            k = i
            while k < len(dates) and Xv[k, j]:
                k += 1
            ends.append(k - i)
        run4[c] = s[np.array(ends) == 4]
    ADV = AMT.rolling(20, min_periods=10).mean()       # ADV.iloc[i]＝截至 i 收盤的 20 日均值（用 i＝E−1）
    e = pd.read_csv(E50, parse_dates=['date']).set_index('date')['adj']
    E5 = e.reindex(dates.union(e.index)).ffill().reindex(dates)
    E5[dates > e.index.max()] = np.nan
    return dict(dates=dates, codes=codes, mkt=mkt, O=O.to_numpy(), C=C.to_numpy(), AMT=AMT.to_numpy(), REF=REF.to_numpy(),
                SB=SB.to_numpy(), MB=MB.to_numpy(), X=Xv, xstart=xstart, run4=run4, ADV=ADV.to_numpy(), E5=E5.to_numpy(),
                col=pd.Series(np.arange(len(codes)), index=codes))


def predicted_events(D):
    """事前可得的預測事件：(code, D0_hat 列號, 來源事件列號)。來源＝去年的 4 日 X 區段。"""
    dates = D['dates']; out = []
    for c, s in D['run4'].items():
        for i in s:
            t = dates[i] + pd.Timedelta(days=PROXY_DAYS)
            if t > dates[-1]:
                continue
            h = int(dates.searchsorted(t))
            out.append((c, h, int(i)))
    return pd.DataFrame(out, columns=['code', 'hat', 'src'])


def day_ret(D, j, i):
    """i 日收盤相對參考價的報酬；|r|>10.5%（超過漲跌幅，公司行動或資料問題）設 0 並回報。"""
    c, r = D['C'][i, j], D['REF'][i, j]
    if not (np.isfinite(c) and np.isfinite(r) and r > 0):
        return 0.0, False
    x = c / r - 1
    if abs(x) > 0.105:
        return 0.0, True
    return x, False


def simulate(D, code, E, hat, mode='proxy', D0=None):
    """E 列開盤買。mode='proxy'：E 之後第一個 X 區段首日 s*（≤ hat+TIME_STOP）→ s*+1 收盤賣；否則 hat+TIME_STOP 收盤賣。
    mode='oracle'：已知實際 D0（參考用，不是事前可得）→ D0+1 收盤賣。回傳 dict（含逐日淨報酬路徑供組合用）。"""
    j = int(D['col'][code]); O, C, REF = D['O'][:, j], D['C'][:, j], D['REF'][:, j]
    n = len(D['dates'])
    if not (np.isfinite(O[E]) and np.isfinite(C[E]) and np.isfinite(REF[E])):
        return dict(status='no_open')
    if O[E] >= up_price(REF[E]) - 1e-9:
        return dict(status='limit_up_open')
    if mode == 'proxy':
        xs = D['xstart'].get(code, np.array([], int))
        cand = xs[(xs >= E) & (xs <= hat + TIME_STOP)]
        if len(cand):
            sstar = int(cand[0]); X = sstar + 1; how = 'cover_day_close'
        else:
            sstar = None; X = hat + TIME_STOP; how = 'time_stop_close'
    else:
        sstar = D0; X = D0 + 1; how = 'cover_day_close'
    if X >= n:
        return dict(status='beyond_data')
    # 收盤賣出日若收盤鎖跌停（或無成交）→ 順延到下一交易日開盤
    path = []   # (列號, 當日毛報酬)
    buyf = 1 + COMM + SLIP + 0.5 * float(tick(O[E])) / O[E]
    path.append((E, C[E] / O[E] - 1))
    anom = 0
    for i in range(E + 1, X + 1):
        r, a = day_ret(D, j, i); anom += a; path.append((i, r))
    px = C[X]; delayed = 0
    if not np.isfinite(px) or (np.isfinite(REF[X]) and px <= dn_price(REF[X]) + 1e-9):
        k = X + 1
        while k < n:
            delayed += 1
            if np.isfinite(O[k]) and np.isfinite(REF[k]) and O[k] > dn_price(REF[k]) + 1e-9:
                prev_close = C[k - 1] if np.isfinite(C[k - 1]) else REF[k]
                path.append((k, O[k] / REF[k] - 1 if REF[k] > 0 else 0.0))
                px = O[k]; X = k; how += '_ld_delay_open'
                break
            r, a = day_ret(D, j, k); anom += a; path.append((k, r)); k += 1
        else:
            return dict(status='beyond_data')
    sellf = 1 - COMM - TAX - SLIP - 0.5 * float(tick(px)) / px
    g = np.prod([1 + r for _, r in path])
    net = g * sellf / buyf - 1
    e5 = D['E5']
    b = e5[X] / e5[E - 1] - 1 if np.isfinite(e5[X]) and np.isfinite(e5[E - 1]) else np.nan
    # 組合用逐日淨報酬：第一天扣買進成本、最後一天扣賣出成本
    pr = [r for _, r in path]
    pr[0] = (1 + pr[0]) / buyf - 1
    pr[-1] = (1 + pr[-1]) * sellf - 1
    return dict(status='ok', code=code, E=int(E), X=int(X), hat=int(hat), sstar=sstar, how=how, ld_delay=delayed, anomaly_days=anom,
                gross=g - 1, net=net, e50=b, exn=net - b if np.isfinite(b) else np.nan, path=[(int(i), float(r)) for (i, _), r in zip(path, pr)])


def gen_trades(D, P, L, thr, period, mode='proxy', R4=None):
    """產生某格的交易。P＝predicted_events；mode='oracle' 時用實際 4 日區段（R4：DataFrame code, i）。"""
    dates = D['dates']; lo, hi = pd.Timestamp(period[0]), pd.Timestamp(period[1])
    SB, MB, ADV = D['SB'], D['MB'], D['ADV']
    rows = []
    src = P if mode == 'proxy' else R4.rename(columns={'i': 'hat'})
    src = src.sort_values(['hat', 'code'])
    held_until = {}
    skip = dict(stale=0, filt=0, held=0, no_open=0, limit_up_open=0, beyond_data=0, no_e50=0)
    for c, h in zip(src.code, src.hat):
        E = h - L
        if E < 25 or E >= len(dates) or not (lo <= dates[E] <= hi):
            continue
        j = int(D['col'][c])
        if mode == 'proxy':
            xs = D['xstart'].get(c, np.array([], int))
            if ((xs >= E - STALE) & (xs <= E - 1)).any():
                skip['stale'] += 1; continue
        sb, mb, adv = SB[E - 1, j], MB[E - 1, j], ADV[E - 1, j]
        if not (np.isfinite(sb) and np.isfinite(mb) and mb > 0 and sb >= MIN_SB and sb / mb >= thr and adv >= MIN_ADV):
            skip['filt'] += 1; continue
        if held_until.get(c, -1) >= E:
            skip['held'] += 1; continue
        t = simulate(D, c, E, h, mode=mode, D0=h if mode == 'oracle' else None)
        if t['status'] != 'ok':
            skip[t['status']] += 1; continue
        if not np.isfinite(t['e50']):
            skip['no_e50'] += 1; continue
        held_until[c] = t['X']
        t.update(entry=str(dates[E].date()), exit=str(dates[t['X']].date()), ratio=float(sb / mb), sb=float(sb), adv20=float(adv),
                 entry_amt=float(D['AMT'][E, j]) if np.isfinite(D['AMT'][E, j]) else None,
                 hit=(t['sstar'] is not None), d0_err=(int(t['sstar']) - int(h)) if t['sstar'] is not None else None,
                 hold=int(t['X'] - E + 1))
        rows.append(t)
    T = pd.DataFrame(rows)
    return T, skip


def tstat(x):
    x = pd.Series(x, dtype=float).dropna()
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))) if len(x) > 2 and x.std() > 0 else None


def summarize(T):
    if T is None or len(T) == 0:
        return dict(n=0)
    T = T.copy(); T['ym'] = pd.to_datetime(T.entry).dt.to_period('M'); T['yr'] = pd.to_datetime(T.entry).dt.year
    mm = T.groupby('ym').exn.mean(); yy = T.groupby('yr').exn.mean()
    top5 = T.exn.nlargest(5).index
    o = dict(n=int(len(T)), months=int(len(mm)), mean_net=float(T.net.mean()), mean_gross=float(T.gross.mean()),
             mean_e50=float(T.e50.mean()), mean_excess_net=float(T.exn.mean()), median_excess_net=float(T.exn.median()),
             hit_excess=float((T.exn > 0).mean()), hit_net=float((T.net > 0).mean()),
             t_month=tstat(mm), t_year=tstat(yy), n_years=int(len(yy)),
             drop_top5_mean_excess_net=float(T.drop(index=top5).exn.mean()),
             top5=[f"{T.loc[i, 'entry']}:{T.loc[i, 'code']}:{T.loc[i, 'exn']:.3f}" for i in top5],
             hit_rate_x_observed=float(T.hit.mean()), mean_hold_days=float(T.hold.mean()),
             median_d0_err=float(pd.Series(T.d0_err, dtype=float).median()) if T.hit.any() else None,
             n_ld_delay=int((T.ld_delay > 0).sum()), n_anomaly_trades=int((T.anomaly_days > 0).sum()),
             by_year={int(k): dict(n=int(len(g)), mean_excess_net=float(g.exn.mean()), mean_net=float(g.net.mean()))
                      for k, g in T.groupby('yr')})
    return o


def portfolio(D, T, period_dates, filler):
    """逐日組合：每檔權重 min(CAP, 1/同時持有檔數)，其餘放 filler（'cash'＝0、'0050'＝0050 含息）。"""
    dates = D['dates']; e5 = pd.Series(D['E5'], index=dates).pct_change()
    idx = dates[(dates >= period_dates[0]) & (dates <= period_dates[1])]
    by_day = {}
    for p in T.path:
        for i, r in p:
            by_day.setdefault(i, []).append(r)
    out = []
    for t in idx:
        i = dates.get_loc(t); rs = by_day.get(i, [])
        n = len(rs); w = min(CAP, 1.0 / n) if n else 0.0
        f = e5.iloc[i] if filler == '0050' else 0.0
        f = 0.0 if not np.isfinite(f) else f
        out.append(w * sum(rs) + (1 - w * n) * f)
    return pd.Series(out, index=idx)


def perf(r):
    r = r.dropna()
    if len(r) < 20:
        return {}
    nav = (1 + r).cumprod(); yrs = len(r) / 245.0
    cagr = nav.iloc[-1] ** (1 / yrs) - 1
    vol = r.std() * math.sqrt(245)
    sh = r.mean() * 245 / vol if vol > 0 else None
    dd = (nav / nav.cummax() - 1).min()
    return dict(days=int(len(r)), cagr=float(cagr), vol=float(vol), sharpe=sh, mdd=float(dd), total=float(nav.iloc[-1] - 1))
