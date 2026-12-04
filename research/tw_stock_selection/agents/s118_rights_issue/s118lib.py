#!/usr/bin/env python3
"""S118 共用程式庫：現金增資（原股東認購）除權前買、除權前一日收盤賣。

資料（只讀本機）：
* 除權事件：上市 raw/twt49u/twse-exright（TWT49U 封存，2014-01～2026-11-20）；上櫃 raw/tsd_extra/otc_exright（2008～）。
* 日 K：raw/tsd_extra/daily（上市＋上櫃未還原 OHLC、成交金額、發行股數，2015-01-05～）。
* 減資／面額變更：raw/twse_reduce、raw/tsd_extra/otc_reduce、otc_parvalue（只用來做還原因子）。
* 現增分類與公告時點：MOPS 重大訊息主旨（官方日 K 倉庫 tsd 的 data/mops/news，抽出含增資／除權／配股等字的列，
  存在 scratchpad 的 mops_news_sel.csv；路徑見 NEWS）＋金管會申報案件彙總表（agents/o_issuance_avoid/fsc_cases_all.csv）。
* 0050 含息：raw/e50_tr_official/etf_0050_tr.csv。SURGE：agents/official_nav/out_v2。
一律 python3 -I -B；不改任何既有檔。"""
import glob, math, sys, re
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
ROOT = AG.parent
RAW = ROOT / 'raw'
TSD = RAW / 'tsd_extra'
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s118')
NEWS = SCR / 'mops_news_sel.csv'
FSC = AG / 'o_issuance_avoid' / 'fsc_cases_all.csv'
E50 = RAW / 'e50_tr_official' / 'etf_0050_tr.csv'
SURGE_TRADES = AG / 'official_nav' / 'out_v2' / 'trades_E0.csv'
SURGE_NAV = AG / 'official_nav' / 'out_v2' / 'navs_official_v2.csv.gz'
SURGE_COL = 'E0|W10_70'
sys.path.insert(0, str(TSD))
from tsd_extra_load import load   # noqa: E402

COMM = 0.001425 * 0.28
TAX = 0.003
SLIP = 0.003
E50_SWITCH = 2 * COMM + 0.001 + 2 * 0.001   # 0050 換出再換回一次的來回成本（手續費兩邊、ETF 證交稅 0.1%、滑價每邊 0.1%）

TRAIN = ('2015-04-01', '2019-04-30')
VALID = ('2019-05-01', '2026-11-20')

# ---------------- 文字規則（分類） ----------------
RE_SEO = re.compile(r'(?:現金增資|現增)')
RE_SEO_BASE = re.compile(r'(?:認股基準日|認購基準日|除權)')
RE_SEO_EXCL = re.compile(r'(?:私募|收足股款|初次上|上市前|上櫃前|子公司|特別股|海外存託|存託憑證|減資)')
RE_BONUS = re.compile(r'(?:盈餘轉增資|資本公積轉增資|配股基準日|配股率|配股\(|股票股利|無償配|除權基準日|除權除息基準日|除權息基準日|除權交易日|除權息交易日)')
RE_BONUS_EXCL = re.compile(r'(?:現金增資|現增|子公司|私募|減資)')


def tick(p):
    p = np.asarray(p, float)
    return np.select([p < 10, p < 50, p < 100, p < 500, p < 1000], [0.01, 0.05, 0.1, 0.5, 1.0], 5.0)


def lim_up(ref):
    t = float(tick(ref * 1.1))
    return math.floor(round(ref * 1.1 / t, 6)) * t


def lim_dn(ref):
    t = float(tick(ref * 0.9))
    return math.ceil(round(ref * 0.9 / t, 6)) * t


def tstat(x):
    x = pd.Series(x, dtype=float).dropna()
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))) if len(x) > 2 and x.std() > 0 else None


def cluster_t(v, g):
    """月叢集穩健 t：Σ 叢集殘差和平方（CR0 + 小樣本 G/(G-1)）。"""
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


