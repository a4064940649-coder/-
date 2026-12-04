#!/usr/bin/env python3
"""S122 共用程式庫：股利公告驚奇後的波段漂移（個股事件，持有 20～60 個交易日）。

事件定義（事前寫死，見 PREREG.json）：
* 官方每日「本益比／殖利率／股價淨值比」表（raw/tsd_extra 的 per_twse_early、per_twse、per_tpex）每天盤後公布。
  表上每股股利＝殖利率(%)×當日收盤÷100（殖利率只到小數 2 位，所以有四捨五入誤差）。
* T 日＝表上每股股利「換新」的那一天：相對前一日的變化超過容許誤差，且前一日與「前 5 日中位數」一致（＝第一天換）。
  驚奇 S＝T 日表上每股股利 ÷ 前 5 日中位數 − 1。舊股利必須 > 0（從 0 變成有配息的不算）。T 當天是除權息／減資日的不算。
* 交易：T+1 開盤買（開盤漲停＝買不到，不追）；持有 H 個交易日，第 T+1+H 個交易日開盤賣（開盤跌停或無成交順延；下市用最後收盤）。
* 成本：買 0.1425%、賣 0.1425%＋0.3%，滑價每邊 0.1%（另報 0.2%）。
價格：上市 2014 以前用 data_panel/panel（只到 2014-12-31 那段）、2015 起上市櫃都用官方日 K（raw/tsd_extra/daily）；
還原因子 2015 起用除權息（TWT49U 封存＋otc_exright）與減資／面額變更事件自算。
只讀本機資料；一律 python3 -I -B；不改任何既有檔。"""
import glob, hashlib, json, math, sys
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
ROOT = AG.parent
RAW = ROOT / 'raw'
TSD = RAW / 'tsd_extra'
PANEL = ROOT / 'data_panel' / 'panel'
E50 = RAW / 'e50_tr_official' / 'etf_0050_tr.csv'
E50_OLD = Path('/home/user/jonatw/finlab-txd/data/raw/etf_0050.csv')     # 只用 2015-01-05 以前那段
SURGE_TRADES = AG / 'official_nav' / 'out_v2' / 'trades_E0.csv'
SURGE_NAV = ROOT.parent.parent / 'xq_scripts' / 'site' / 'navs_official.csv.gz'   # 同 s119lib.NAV（只讀）
SURGE_COL = 'E0|W10_70'
sys.path.insert(0, str(TSD))
from tsd_extra_load import load   # noqa: E402

SEAM = pd.Timestamp('2015-01-05')
START = pd.Timestamp('2011-10-01')
COMM = 0.001425          # 手續費不打折（題目規定）
TAX = 0.003
SLIP = 0.001             # 每邊；另報 0.002
LIQ_MIN = 3e7            # 20 日均成交額
TRAIN = ('2013-01-01', '2019-12-31')     # 以 T 日（表換新日）歸期
VALID = ('2020-01-01', '2026-10-31')
CELLS = {
    'C1': dict(S=0.20, H=20), 'C2': dict(S=0.20, H=40), 'C3': dict(S=0.20, H=60),
    'C4': dict(S=0.50, H=20), 'C5': dict(S=0.50, H=40), 'C6': dict(S=0.50, H=60),
}
MAXPOS = 20


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def rnd(o, n=6):
    if isinstance(o, dict):
        return {str(k): rnd(v, n) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [rnd(v, n) for v in o]
    if isinstance(o, (float, np.floating)):
        return None if not np.isfinite(o) else round(float(o), n)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, (pd.Timestamp,)):
        return str(o.date())
    return o


def tick(p):
    p = np.asarray(p, float)
    return np.select([p < 10, p < 50, p < 100, p < 500, p < 1000], [0.01, 0.05, 0.1, 0.5, 1.0], 5.0)


def lim_rate(ts):
    return 0.07 if ts < pd.Timestamp('2015-06-01') else 0.10


