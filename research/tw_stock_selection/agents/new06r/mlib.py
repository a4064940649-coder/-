#!/usr/bin/env python3
"""NEW-06 MAC-01「央行貨幣資金面擇時」共用程式庫：0050（含息）與一個月期定存之間月頻切換。一律 python3 -I -B。
訊號只用全市場／總經層級資料：央行貨幣總計數 M1B、M2 年增率（日平均，EF17M01）、央行重貼現率生效日（EG28D01）。
不用 TAIFEX、不用個股資料、不用 SURGE 任何規則（SURGE 淨值只拿來算相關，描述）。
成績單函式 _bounds／win／bears／yearly 的口徑抄自 agents/new01/cblib.py（245 日年化、Sharpe×√245、0 利率、DSR 用 longlib.dsr）。
只讀既有檔；不寫任何檔（寫檔由 run.py／phase1_feas.py／dryrun_checks.py 決定）。不連網、不呼叫 git。規則寫在 PREREG.txt。"""
import sys, math
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
RS = Path('/home/user/-/research/tw_stock_selection')
RAW = RS / 'raw'
CBC = RAW / 'ext_macro' / 'cbc'
MONEY_FILE = CBC / '6024_貨幣總計數' / 'EF15M01.csv.gz'          # 日平均（NEW-06R：MON-50 確認 EF15＝日平均、EF17＝月底數）
MONEY_VINTAGE = RAW / 'ext_macro_vintage' / 'cbc_m1b_m2_vintage.csv'   # NEW-06R：央行新聞稿日平均初值表（一致性檢查）
MONEY_FILE_EOP = CBC / '6024_貨幣總計數' / 'EF15M01.csv.gz'      # 期底（只做第一階段核對）
RATE_POLICY_FILE = CBC / '10783_中央銀行利率' / 'EG28D01.csv.gz'
RATE_POLICY_FILE2 = CBC / '6022_央行貼放利率' / 'webF1.csv.gz'    # 第二來源（只做核對）
DEPOSIT_FILE = CBC / '10359_五大銀行存放款利率歷史月資料' / 'A13Rate.csv.gz'
E50_SPLICED = AG / 's75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
SURGE_BASE = AG / 'long_base_v3/base_daily_v3.csv.gz'
sys.path.insert(0, str(AG / 'long_base_v3'))
import longlib as LB  # noqa: E402  只用 dsr()

# ---------------------------------------------------------------- 期間（PREREG 第七節）
END = pd.Timestamp('2026-10-22')
T_START = pd.Timestamp('2007-12-31')   # 帳戶起始日：2007 年最後一個交易日收盤＝本金（找不到就用之前最後一個交易日）
TRAIN = ('2008-01', '2019-03'); VALID = ('2019-04', '2026-10'); FULL = ('2008-01', '2026-10')
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
         '2018': ('2018-01-01', '2018-12-31'), '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-07～2025-04': ('2024-07-01', '2025-04-30')}
ANN = 245

# ---------------------------------------------------------------- 成本（PREREG 第五節）
FEE, MINFEE, TAX_ETF, SLIP = 0.001425 * 0.28, 20.0, 0.001, 0.001
COSTS = {'strict': 1.0, 'x2': 2.0, 'zero': 0.0}
CAPITAL = 1e7
LAG_MONTHS = 2          # 資料月 M → M+2 月 1 日起可用
EXEC_NTH = 2            # 每月第 2 個交易日收盤成交
RATE_LOOKBACK_DAYS = 365

# ---------------------------------------------------------------- 格（PREREG 第六節）：名稱: (訊號, 空手時 0050 權重)
CELLS = {
    'GAP0': ('gap0', 0.0), 'GAPUP': ('gapup', 0.0), 'M1BUP': ('m1bup', 0.0), 'EITHER': ('either', 0.0), 'RATE12': ('rate12', 0.0),
    'GAP0_H': ('gap0', 0.5), 'GAPUP_H': ('gapup', 0.5), 'EITHER_H': ('either', 0.5)}
DESC_CELLS = {'D1_MA200': ('ma200', 0.0)}   # 描述格（計入試驗數）：0050 收盤對 200 日均線