# ---------------- 事件 ----------------
def load_exright():
    fs = sorted(glob.glob(str(RAW / 'twt49u' / 'twse-exright' / '*' / '*.csv.gz')))
    t = pd.concat([pd.read_csv(f, dtype={'code': str}) for f in fs], ignore_index=True)
    t['mkt'] = 'twse'
    o = load('otc_exright')[['date', 'code', 'prev_close', 'ref_price', 'value', 'type']].copy()
    o['mkt'] = 'tpex'
    E = pd.concat([t, o], ignore_index=True)
    E['date'] = pd.to_datetime(E['date'])
    E = E[E['code'].astype(str).str.match(r'^[1-9]\d{3}$') & ~E['code'].astype(str).str.startswith('91')]
    return E.drop_duplicates(['mkt', 'code', 'date', 'type']).reset_index(drop=True)


def load_reduce():
    a = pd.read_csv(RAW / 'twse_reduce' / 'twse_reduce_events.csv', dtype={'code': str})[['date', 'code', 'prev_close', 'ref_price']]
    a['mkt'] = 'twse'
    b = load('otc_reduce')[['date', 'code', 'prev_close', 'ref_price']].copy(); b['mkt'] = 'tpex'
    c = load('otc_parvalue')[['date', 'code', 'prev_close', 'ref_price']].copy(); c['mkt'] = 'tpex'
    r = pd.concat([a, b, c], ignore_index=True)
    r['date'] = pd.to_datetime(r['date'])
    return r


def load_news():
    n = pd.read_csv(NEWS, dtype={'stock_id': str})
    n['date'] = pd.to_datetime(n['date'])
    s = n['subject'].astype(str)
    n['seo'] = s.str.contains(RE_SEO) & s.str.contains(RE_SEO_BASE) & ~s.str.contains(RE_SEO_EXCL)
    n['bonus'] = s.str.contains(RE_BONUS) & ~s.str.contains(RE_BONUS_EXCL)
    return n


def load_fsc():
    f = pd.read_csv(FSC, dtype={'code': str})
    f = f[f['ctype'].isin(['上市', '上櫃']) & f['result'].isin(['生效', '核減'])].copy()
    it = f['item'].astype(str)
    f['is_seo'] = it.str.startswith('現金') & ~it.str.contains(r'減資|特別股|特\)|\(特')
    f['is_sdiv'] = it.str.contains('盈餘|資本公積|員工紅利|員工酬勞') & ~it.str.startswith('現金')
    for c in ('recv', 'eff'):
        f[c] = pd.to_datetime(f[c], errors='coerce')
    return f


