#!/usr/bin/env python3
"""S113 共用程式庫：投信「首次連續買超」個股短線（持有 5／10 個交易日）。
一律 python3 -I -B。只讀本機資料：raw/tsd_extra（daily、inst_twse、fulldelivery_twse）、raw/twt49u（除權息參考價）、
raw/twse_reduce（減資參考價）、raw/e50_tr_official（0050 官方含息）。除權息／減資修正直接 import o_ext_canslim_xs/cslib.py 的函式（不改原檔）。
面板快取放 scratchpad/s113（用完可刪）。規格見 PREREG.json。

時點：三大法人買賣超（T86）是交易所當天收盤後公布 → 訊號日 t 收盤後才知道，最早 t+1 開盤進場。
成本（嚴）：手續費 0.1425%×0.28（買賣各一次）、證交稅 0.3%（賣）、每邊滑價 0.3%＋半個跳動點。成本加倍＝以上全部 ×2。
成交限制：進場日開盤 ≥ 漲停價−半檔（開盤漲停）→ 買不到、放棄；出場日開盤 ≤ 跌停價＋半檔（開盤跌停）或沒成交 → 延到下一個可賣的開盤。"""
import sys
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
RAWX = AG.parent / 'raw' / 'tsd_extra'
TMP = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s113')
sys.path.insert(0, str(RAWX))
sys.path.insert(0, str(AG / 'o_ext_canslim_xs'))
import tsd_extra_load as XL                                # noqa: E402
import cslib                                               # noqa: E402

E50_TR = AG.parent / 'raw' / 'e50_tr_official' / 'etf_0050_tr.csv'
START, END = '2015-01-01', '2026-12-03'
FEE, TAX = 0.001425 * 0.28, 0.003
SLIP = 0.003
TRAIN = ('2016-01-01', '2021-12-31')                       # 依進場日歸屬
VALID = ('2022-01-01', '2026-10-31')
LOOKBACK = 60                                              # t-62～t-3 共 60 個交易日投信不得有買超日
STREAK = 3
MIN_V60 = 1e7
MIN_PX = 10.0
SLOTS = 10
GRID_X = (0.01, 0.03, 0.05)                                # 3 日投信買超金額 ÷ 3 日成交金額 門檻
GRID_H = (5, 10)                                           # 持有交易日數（進場開盤 → 第 H 個交易日後的開盤）
CELLS = tuple(f'X{int(x*100)}|H{h}' for x in GRID_X for h in GRID_H)


def parse_cell(c):
    a, b = c.split('|')
    return int(a[1:]) / 100.0, int(b[1:])


# ---------------------------------------------------------------- 面板
class Panel:
    pass


def build():
    TMP.mkdir(parents=True, exist_ok=True)
    f = TMP / 'panel.npz'
    if not f.exists():
        d = XL.load('daily', START, END, columns=['date', 'code', 'market', 'open', 'high', 'low', 'close', 'volume', 'amount', 'change'])
        d = d[(d['market'] == 'twse') & d['code'].str.fullmatch(r'[1-9]\d{3}')].drop_duplicates(['date', 'code'], keep='last')
        d['date'] = pd.to_datetime(d['date'])
        idx = pd.DatetimeIndex(sorted(d['date'].unique())); cols = np.array(sorted(d['code'].unique()))
        di = pd.Series(np.arange(len(idx)), idx); ci = pd.Series(np.arange(len(cols)), cols)
        r, c = di[d['date']].to_numpy(), ci[d['code']].to_numpy()
        A = {}
        for k, col in (('O', 'open'), ('H', 'high'), ('L', 'low'), ('C', 'close'), ('VOL', 'volume'), ('AMT', 'amount'), ('CHG', 'change')):
            a = np.full((len(idx), len(cols)), np.nan); a[r, c] = pd.to_numeric(d[col], errors='coerce').to_numpy(float); A[k] = a
        MK = np.zeros((len(idx), len(cols)), np.int8); MK[r, c] = 1
        del d
        i = XL.load('inst_twse', START, END, columns=['date', 'code', 'trust'])
        i['date'] = pd.to_datetime(i['date'])
        i = i[i['code'].isin(ci.index) & i['date'].isin(di.index)].drop_duplicates(['date', 'code'], keep='last')
        TR = np.zeros((len(idx), len(cols))); TRROW = np.zeros((len(idx), len(cols)), bool)
        TR[di[i['date']].to_numpy(), ci[i['code']].to_numpy()] = pd.to_numeric(i['trust'], errors='coerce').fillna(0).to_numpy(float)
        TRROW[di[i['date']].to_numpy(), ci[i['code']].to_numpy()] = True
        inst_days = np.array(sorted(i['date'].unique()), dtype='datetime64[ns]')
        del i
        fd = XL.load('fulldelivery_twse', START, END, columns=['date', 'code'])
        fd['date'] = pd.to_datetime(fd['date'])
        fd = fd[fd['code'].isin(ci.index) & fd['date'].isin(di.index)]
        FD = np.zeros((len(idx), len(cols)), bool); FD[di[fd['date']].to_numpy(), ci[fd['code']].to_numpy()] = True
        np.savez_compressed(f, IDX=idx.values.astype('datetime64[ns]'), COLS=cols.astype(str), MK=MK, TR=TR, TRROW=TRROW, FD=FD,
                            INST_DAYS=inst_days, **A)
    return f


