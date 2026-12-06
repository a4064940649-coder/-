"""MON-08 監控 C2：不 import 任何研究程式，自己用 base_daily_v3／v2＋00632R／0050 日 K＋費半訊號重算 G2、G1、
並自己寫台指期近月放空版（S139 A）重算 2008～2015-01-13，做併接。期交所資料只在記憶體讀；輸出只有報酬統計與淨值比較。
python3 -I -B m_data.py（先建快取）；python3 -I -B m_recalc.py"""
import json, math
from pathlib import Path
import numpy as np, pandas as pd
from statistics import NormalDist
HERE = Path(__file__).resolve().parent
AG = HERE.parents[1]; ROOT = HERE.parents[2]; RAW = ROOT / 'raw'
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon08')
ND = NormalDist()
N_TRIALS = 4251
# ---------- 訊號 SOXMA_200
sox = pd.read_csv(RAW / 'ext_usmkt/tables/best/SOX.csv.gz', parse_dates=['date']).set_index('date').sort_index()['close'].dropna()
ma = sox.rolling(200).mean()
al = pd.read_csv(RAW / 'ext_usmkt/tables/tw_us_alignment.csv.gz', parse_dates=['tw_date', 'us_close_date']).set_index('tw_date')
def risk_on(t):
    us = al.loc[t, 'us_close_date']
    s = sox.loc[:us]; m = ma.loc[:us]
    return bool(s.iloc[-1] < m.iloc[-1]), s.index[-1]
# ---------- 價格
px = pd.read_csv(SCR / 'px.csv', parse_dates=['date'])
def adj(code, cut, mult):
    s = px[px.code == code].set_index('date').sort_index()[['open', 'close', 'amount']].copy()
    m = s.index < pd.Timestamp(cut)
    s.loc[m, 'open'] *= mult; s.loc[m, 'close'] *= mult
    return s
R = adj('00632R', '2024-12-11', 7.0)
E = adj('0050', '2025-06-18', 0.25)
traded = set(R.index) & set(E.index)

def load_base(name):
    b = pd.read_csv(AG / 'long_base_v3' / name, parse_dates=['date']).set_index('date')
    return b

COST_ETF_BUY, COST_ETF_SELL = 0.001399, 0.002399
SW = dict(sb=0.004399, ss=0.007399, eb=0.000899, es=0.001899)

def sweep_cost(pnl, sf, cm):
    if pnl >= 0:
        return pnl * (sf * SW['sb'] + (1 - sf) * SW['eb']) * cm
    return -pnl * (sf * SW['ss'] + (1 - sf) * SW['es']) * cm

def run_etf(b, k, start='2015-01-14', cm=1.0, log=None):
    d = b.loc[pd.Timestamp(start) - pd.Timedelta(days=10):]
    dates = list(d.index); i0 = dates.index(pd.Timestamp(start))
    X = 1e6; Y = 0.0; V = 0.0; pend = True  # 起點當天＝調整
    out = {dates[i0 - 1]: 1e6}; hed = {dates[i0 - 1]: 0.0}
    rlast = R.loc[:dates[i0 - 1], 'close'].iloc[-1]; elast = b.loc[dates[i0 - 1], 'e50C']
    costsum = 0.0
    for i in range(i0, len(dates)):
        t = dates[i]; tp = dates[i - 1]
        if b.loc[t, 'exec_day']:
            pend = True
        # 開盤
        Xo = X * b.loc[t, 'navO'] / b.loc[tp, 'navC']
        Yo = Y * b.loc[t, 'e50O'] / b.loc[tp, 'e50C']
        rtr = t in R.index
        Vo = V * (R.loc[t, 'open'] / rlast) if rtr else V
        X, Y, V = Xo, Yo, Vo
        if pend and t in traded:
            sf = b.loc[tp, 'stockfrac']; sf = 0.0 if pd.isna(sf) else sf
            ron, usd = risk_on(t)
            pnl = V + Y
            c = sweep_cost(pnl, sf, cm); X = X + pnl - c; costsum += c / (X + 0)
            Vt = min(k * sf * X, (1 - sf) * X) if ron else 0.0
            capped = ron and k * sf * X > (1 - sf) * X
            dV = Vt - V; dY = -Vt - Y
            c2 = (abs(dV) * (COST_ETF_BUY if dV > 0 else COST_ETF_SELL) + abs(dY) * (COST_ETF_SELL if dY < 0 else COST_ETF_BUY)) * cm
            V = Vt; Y = -Vt; X -= c2; costsum += c2 / (X + V + Y)
            if log is not None and (dV != 0 or Vt != 0 or pnl != 0):
                log.append(dict(date=str(t.date()), risk=ron, us=str(usd.date()), sf_prev=sf, V_over_T=Vt / (X + V + Y), capped=capped,
                                trade_00632R=dV, T=X + V + Y))
            pend = False
        # 收盤
        X = X * b.loc[t, 'navC'] / b.loc[t, 'navO']
        Y = Y * b.loc[t, 'e50C'] / b.loc[t, 'e50O']
        if rtr:
            V = V * R.loc[t, 'close'] / R.loc[t, 'open']; rlast = R.loc[t, 'close']
        out[t] = X + Y + V; hed[t] = V / (X + Y + V)
    return pd.Series(out), pd.Series(hed), costsum