def classify(E, news, fsc, seo_win=60, bonus_win=60, fsc_win=240):
    """E：權／權息事件。回傳加上分類欄位的 DataFrame。
    主分類（MOPS 主旨）：除權日前 seo_win 天內（不含當天）同代號有「現金增資＋認股基準日／除權」公告 → seo_news；
    有「配股／盈餘或公積轉增資／除權（息）基準日」且不含現增字樣的公告 → bonus_news。
    第二來源（金管會）：除權日前 fsc_win 天內生效的現增案（fsc_seo，帶暫定發行價）、盈餘／公積轉增資案（fsc_sdiv）。
    類別：RIGHTS＝seo_news 且非 bonus_news；BONUS＝bonus_news 且非 seo_news；MIXED＝兩者皆有；NONE＝都沒有。"""
    nseo = news[news['seo']].groupby('stock_id'); nbon = news[news['bonus']].groupby('stock_id')
    fs = fsc[fsc['is_seo']].groupby('code'); fd = fsc[fsc['is_sdiv']].groupby('code')
    out = []
    for r in E.itertuples():
        X = r.date; c = r.code
        rec = {}
        g = nseo.get_group(c) if c in nseo.groups else None
        h = g[(g['date'] < X) & (g['date'] >= X - pd.Timedelta(days=seo_win))] if g is not None else None
        rec['seo_news'] = bool(h is not None and len(h))
        rec['ann_date'] = h['date'].min() if rec['seo_news'] else pd.NaT
        rec['ann_time'] = h.sort_values(['date', 'time'])['time'].iloc[0] if rec['seo_news'] else None
        rec['ann_subject'] = h.sort_values(['date', 'time'])['subject'].iloc[0] if rec['seo_news'] else None
        g = nbon.get_group(c) if c in nbon.groups else None
        h = g[(g['date'] < X) & (g['date'] >= X - pd.Timedelta(days=bonus_win))] if g is not None else None
        rec['bonus_news'] = bool(h is not None and len(h))
        rec['bonus_subject'] = h['subject'].iloc[0] if rec['bonus_news'] else None
        g = fs.get_group(c) if c in fs.groups else None
        h = g[(g['eff'] < X) & (g['eff'] >= X - pd.Timedelta(days=fsc_win))] if g is not None else None
        rec['fsc_seo'] = bool(h is not None and len(h))
        if rec['fsc_seo']:
            k = h.sort_values('eff').iloc[-1]
            rec['fsc_price'] = float(k['price']) if pd.notna(k['price']) else np.nan
            rec['fsc_eff'] = k['eff']; rec['fsc_amount'] = float(k['amount']) if pd.notna(k['amount']) else np.nan
        else:
            rec['fsc_price'] = np.nan; rec['fsc_eff'] = pd.NaT; rec['fsc_amount'] = np.nan
        g = fd.get_group(c) if c in fd.groups else None
        h = g[(g['eff'] < X) & (g['eff'] >= X - pd.Timedelta(days=fsc_win))] if g is not None else None
        rec['fsc_sdiv'] = bool(h is not None and len(h))
        out.append(rec)
    C = pd.concat([E.reset_index(drop=True), pd.DataFrame(out)], axis=1)
    C['cls'] = np.select([C['seo_news'] & ~C['bonus_news'], ~C['seo_news'] & C['bonus_news'], C['seo_news'] & C['bonus_news']],
                         ['RIGHTS', 'BONUS', 'MIXED'], 'NONE')
    C['cls_fsc'] = np.select([C['fsc_seo'] & ~C['fsc_sdiv'], ~C['fsc_seo'] & C['fsc_sdiv'], C['fsc_seo'] & C['fsc_sdiv']],
                             ['RIGHTS', 'BONUS', 'MIXED'], 'NONE')
    # 純權事件：若是無償配股，參考價隱含配股率 s＝P/R−1；若是現增且知道發行價 p，隱含原股東認股率 r＝(P−R)/(R−p)
    P = C['prev_close'].astype(float); R = C['ref_price'].astype(float)
    C['impl_s'] = P / R - 1
    p = C['fsc_price']
    C['impl_r'] = np.where((C['type'] == '權') & (R > p), (P - R) / (R - p), np.nan)
    return C


# ---------------- 價格 ----------------
class Prices:
    """每個代號一份日序列：date、open、close、amount、shares、adj 因子（F：adj＝raw×F）。"""

    def __init__(self, codes, start='2015-01-01', end='2026-12-31'):
        cols = ['date', 'code', 'market', 'open', 'close', 'amount', 'shares', 'limit']
        codes = set(codes)
        parts = []
        for f in sorted(glob.glob(str(TSD / 'daily' / '[0-9][0-9][0-9][0-9]' / '*.parquet'))):
            stem = Path(f).stem
            if stem < start[:len(stem)] or stem > end[:len(stem)]:
                continue
            d = pd.read_parquet(f, columns=cols)
            parts.append(d[d['code'].isin(codes) & d['market'].isin(['twse', 'tpex'])])
        D = pd.concat(parts, ignore_index=True)
        D['date'] = pd.to_datetime(D['date'])
        self.cal = {m: pd.DatetimeIndex(sorted(D.loc[D['market'] == m, 'date'].unique())) for m in ('twse', 'tpex')}
        self.D = {}
        ex = load_exright(); rd = load_reduce()
        exa = pd.concat([ex[['date', 'code', 'prev_close', 'ref_price', 'mkt']], rd], ignore_index=True)
        exa = exa[exa['code'].isin(codes)]
        self.ev = {k: g for k, g in exa.groupby('code')}
        for (code, mkt), g in D.groupby(['code', 'market']):
            g = g.drop_duplicates('date').set_index('date').sort_index()
            for col in ('open', 'close'):
                g.loc[~(g[col] > 0), col] = np.nan
            self.D[(code, mkt)] = self._build(code, g)

    def _build(self, code, g):
        g = g.copy()
        C = g['close'].to_numpy(float)
        f = np.ones(len(g))     # 當日除權息／減資因子 R/P
        refd = np.full(len(g), np.nan)
        if code in self.ev:
            evs = self.ev[code]
            pos = {d: i for i, d in enumerate(g.index)}
            for r in evs.itertuples():
                i = pos.get(r.date)
                if i is None or not (r.prev_close > 0 and r.ref_price > 0):
                    continue
                f[i] *= r.ref_price / r.prev_close
                refd[i] = r.ref_price
        # 還原：adj_t = adj_{t-1} × C_t /(Cprev × f_t)；無成交日 close 為 NaN → 沿用
        adj = np.full(len(g), np.nan); last = np.nan; a = np.nan
        for i in range(len(g)):
            if np.isfinite(C[i]) and C[i] > 0:
                if not np.isfinite(last):
                    a = C[i]
                else:
                    a = a * C[i] / (last * f[i])
                last = C[i]
            else:
                if np.isfinite(last) and f[i] != 1.0:
                    last = last * f[i]     # 無成交但有除權：前收跟著調整
            adj[i] = a if np.isfinite(last) else np.nan
        g['adj'] = adj; g['f'] = f; g['refd'] = refd
        g['F'] = g['adj'] / g['close']
        return g


