#!/usr/bin/env python3
"""NEW-09 共用程式庫：私募（普通股）董事會決議公告後買進、持有固定天數（事件型，只做多上市櫃普通股，閒置放 0050）。一律 python3 -I -B。
引擎與成績單「直接 import」agents/new05/talib.py 的逐位複本 talib_orig_copy.py（sha256 05c3925e…，與 new05 原檔相同；new05/ 原檔未動）：
  simulate_ta（引擎）、build_panel、finish、load_e50、win、bears、yearly、trade_stats、cell_report、e50_nav、cash_nav、load_rate、load_surge、tick、limits。
NEW-09 自寫（本檔）：
  (1) 交易日曆：市場層級（2015 起 tsd 上市日 K 日期、之前 asoul 上市日期），不用 0050 日期（DATA_MAP MON-40 交易日曆陷阱）。
  (2) 價格長表 load_px_all：來源與優先序同 talib.load_px_long（tsd → tpex_hist → asoul → data_panel 補），但改成全市場 4 碼普通股、data_panel 補列向量化；
      排除 91 開頭（存託憑證）、0 開頭（ETF）、名稱以「創」結尾（創新板）。
  (3) 名單：處置（上市＋上櫃，2010-12 起）、上市全額交割（2015 起）、上櫃變更交易方法／管理股票（chtm_tpex，2015 起）。
  (4) 股池（訊號日 t＝進場日前一交易日）：t 有成交列、日 K ≥ 60 列、60 日均成交值（無成交記 0）≥ 500 萬、t 不在處置中且 t+1 不進處置、t 或 t+1 不在全額交割／變更交易／管理股票。
  (5) 事件：events_pp.csv（phase1_feas.py 產出；只用主旨與發布時間；avail_date＝可交易日），進場日＝avail_date 起第一個交易日開盤，不遞延。
  (6) 同池對照（描述）：每個合格事件，事件股 [進場前一日收盤 → 第 H 日收盤] 含息報酬減訊號日股池全部股票同期等權平均。
只讀既有檔；不寫檔。不連網、不呼叫 git。規則全文在 PREREG.txt。"""
import sys, math, glob
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import talib_orig_copy as TL  # noqa: E402  引擎逐位複本

AG = HERE.parent
RS = AG.parent
RAW = RS / 'raw'
END = TL.END
TRAIN, VALID, FULL = TL.TRAIN, TL.VALID, TL.FULL
ANN = TL.ANN
SLOTS = 10
TV_MIN = 5e6
NROW_MIN = 60
MIN_TRAIN_TRADES = 40
CAPITAL = 1e7
CELLS = {'ALL_H20': ('new12', 20), 'ALL_H60': ('new12', 60), 'ALL_H120': ('new12', 120),
         'FIRST_H20': ('first36', 20), 'FIRST_H60': ('first36', 60), 'FIRST_H120': ('first36', 120)}

simulate_ta = TL.simulate_ta
win, bears, yearly, trade_stats, cell_report = TL.win, TL.bears, TL.yearly, TL.trade_stats, TL.cell_report
e50_nav, cash_nav, load_e50, load_rate, load_surge = TL.e50_nav, TL.cash_nav, TL.load_e50, TL.load_rate, TL.load_surge
build_panel, finish = TL.build_panel, TL.finish


# ================================================================ 真實資料
def _codes_ok(s):
    s = s.astype(str)
    return s.str.fullmatch(r'[1-9]\d{3}') & ~s.str.startswith('91')


def load_calendar():
    d = set()
    for f in sorted(glob.glob(str(RAW / 'tsd_extra/daily/20*/*.parquet'))):
        x = pd.read_parquet(f, columns=['date', 'market'])
        d |= set(pd.to_datetime(x.loc[x.market == 'twse', 'date'].astype(str)))
    a = pd.read_csv(RAW / 'pre2015/asoul_twse_2007_2015H1.csv.gz', usecols=['date'])
    d |= set(pd.to_datetime(a.date.astype(str)))
    c = pd.DatetimeIndex(sorted(x for x in d if pd.Timestamp('2007-01-02') <= x <= END))
    return c