def load():
    z = np.load(build(), allow_pickle=False)
    P = Panel()
    P.IDX = pd.DatetimeIndex(z['IDX']); P.COLS = np.array(z['COLS']); P.T, P.N = len(P.IDX), len(P.COLS)
    for k in ('O', 'H', 'L', 'C', 'VOL', 'AMT', 'CHG', 'MK', 'TR', 'TRROW', 'FD'):
        setattr(P, k, z[k])
    P.INST_DAYS = pd.DatetimeIndex(z['INST_DAYS'])
    P.CHG_raw = P.CHG.copy()
    P.CHG, P.exright_info = cslib.exright_fix_chg(P.IDX, P.COLS, P.C, P.CHG, P.MK, cslib.load_twt49u())
    P.CHG, P.reduce_info = cslib.reduce_fix_chg(P.IDX, P.COLS, P.C, P.CHG, P.MK, cslib.load_reduce())
    C = P.C
    P.has = np.isfinite(C) & (C > 0)
    ref = C - P.CHG; ref[~(ref > 0)] = np.nan
    R = C / ref - 1
    P.bad_ret = int(np.nansum(np.abs(R) > 0.5))
    R[np.abs(R) > 0.5] = np.nan
    CF = pd.DataFrame(np.where(P.has, C, np.nan)).ffill().to_numpy()
    prevC = np.vstack([np.full((1, P.N), np.nan), CF[:-1]])
    R = np.where(np.isfinite(R), R, np.where(P.has, C / prevC - 1, 0.0))
    R = np.where(np.isfinite(R), R, 0.0)
    P.R, P.CF = R, CF
    P.REF = np.where(np.isfinite(ref), ref, prevC)
    t = cslib.tick(P.REF * 1.10); P.LIMUP = np.floor(P.REF * 1.10 / t + 1e-9) * t
    t = cslib.tick(P.REF * 0.90); P.LIMDN = np.ceil(P.REF * 0.90 / t - 1e-9) * t
    P.G = np.cumprod(1 + R, axis=0)                        # 含息累積指數（收盤）
    P.hasO = P.has & np.isfinite(P.O) & (P.O > 0)
    with np.errstate(invalid='ignore', divide='ignore'):
        P.AO = np.where(P.hasO, P.O * P.G / C, np.nan)      # 還原開盤（與 G 同一基準）
    amt = np.where(P.MK == 1, np.nan_to_num(P.AMT), np.nan)
    P.V60 = pd.DataFrame(amt).rolling(60, min_periods=60).mean().to_numpy()
    P.not91 = np.array([not c.startswith('91') for c in P.COLS])
    e = pd.read_csv(E50_TR, parse_dates=['date']).set_index('date')['adj'].sort_index()
    P.E50 = e.reindex(P.IDX.union(e.index)).ffill().reindex(P.IDX).to_numpy()
    P.e50_last = str(e.index.max().date())
    P.di = {d: i for i, d in enumerate(P.IDX)}
    return P