def e50_series():
    e = pd.read_csv(E50, parse_dates=['date']).set_index('date')['adj']
    return e


def surge_daily():
    nav = pd.read_csv(SURGE_NAV, index_col=0, parse_dates=True)[SURGE_COL]
    return nav.pct_change().dropna()


# ---------------- 交易 ----------------
def simulate(P, ev, k, disc_min=None, ma60=False, exit_mode='close_xm1'):
    """ev：一筆 RIGHTS 事件（Series：code、mkt、date（除權日）、ann_date、fsc_price）。
    進場：除權日前第 k 個交易日 e 開盤買（認股基準日公告日必須早於 e 的日曆日，否則不交易）。
    出場：exit_mode='close_xm1' 除權前一日收盤賣（收盤跌停賣不掉 → 除權日開盤起逐日開盤賣，拿不到認股權價值）；
          'open_x' 除權日開盤賣（拿不到認股權價值，息值亦不計）。
    回傳 dict(status=..., ...)。"""
    key = (ev['code'], ev['mkt'])
    if key not in P.D:
        return dict(status='no_price')
    g = P.D[key]
    idx = g.index
    if ev['date'] not in idx:
        return dict(status='ex_not_traded')
    x = idx.get_loc(ev['date'])
    e = x - k
    if e < 61:
        return dict(status='no_history')
    # 交易日間隔用該市場行事曆檢查（停牌造成的缺日不當作交易日）
    cal = P.cal[ev['mkt']]
    xc = cal.get_loc(ev['date'])
    if cal[xc - k] != idx[e]:
        return dict(status='suspended_gap')
    O = g['open'].to_numpy(float); C = g['close'].to_numpy(float); F = g['F'].to_numpy(float)
    A = g['adj'].to_numpy(float); AMT = g['amount'].to_numpy(float); fac = g['f'].to_numpy(float); lim = g['limit'].astype(str).to_numpy()
    if not (pd.notna(ev['ann_date']) and ev['ann_date'] < idx[e]):
        return dict(status='not_announced')
    pc = C[e - 1]
    if not (np.isfinite(pc) and pc > 0):
        return dict(status='no_prev_close')
    adv60 = float(np.nanmean(AMT[e - 60:e]))
    disc = 1 - ev['fsc_price'] / pc if pd.notna(ev.get('fsc_price', np.nan)) else np.nan
    above = bool(A[e - 1] > np.nanmean(A[e - 60:e])) if np.isfinite(A[e - 1]) else False
    info = dict(adv60=adv60, disc=disc, above_ma60=above, liq_ok=bool(adv60 >= 1e7 and pc >= 10))
    if not info['liq_ok']:
        return dict(status='illiquid', **info)
    if disc_min is not None and not (np.isfinite(disc) and disc >= disc_min):
        return dict(status='filter_disc', **info)
    if ma60 and not above:
        return dict(status='filter_ma', **info)
    if not (np.isfinite(O[e]) and O[e] > 0):
        return dict(status='no_open', **info)
    ref_e = pc * fac[e]
    if O[e] >= lim_up(ref_e) - 1e-9:
        return dict(status='limit_up', **info)
    buy = O[e]; buyf = 1 + COMM + SLIP + 0.5 * float(tick(buy)) / buy
    V0 = buy * F[e] * buyf          # 以還原價計的成本
    path = []                       # (日序, 還原價值)
    sold = None
    if exit_mode == 'close_xm1':
        for t in range(e, x):
            if np.isfinite(C[t]):
                path.append((t, C[t] * F[t]))
        t = x - 1
        ref_t = C[t - 1] * fac[t] if np.isfinite(C[t - 1]) else np.nan
        blocked = (not np.isfinite(C[t])) or (np.isfinite(ref_t) and C[t] <= lim_dn(ref_t) + 1e-9) or lim[t] == 'down'
        if not blocked:
            sold = (t, C[t], C[t] * F[t], 'close_xm1')
        start = x
    else:
        for t in range(e, x):
            if np.isfinite(C[t]):
                path.append((t, C[t] * F[t]))
        start = x
    if sold is None:
        # 除權日起逐日開盤賣：不給認股權價值（價值換算回除權前的因子 F[x-1]）
        corr = F[x - 1] / F[x] if np.isfinite(F[x]) and F[x] > 0 else 1.0
        t = start
        while t < len(idx):
            prev = C[t - 1] if np.isfinite(C[t - 1]) else np.nan
            ref_t = prev * fac[t] if np.isfinite(prev) else np.nan
            if np.isfinite(O[t]) and O[t] > 0 and not (np.isfinite(ref_t) and O[t] <= lim_dn(ref_t) + 1e-9):
                sold = (t, O[t], O[t] * F[t] * corr, 'open_after' if exit_mode == 'close_xm1' else 'open_x')
                break
            t += 1
        if sold is None:
            return dict(status='never_sold', **info)
    t, px, val, how = sold
    sellf = 1 - COMM - TAX - SLIP - 0.5 * float(tick(px)) / px
    V1 = val * sellf
    net = V1 / V0 - 1
    gross = val / (buy * F[e]) - 1
    # 逐日價值路徑（成本計入首日與末日）
    days = [idx[i] for i, _ in path if i < t] + [idx[t]]
    vals = [v for i, v in path if i < t] + [V1]
    dr = []
    prev = V0
    for d, v in zip(days, vals):
        dr.append((d, v / prev - 1)); prev = v
    return dict(status='ok', entry=idx[e], exit=idx[t], how=how, hold=int(t - e + 1), buy=buy, sell=px, gross=gross, net=net,
                daily=dr, **info)