def lim_up(ref, rate):
    t = float(tick(ref * (1 + rate)))
    return math.floor(round(ref * (1 + rate) / t, 6)) * t


def lim_dn(ref, rate):
    t = float(tick(ref * (1 - rate)))
    return math.ceil(round(ref * (1 - rate) / t, 6)) * t


def cluster_t(v, g):
    """叢集穩健 t（CR0＋G/(G−1)）。"""
    v = np.asarray(v, float); g = np.asarray(g)
    ok = np.isfinite(v); v = v[ok]; g = g[ok]
    n = len(v)
    if n < 3:
        return None
    m = v.mean(); e = v - m
    s = pd.Series(e).groupby(g).sum().to_numpy()
    G = len(s)
    if G < 3:
        return None
    var = (s ** 2).sum() / n ** 2 * G / (G - 1)
    return float(m / math.sqrt(var)) if var > 0 else None


# ---------------------------------------------------------------- 價格
def _exright_events():
    fs = sorted(glob.glob(str(RAW / 'twt49u' / 'twse-exright' / '*' / '*.csv.gz')))
    t = pd.concat([pd.read_csv(f, dtype={'code': str}) for f in fs], ignore_index=True)[['date', 'code', 'prev_close', 'ref_price']]
    o = load('otc_exright')[['date', 'code', 'prev_close', 'ref_price']]
    a = pd.read_csv(RAW / 'twse_reduce' / 'twse_reduce_events.csv', dtype={'code': str})[['date', 'code', 'prev_close', 'ref_price']]
    b = load('otc_reduce')[['date', 'code', 'prev_close', 'ref_price']]
    c = load('otc_parvalue')[['date', 'code', 'prev_close', 'ref_price']]
    parts = []
    for nm, d in (('exright_twse', t), ('exright_tpex', o), ('reduce_twse', a), ('reduce_tpex', b), ('parvalue_tpex', c)):
        d = d.copy(); d['kind'] = nm; parts.append(d)
    E = pd.concat(parts, ignore_index=True)
    E['date'] = pd.to_datetime(E['date'])
    E['code'] = E['code'].astype(str)
    E = E[(E['prev_close'] > 0) & (E['ref_price'] > 0)]
    return E.drop_duplicates(['date', 'code', 'kind', 'prev_close', 'ref_price'])


