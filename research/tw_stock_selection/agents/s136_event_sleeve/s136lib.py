#!/usr/bin/env python3
"""S136 共用程式庫：事件驅動部位（庫藏股、董監持股淨增、被公開收購）＋取代 SURGE 帳戶部分 0050 的組合。
規則全部照 PREREG.txt。python3 -I -B。只讀資料，不改任何既有檔。"""
import glob, hashlib, math, sys
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
ROOT = AG.parent
REPO = ROOT.parent.parent
TSD = ROOT / 'raw' / 'tsd_extra'
EVD = ROOT / 'raw' / 'ext_events' / 'events'
IRB = ROOT / 'raw' / 'ext_ownership' / 'upstream_tsd' / 'data' / 'meta' / 'insider_holding'
NAV = REPO / 'xq_scripts/site/navs_official.csv.gz'
SURGE_COL = 'E0|W10_70'
CACHE = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s136_cache')
sys.path.insert(0, str(TSD))
from tsd_extra_load import load  # noqa: E402
sys.path.insert(0, str(AG / 's132_combo'))
import combo_engine as CE  # noqa: E402

FEE = 0.001425 * 0.28          # 正式 s10lib.FEE = 0.000399
TAX = 0.003
XSLIP = 0.003
E50_BUY = 0.0009
E50_SELL = 0.0019
NSLOT = 10
MIN_ADV = 2e7
ADV_N = 20
ADV_MINOBS = 15
SIM_START = '2015-07-01'
TRAIN = ('2015-07-01', '2021-12-31')
VALID = ('2022-01-01', '2026-10-22')
HS = (20, 60)
XS = (30, 15, 0)
EVENTS = ('TB', 'DS', 'TO')
N_TRIALS = 4165 + 14
ANN = 245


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


# ---------------------------------------------------------------- 面板
def load_panel(end):
    """上市＋上櫃普通股日 K（2015-01 起），還原參考價、20 日平均成交值、0050（navs_official）。end 含。"""
    d = load('daily', '2015-01-01', end, columns=['date', 'code', 'market', 'open', 'close', 'amount', 'change'])
    d = d[d.code.str.match(r'^[1-9]\d{3}$') & ~d.code.str.startswith('91') & d.market.isin(['twse', 'tpex'])].copy()
    d['date'] = pd.to_datetime(d['date'].astype(str))
    d = d.drop_duplicates(['date', 'code'], keep='last')
    d.loc[~(d.close > 0), ['open', 'close', 'change']] = np.nan
    d.loc[~(d.open > 0), 'open'] = np.nan
    mkt = d.drop_duplicates('code', keep='last').set_index('code').market
    dates = pd.DatetimeIndex(sorted(d.date.unique()))
    P = {}
    for k in ('open', 'close', 'amount', 'change'):
        P[k] = d.pivot(index='date', columns='code', values=k).reindex(dates)
    codes = P['close'].columns
    for k in P:
        P[k] = P[k].reindex(columns=codes)
    del d
    C = P['close']
    ex_tw = pd.concat([pd.read_csv(f, dtype={'code': str}) for f in sorted(glob.glob(str(ROOT / 'raw/twt49u/twse-exright/*/*.csv.gz')))])
    red_tw = pd.read_csv(ROOT / 'raw/twse_reduce/twse_reduce_events.csv', dtype={'code': str})
    ev = pd.concat([ex_tw[['date', 'code', 'ref_price']], load('otc_exright', columns=['date', 'code', 'ref_price']),
                    red_tw[['date', 'code', 'ref_price']], load('otc_reduce', columns=['date', 'code', 'ref_price']),
                    load('otc_parvalue', columns=['date', 'code', 'ref_price'])])
    ev['date'] = pd.to_datetime(ev['date'].astype(str)); ev['code'] = ev['code'].astype(str)
    ev['ref_price'] = pd.to_numeric(ev['ref_price'], errors='coerce')
    ev = ev[(ev.ref_price > 0) & ev.code.isin(codes) & ev.date.isin(dates)].drop_duplicates(['date', 'code'], keep='last')
    PREV = C.ffill().shift(1)
    EVR = ev.pivot(index='date', columns='code', values='ref_price').reindex(index=dates, columns=codes)
    REF = EVR.combine_first(PREV)
    alt = C - P['change']
    r0 = C / REF - 1; r1 = C / alt - 1
    use_alt = EVR.isna() & (r0.abs() > 0.106) & (r1.abs() <= 0.106) & (alt > 0)
    REF = REF.where(~use_alt, alt)
    amt = P['amount'].where(C.notna())
    adv = amt.fillna(0).rolling(ADV_N, min_periods=ADV_N).mean().shift(1)        # r−20～r−1
    nobs = C.notna().rolling(ADV_N, min_periods=ADV_N).sum().shift(1)
    liq = ((adv >= MIN_ADV) & (nobs >= ADV_MINOBS)).to_numpy()
    nav = pd.read_csv(NAV, parse_dates=['date']).set_index('date')
    e50 = nav['0050'].reindex(dates)
    r50 = e50.pct_change()
    return dict(dates=dates, codes=codes, mkt=mkt.reindex(codes), O=P['open'].to_numpy(), C=C.to_numpy(), REF=REF.to_numpy(),
                ADV=adv.to_numpy(), LIQ=liq, R50=r50.to_numpy(), E50=e50, n_alt_ref=int(use_alt.to_numpy().sum()),
                n_event_ref=int(EVR.notna().to_numpy().sum()), col=pd.Series(np.arange(len(codes)), index=codes),
                common=np.ones(len(codes), bool))