# ---------------------------------------------------------------- 訊號
def signal_table(P):
    """回傳所有「首次連續買超」候選（不套 X 門檻；比率欄 ratio 供套門檻），每列一個訊號日 t、一檔股票。只用 t 日（含）以前資料。"""
    buy = P.TR > 0
    T, N = buy.shape
    cs = np.vstack([np.zeros((1, N)), np.cumsum(buy, axis=0)])   # cs[k] = buy[0:k] 的和
    out = []
    trust_amt = np.where(P.has, P.TR * P.C, 0.0)                   # 投信買超金額（股 × 當日收盤）
    amt = np.nan_to_num(P.AMT)
    for t in range(LOOKBACK + STREAK, T):
        streak = buy[t] & buy[t - 1] & buy[t - 2]
        prior = cs[t - 2] - cs[t - 2 - LOOKBACK]                    # 列 t-62 … t-3 的買超日數
        ok = streak & (prior == 0)
        ok &= (P.MK[t - 2 - LOOKBACK:t + 1] == 1).all(axis=0)      # 回看期間都在上市日 K 內
        ok &= np.isfinite(P.V60[t]) & (P.V60[t] >= MIN_V60) & P.has[t] & (P.C[t] >= MIN_PX) & P.not91 & ~P.FD[t]
        j = np.flatnonzero(ok)
        if not len(j):
            continue
        a3 = amt[t - 2:t + 1, j].sum(axis=0)
        b3 = trust_amt[t - 2:t + 1, j].sum(axis=0)
        with np.errstate(invalid='ignore', divide='ignore'):
            ratio = np.where(a3 > 0, b3 / a3, np.nan)
        for jj, r in zip(j, ratio):
            out.append((t, jj, r))
    S = pd.DataFrame(out, columns=['t', 'j', 'ratio'])
    S['sig_date'] = P.IDX[S['t'].to_numpy()]
    S['code'] = P.COLS[S['j'].to_numpy()]
    return S


# ---------------------------------------------------------------- 交易
def half_tick(p):
    return 0.5 * cslib.tick(p) / p


def trades(P, S, H, cmult=1.0):
    """S：訊號表（已套門檻）。每列 → 一筆交易（或標記買不到）。回傳 DataFrame。"""
    fee, tax, slip = FEE * cmult, TAX * cmult, SLIP * cmult
    rows = []
    for t, j, r in zip(S['t'].to_numpy(), S['j'].to_numpy(), S['ratio'].to_numpy()):
        e = t + 1
        if e >= P.T:
            continue
        rec = dict(t=int(t), j=int(j), code=P.COLS[j], sig_date=P.IDX[t], ent_date=P.IDX[e], ratio=float(r))
        if not P.hasO[e, j]:
            rec['status'] = 'no_open'; rows.append(rec); continue
        if P.O[e, j] >= P.LIMUP[e, j] - 0.5 * cslib.tick(P.LIMUP[e, j]):
            rec['status'] = 'limup_open'; rows.append(rec); continue
        x = e + H; why = 'time'
        while x < P.T and (not P.hasO[x, j] or P.O[x, j] <= P.LIMDN[x, j] + 0.5 * cslib.tick(P.LIMDN[x, j])):
            x += 1; why = 'deferred'
        if x >= P.T:
            # 資料結束或下市：以最後有成交收盤平倉（收盤價，滑價同樣扣）
            last = np.flatnonzero(P.has[e:, j])
            xl = e + int(last[-1]); rec.update(status='closed_lastclose', exit_date=P.IDX[xl], why='last_close')
            gx = P.G[xl, j]; px_raw = P.C[xl, j]; xi = xl
        else:
            rec.update(status='ok', exit_date=P.IDX[x], why=why)
            gx = P.AO[x, j]; px_raw = P.O[x, j]; xi = x
        ge = P.AO[e, j]
        gross = gx / ge - 1
        sb = slip + cmult * half_tick(P.O[e, j]); ss = slip + cmult * half_tick(px_raw)
        net = (1 + gross) * (1 - ss) * (1 - fee - tax) / ((1 + sb) * (1 + fee)) - 1
        b50 = P.E50[xi] / P.E50[e - 1] - 1 if np.isfinite(P.E50[xi]) and np.isfinite(P.E50[e - 1]) else np.nan  # 0050 參考（不判定）
        rec.update(gross=gross, net=net, cost=(1 + gross) - (1 + net), hold_days=int(xi - e), e=int(e), x=int(xi),
                   ent_open_raw=float(P.O[e, j]), e50_ref=b50)
        rows.append(rec)
    return pd.DataFrame(rows)


def per(df, a, b):
    return df[(df['ent_date'] >= pd.Timestamp(a)) & (df['ent_date'] <= pd.Timestamp(b))]