def load_market(end=None):
    """回傳 dict：idx、codes、O、C、V（成交額）、A（還原收盤，沿用前值）、F（當日除權息／減資因子，參考價÷前收）、MK（市場）。"""
    cols = ['date', 'code', 'market', 'open', 'close', 'amount']
    parts = []
    for f in sorted(glob.glob(str(TSD / 'daily' / '[0-9][0-9][0-9][0-9]' / '*.parquet'))):
        d = pd.read_parquet(f, columns=cols)
        d = d[d['market'].isin(['twse', 'tpex']) & d['code'].str.match(r'^[1-9]\d{3}$') & ~d['code'].str.startswith('91')]
        parts.append(d)
    K = pd.concat(parts, ignore_index=True); del parts
    K['date'] = pd.to_datetime(K['date'])
    K = K.drop_duplicates(['date', 'code'])
    for c in ('open', 'close'):
        K.loc[~(K[c] > 0), c] = np.nan
    O2 = K.pivot(index='date', columns='code', values='open')
    C2 = K.pivot(index='date', columns='code', values='close')
    V2 = K.pivot(index='date', columns='code', values='amount').astype(float)
    M2 = K.pivot(index='date', columns='code', values='market')
    del K
    pidx = pd.read_parquet(PANEL / 'close_raw.parquet', columns=['2330']).index
    pidx = pidx[(pidx >= START) & (pidx < SEAM)]
    pan = {k: pd.read_parquet(PANEL / f'{k}.parquet').loc[pidx] for k in ('open', 'close_raw', 'value', 'adj')}
    pc = [c for c in pan['adj'].columns if not str(c).startswith('91') and str(c)[0] in '123456789' and len(str(c)) == 4]
    codes = sorted(set(C2.columns) | set(pc))
    idx = pidx.append(C2.index)
    def stack(a, b):
        return pd.concat([a.reindex(columns=codes), b.reindex(columns=codes)])
    O = stack(pan['open'][pc], O2); C = stack(pan['close_raw'][pc], C2); V = stack(pan['value'][pc], V2)
    for X in (O, C):
        X[~(X > 0)] = np.nan
    MK = M2.reindex(columns=codes)
    # 因子 F
    E = _exright_events()
    E = E[E['code'].isin(codes) & (E['date'] >= SEAM) & E['date'].isin(idx)]
    g = E.groupby(['date', 'code']).apply(lambda d: float(np.prod(d['ref_price'].to_numpy() / d['prev_close'].to_numpy())), include_groups=False)
    ci = {c: i for i, c in enumerate(codes)}; di = {d: i for i, d in enumerate(idx)}
    Fv = np.ones((len(idx), len(codes)))
    for (d, c), v in g.items():
        Fv[di[d], ci[c]] = v
    # 2014 以前：由面板還原價反推
    Ap = pan['adj'][pc].reindex(columns=codes); Cp = pan['close_raw'][pc].reindex(columns=codes)
    Cp = Cp.where(Cp > 0)
    fp = (Cp / Cp.ffill().shift(1)) / (Ap / Ap.ffill().shift(1))
    fp = fp.where((fp > 0.3) & (fp <= 1 - 1e-6), 1.0).fillna(1.0)
    Fv[:len(pidx)] = fp.to_numpy()
    npre = len(pidx)
    F = pd.DataFrame(Fv, index=idx, columns=codes)
    # 還原收盤
    Cf = C.ffill()
    cum = np.cumprod(np.where(np.arange(len(idx))[:, None] >= npre, Fv, 1.0), axis=0)
    A = Cf / cum
    # 2014 以前接上面板還原價（比例對齊到 2014 年最後一個有價日）
    Apf = Ap.ffill(); Cpf = Cp.ffill()
    k = (Cpf.iloc[-1] / Apf.iloc[-1])
    A.iloc[:npre] = (Apf * k).to_numpy()
    out = dict(idx=idx, codes=codes, O=O, C=C, V=V, A=A, F=F, MK=MK, npre=npre)
    return out


def load_e50(idx):
    """0050 含息：2015-01-05 起官方自建檔；之前用舊來源（jonatw etf_0050.csv）的日報酬接上。"""
    a = pd.read_csv(E50, parse_dates=['date']).set_index('date')['adj']
    b = pd.read_csv(E50_OLD, parse_dates=['date']).set_index('date')['adj']
    b = b[b.index <= a.index[0]]
    b = b * (a.iloc[0] / b.iloc[-1])
    s = pd.concat([b.iloc[:-1], a])
    return s.reindex(idx.union(s.index)).ffill().reindex(idx)


# ---------------------------------------------------------------- 事件
def load_yield(idx, codes):
    parts = []
    for nm in ('per_twse_early', 'per_twse', 'per_tpex'):
        d = load(nm, columns=['date', 'code', 'yield_pct', 'dividend_year'])
        d['src'] = nm
        parts.append(d)
    P = pd.concat(parts, ignore_index=True)
    P['date'] = pd.to_datetime(P['date'])
    P = P[P['code'].isin(set(codes)) & (P['date'] >= idx[0])].drop_duplicates(['date', 'code'])
    P['y'] = P['yield_pct'].astype(float).round(2)
    Y = P.pivot(index='date', columns='code', values='y').reindex(index=idx, columns=codes)
    DY = P.pivot(index='date', columns='code', values='dividend_year').reindex(index=idx, columns=codes)
    return Y, DY