# ---------- 台指期近月（只在記憶體）
tx = pd.read_csv(RAW / 'ext_taifex/tables/fut_daily_TX.csv.gz', usecols=['date', 'expiry', 'session', 'is_spread', 'open', 'close', 'volume', 'settle'])
tx = tx[(tx.session == 'regular') & (tx.is_spread == 0)].copy(); tx['date'] = pd.to_datetime(tx['date']); tx['expiry'] = tx['expiry'].astype(str)
ltd = tx[tx.volume > 0].groupby('expiry').date.max()
TXO = tx.set_index(['date', 'expiry'])['open'].to_dict(); TXC = tx.set_index(['date', 'expiry'])['close'].to_dict()
TXS = tx.set_index(['date', 'expiry'])['settle'].to_dict()
txdates = sorted(tx.date.unique())
def near_after(e_date, nxt):
    c = ltd[ltd > nxt]
    return c.sort_values().index[0] if False else min(c.index, key=lambda x: (ltd[x], x))
def pclose(t, c):
    v = TXC.get((t, c))
    if v is None or (isinstance(v, float) and math.isnan(v)):
        v = TXS.get((t, c))
    return v

def run_fut(b, start='2008-01-03', cm=1.0):
    dates = list(b.index); i0 = dates.index(pd.Timestamp(start))
    X = b.loc[dates[i0 - 1], 'navC']; C = 0.0; q = 0.0
    out = {dates[i0 - 1]: X}; frac = {dates[i0 - 1]: 0.0}
    held = near_after(dates[i0 - 1], dates[i0])
    for i in range(i0, len(dates)):
        t = dates[i]; tp = dates[i - 1]
        po = TXO.get((t, held)); pc_prev = pclose(tp, held)
        Xo = X * b.loc[t, 'navO'] / b.loc[tp, 'navC']
        if q != 0:
            C += -q * 200 * (po - pc_prev)
        X = Xo
        if b.loc[t, 'exec_day'] or i == i0:
            sf = b.loc[tp, 'stockfrac']; sf = 0.0 if pd.isna(sf) else sf
            ron, _ = risk_on(t)
            c = sweep_cost(C, sf, cm); X = X + C - c; C = 0.0
            qt = (1.0 * sf * X / (200 * po)) if ron else 0.0
            dq = abs(qt - q)
            C -= dq * (50 + 0.00002 * 200 * po) * cm
            q = qt
        pc = pclose(t, held)
        if q != 0:
            C += -q * 200 * (pc - po)
        X = X * b.loc[t, 'navC'] / b.loc[t, 'navO']
        # 換月：收盤後若持有契約最後交易日不晚於次一交易日 → 換
        if i + 1 < len(dates):
            nxt = dates[i + 1]
            if not ltd[held] > nxt:
                new = near_after(t, nxt)
                if q != 0:
                    pn = pclose(t, new)
                    C -= q * ((50 + 0.00002 * 200 * pc) + (50 + 0.00002 * 200 * pn)) * cm
                held = new
        out[t] = X + C; frac[t] = (q * 200 * pc) / (X + C) if q else 0.0
    return pd.Series(out), pd.Series(frac)

# ---------- 成績
def window(nav, a, b_):
    r = nav.pct_change().dropna()
    r = r[(r.index >= pd.Timestamp(a + '-01')) & (r.index <= pd.Timestamp(b_ + '-01') + pd.offsets.MonthEnd(0))]
    return r