def stats(tr, col='net'):
    z = tr[tr['status'].isin(['ok', 'closed_lastclose'])].copy()
    n = len(z)
    if n < 3:
        return dict(n=n)
    m = z.groupby(z['ent_date'].dt.to_period('M'))[col].mean()
    tm = float(m.mean() / (m.std(ddof=1) / np.sqrt(len(m)))) if len(m) > 2 and m.std(ddof=1) > 0 else np.nan
    v = z[col].to_numpy()
    top5 = np.sort(v)[::-1][:5]
    rest = np.sort(v)[::-1][5:]
    return dict(n=n, n_months=int(len(m)), mean=float(v.mean()), median=float(np.median(v)), win=float((v > 0).mean()),
                t_month=tm, t_trade=float(v.mean() / (v.std(ddof=1) / np.sqrt(n))),
                mean_ex_top5=float(rest.mean()) if len(rest) else np.nan, top5=[float(x) for x in top5],
                gross_mean=float(z['gross'].mean()), cost_mean=float(z['cost'].mean()),
                cost_share_of_gross=float(z['cost'].mean() / z['gross'].mean()) if z['gross'].mean() > 0 else None,
                e50_ref_mean=float(np.nanmean(z['e50_ref'])), n_deferred_exit=int((z['why'] == 'deferred').sum()),
                n_closed_lastclose=int((z['status'] == 'closed_lastclose').sum()))


def blocked(tr):
    return dict(limup_open=int((tr['status'] == 'limup_open').sum()), no_open=int((tr['status'] == 'no_open').sum()))


# ---------------------------------------------------------------- 組合（10 槽、空位現金 0 報酬）
def portfolio(P, tr, a, b, cmult=1.0):
    """同日候選依 ratio 由高到低；每筆投入 = 前一日收盤 NAV ÷ 10（現金不足就用剩下的現金，< 1 萬放棄）。
    持有中按含息收盤逐日計值；出場開盤成交扣成本。期間：進場日在 [a, b] 的交易；NAV 從 a 起算到最後一筆出場。"""
    fee, tax, slip = FEE * cmult, TAX * cmult, SLIP * cmult
    z = per(tr[tr['status'].isin(['ok', 'closed_lastclose'])], a, b).sort_values(['e', 'ratio'], ascending=[True, False])
    t0 = int(np.searchsorted(P.IDX.values, np.datetime64(pd.Timestamp(a)), side='left'))
    t1 = int(max(z['x'].max(), np.searchsorted(P.IDX.values, np.datetime64(pd.Timestamp(b)), side='right') - 1)) if len(z) else t0
    byday = {k: g for k, g in z.groupby('e')}
    cash = 1e6; pos = []          # dict(j, units(還原價單位數), x, px_raw_exit)
    nav = []; n_taken = 0; n_noslot = 0
    for t in range(t0, t1 + 1):
        # 出場（開盤）
        keep = []
        for p in pos:
            if p['x'] == t:
                j = p['j']
                if p['closed_last']:
                    val = p['units'] * P.G[t, j]; px = P.C[t, j]
                else:
                    val = p['units'] * P.AO[t, j]; px = P.O[t, j]
                ss = slip + cmult * half_tick(px)
                cash += val * (1 - ss) * (1 - fee - tax)
            else:
                keep.append(p)
        pos = keep
        # 進場（開盤）
        if t in byday:
            prev_nav = nav[-1] if nav else 1e6
            for _, r in byday[t].iterrows():
                if len(pos) >= SLOTS:
                    n_noslot += 1; continue
                amt = min(prev_nav / SLOTS, cash)
                if amt < 1e4:
                    n_noslot += 1; continue
                j = int(r['j']); sb = slip + cmult * half_tick(P.O[t, j])
                units = amt / (1 + fee) / (1 + sb) / P.AO[t, j]
                cash -= amt
                pos.append(dict(j=j, units=units, x=int(r['x']), closed_last=r['status'] == 'closed_lastclose'))
                n_taken += 1
        nav.append(cash + sum(p['units'] * P.G[t, p['j']] for p in pos))
    nav = pd.Series(nav, index=P.IDX[t0:t1 + 1])
    return nav, dict(n_taken=n_taken, n_noslot=n_noslot)


def cagr(s):
    s = s.dropna()
    yrs = (s.index[-1] - s.index[0]).days / 365.25
    return float((s.iloc[-1] / s.iloc[0]) ** (1 / yrs) - 1)


def maxdd(s):
    return float((s / s.cummax() - 1).min())


def sharpe(s):
    r = s.pct_change().dropna()
    return float(r.mean() / r.std() * np.sqrt(252)) if r.std() > 0 else np.nan


def e50_series(P, idx):
    return pd.Series(P.E50, index=P.IDX).reindex(idx)


def port_summary(P, nav, info):
    b = e50_series(P, nav.index)
    return dict(start=str(nav.index[0].date()), end=str(nav.index[-1].date()), cagr=cagr(nav), maxdd=maxdd(nav), sharpe=sharpe(nav),
                e50_cagr=cagr(b), e50_maxdd=maxdd(b), e50_sharpe=sharpe(b), beats_0050=bool(cagr(nav) > cagr(b)), **info)