def build_events(M, Y, DY=None):
    """回傳事件表：T（表換新日）、code、old（前 5 日中位數）、new、S、是否同日股利年度換新。只用 T 日（含）以前的資料。"""
    C = M['C']; F = M['F']
    ok = (Y > 0) & (C > 0)
    dps = (Y * C / 100).where(ok)
    err = 0.005 / Y.where(Y > 0)
    prev = dps.shift(1)
    old = prev.rolling(5, min_periods=3).median()
    tol = np.maximum(0.03, 3 * (err + err.shift(1)))
    step = (dps / prev - 1).abs() > tol
    fresh = (prev / old - 1).abs() <= tol
    noex = (F == 1.0)
    ev = step & fresh & noex & (old > 0)
    S = dps / old - 1
    e = ev.stack(); e = e[e]
    rows = []
    di = {d: i for i, d in enumerate(M['idx'])}
    dv, ov, sv = dps.to_numpy(), old.to_numpy(), S.to_numpy()
    ci = {c: i for i, c in enumerate(M['codes'])}
    DYv = DY.to_numpy() if DY is not None else None
    for (d, c) in e.index:
        i, j = di[d], ci[c]
        r = dict(T=d, t=i, code=c, old=ov[i, j], new=dv[i, j], S=sv[i, j])
        if DYv is not None:
            a, b = DYv[i, j], DYv[i - 1, j]
            r['dy_new'] = a; r['dy_changed'] = bool(np.isfinite(a) and np.isfinite(b) and a != b)
        rows.append(r)
    return pd.DataFrame(rows).sort_values(['T', 'code']).reset_index(drop=True)


# ---------------------------------------------------------------- 交易
class Sim:
    def __init__(self, M, e50):
        self.M = M
        self.idx = M['idx']; self.n = len(self.idx)
        self.ci = {c: i for i, c in enumerate(M['codes'])}
        self.O = M['O'].to_numpy(); self.C = M['C'].to_numpy(); self.A = M['A'].to_numpy(); self.F = M['F'].to_numpy()
        self.V = M['V'].to_numpy()
        self.adv20 = M['V'].rolling(20, min_periods=15).mean().to_numpy()
        self.e50 = e50.to_numpy()
        self.rate = np.array([lim_rate(d) for d in self.idx])

    def ref(self, r, j):
        p = r - 1
        while p >= 0 and not np.isfinite(self.C[p, j]):
            p -= 1
        if p < 0:
            return np.nan
        f = np.prod(self.F[p + 1:r + 1, j])
        return self.C[p, j] * f

    def trade(self, code, t, H, slip=SLIP):
        """T 日列號 t；T+1 開盤買、T+1+H 開盤賣。"""
        j = self.ci[code]; O, C, A = self.O[:, j], self.C[:, j], self.A[:, j]
        adv = self.adv20[t, j]
        base = dict(code=code, t=t, adv20=float(adv) if np.isfinite(adv) else None)
        if not (np.isfinite(C[t]) and np.isfinite(adv) and adv >= LIQ_MIN):
            return dict(status='illiquid', **base)
        e = t + 1; x = e + H
        if x >= self.n:
            return dict(status='incomplete', **base)
        if not (np.isfinite(O[e]) and np.isfinite(C[e])):
            return dict(status='no_open', **base)
        ref = self.ref(e, j)
        if np.isfinite(ref) and O[e] >= lim_up(ref, self.rate[e]) - 1e-9:
            return dict(status='limit_up', **base)
        adjO = O[e] * A[e] / C[e]
        xr = x; how = 'open'; delay = 0
        while True:
            if xr >= self.n:
                how = 'data_end'; break
            if np.isfinite(O[xr]) and np.isfinite(C[xr]):
                rf = self.ref(xr, j)
                if not (np.isfinite(rf) and O[xr] <= lim_dn(rf, self.rate[xr]) + 1e-9):
                    break
                delay += 1
            if not np.isfinite(C[xr:]).any():
                how = 'delisted'; break
            xr += 1
        if how == 'open':
            adjX = O[xr] * A[xr] / C[xr]
        else:
            last = int(np.flatnonzero(np.isfinite(C[:min(xr, self.n)]))[-1])
            adjX = A[last]; xr = last
        gross = adjX / adjO
        def net(s):
            return gross * (1 - COMM - TAX - s) / (1 + COMM + s) - 1
        b = self.e50[xr - 1] / self.e50[t] - 1     # 0050 含息：T 收盤 → 出場日前一日收盤（同樣約 H 個交易日）
        return dict(status='ok', e=e, x=int(xr), how=how, ld_delay=delay, gross=gross - 1, net=net(slip), net_slip02=net(0.002),
                    e50=float(b), buy_px=float(O[e]), **base)