def row_of(D, dates_like, strict_after=False):
    """日期 → 列號：第一個 ≥ 日期（strict_after＝True 時 > 日期）的交易日；超出面板回傳 −1。"""
    x = pd.to_datetime(pd.Series(dates_like)).values
    r = np.searchsorted(D['dates'].values, x, side='right' if strict_after else 'left')
    r = np.where(r >= len(D['dates']), -1, r)
    return r


# ---------------------------------------------------------------- 事件
def events(D, name):
    """回傳 DataFrame：r（進場列）、j（欄號）、pri（越大越優先）、code、info。只收 avail ≥ SIM_START、面板內的普通股。"""
    if name == 'TB':
        e = pd.read_csv(EVD / 'ev_treasury_buyback.csv.gz', dtype=str)
        e = e[['stock_id', 'avail_date', 'board_date', 'purpose']].rename(columns={'stock_id': 'code'})
        e['r'] = row_of(D, e.avail_date)
        e['info'] = 'board ' + e.board_date + ' p' + e.purpose.fillna('')
        pri_kind = 'adv'
    elif name == 'TO':
        e = pd.read_csv(EVD / 'ev_takeover.csv.gz', dtype=str)
        e = e[(e.category == 'tender_offer_target') & (e.followup == '0')]
        e = e[['stock_id', 'avail_date', 'date', 'subject']].rename(columns={'stock_id': 'code'})
        e['r'] = row_of(D, e.avail_date)
        e['info'] = e.date + ' ' + e.subject.str.slice(0, 40)
        pri_kind = 'adv'
    elif name == 'DS':
        f = sorted(glob.glob(str(IRB / 'irb110_*.csv.gz')))
        x = pd.concat([pd.read_csv(p, dtype={'stock_id': str}) for p in f])
        x = x[x.data_ym >= '2014-06'].sort_values(['stock_id', 'data_ym']).drop_duplicates(['stock_id', 'data_ym'], keep='last')
        g = x.groupby('stock_id')
        x['ym_prev'] = g.data_ym.shift(1); x['ds_prev'] = g.ds_shares.shift(1); x['iss_prev'] = g.issued_shares.shift(1)
        p = pd.PeriodIndex(x.data_ym, freq='M'); pp = pd.PeriodIndex(x.ym_prev.fillna(x.data_ym), freq='M')
        consec = ((p - pp).map(lambda z: z.n) == 1) & x.ym_prev.notna()
        net = x.ds_increase - x.ds_decrease
        x['np'] = net / x.issued_shares
        ok = consec & (x.issued_shares > 0) & (x.np >= 0.001) & ((x.ds_shares - x.ds_prev) >= 0.001 * x.issued_shares) & \
            ((x.issued_shares / x.iss_prev - 1).abs() <= 0.02)
        e = x[ok][['stock_id', 'published', 'data_ym', 'np']].rename(columns={'stock_id': 'code'})
        e['r'] = row_of(D, e.published, strict_after=True)
        e['info'] = e.data_ym + ' np=' + e.np.round(5).astype(str)
        pri_kind = 'np'
    elif name == 'CL':
        e = pd.read_csv(EVD / 'ev_news_keyword.csv.gz', dtype=str)
        e = e[(e.category == 'clarification') & (e.repeat30 == '0')]
        e = e[['stock_id', 'avail_date']].rename(columns={'stock_id': 'code'})
        e['r'] = row_of(D, e.avail_date)
        e['info'] = ''
        pri_kind = 'adv'
    else:
        raise ValueError(name)
    e = e[e.code.isin(D['col'].index)].copy()
    e['j'] = D['col'].reindex(e.code).values
    r0 = int(np.searchsorted(D['dates'].values, np.datetime64(pd.Timestamp(SIM_START))))
    e = e[(e.r >= r0)].copy()
    e['r'] = e.r.astype(int); e['j'] = e.j.astype(int)
    adv = D['ADV']
    e['adv'] = adv[e.r.values, e.j.values]
    e['pri'] = e['np'].astype(float) if pri_kind == 'np' else np.nan_to_num(e['adv'].astype(float), nan=-1)
    e = e.sort_values(['r', 'pri', 'code'], ascending=[True, False, True]).drop_duplicates(['r', 'j'])
    return e.reset_index(drop=True)