def load_px_all():
    P = []; innov = set()
    for f in sorted(glob.glob(str(RAW / 'tsd_extra/daily/20*/*.parquet'))):
        d = pd.read_parquet(f, columns=['date', 'code', 'name', 'market', 'open', 'close', 'change', 'amount'])
        d = d[d.market.isin(['twse', 'tpex'])]
        innov |= set(d.loc[d.name.astype(str).str.endswith('創'), 'code'].astype(str))
        P.append(d.drop(columns='name').assign(src='tsd'))
    for f in sorted(glob.glob(str(RAW / 'ext_tpex_hist/tables/daily/20*/*.parquet'))):
        d = pd.read_parquet(f, columns=['date', 'code', 'market', 'open', 'close', 'change', 'amount'])
        P.append(d[d.market == 'tpex'].assign(src='tpexh'))
    a = pd.read_csv(RAW / 'pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, usecols=['date', 'code', 'open', 'close', 'change', 'amount'])
    P.append(a.assign(market='twse', src='asoul'))
    P = pd.concat(P, ignore_index=True)
    P['code'] = P.code.astype(str)
    P = P[_codes_ok(P.code) & ~P.code.isin(innov)]
    P['date'] = pd.to_datetime(P.date.astype(str))
    P = P[~((P.src == 'asoul') & (P.date >= pd.Timestamp('2015-01-01')))]
    P = P[~((P.src == 'tpexh') & (P.date >= pd.Timestamp('2015-01-01')))]
    P = P.assign(pr=P.src.map({'tsd': 0, 'tpexh': 1, 'asoul': 2})).sort_values(['code', 'date', 'pr']).drop_duplicates(['code', 'date'], keep='first')
    P['ref'] = P.close - P.change
    # data_panel 補 asoul 缺的上市列（2015 前）；參考價＝收盤÷(1＋ret)（同 talib，改向量化）
    dp = RS / 'data_panel/panel'
    def lng(nm, col):
        x = pd.read_parquet(dp / f'{nm}.parquet')
        x = x[(x.index >= pd.Timestamp('2007-01-01')) & (x.index < pd.Timestamp('2015-01-01'))]
        x = x[[c for c in x.columns if _codes_ok(pd.Series([str(c)])).iloc[0]]]
        s = x.stack(); s.index.names = ['date', 'code']; return s.rename(col)
    cr = lng('close_raw', 'close').dropna()
    X = pd.concat([cr, lng('open', 'open').reindex(cr.index), lng('value', 'amount').reindex(cr.index), lng('ret', 'ret').reindex(cr.index)], axis=1).reset_index()
    X['code'] = X.code.astype(str); X['date'] = pd.to_datetime(X.date)
    X = X[~X.code.isin(innov)]
    have = pd.MultiIndex.from_frame(P[['code', 'date']])
    X = X[~pd.MultiIndex.from_frame(X[['code', 'date']]).isin(have)]
    X['ref'] = np.where(np.isfinite(X.ret) & (X.ret > -0.99), X.close / (1 + X.ret), np.nan)
    X = X.assign(market='twse', change=np.nan, src='dpanel', pr=3).drop(columns='ret')
    P = pd.concat([P, X[P.columns]], ignore_index=True).sort_values(['code', 'date'])
    P = P.rename(columns={'market': 'mkt'})
    return P[['date', 'code', 'mkt', 'open', 'close', 'ref', 'amount', 'src']].reset_index(drop=True)


def load_lists(IDX, ci):
    """X[t,j]：t 在處置中或 t+1 起處置（公告日起）；FDX[t,j]：t 或 t+1 在上市全額交割或上櫃變更交易／管理股票。"""
    T, N = len(IDX), len(ci); iv = IDX.values
    X = np.zeros((T, N), bool)
    d = pd.read_csv(RAW / 'ext_ownership/upstream_tsd/data/meta/disposal.csv.gz', dtype={'stock_id': str})
    d = d[d.market.isin(['twse', 'tpex']) & d.stock_id.isin(ci)]
    for c, a, s, e in zip(d.stock_id, d.announce_date, d.start_date, d.end_date):
        if pd.isna(s) or pd.isna(e) or pd.isna(a):
            continue
        j = ci[c]
        i0 = int(np.searchsorted(iv, np.datetime64(pd.Timestamp(s)), 'left')); i1 = int(np.searchsorted(iv, np.datetime64(pd.Timestamp(e)), 'right'))
        ia = int(np.searchsorted(iv, np.datetime64(pd.Timestamp(a)), 'left'))
        X[i0:i1, j] = True; X[ia:i0, j] = True
    FD = np.zeros((T, N), bool); di = {x: i for i, x in enumerate(IDX)}
    f = pd.concat([pd.read_parquet(p, columns=['date', 'code']) for p in sorted(glob.glob(str(RAW / 'tsd_extra/fulldelivery_twse/*/*.parquet')))])
    g = pd.concat([pd.read_parquet(p, columns=['date', 'code', 'changed', 'managed']) for p in sorted(glob.glob(str(RAW / 'tsd_extra/chtm_tpex/*/*.parquet')))])
    g = g[(g.changed.astype(float) > 0) | (g.managed.astype(float) > 0)][['date', 'code']]
    for z in (f, g):
        z = z.assign(date=pd.to_datetime(z.date.astype(str)), code=z.code.astype(str))
        z = z[z.code.isin(ci) & z.date.isin(di)]
        FD[z.date.map(di).to_numpy(), z.code.map(ci).to_numpy()] = True
    FDX = FD.copy(); FDX[:-1] |= FD[1:]
    return X, FDX


def load_events():
    return pd.read_csv(HERE / 'events_pp.csv', dtype={'stock_id': str})


# ================================================================ 股池、進場清單
def pool_mask(D):
    AMT0 = np.nan_to_num(D['AMT'], nan=0.0) * D['has']
    tv60 = pd.DataFrame(AMT0).rolling(60, min_periods=60).mean().to_numpy()
    nrow = np.cumsum(D['ROW'], 0)
    P = D['has'] & (nrow >= NROW_MIN) & (np.nan_to_num(tv60, nan=0.0) >= TV_MIN) & ~D['X'] & ~D['FDX']
    D['TV60'] = tv60
    return P


def event_index(D, EV):
    """事件 → (j, te)；te＝avail_date 起第一個交易日；無對應代號或超出日曆者略過。"""
    IDX = D['IDX']; ci = D['ci']; rows = []
    for k, r in EV.reset_index(drop=True).iterrows():
        if r.stock_id not in ci:
            continue
        te = int(np.searchsorted(IDX.values, np.datetime64(pd.Timestamp(r.avail_date)), 'left'))
        if te < 1 or te >= len(IDX):
            continue
        rows.append(dict(case_id=f'{r.stock_id}_{r.date}', j=ci[r.stock_id], te=te, new12=bool(r.new12), first36=bool(r.first36),
                         news_market=r.get('news_market', ''), date=r.date))
    return pd.DataFrame(rows)


def make_entries(K, D, cell):
    flag, H = CELLS[cell]
    P = D['POOL']; out = []
    for r in K.itertuples():
        if not getattr(r, flag):
            continue
        if not P[r.te - 1, r.j]:
            continue
        out.append(dict(j=int(r.j), case_id=r.case_id, t_a=int(r.te), t_b=int(r.te), t_x=-1, H=int(H)))
    return pd.DataFrame(out, columns=['j', 'case_id', 't_a', 't_b', 't_x', 'H'])


# ================================================================ 同池對照（描述）
def same_pool(D, E, H):
    """E：make_entries 的清單（已在股池）。事件股 [te−1 收盤 → te+H−1 收盤] 含息報酬 − 訊號日股池全部股票同期等權平均。"""
    R = D['R']; P = D['POOL']; T = R.shape[0]; out = []
    L = np.log1p(np.clip(R, -0.99, None)); CL = np.vstack([np.zeros((1, R.shape[1])), np.cumsum(L, 0)])
    for r in E.itertuples():
        ts = r.t_a - 1; t1 = min(r.t_a + H - 1, T - 1)
        if t1 <= ts:
            continue
        cum = np.expm1(CL[t1 + 1] - CL[ts + 1])
        pool = P[ts]
        ex = float(cum[r.j] - cum[pool].mean())
        out.append(dict(case_id=r.case_id, ent_date=D['IDX'][r.t_a], ev_ret=float(cum[r.j]), pool_ret=float(cum[pool].mean()), excess=ex, n_pool=int(pool.sum())))
    return pd.DataFrame(out)


def cluster_t(df, col='excess'):
    if not len(df):
        return dict(n=0)
    m = df.groupby(df.ent_date.dt.to_period('M'))[col].mean()
    t = float(m.mean() / (m.std(ddof=1) / math.sqrt(len(m)))) if len(m) > 1 and m.std(ddof=1) > 0 else float('nan')
    return dict(n=int(len(df)), mean=float(df[col].mean()), median=float(df[col].median()), win=float((df[col] > 0).mean()), months=int(len(m)), t_month=t)


# ================================================================ 合成資料（乾跑）
def make_synth(seed=9, N=60):
    """合成全市場面板＋合成私募事件：隨機價格、停牌、下市、除息、處置／全額交割名單。乾跑只檢查程式與不變式，不代表真實。"""
    rng = np.random.default_rng(seed)
    IDX = pd.bdate_range('2007-01-02', END); T = len(IDX)
    COLS = np.array([str(3001 + k) for k in range(N)])
    r = rng.normal(0.0002, 0.02, (T, N))
    C = np.maximum(np.round(20 * np.exp(np.cumsum(r, 0)) * rng.uniform(0.5, 3, N), 2), 1.0)
    CF0 = pd.DataFrame(C).ffill().to_numpy()
    O = np.round(np.vstack([CF0[:1], CF0[:-1]]) * (1 + rng.normal(0, 0.005, (T, N))), 2)
    halt = rng.random((T, N)) < 0.003
    MK = np.ones((T, N), np.int8); MK[4000:, 3] = 0; MK[:300, 5] = 0
    C[halt] = np.nan; O[halt] = np.nan; C[MK == 0] = np.nan; O[MK == 0] = np.nan
    lim = rng.random((T, N)) < 0.01
    CF = pd.DataFrame(C).ffill().to_numpy(); prevC = np.vstack([np.full((1, N), np.nan), CF[:-1]])
    O[lim & np.isfinite(O)] = np.round(prevC[lim & np.isfinite(O)] * 1.07, 2)
    REF0 = prevC.copy()
    exd = (rng.random((T, N)) < 0.002) & np.isfinite(C)
    REF0[exd] = prevC[exd] * 0.95
    AMT = rng.uniform(1e6, 1e8, (T, N)); AMT[:, 7] = 1e6; AMT[~np.isfinite(C)] = np.nan
    ROW = np.isfinite(C) | (halt & (MK == 1))
    D = finish(dict(IDX=IDX, COLS=COLS, O=O, C=C, REF0=REF0, AMT=AMT, MK=MK, ROW=ROW))
    X = np.zeros((T, N), bool); X[1000:1100, 10] = True
    FDX = np.zeros((T, N), bool); FDX[2000:2200, 11] = True
    D['X'], D['FDX'] = X, FDX
    e = 50 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, T)))
    D['E50C'] = e; D['E50O'] = np.r_[e[0], e[:-1]] * (1 + rng.normal(0, 0.003, T)); D['E50O_raw'] = D['E50O'] / 2
    D['RATE'] = np.full(T, (1.012) ** (1 / ANN) - 1)
    ev = []
    for y in range(2008, 2026):
        for j in rng.choice(np.arange(N), 12, replace=False):
            d = IDX[int(np.searchsorted(IDX.values, np.datetime64(pd.Timestamp(f'{y}-{rng.integers(1, 12):02d}-{rng.integers(1, 28):02d}'))))]
            ev.append(dict(stock_id=COLS[j], date=str(d.date()), avail_date=str((d + pd.Timedelta(days=int(rng.integers(0, 3)))).date()),
                           new12=bool(rng.random() < 0.7), first36=False, news_market=rng.choice(['sii', 'otc', 'pub'])))
    EV = pd.DataFrame(ev)
    EV.loc[EV.new12 & (rng.random(len(EV)) < 0.5), 'first36'] = True
    for j in (10, 11, 7):
        for t in (1050, 2100, 3000):
            EV.loc[len(EV)] = dict(stock_id=COLS[j], date=str(IDX[t - 1].date()), avail_date=str(IDX[t].date()), new12=True, first36=True, news_market='sii')
    D['POOL'] = pool_mask(D)
    return D, EV


def synth_surge(IDX, seed=11):
    rng = np.random.default_rng(seed)
    return pd.Series(1e7 * np.exp(np.cumsum(rng.normal(0.0004, 0.012, len(IDX)))), index=IDX)