def run_cell(S, EV, cell, period, slip=SLIP):
    c = CELLS[cell]
    ev = EV[(EV['S'] >= c['S']) & (EV['T'] >= period[0]) & (EV['T'] <= period[1])]
    rows = []; st = {}
    for r in ev.itertuples():
        k = S.trade(r.code, int(r.t), c['H'], slip)
        st[k['status']] = st.get(k['status'], 0) + 1
        if k['status'] == 'ok':
            k.update(T=r.T, S=r.S, old=r.old, new=r.new, entry=S.idx[k['e']], exit=S.idx[k['x']])
            rows.append(k)
    T = pd.DataFrame(rows)
    if len(T):
        T['excess'] = T['net'] - T['e50']
        T['month'] = T['entry'].dt.strftime('%Y-%m'); T['year'] = T['entry'].dt.year
    return T, st


def summarize(T):
    if not len(T):
        return dict(n=0)
    o = dict(n=int(len(T)), mean_net=float(T['net'].mean()), median_net=float(T['net'].median()), hit_net=float((T['net'] > 0).mean()),
             t_month_net=cluster_t(T['net'], T['month']), t_year_net=cluster_t(T['net'], T['year']),
             mean_gross=float(T['gross'].mean()), mean_net_slip02=float(T['net_slip02'].mean()),
             mean_e50=float(T['e50'].mean()), mean_excess=float(T['excess'].mean()), median_excess=float(T['excess'].median()),
             t_month_excess=cluster_t(T['excess'], T['month']), t_year_excess=cluster_t(T['excess'], T['year']),
             n_months=int(T['month'].nunique()),
             drop_top5_mean_net=float(T['net'].drop(T['net'].nlargest(5).index).mean()),
             drop_top5_mean_excess=float(T['excess'].drop(T['net'].nlargest(5).index).mean()),
             top5=[f"{str(T.loc[i, 'entry'].date())}:{T.loc[i, 'code']}:{T.loc[i, 'net']:.3f}" for i in T['net'].nlargest(5).index],
             n_ld_delayed=int((T['ld_delay'] > 0).sum()), n_not_open_exit=int((T['how'] != 'open').sum()),
             median_adv20=float(T['adv20'].median()), p10_adv20=float(T['adv20'].quantile(0.1)))
    o['by_year'] = {int(y): dict(n=int(len(g)), mean_net=float(g['net'].mean()), mean_excess=float(g['excess'].mean())) for y, g in T.groupby('year')}
    o['by_entry_month_of_year'] = {int(m): dict(n=int(len(g)), mean_excess=float(g['excess'].mean())) for m, g in T.groupby(T['entry'].dt.month)}
    return o


