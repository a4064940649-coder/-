# -*- coding: utf-8 -*-
"""MON-43 自寫資料層（不 import 研究員的 pplib／run／talib_orig_copy）。只依 PREREG 第三、四節文字自寫。
提供 build()：回傳 dict（日曆、面板、名單、股池、0050、利率、SURGE、事件對應）。供 mon43_recompute.py 使用。
一律 python3 -I -B。只讀，不寫被檢查的檔。"""
import glob, math
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
RAW = RS / 'raw'
N9 = RS / 'agents/new09'
E50F = RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
E50OF = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont/e50_ohlc.csv')
RATEF = RAW / 'ext_macro/cbc/10359_五大銀行存放款利率歷史月資料/A13Rate.csv.gz'
SURGEF = RS / 'agents/long_base_v3/base_daily_v3.csv.gz'
END = pd.Timestamp('2026-10-22')
ANN = 245


def code_ok(s):
    s = s.astype(str)
    return s.str.match(r'^[1-9][0-9]{3}$') & ~s.str.startswith('91')


def tick(p):
    p = np.asarray(p, float)
    return np.select([p < 10, p < 50, p < 100, p < 500, p < 1000], [0.01, 0.05, 0.1, 0.5, 1.0], 5.0)


def lim(ref, pct):
    u = ref * (1 + pct); tu = tick(u); u = np.floor(u / tu + 1e-9) * tu
    d = ref * (1 - pct); td = tick(d); d = np.ceil(d / td - 1e-9) * td
    return u, d


def calendar():
    days = set()
    for f in sorted(glob.glob(str(RAW / 'tsd_extra/daily/20*/*.parquet'))):
        x = pd.read_parquet(f, columns=['date', 'market'])
        days.update(pd.to_datetime(x.date[x.market == 'twse'].astype(str).unique()))
    a = pd.read_csv(RAW / 'pre2015/asoul_twse_2007_2015H1.csv.gz', usecols=['date'])
    days.update(pd.to_datetime(a.date.astype(str).unique()))
    return pd.DatetimeIndex(sorted(d for d in days if pd.Timestamp('2007-01-02') <= d <= END))