CELLS = {
    'G1': dict(k=10, disc=None, ma=False, text='除權前 10 個交易日開盤買、除權前一日收盤賣（原發現的窗）'),
    'G2': dict(k=5, disc=None, ma=False, text='除權前 5 個交易日開盤買'),
    'G3': dict(k=15, disc=None, ma=False, text='除權前 15 個交易日開盤買'),
    'G4': dict(k=10, disc=0.20, ma=False, text='除權前 10 日；限認購價（金管會申報暫定價）較進場前一日收盤折價 ≥ 20%'),
    'G5': dict(k=10, disc=None, ma=True, text='除權前 10 日；限進場前一日還原收盤站上 60 日均線（季線）'),
    'G6': dict(k=5, disc=0.20, ma=False, text='除權前 5 日；限折價 ≥ 20%'),
}


def run_cell(P, EV, cell, period, exit_mode='close_xm1'):
    c = CELLS[cell]
    a, b = pd.Timestamp(period[0]), pd.Timestamp(period[1])
    rows = []
    stat = {}
    for _, ev in EV[(EV['date'] >= a) & (EV['date'] <= b)].iterrows():
        r = simulate(P, ev, c['k'], c['disc'], c['ma'], exit_mode)
        stat[r['status']] = stat.get(r['status'], 0) + 1
        if r['status'] == 'ok':
            rows.append(dict(code=ev['code'], mkt=ev['mkt'], exdate=ev['date'], type=ev['type'], ann_date=ev['ann_date'],
                             **{k: v for k, v in r.items() if k != 'status'}))
    T = pd.DataFrame(rows)
    return T, stat