def stats(nav, a, b_):
    r = window(nav, a, b_)
    n = len(r); g = (1 + r).prod()
    cagr = g ** (245 / n) - 1
    v = np.concatenate([[1.0], (1 + r).cumprod().values])
    dd = v / np.maximum.accumulate(v) - 1; mdd = dd.min()
    sr = r.mean() / r.std(ddof=1) * math.sqrt(245)
    # DSR（Bailey & López de Prado；年化 Sharpe 變異數 0.25）
    srd = r.mean() / r.std(ddof=1); sk = float(((r - r.mean()) ** 3).mean() / r.std(ddof=0) ** 3); ku = float(((r - r.mean()) ** 4).mean() / r.std(ddof=0) ** 4)
    gam = 0.5772156649; N = N_TRIALS
    sr0 = math.sqrt(0.25) * ((1 - gam) * ND.inv_cdf(1 - 1 / N) + gam * ND.inv_cdf(1 - 1 / (N * math.e))) / math.sqrt(245)
    dsr = ND.cdf((srd - sr0) * math.sqrt(n - 1) / math.sqrt(1 - sk * srd + (ku - 1) / 4 * srd ** 2))
    return dict(CAGR=round(cagr * 100, 3), MDD=round(mdd * 100, 3), calmar=round(cagr / abs(mdd), 3), sharpe=round(sr, 3), dsr=round(dsr, 4), n=n)
def bear(nav, a, b_):
    s = nav[(nav.index >= pd.Timestamp(a)) & (nav.index <= pd.Timestamp(b_))]
    return round((s / s.cummax() - 1).min() * 100, 2)
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-14', '2015-12-31'),
         '2018': ('2018-01-01', '2018-12-31'), '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-07～2025-04': ('2024-07-01', '2025-04-30')}