# ---------------------------------------------------------------- 模擬
def simulate(D, ev, H, stale_exit5=False, rng=None, end=None):
    """事件部位日模擬（PREREG 第四節）。rng 不為 None 時為安慰劑：每個通過流動性門檻的真實事件換成當天合格股池隨機一檔。
    回傳 (日報酬 Series, 逐筆 DataFrame, 統計 dict)。"""
    dates = D['dates']; O, C, REF, LIQ, R50 = D['O'], D['C'], D['REF'], D['LIQ'], D['R50']
    T = len(dates) if end is None else int(np.searchsorted(dates.values, np.datetime64(pd.Timestamp(end)), side='right'))
    r0 = int(np.searchsorted(dates.values, np.datetime64(pd.Timestamp(SIM_START))))
    byr = {}
    for r, j in zip(ev.r.values, ev.j.values):
        if r < T:
            byr.setdefault(int(r), []).append(int(j))
    e50 = 1.0; cash = 0.0; pos = {}
    nav = np.full(T, np.nan); nav[r0 - 1] = 1.0
    nslot = np.zeros(T)
    trades = []
    st = dict(n_events=0, liq_fail=0, held_skip=0, full_skip=0, limit_up=0, no_open=0, sell_defer=0, stale60=0, stale5=0, bought=0)
    for r in range(r0, T):
        # 1. 開盤賣出
        for j in list(pos):
            p = pos[j]
            if stale_exit5 and p['stale'] >= 5:
                val = p['v'] * (1 - FEE - TAX - XSLIP)
                cash += val; st['stale5'] += 1
                trades.append(dict(code=D['codes'][j], ent=dates[p['er']], exit=dates[r], how='stale5', ret=val / p['alloc'] - 1)); del pos[j]; continue
            if p['stale'] >= 60:
                val = p['v'] * 0.5
                cash += val; st['stale60'] += 1
                trades.append(dict(code=D['codes'][j], ent=dates[p['er']], exit=dates[r], how='stale60', ret=val / p['alloc'] - 1)); del pos[j]; continue
            if r >= p['er'] + H:
                o = O[r, j]; ref = REF[r, j]
                if np.isfinite(o) and o > 0 and np.isfinite(ref) and ref > 0 and o > dn_price(ref) + 1e-9:
                    cs = FEE + TAX + XSLIP + 0.5 * float(tick(o)) / o
                    val = p['v'] * o / ref * (1 - cs)
                    cash += val
                    trades.append(dict(code=D['codes'][j], ent=dates[p['er']], exit=dates[r], how='open', ret=val / p['alloc'] - 1)); del pos[j]
                else:
                    st['sell_defer'] += 1
        # 2. 開盤買進
        cands = byr.get(r, [])
        if cands:
            alloc0 = nav[r - 1] / NSLOT
            chosen = set()
            if rng is not None:
                pool = np.flatnonzero(LIQ[r] & np.isfinite(C[r - 1]))
            for j in cands:
                st['n_events'] += 1
                if not LIQ[r, j]:
                    st['liq_fail'] += 1; continue
                if rng is not None:
                    ok = [k for k in pool if k not in pos and k not in chosen]
                    if not ok:
                        continue
                    j = int(ok[rng.integers(len(ok))])
                chosen.add(j)
                if j in pos:
                    st['held_skip'] += 1; continue
                if len(pos) >= NSLOT:
                    st['full_skip'] += 1; continue
                o = O[r, j]; ref = REF[r, j]
                if not (np.isfinite(o) and o > 0 and np.isfinite(ref) and ref > 0):
                    st['no_open'] += 1; continue
                if o >= up_price(ref) - 1e-9:
                    st['limit_up'] += 1; continue
                c1 = min(cash, alloc0)
                need = alloc0 - c1
                sell50 = need / (1 - E50_SELL)
                if sell50 > e50:
                    sell50 = e50; need = sell50 * (1 - E50_SELL)
                alloc = c1 + need
                if alloc <= 1e-9:
                    continue
                cash -= c1; e50 -= sell50
                cb = FEE + XSLIP + 0.5 * float(tick(o)) / o
                v = alloc / (1 + cb) * C[r, j] / o if np.isfinite(C[r, j]) else alloc / (1 + cb)
                pos[j] = dict(v=v, er=r, alloc=alloc, stale=0, new=True)
                st['bought'] += 1
        # 3. 收盤計價
        e50 *= (1 + (R50[r] if np.isfinite(R50[r]) else 0.0))
        for j, p in pos.items():
            if p.pop('new', False):
                continue
            if np.isfinite(C[r, j]) and np.isfinite(REF[r, j]) and REF[r, j] > 0:
                p['v'] *= C[r, j] / REF[r, j]; p['stale'] = 0
            else:
                p['stale'] += 1
        if cash > 0:
            e50 += cash * (1 - E50_BUY); cash = 0.0
        nav[r] = e50 + cash + sum(p['v'] for p in pos.values())
        nslot[r] = len(pos)
    s = pd.Series(nav[r0 - 1:T], index=dates[r0 - 1:T])
    ret = s.pct_change().iloc[1:]
    for j, p in pos.items():
        trades.append(dict(code=D['codes'][j], ent=dates[p['er']], exit=pd.NaT, how='open_at_end', ret=p['v'] / p['alloc'] - 1))
    st['avg_slots'] = float(nslot[r0:T].mean())
    st['nslot'] = pd.Series(nslot[r0:T], index=dates[r0:T])
    return ret, pd.DataFrame(trades), st