def summarize(T, e50=None):
    if T is None or len(T) == 0:
        return dict(n=0)
    v = T['net'].to_numpy(float)
    mon = pd.to_datetime(T['entry']).dt.to_period('M').astype(str).to_numpy()
    o = dict(n=int(len(T)), mean_net=float(v.mean()), median_net=float(np.median(v)), hit=float((v > 0).mean()),
             t_plain=tstat(v), t_month_cluster=cluster_t(v, mon), mean_gross=float(T['gross'].mean()),
             n_months=int(len(set(mon))), mean_hold=float(T['hold'].mean()))
    top = T['net'].nlargest(5)
    o['drop_top5_mean_net'] = float(T.drop(index=top.index)['net'].mean()) if len(T) > 5 else None
    o['top5'] = [f"{T.loc[i, 'code']} {pd.Timestamp(T.loc[i, 'exdate']).date()} {T.loc[i, 'net']:+.3f}" for i in top.index]
    if e50 is not None:
        ex = []
        for r in T.itertuples():
            # 0050 同期：進場前一日收盤 → 出場日收盤（0050 開盤價本機 2025 前沒有）
            s = e50.loc[:r.entry]
            s0 = s.iloc[-2] if len(s) >= 2 else np.nan
            s1 = e50.loc[:r.exit].iloc[-1]
            ex.append(r.net - (s1 / s0 - 1))
        T = T.assign(excess_e50=ex)
        o['mean_excess_e50'] = float(np.nanmean(ex))
        o['t_excess_month_cluster'] = cluster_t(np.array(ex), mon)
    by = {}
    for y, g in T.groupby(pd.to_datetime(T['exdate']).dt.year):
        by[int(y)] = dict(n=int(len(g)), mean_net=float(g['net'].mean()), hit=float((g['net'] > 0).mean()))
    o['by_year'] = by
    o['by_mkt'] = {m: dict(n=int(len(g)), mean_net=float(g['net'].mean()), t_month_cluster=cluster_t(g['net'].to_numpy(float), pd.to_datetime(g['entry']).dt.to_period('M').astype(str).to_numpy()))
                   for m, g in T.groupby('mkt')}
    o['exit_how'] = T['how'].value_counts().to_dict()
    return o


def combo(T, e50, a, b, M=5):
    """組合：資金分 M 份，每份平時持 0050；事件交易佔用一份（同時超過 M 筆時，依公告日、代號先到先得）。
    每日報酬＝Σ(佔用份的交易日報酬)/M＋(未佔用份數/M)×0050 日報酬；每次換出換回 0050 扣 E50_SWITCH/M。"""
    days = e50.loc[a:b].index
    r50 = e50.pct_change().reindex(days).fillna(0.0)
    T = T.sort_values(['entry', 'ann_date', 'code']).reset_index(drop=True)
    occ = {}            # day -> n slots used
    contrib = pd.Series(0.0, index=days)
    used = pd.Series(0, index=days)
    taken = 0; skipped = 0
    for r in T.itertuples():
        ds = [d for d, _ in r.daily if d in contrib.index]
        if not ds:
            continue
        if any(used[d] >= M for d in ds):
            skipped += 1
            continue
        taken += 1
        for d, x in r.daily:
            if d in contrib.index:
                contrib[d] += x / M; used[d] += 1
        contrib[ds[0]] -= E50_SWITCH / M
    port = contrib + (M - used) / M * r50
    return port, r50, dict(taken=taken, skipped_full=skipped, mean_slots_used=float(used.mean()), share_days_any=float((used > 0).mean()))


def perf(r):
    r = pd.Series(r).dropna()
    nav = (1 + r).cumprod()
    yrs = len(r) / 252
    cagr = float(nav.iloc[-1] ** (1 / yrs) - 1) if yrs > 0 else None
    vol = float(r.std() * math.sqrt(252))
    sh = float(r.mean() / r.std() * math.sqrt(252)) if r.std() > 0 else None
    mdd = float((nav / nav.cummax() - 1).min())
    return dict(cagr=cagr, vol=vol, sharpe=sh, mdd=mdd, total=float(nav.iloc[-1] - 1), days=int(len(r)))