if __name__ == '__main__':
    navf = pd.read_csv(HERE.parent / 'nav_long_s138.csv.gz', parse_dates=['date']).set_index('date')
    res = {}
    SEG = {'Pa': ('2015-01', '2018-12'), 'Pb': ('2019-01', '2026-10'), '全段': ('2015-01', '2026-10')}
    logs = {}
    for ver, fn in [('v3_strict', 'base_daily_v3.csv.gz'), ('v3_x2', 'base_daily_v3_x2.csv.gz'), ('v2_strict', 'base_daily_v2.csv.gz'), ('v2_x2', 'base_daily_v2_x2.csv.gz')]:
        b = load_base(fn); cm = 2.0 if 'x2' in ver else 1.0
        orig = b.navC.loc['2015-01-13':] / b.navC.loc['2015-01-13'] * 1e6
        rr = {'orig': orig}
        for g, k in [('G2', 1.0), ('G1', 0.5)]:
            lg = [] if ver == 'v3_strict' else None
            nav, hed, cs = run_etf(b, k, cm=cm, log=lg)
            rr[g] = nav
            if lg is not None:
                logs[g] = dict(log=lg, costsum=cs, hed=hed)
            f = navf[f'{ver}_{g}'].dropna()
            dd = (nav.pct_change() - f.pct_change()).dropna().abs()
            fh = navf[f'{ver}_{g}_hedge'].dropna()
            res[f'{ver}|{g}|對研究淨值'] = dict(日報酬最大差=float(dd.max()), 最大差日=str(dd.idxmax().date()), 期末比=float(nav.iloc[-1] / f.iloc[-1] - 1),
                                           避險比例最大差=float((hed - fh).abs().max()))
        for nm, s in rr.items():
            res[f'{ver}|{nm}'] = {k: stats(s, *w) for k, w in SEG.items()}
            res[f'{ver}|{nm}']['bears5'] = {k: bear(s, *w) for k, w in BEARS.items() if k not in ('2008', '2011')}
        if ver in ('v3_strict', 'v3_x2', 'v2_strict'):
            A, frac = run_fut(b, cm=cm)
            fA = navf[f'{ver}_A_cont_full'].dropna()
            dA = (A.pct_change() - fA.pct_change()).dropna().abs()
            res[f'{ver}|A_cont|對研究淨值'] = dict(日報酬最大差=float(dA.max()), 最大差日=str(dA.idxmax().date()), 期末比=float(A.iloc[-1] / fA.iloc[-1] - 1))
            full = b.navC / b.navC.iloc[0] * 1e6
            A = A / A.iloc[0] * 1e6
            # 併接：2015-01-13 以前用 A，之後接 G2 日報酬
            g2r = rr['G2'].pct_change().dropna()
            sp = A.loc[:'2015-01-13'].copy()
            sp = pd.concat([sp, sp.iloc[-1] * (1 + g2r).cumprod()])
            fs = navf[f'{ver}_splice'].dropna()
            res[f'{ver}|splice|對研究淨值'] = dict(日報酬最大差=float((sp.pct_change() - fs.pct_change()).dropna().abs().max()))
            res[f'{ver}|併接日'] = dict(A_空單比例_20150113=float(frac.loc['2015-01-13']), A_空單比例_20150114=float(frac.loc['2015-01-14']),
                                     A_最後一次有空單日=str(frac[frac.abs() > 0].loc[:'2015-01-13'].index[-1].date()),
                                     併接日_20150114_報酬=float(sp.pct_change().loc['2015-01-14']), 原版_20150114_報酬=float(full.pct_change().loc['2015-01-14']),
                                     G2_20150114_報酬=float(rr['G2'].pct_change().loc['2015-01-14']))
            for nm, s in [('orig_full', full), ('A_cont_full', A), ('splice', sp)]:
                res[f'{ver}|{nm}|全期'] = stats(s, '2008-01', '2026-10')
                res[f'{ver}|{nm}|段'] = {k: stats(s, *w) for k, w in {'2008-01～2015-06': ('2008-01', '2015-06'), '2015-07～2018-12': ('2015-07', '2018-12'), '2019-01～2026-10': ('2019-01', '2026-10')}.items()}
                res[f'{ver}|{nm}|七段'] = {k: bear(s, *w) for k, w in BEARS.items()}
                if nm != 'splice':
                    res[f'{ver}|{nm}|逐年'] = {str(y): round((s[s.index.year == y].iloc[-1] / (s[s.index.year < y].iloc[-1] if y > 2008 else s.iloc[0]) - 1) * 100, 2) for y in range(2008, 2027)}
            if ver == 'v3_strict':
                res['v3_strict|七段_2015全年_A_splice'] = dict(A=bear(A, '2015-01-01', '2015-12-31'), splice=bear(sp, '2015-01-01', '2015-12-31'), orig=bear(full, '2015-01-01', '2015-12-31'))
    # G2 v3 調整紀錄
    lg = logs['G2']['log']
    res['v3_strict|G2|調整'] = dict(n_adjust_with_trade=sum(1 for x in lg if abs(x['trade_00632R']) > 1e-9), costsum_approx=logs['G2']['costsum'],
                                   n_capped=sum(1 for x in lg if x['capped']), log=lg)
    res['v3_strict|G1|調整_n'] = sum(1 for x in logs['G1']['log'] if abs(x['trade_00632R']) > 1e-9)
    hed = logs['G2']['hed']
    res['v3_strict|G2|風險高天數占比'] = float((hed > 0).mean())
    # G2 Pb 最大回撤時點與當時避險
    g2 = (navf['v3_strict_G2'].dropna())
    s = g2.loc['2018-12-28':]
    dd = s / s.cummax() - 1; tr = dd.idxmin(); pk = s.loc[:tr].idxmax()
    res['v3_strict|G2|Pb回撤'] = dict(peak=str(pk.date()), trough=str(tr.date()), mdd=float(dd.min()),
                                    hedge_max_in_dd=float(navf['v3_strict_G2_hedge'].loc[pk:tr].abs().max()),
                                    orig_same_window=float(navf['v3_strict_orig'].loc[tr] / navf['v3_strict_orig'].loc[pk] - 1),
                                    signal_on_exec_days_in_window=[(str(t.date()), risk_on(t)[0]) for t in navf.index[(navf.index >= pk - pd.Timedelta(days=40)) & (navf.index <= tr)] if load_base('base_daily_v3.csv.gz').loc[t, 'exec_day']])
    json.dump(res, open(HERE / 'm_recalc.json', 'w'), ensure_ascii=False, indent=1, default=str)
    print(json.dumps({k: v for k, v in res.items() if 'log' not in str(k) and k != 'v3_strict|G2|調整'}, ensure_ascii=False, default=str)[:12000])