# ---------------------------------------------------------------- 描述（澄清）
def describe_events(D, ev, H, win):
    dates = D['dates']; O, C, REF = D['O'], D['C'], D['REF']
    G = np.where(np.isfinite(C) & np.isfinite(REF) & (REF > 0), C / REF, 1.0).cumprod(axis=0)
    E = D['E50'].to_numpy()
    a, b = [np.searchsorted(dates.values, np.datetime64(pd.Timestamp(x)), side=s) for x, s in ((win[0], 'left'), (win[1], 'right'))]
    rows = []
    for r, j in zip(ev.r.values, ev.j.values):
        if not (a <= r < b) or r + H - 1 >= len(dates) or not D['LIQ'][r, j]:
            continue
        o = O[r, j]
        if not (np.isfinite(o) and o > 0 and np.isfinite(C[r, j])):
            continue
        g = C[r, j] / o * G[r + H - 1, j] / G[r, j] - 1
        m = E[r + H - 1] / E[r - 1] - 1
        rows.append(dict(month=str(dates[r].to_period('M')), ret=g, ex=g - m))
    df = pd.DataFrame(rows)
    if df.empty:
        return dict(n=0)
    mm = df.groupby('month').ex.mean()
    t = float(mm.mean() / (mm.std(ddof=1) / math.sqrt(len(mm)))) if len(mm) > 2 else float('nan')
    return dict(n=int(len(df)), mean_ret=float(df.ret.mean()), mean_ex=float(df.ex.mean()), median_ex=float(df.ex.median()),
                n_months=int(len(mm)), t_month=t)


# ---------------------------------------------------------------- 組合與績效
def surge_returns():
    nav = pd.read_csv(NAV, parse_dates=['date']).set_index('date')
    return nav[SURGE_COL].pct_change().iloc[1:], nav['0050'].pct_change().iloc[1:]


def combo(rs, r50, rev, x):
    w = (30 - x) / 100.0
    R = pd.DataFrame({'SURGE': rs, '0050': r50, 'EV': rev}).dropna()
    return CE.allocate(R, 'fixed', weights={'SURGE': 1.0, '0050': -w, 'EV': w}, rebal='M',
                       cost_bps={'SURGE': 0.0, '0050': 10.0, 'EV': 30.0})['ret']


def perf(r):
    m = CE.metrics(r)
    if 'CAGR' in m:
        m['calmar'] = m['CAGR'] / abs(m['maxDD']) if m['maxDD'] < 0 else float('nan')
    return m


def mdd_window(r):
    eq = (1 + r).cumprod(); dd = eq / eq.cummax() - 1
    tr = dd.idxmin(); pk = eq.loc[:tr].idxmax()
    return pk, tr


def seg_ret(r, a, b):
    x = r.loc[a:b]
    if pd.Timestamp(a) in x.index:
        x = x.iloc[1:]            # 從峰值收盤之後起算
    return float((1 + x).prod() - 1)


def qualifies(c, b):
    s = (c['sharpe'] > b['sharpe']) and (c['maxDD'] >= b['maxDD'] - 1e-12)
    k = (c['calmar'] > b['calmar']) and (c['CAGR'] >= b['CAGR'] - 0.02)
    return bool(s or k), bool(s), bool(k)