# ---------------------------------------------------------------- 日曆時間組合
def portfolio(S, T, period, maxpos=MAXPOS, slip=SLIP, idle='cash'):
    """等權、最多 maxpos 檔：每筆新部位投入「當時淨值 ÷ maxpos」；同一天訊號多於空位時取驚奇最大的（同分取代號小的）；
    已持有同一檔不重複買。idle='cash' 閒置資金報酬 0；'e50' 閒置資金放 0050 含息
    （買股票時賣 0050：手續費＋ETF 證交稅 0.1%＋滑價；賣股票後買回 0050：手續費＋滑價）。
    逐日以還原收盤計價；買賣成本在成交當日入帳。回傳日報酬 Series、持股日清單。"""
    idx = S.idx
    a = int(np.searchsorted(idx.values, np.datetime64(pd.Timestamp(period[0])), side='left'))
    b = int(np.searchsorted(idx.values, np.datetime64(pd.Timestamp(period[1])), side='right')) - 1
    by_e = {}
    for r in T.sort_values(['e', 'S', 'code'], ascending=[True, False, True]).itertuples():
        by_e.setdefault(int(r.e), []).append(r)
    cash = 1.0; pos = {}   # code -> dict(sh=還原股數, x=出場列)
    nav_prev = 1.0; rets = []; hold = []; taken = 0; skipped = 0
    e50 = S.e50
    for d in range(a, b + 1):
        # 閒置資金放 0050：前一日收盤到今日收盤
        if idle == 'e50' and d > a and cash > 0 and np.isfinite(e50[d]) and np.isfinite(e50[d - 1]):
            cash *= e50[d] / e50[d - 1]
        # 出場（開盤）
        for code in [c for c, p in pos.items() if p['x'] == d]:
            p = pos.pop(code)
            pr = p['sh'] * p['adjX'] * (1 - COMM - TAX - slip)
            cash += pr * (1 - COMM - slip) if idle == 'e50' else pr
        # 進場（開盤）
        for r in by_e.get(d, []):
            if r.code in pos or len(pos) >= maxpos:
                skipped += 1; continue
            j = S.ci[r.code]
            equity = cash + sum(p['sh'] * p['last'] for p in pos.values())
            amt = min(equity / maxpos, cash / (1 + COMM + 0.001 + slip) if idle == 'e50' else cash)
            if amt <= 0:
                skipped += 1; continue
            adjO = S.O[d, j] * S.A[d, j] / S.C[d, j]
            sh = amt / (adjO * (1 + COMM + slip))
            xr = int(r.x)
            adjX = (S.O[xr, j] * S.A[xr, j] / S.C[xr, j]) if r.how == 'open' else S.A[xr, j]
            pos[r.code] = dict(sh=sh, x=xr, adjX=adjX, last=adjO)
            cash -= amt * (1 + COMM + 0.001 + slip) if idle == 'e50' else amt
            taken += 1
        for code, p in pos.items():
            v = S.A[d, S.ci[code]]
            if np.isfinite(v):
                p['last'] = v
            hold.append((idx[d], code))
        nav = cash + sum(p['sh'] * p['last'] for p in pos.values())
        rets.append(nav / nav_prev - 1); nav_prev = nav
    return pd.Series(rets, index=idx[a:b + 1]), hold, dict(taken=taken, skipped=skipped)


def perf(r):
    r = r.dropna()
    eq = (1 + r).cumprod()
    yrs = len(r) / 245.0
    cagr = eq.iloc[-1] ** (1 / yrs) - 1
    sd = r.std(ddof=1)
    return dict(cagr=float(cagr), vol=float(sd * math.sqrt(245)), sharpe=float(r.mean() / sd * math.sqrt(245)) if sd > 0 else None,
                mdd=float((eq / eq.cummax() - 1).min()), days=int(len(r)), in_market_days=int((r != 0).sum()))


def surge_returns():
    n = pd.read_csv(SURGE_NAV, index_col=0, parse_dates=True)[SURGE_COL].dropna()
    return n.pct_change().dropna()


def surge_holdings(idx):
    t = pd.read_csv(SURGE_TRADES, dtype={'code': str}, parse_dates=['ent_date', 'exit_date'])
    s = set()
    pos = {d: i for i, d in enumerate(idx)}
    for r in t.itertuples():
        a = pos.get(r.ent_date); b = pos.get(r.exit_date)
        if a is None or b is None:
            continue
        for i in range(a, b):       # 進場日收盤持有～出場日前一日收盤
            s.add((idx[i], r.code))
    return s, t