# ================================================================ 資料讀取
def read_money(path=MONEY_FILE):
    """回傳月度 DataFrame（index＝Period[M]）：m1b_yoy、m2_yoy、m1b、m2（原始值，百萬元）。"""
    a = pd.read_csv(path, dtype=str, encoding='utf-8-sig')
    col = {c: c for c in a.columns}
    def find(key):
        for c in a.columns:
            if key in c:
                return c
        raise KeyError(key)
    c_p = a.columns[0]
    c1, c1y = find('Ｍ１Ｂ-原始值'), find('Ｍ１Ｂ-年增率')
    c2, c2y = find('Ｍ２-原始值'), find('Ｍ２-年增率')
    del col
    per = pd.PeriodIndex([pd.Period(year=int(s[:4]), month=int(s[5:]), freq='M') for s in a[c_p]])
    num = lambda c: pd.to_numeric(a[c].replace('-', np.nan), errors='coerce').to_numpy(dtype=float)
    df = pd.DataFrame({'m1b': num(c1), 'm1b_yoy': num(c1y), 'm2': num(c2), 'm2_yoy': num(c2y)}, index=per).sort_index()
    return df


def read_money_vintage(path=MONEY_VINTAGE):
    """NEW-06R：初值表（data_month YYYY-MM、m1b_yoy、m2_yoy，%）→ 與 read_money 相同格式（m1b、m2 原始值為 NaN，訊號不用）。"""
    a = pd.read_csv(path, dtype=str, encoding='utf-8-sig')
    per = pd.PeriodIndex([pd.Period(year=int(s[:4]), month=int(s[5:7]), freq='M') for s in a['data_month']])
    num = lambda c: pd.to_numeric(a[c], errors='coerce').to_numpy(dtype=float)
    return pd.DataFrame({'m1b': np.nan, 'm1b_yoy': num('m1b_yoy'), 'm2': np.nan, 'm2_yoy': num('m2_yoy')}, index=per).sort_index()


def read_policy(path=RATE_POLICY_FILE):
    """重貼現率生效日序列：DataFrame(date, rate)。"""
    a = pd.read_csv(path, dtype=str, encoding='utf-8-sig')
    d = pd.to_datetime(a.iloc[:, 0], format='%Y%m%d')
    r = pd.to_numeric(a.iloc[:, 1], errors='coerce')
    return pd.DataFrame({'date': d, 'rate': r}).sort_values('date').reset_index(drop=True)


def hike_dates(pol):
    """重貼現率調升的生效日（與前一筆比較，> 0 才算）。"""
    dr = pol['rate'].diff()
    return list(pol.loc[dr > 1e-12, 'date'])