def prices():
    fr = []; innov = set()
    for f in sorted(glob.glob(str(RAW / 'tsd_extra/daily/20*/*.parquet'))):
        d = pd.read_parquet(f, columns=['date', 'code', 'name', 'market', 'open', 'close', 'change', 'amount'])
        d = d[d.market.isin(['twse', 'tpex'])]
        innov.update(d.code[d.name.astype(str).str.endswith('創')].astype(str))
        fr.append(d.drop(columns=['name']).assign(pri=0))
    for f in sorted(glob.glob(str(RAW / 'ext_tpex_hist/tables/daily/20*/*.parquet'))):
        d = pd.read_parquet(f, columns=['date', 'code', 'market', 'open', 'close', 'change', 'amount'])
        fr.append(d[d.market == 'tpex'].assign(pri=1))
    a = pd.read_csv(RAW / 'pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, usecols=['date', 'code', 'open', 'close', 'change', 'amount'])
    fr.append(a.assign(market='twse', pri=2))
    P = pd.concat(fr, ignore_index=True)
    P['code'] = P.code.astype(str); P['date'] = pd.to_datetime(P.date.astype(str))
    P = P[code_ok(P.code) & ~P.code.isin(innov)]
    P = P[(P.pri == 0) | (P.date < pd.Timestamp('2015-01-01'))]
    P = P.sort_values(['code', 'date', 'pri']).drop_duplicates(['code', 'date'], keep='first')
    P['ref'] = P.close - P.change
    # data_panel 補列（自寫：melt＋反向合併）
    dp = RS / 'data_panel/panel'
    def melt(nm, col):
        w = pd.read_parquet(dp / f'{nm}.parquet')
        w = w.loc[(w.index >= '2007-01-01') & (w.index < '2015-01-01')]
        w = w[[c for c in w.columns if code_ok(pd.Series([c])).iloc[0] and c not in innov]]
        w.index.name = 'date'
        return w.reset_index().melt(id_vars='date', var_name='code', value_name=col)
    X = melt('close_raw', 'close').dropna(subset=['close'])
    for nm, col in (('open', 'open'), ('value', 'amount'), ('ret', 'ret')):
        X = X.merge(melt(nm, col), on=['date', 'code'], how='left')
    X['date'] = pd.to_datetime(X.date); X['code'] = X.code.astype(str)
    k = X.merge(P[['code', 'date']].assign(_h=1), on=['code', 'date'], how='left')
    X = X[k._h.isna().to_numpy()]
    good = np.isfinite(X.ret) & (X.ret > -0.99)
    X['ref'] = np.where(good, X.close / (1 + X.ret.where(good, 0)), np.nan)
    X = X.assign(market='twse', change=np.nan, pri=3).drop(columns=['ret'])
    P = pd.concat([P, X[P.columns]], ignore_index=True).sort_values(['code', 'date']).reset_index(drop=True)
    return P


def build(load_surge=True):
    IDX = calendar(); T = len(IDX); di = pd.Series(np.arange(T), index=IDX)
    P = prices()
    nsrc = P.pri.value_counts().sort_index().to_dict()
    P = P[P.date.isin(IDX)]
    COLS = np.array(sorted(P.code.unique())); N = len(COLS); ci = {c: j for j, c in enumerate(COLS)}
    ti = di.reindex(P.date).to_numpy(); tj = np.array([ci[c] for c in P.code])
    O = np.full((T, N), np.nan); C = np.full((T, N), np.nan); RF = np.full((T, N), np.nan); A = np.full((T, N), np.nan); ROW = np.zeros((T, N), bool)
    O[ti, tj] = P.open.astype(float); C[ti, tj] = P.close.astype(float); RF[ti, tj] = P.ref.astype(float); A[ti, tj] = P.amount.astype(float); ROW[ti, tj] = True
    SRC = np.full((T, N), -1, np.int8); SRC[ti, tj] = P.pri.to_numpy()
    O[~(O > 0)] = np.nan; C[~(C > 0)] = np.nan
    first = np.where(ROW.any(0), ROW.argmax(0), T); last = np.where(ROW.any(0), T - 1 - ROW[::-1].argmax(0), -1)
    tt = np.arange(T)[:, None]
    LISTED = (tt >= first[None, :]) & (tt <= last[None, :])
    HAS = np.isfinite(C)
    CFF = pd.DataFrame(C).ffill().to_numpy()
    PREV = np.vstack([np.full((1, N), np.nan), CFF[:-1]])
    REFo = np.where(np.isfinite(RF) & (RF > 0), RF, PREV)
    with np.errstate(all='ignore'):
        R = np.where(HAS, C / REFo - 1, 0.0)
        bad = (~np.isfinite(R) | (np.abs(R) > 0.5)) & HAS
        R = np.where(bad, C / PREV - 1, R)
    R = np.where(np.isfinite(R), R, 0.0)
    REFv = np.where(np.isfinite(REFo), REFo, PREV)
    cut = int(np.searchsorted(IDX.values, np.datetime64('2015-06-01')))
    LU = np.full((T, N), np.nan); LD = np.full((T, N), np.nan)
    LU[:cut], LD[:cut] = lim(REFv[:cut], 0.07); LU[cut:], LD[cut:] = lim(REFv[cut:], 0.10)
    # 名單
    X = np.zeros((T, N), bool)
    d = pd.read_csv(RAW / 'ext_ownership/upstream_tsd/data/meta/disposal.csv.gz', dtype={'stock_id': str})
    d = d[d.market.isin(['twse', 'tpex']) & d.stock_id.isin(ci)].dropna(subset=['announce_date', 'start_date', 'end_date'])
    iv = IDX.values
    for c, an, s, e in zip(d.stock_id, d.announce_date, d.start_date, d.end_date):
        j = ci[c]
        ia = np.searchsorted(iv, np.datetime64(an), 'left'); i0 = np.searchsorted(iv, np.datetime64(s), 'left'); i1 = np.searchsorted(iv, np.datetime64(e), 'right')
        X[min(ia, i0):i1, j] = True
    FD = np.zeros((T, N), bool)
    for pat, kind in ((RAW / 'tsd_extra/fulldelivery_twse/*/*.parquet', 'fd'), (RAW / 'tsd_extra/chtm_tpex/*/*.parquet', 'ch')):
        for f in sorted(glob.glob(str(pat))):
            z = pd.read_parquet(f)
            if kind == 'ch':
                z = z[(pd.to_numeric(z.changed, errors='coerce') > 0) | (pd.to_numeric(z.managed, errors='coerce') > 0)]
            z = z.assign(date=pd.to_datetime(z.date.astype(str)), code=z.code.astype(str))
            z = z[z.code.isin(ci) & z.date.isin(IDX)]
            FD[di.reindex(z.date).to_numpy(), [ci[c] for c in z.code]] = True
    FDX = FD.copy(); FDX[:-1] |= FD[1:]
    # 股池
    A0 = np.where(HAS, np.nan_to_num(A, nan=0.0), 0.0)
    TV60 = pd.DataFrame(A0).rolling(60, min_periods=60).mean().to_numpy()
    NROW = np.cumsum(ROW, 0)
    POOL = HAS & (NROW >= 60) & (np.nan_to_num(TV60, nan=0.0) >= 5e6) & ~X & ~FDX
    # 0050
    e = pd.read_csv(E50F, parse_dates=['date']).set_index('date')['adj'].sort_index()
    E50C = e.reindex(IDX.union(e.index)).ffill().reindex(IDX).to_numpy()
    eo = pd.read_csv(E50OF, parse_dates=['date']).set_index('date').reindex(IDX)
    ratio = (eo.open / eo.close).to_numpy()
    E50O = np.where(np.isfinite(ratio), E50C * ratio, np.r_[np.nan, E50C[:-1]])
    E50raw = eo.open.to_numpy()
    ra = pd.read_csv(RATEF); ra = ra[ra['銀行'] == '第一銀行'][['年月', '定存利率-一年期-機動']].dropna()
    rp = pd.Series(ra['定存利率-一年期-機動'].astype(float).to_numpy(),
                   index=pd.PeriodIndex([pd.Period(year=int(x) // 100 + 1911, month=int(x) % 100, freq='M') for x in ra['年月']])).sort_index()
    mp = pd.PeriodIndex(IDX, freq='M')
    RATE = (1 + rp.reindex(rp.index.union(mp.unique())).sort_index().ffill().reindex(mp).to_numpy() / 100) ** (1 / ANN) - 1
    D = dict(IDX=IDX, T=T, COLS=COLS, N=N, ci=ci, O=O, C=C, CFF=CFF, R=R, REF=REFv, A=A, ROW=ROW, SRC=SRC, HAS=HAS, LISTED=LISTED, LU=LU, LD=LD,
             X=X, FDX=FDX, TV60=TV60, POOL=POOL, E50C=E50C, E50O=E50O, E50raw=E50raw, RATE=RATE, n_bad=int(bad.sum()), nsrc=nsrc, PREV=PREV, RF=RF)
    if load_surge:
        D['SURGE'] = pd.read_csv(SURGEF, parse_dates=['date']).set_index('date')['navC']
    return D


def events(D):
    EV = pd.read_csv(N9 / 'events_pp.csv', dtype={'stock_id': str})
    rows = []
    for r in EV.itertuples():
        if r.stock_id not in D['ci']:
            continue
        te = int(np.searchsorted(D['IDX'].values, np.datetime64(pd.Timestamp(r.avail_date)), 'left'))
        if te < 1 or te >= D['T']:
            continue
        rows.append(dict(case_id=f'{r.stock_id}_{r.date}', j=D['ci'][r.stock_id], te=te, new12=bool(r.new12), first36=bool(r.first36),
                         news_market=r.news_market, date=r.date, avail=r.avail_date))
    return EV, pd.DataFrame(rows)