def load_deposit(IDX, path=DEPOSIT_FILE):
    """第一銀行一個月期定存機動利率（年率 %，月）；交易日用當月牌告，缺月往前帶。每個交易日現金報酬＝(1＋年率)^(1/245)−1。"""
    a = pd.read_csv(path, encoding='utf-8-sig')
    a = a[a['銀行'] == '第一銀行'][['年月', '定存利率-一個月-機動']].dropna()
    ym = a['年月'].astype(int)
    per = pd.PeriodIndex([pd.Period(year=int(x // 100) + 1911, month=int(x % 100), freq='M') for x in ym])
    s = pd.Series(a['定存利率-一個月-機動'].to_numpy(dtype=float), index=per).sort_index()
    mp = pd.PeriodIndex(IDX, freq='M')
    r = s.reindex(s.index.union(mp.unique())).sort_index().ffill().reindex(mp).to_numpy() / 100.0
    return (1 + r) ** (1 / ANN) - 1, s


def load_e50():
    s = pd.read_csv(E50_SPLICED, parse_dates=['date']).set_index('date')['adj'].sort_index()
    return s


def load_surge(IDX):
    b = pd.read_csv(SURGE_BASE, parse_dates=['date']).set_index('date')['navC']
    return b.reindex(IDX)


def load_real(vintage=False):
    e = load_e50()
    e = e[e.index <= END]
    IDX = e.index
    rate_d, rate_m = load_deposit(IDX)
    D = dict(IDX=IDX, E50=e.to_numpy(dtype=float), RATE=rate_d, RATE_M=rate_m, MONEY=(read_money_vintage() if vintage else read_money()), POL=read_policy())
    return D


# ================================================================ 合成資料（乾跑專用；不讀任何真實價格、貨幣、利率數值）
def make_synth(seed=7, start='2003-07-01', end='2026-10-22'):
    rng = np.random.default_rng(seed)
    IDX = pd.bdate_range(start, end)
    n = len(IDX)
    # 隨機狀態切換的 0050：好狀態漂移 +、壞狀態漂移 −
    st = np.zeros(n, dtype=int); s = 0
    for i in range(n):
        if rng.random() < 1 / 120:
            s = 1 - s
        st[i] = s
    mu = np.where(st == 0, 0.0007, -0.0012); sd = np.where(st == 0, 0.010, 0.022)
    r = rng.normal(mu, sd)
    e = 30.0 * np.cumprod(1 + r)
    months = pd.period_range(pd.Period(start, 'M') - 36, pd.Period(end, 'M'), freq='M')
    m = len(months)
    g1 = np.cumsum(rng.normal(0, 1.2, m)) * 0.3 + 6
    g2 = np.cumsum(rng.normal(0, 0.5, m)) * 0.2 + 5
    money = pd.DataFrame({'m1b': np.nan, 'm1b_yoy': g1, 'm2': np.nan, 'm2_yoy': g2}, index=months)
    pol = pd.DataFrame({'date': pd.to_datetime(['2004-03-01', '2006-06-01', '2008-09-15', '2011-04-01', '2016-07-01', '2022-03-18', '2023-03-24']),
                        'rate': [1.5, 2.0, 1.8, 2.1, 1.6, 1.9, 2.0]})
    rate_m = pd.Series(np.round(rng.uniform(0.5, 2.5, m), 3), index=months)
    mp = pd.PeriodIndex(IDX, freq='M')
    rd = (1 + rate_m.reindex(mp).to_numpy() / 100) ** (1 / ANN) - 1
    return dict(IDX=IDX, E50=e, RATE=rd, RATE_M=rate_m, MONEY=money, POL=pol)


def synth_surge(IDX, seed=11):
    rng = np.random.default_rng(seed)
    return pd.Series(1e6 * np.cumprod(1 + rng.normal(0.0008, 0.015, len(IDX))), index=IDX)


# ================================================================ 決策日與訊號
def t0_index(IDX, t_start=T_START):
    return int(np.searchsorted(IDX.values, np.datetime64(t_start), side='right') - 1)


def exec_days(IDX, t0):
    """執行日：t0（起始日收盤建立初始部位）＋之後每月第 EXEC_NTH 個交易日。回傳索引陣列。"""
    mon = pd.PeriodIndex(IDX, freq='M')
    out = [t0]
    cnt = 0
    for t in range(t0 + 1, len(IDX)):
        if mon[t] != mon[t - 1]:
            cnt = 1
        else:
            cnt += 1
        if cnt == EXEC_NTH:
            out.append(t)
    return np.array(sorted(set(out)), dtype=int)


def money_signal(money, kind, month):
    """在 month（Period[M]，執行日所在月）可用的最新資料月 L＝month−LAG_MONTHS。回傳 1（看多）／0（看空）／None（資料不足）。"""
    L = month - LAG_MONTHS
    def get(p, c):
        if p not in money.index:
            return np.nan
        return float(money.at[p, c])
    g = lambda p: get(p, 'm1b_yoy') - get(p, 'm2_yoy')
    if kind == 'gap0':
        v = g(L)
        return None if not np.isfinite(v) else int(v > 0)
    if kind == 'gapup':
        a, b = g(L), g(L - 3)
        return None if not (np.isfinite(a) and np.isfinite(b)) else int(a > b)
    if kind == 'm1bup':
        a, b = get(L, 'm1b_yoy'), get(L - 3, 'm1b_yoy')
        return None if not (np.isfinite(a) and np.isfinite(b)) else int(a > b)
    if kind == 'either':
        x, y = money_signal(money, 'gap0', month), money_signal(money, 'gapup', month)
        return None if (x is None or y is None) else int(x == 1 or y == 1)
    raise KeyError(kind)


def rate_signal(hikes, day):
    """執行日 day 之前（嚴格早於 day）365 個日曆日內有任一次重貼現率調升生效 → 0（看空），否則 1。"""
    lo = day - pd.Timedelta(days=RATE_LOOKBACK_DAYS)
    return int(not any((h < day) and (h >= lo) for h in hikes))


def ma_signal(E, t, n=200):
    """執行日 t 用前一交易日 t−1 收盤（含息）對其前 n 日（含 t−1）均線：> 均線 → 1。"""
    if t - n < 0:
        return None
    w = E[t - n:t]
    return int(E[t - 1] > w.mean())


def targets(D, kind, off_w, t0=None):
    """每個執行日的目標 0050 權重（1 或 off_w）。資料不足 → 1（不擇時，等同 0050）。回傳 dict{t: (w, sig)}。"""
    IDX = D['IDX']
    t0 = t0_index(IDX) if t0 is None else t0
    ex = exec_days(IDX, t0)
    hikes = hike_dates(D['POL'])
    mon = pd.PeriodIndex(IDX, freq='M')
    out = {}
    for t in ex:
        if kind == 'rate12':
            s = rate_signal(hikes, IDX[t])
        elif kind == 'ma200':
            s = ma_signal(D['E50'], t)
        else:
            s = money_signal(D['MONEY'], kind, mon[t])
        w = 1.0 if (s is None or s == 1) else off_w
        out[int(t)] = (w, s)
    return out


# ================================================================ 引擎
def simulate(D, kind, off_w, cost='strict', capital=CAPITAL, t0=None, override=None):
    """0050／定存兩資產帳戶。t0 收盤＝本金（全現金），t0 收盤依訊號建立初始部位；之後每月第 2 個交易日收盤：
    若目標狀態（w）與上一次目標不同 → 交易到目標權重；相同 → 不交易（權重自然漂移）。
    買進成本＝金額×(手續費＋滑價)、手續費最低 20 元；賣出成本＝金額×(手續費＋證交稅 0.1%＋滑價)。成本×k 全部 ×k（含最低手續費）。
    override：{t: w} 直接指定目標（只用於安慰劑與測試）。回傳 (nav Series, 日目標權重 Series, 交易紀錄 DataFrame, 成本合計)。"""
    k = COSTS[cost]
    IDX = D['IDX']; E = D['E50']; R = D['RATE']
    t0 = t0_index(IDX) if t0 is None else t0
    tg = override if override is not None else {t: v[0] for t, v in targets(D, kind, off_w, t0).items()}
    T = len(IDX)
    ve, vc = 0.0, float(capital)
    nav = np.full(T, np.nan); wday = np.full(T, np.nan)
    last_target = None
    log = []; costsum = 0.0
    cur_target = 0.0
    for t in range(t0, T):
        if t > t0:
            ve *= E[t] / E[t - 1]
            vc *= 1 + R[t]
        if t in tg:
            w = tg[t]
            if last_target is None or abs(w - last_target) > 1e-12:
                v = ve + vc
                trade = w * v - ve
                if trade > 0:   # 買 0050：成本從現金付；買進金額 x 滿足 x＋c(x)＝可用額
                    x = trade
                    cf = lambda q: (k * max(FEE * q, MINFEE) + k * SLIP * q) if q > 0 else 0.0
                    if x + cf(x) > vc:          # 現金不夠付成本 → 解 x＋c(x)＝vc
                        x = vc / (1 + k * (FEE + SLIP))
                        if k * FEE * x < k * MINFEE:
                            x = (vc - k * MINFEE) / (1 + k * SLIP)
                        x = max(0.0, x)
                    c = cf(x)
                    ve += x; vc -= x + c
                elif trade < 0:
                    x = -trade
                    c = k * max(FEE * x, MINFEE) + k * (TAX_ETF + SLIP) * x
                    ve -= x; vc += x - c
                else:
                    x, c = 0.0, 0.0
                costsum += c
                log.append(dict(date=IDX[t], t=t, target=w, prev=last_target, amount=float(x), cost=float(c), nav_after=float(ve + vc)))
                last_target = w
            cur_target = last_target
        nav[t] = ve + vc
        wday[t] = cur_target
    s = pd.Series(nav[t0:], index=IDX[t0:])
    return s, pd.Series(wday[t0:], index=IDX[t0:]), pd.DataFrame(log), costsum


def e50_nav(D, capital=CAPITAL, t0=None):
    IDX = D['IDX']
    t0 = t0_index(IDX) if t0 is None else t0
    e = D['E50'][t0:]
    return pd.Series(capital * e / e[0], index=IDX[t0:])


def cash_nav(D, capital=CAPITAL, t0=None):
    IDX = D['IDX']
    t0 = t0_index(IDX) if t0 is None else t0
    r = D['RATE'][t0 + 1:]
    return pd.Series(capital * np.r_[1.0, np.cumprod(1 + r)], index=IDX[t0:])


# ================================================================ 成績單（口徑抄自 new01/cblib.py）
def _bounds(idx, a, b):
    pa, pb = pd.Period(a, 'M'), pd.Period(b, 'M')
    w = idx[(idx >= pa.to_timestamp()) & (idx <= pb.to_timestamp(how='end'))]
    pre = idx[idx < w[0]]
    return (pre[-1] if len(pre) else w[0]), w[0], w[-1]


def win(nav, a, b, n_trials=1):
    nav = pd.Series(nav).dropna().astype(float)
    d0, w0, w1 = _bounds(nav.index, a, b)
    s = nav.loc[d0:w1]; r = s.pct_change().iloc[1:]; n = len(r)
    g = float((1 + r).prod()); cagr = g ** (ANN / n) - 1 if g > 0 else -1.0
    dd = s / s.cummax() - 1; tr = dd.idxmin(); pk = s.loc[:tr].idxmax()
    sd = float(r.std(ddof=1)); sh = float(r.mean() / sd * math.sqrt(ANN)) if sd > 0 else float('nan')
    sk, ku = float(r.skew()), float(r.kurt() + 3)
    return dict(base=str(d0.date()), end=str(w1.date()), n_days=n, total_ret=g - 1, CAGR=cagr, maxDD=float(dd.min()), dd_peak=str(pk.date()),
                dd_trough=str(tr.date()), sharpe=sh, vol=sd * math.sqrt(ANN), skew=sk, kurt=ku,
                dsr=LB.dsr(sh, n, n_trials, sk, ku) if np.isfinite(sh) else float('nan'), n_trials=int(n_trials))


def bears(nav):
    nav = pd.Series(nav).dropna().astype(float); o = {}
    for k, w in BEARS.items():
        if nav.index[0] > pd.Timestamp(w[0]):
            o[k] = None; continue
        s = nav.loc[:w[1]]
        pre = s.loc[:pd.Timestamp(w[0]) - pd.Timedelta(days=1)]
        s = s.loc[w[0]:]
        if len(pre):
            s = pd.concat([pre.iloc[-1:], s])
        dd = s / s.cummax() - 1
        o[k] = dict(mdd=float(dd.min()), seg_ret=float(s.iloc[-1] / s.iloc[0] - 1))
    return o


def yearly(nav):
    nav = pd.Series(nav).dropna().astype(float); ye = nav.groupby(nav.index.year).last(); prev = nav.iloc[0]; out = {}
    for y, v in ye.items():
        out[int(y)] = float(v / prev - 1); prev = v
    return out


# ================================================================ 空手段落、集中度（K6）
def episodes(wday, a=None, b=None):
    """空手段落：日目標權重 < 1 的連續交易日（段的第一天＝切出當日收盤之後的下一個交易日；最後一天＝切回當日）。
    以日報酬歸屬：第 t 日報酬屬於 t−1 收盤後的權重，故段 = 權重(t−1) < 1 的 t 集合。回傳 [(起日, 迄日)] 依時間；可限制在 [a 月, b 月]。"""
    w = wday.dropna()
    prevw = w.shift(1)
    m = (prevw < 1 - 1e-12)
    idx = w.index
    eps = []; start = None
    for i, d in enumerate(idx):
        if m.iloc[i] and start is None:
            start = d
        if (not m.iloc[i]) and start is not None:
            eps.append((start, idx[i - 1])); start = None
    if start is not None:
        eps.append((start, idx[-1]))
    if a is not None:
        d0, w0, w1 = _bounds(idx, a, b)
        eps = [(max(s, w0), min(e, w1)) for s, e in eps if e >= w0 and s <= w1]
    return eps


def episode_contrib(nav, e50, eps):
    rs = nav.pct_change(); re = e50.pct_change()
    out = []
    for s, e in eps:
        c = float(np.log1p(rs.loc[s:e]).sum() - np.log1p(re.loc[s:e]).sum())
        out.append(dict(start=str(s.date()), end=str(e.date()), days=int(len(rs.loc[s:e])), contrib_log=c,
                        strat_ret=float(np.expm1(np.log1p(rs.loc[s:e]).sum())), e50_ret=float(np.expm1(np.log1p(re.loc[s:e]).sum()))))
    return out


def neutralize(nav, e50, eps_drop):
    """把指定空手段落的策略日報酬換成 0050 日報酬（等於那幾段照抱 0050、不擇時；不另計成本），重組淨值。"""
    rs = nav.pct_change().copy(); re = e50.pct_change()
    for s, e in eps_drop:
        rs.loc[s:e] = re.loc[s:e]
    rs.iloc[0] = 0.0
    return nav.iloc[0] * (1 + rs).cumprod()
