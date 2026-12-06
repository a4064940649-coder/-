#!/usr/bin/env python3
"""MON-25：LONG-S104 K1 獨立重算（不 import 研究員 s104long.py／run_long_s104.py，也不 import 原 S104 的 s104lib／s104cells）。
只 import 資料工具 longtool（面板、v2/v3 漲跌停、SURGE 表）與 cslib.ins15_mask_row（15 日申報期限遮罩，引擎資料函式）。
放空帳戶、訊號、可融券名單、平盤規則、統計（245 日、MDD、Sharpe、七段、水下期）、組合全部自己寫。
用法：python3 -I -B m1_k1.py → m1_out.json（同資料夾）"""
import sys, json, math, glob, time, resource
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent.parent
REPO = AG.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                       # noqa: E402  資料工具
from s75lib import cslib                    # noqa: E402  ins15_mask_row
t00 = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)


def log(*a):
    print(f'[{time.time() - t00:6.1f}s {rss()}MB]', *a, flush=True)


P, U = T.panel()
T._set_version('v3')
IDX = P.IDX
TA = int(P.t0); TE = P.T - 1
LU3, LD3 = P.LIMUP, P.LIMDN
O, CF, R, REF = P.O, P.CF, P.R, P.REF

# ---------------------------------------------------------------- 成本（PREREG 第三節文字）
FEE0 = 0.001425 * 0.28; TAX0 = 0.003; XS0 = 0.003; SBL0 = 0.0008


def tick(p):
    return 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1.0 if p < 1000 else 5.0


# ---------------------------------------------------------------- 訊號（自己寫）
def build_rows(RT, shift, Umask, ta=TA, te=TE):
    S, av = RT['S'], RT['av']
    rows = {}
    for m in S.index:
        k0 = int(av[m])
        if k0 >= P.T or k0 < 61:
            continue
        s = S.loc[m].to_numpy().astype(float)
        if int((U[k0] & np.isfinite(s)).sum()) < 50:      # 月份是否成立：用原股池（同長期引擎）
            continue
        k = k0 + shift
        if k >= P.T or k <= ta or k >= te:
            continue
        s = np.asarray(cslib.ins15_mask_row(P, m, k, s), float)
        ok = Umask[k] & np.isfinite(s) & ~P.F_MA60[k]
        idx = np.flatnonzero(ok)
        rows[k] = [int(j) for j in idx[np.argsort(s[idx], kind='stable')][:10]]
    return rows


# ---------------------------------------------------------------- 最小放空帳戶（自己寫）
def short_account(rows, LU, LD, borrow=0.02, cm=1.0, ta=TA, te=TE, trace=None):
    """資金 1；最多 10 檔；每檔名目＝前一日收盤淨值/10。訊號日 k 收盤：不在新名單者標記回補（標記後不取消），新名單中未持有者 k+1 開盤放空。
    回補：開盤無價→等（若距最後有開盤日 > 20 交易日→以估值結清）；開盤 ≥ 漲停→等；否則以 v×O/REF 買回，付手續費＋滑價。
    放空：開盤無價或 ≤ 跌停（或平盤規則下的替代跌停）→ 當月不空；成本＝稅＋手續費＋融券手續費＋滑價（名目上）。
    負債 v：進場日收盤＝名目×CF/O，之後每日 ×(1+R)（R 含息→放空付股利）。借券費＝每日 v×borrow/252（含進場日）。"""
    fee, tax, xs, sbl = FEE0 * cm, TAX0 * cm, XS0 * cm, SBL0 * cm
    cash = 1.0
    pos = {}   # j -> dict(n0, v, e, mark, last, cost, bf)
    nav = np.full(P.T, np.nan); nav[ta] = 1.0
    trades = []
    pend = []
    for t in range(ta + 1, te + 1):
        # 回補
        for j in list(pos):
            p = pos[j]
            if not p['mark']:
                continue
            o = O[t, j]
            if not (o > 0):                       # NaN 或 0
                if t - p['last'] > 20:
                    val = p['v']; slp = xs
                    why = 'stale'
                else:
                    continue
            else:
                if o >= LU[t, j] - 1e-9:
                    if trace is not None:
                        trace.append(('defer_cover', int(j), int(t)))
                    continue
                rf = REF[t, j]
                val = p['v'] * o / rf if (np.isfinite(rf) and rf > 0) else p['v']
                slp = 0.5 * tick(o) / o * cm + xs
                why = 'cover'
            buy = val * (1 + fee + slp)
            cash += p['n0'] - buy
            trades.append((int(j), p['e'], t, (p['n0'] - buy - p['cost'] - p['bf']) / p['n0'], why))
            del pos[j]
        # 放空
        if pend:
            tgt = nav[t - 1] / 10
            for j in pend:
                if len(pos) >= 10:
                    break
                o = O[t, j]
                if not (o > 0):
                    if trace is not None:
                        trace.append(('noopen', int(j), int(t)))
                    continue
                if o <= LD[t, j] + 1e-9:
                    if trace is not None:
                        trace.append(('block_entry', int(j), int(t)))
                    continue
                slp = 0.5 * tick(o) / o * cm + xs
                c = tgt * (fee + tax + sbl + slp)
                cash -= c
                pos[j] = dict(n0=tgt, v=tgt * CF[t, j] / o, e=t, mark=False, last=t, cost=c, bf=0.0)
            pend = []
        # 收盤估值
        liab = 0.0; n0s = 0.0
        for j, p in pos.items():
            if p['e'] < t:
                r = R[t, j]
                if np.isfinite(r):
                    p['v'] *= 1 + r
                if O[t, j] > 0:
                    p['last'] = t
            b = p['v'] * borrow / 252 * cm
            p['bf'] += b; cash -= b
            liab += p['v']; n0s += p['n0']
        nav[t] = cash + n0s - liab
        if t == te:
            break
        # 訊號日
        if t in rows:
            new = rows[t]; keep = set(new)
            for j, p in pos.items():
                if not p['mark'] and j not in keep:
                    p['mark'] = True
            pend = [j for j in new if j not in pos]
    for j, p in pos.items():
        trades.append((int(j), p['e'], te, (p['n0'] - p['v'] - p['cost'] - p['bf']) / p['n0'], 'open_end'))
    return nav, pd.DataFrame(trades, columns=['j', 'ent_t', 'exit_t', 'ret', 'why'])


# ---------------------------------------------------------------- 統計（自己寫，口徑照 PREREG：245 日、基底＝區間前一交易日）
WIN = {'TR': ('2008-01', '2018-12'), 'VA': ('2019-01', '2026-10'), 'FULL': ('2008-01', '2026-10'),
       'S1': ('2008-01', '2015-06'), 'S2': ('2015-07', '2018-12'), 'X08': ('2009-01', '2018-12'), 'D05': ('2010-03', '2018-12')}
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
         '2018': ('2018-01-01', '2018-12-31'), '2020H1': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-25': ('2024-07-01', '2025-04-30')}


def stats(s, k):
    a, b = WIN[k]
    i = s.index
    w = (i >= pd.Period(a, 'M').start_time) & (i <= pd.Period(b, 'M').end_time)
    first = np.flatnonzero(w)[0]; last = np.flatnonzero(w)[-1]
    st = max(first - 1, 0)
    x = s.iloc[st:last + 1].to_numpy(float)
    r = x[1:] / x[:-1] - 1
    n = len(r)
    cagr = (x[-1] / x[0]) ** (245 / n) - 1
    yrs = (s.index[last] - s.index[st]).days / 365.25
    mdd = float((x / np.maximum.accumulate(x) - 1).min())
    sh = r.mean() / r.std(ddof=1) * math.sqrt(245)
    return dict(CAGR=float(cagr), CAGR_cal=float((x[-1] / x[0]) ** (1 / yrs) - 1), maxDD=mdd, sharpe=float(sh), n=n)


def bear(s):
    o = {}
    for k, (a, b) in BEARS.items():
        x = s.loc[a:b].to_numpy(float)
        o[k] = dict(mdd=float((x / np.maximum.accumulate(x) - 1).min()), seg_ret=float(x[-1] / x[0] - 1))
    return o


def overlay(base, sl, w):
    rb = base.pct_change().fillna(0.0).to_numpy(); rs = sl.pct_change().fillna(0.0).to_numpy()
    return pd.Series(np.cumprod(1 + rb + w * rs) * base.iloc[0], index=base.index)


def ser(nav, ta=TA, te=TE):
    return pd.Series(nav[ta:te + 1], index=IDX[ta:te + 1])


def base_csv(name):
    df = pd.read_csv(AG / 'long_base_v3' / name, parse_dates=['date']).set_index('date')
    return df['navC']


BASE = {'v3': base_csv('base_daily_v3.csv.gz'), 'x2': base_csv('base_daily_v3_x2.csv.gz'), 'v2': base_csv('base_daily_v2.csv.gz')}
assert BASE['v3'].index.equals(IDX[TA:TE + 1])


def eval_path(nav, base):
    s = ser(nav)
    o = {'short': {k: stats(s, k) for k in WIN}}
    bb = {k: stats(base, k) for k in WIN}
    for w in (0.3, 0.5):
        cb = overlay(base, s, w)
        c = {k: stats(cb, k) for k in WIN}
        o[f'w{w}'] = {k: dict(dC=c[k]['CAGR'] - bb[k]['CAGR'], dM=c[k]['maxDD'] - bb[k]['maxDD'], dS=c[k]['sharpe'] - bb[k]['sharpe'],
                              CAGR=c[k]['CAGR'], maxDD=c[k]['maxDD'], sharpe=c[k]['sharpe']) for k in WIN}
        bc, bs = bear(cb), bear(base)
        o[f'w{w}']['bears_dM'] = {k: bc[k]['mdd'] - bs[k]['mdd'] for k in BEARS}
    o['short_bears'] = bear(s)
    return o


def med(v):
    v = np.array(v, float)
    return dict(median=float(np.median(v)), min=float(v.min()), max=float(v.max()), n_pos=int((v > 1e-12).sum()))


def get(E, *ks):
    out = []
    for e in E:
        x = e
        for k in ks:
            x = x[k]
        out.append(x)
    return out


# ---------------------------------------------------------------- 可融券（自己寫）、平盤規則
def elig_panels():
    has = P.has
    first = np.where(has.any(0), has.argmax(0), P.T)
    rr = np.arange(P.T)[:, None]
    PROXY = ((first[None, :] == 0) | (rr - first[None, :] >= 126)) & (rr >= first[None, :])
    fs = sorted(glob.glob(str(REPO / 'raw' / 'tsd_extra' / 'margin_twse' / '20*' / '*.parquet')))
    m = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'note']) for f in fs])
    m['date'] = pd.to_datetime(m['date'])
    m = m[~m['note'].fillna('').str.contains('X')]
    di = pd.Series(np.arange(P.T), index=IDX); ci = pd.Series(np.arange(P.N), index=list(P.COLS))
    m = m[m['date'].isin(di.index) & m['code'].isin(ci.index)]
    REAL = np.zeros((P.T, P.N), bool)
    REAL[di[m['date']].to_numpy(), ci[m['code']].to_numpy()] = True
    t15 = int(np.searchsorted(IDX.values, np.datetime64('2015-01-05')))
    E = PROXY.copy(); E[t15:] = REAL[t15:]
    return E, PROXY, REAL, t15, len(fs)


BAN_SPANS = (('2007-01-01', '2013-09-22'), ('2015-08-25', '2015-12-31'), ('2020-03-19', '2020-06-30'))
BAN = np.zeros(P.T, bool)
for a, b in BAN_SPANS:
    BAN |= (IDX >= pd.Timestamp(a)) & (IDX <= pd.Timestamp(b))
LDU = LD3.copy()
alt = np.where(np.isfinite(REF), np.maximum(LD3, REF - 1e-6), LD3)
LDU[BAN] = alt[BAN]
del alt

# ---------------------------------------------------------------- 主程式
RT = T.surge_rt('B2')
SH = range(20)
ROWS = {s: build_rows(RT, s, U) for s in SH}
log('rows built', len(ROWS[0]), min(ROWS[0]), max(ROWS[0]))
OUT = {}
b3 = BASE['v3']


def variant(name, rows_d, LU, LD, base, borrow=0.02, cm=1.0, keep=False):
    E, navs, trs = [], {}, {}
    for s in SH:
        nav, tr = short_account(rows_d[s], LU, LD, borrow=borrow, cm=cm)
        E.append(eval_path(nav, base))
        if keep or s == 0:
            navs[s] = nav; trs[s] = tr
    log('variant', name, 'done')
    return E, navs, trs


def summ(E):
    o = {}
    for k in ('TR', 'VA', 'FULL', 'S1', 'S2', 'X08', 'D05'):
        o[k] = dict(short=med(get(E, 'short', k, 'CAGR')), dC03=med(get(E, 'w0.3', k, 'dC')), dM03=med(get(E, 'w0.3', k, 'dM')),
                    dS03=med(get(E, 'w0.3', k, 'dS')), dC05=med(get(E, 'w0.5', k, 'dC')), dM05=med(get(E, 'w0.5', k, 'dM')))
    o['bears_short'] = {k: med(get(E, 'short_bears', k, 'seg_ret')) for k in BEARS}
    o['bears_dM03'] = {k: med(get(E, 'w0.3', 'bears_dM', k)) for k in BEARS}
    return o


Em, navm, trm = variant('main', ROWS, LU3, LD3, b3, keep=True)
OUT['main'] = summ(Em)
# 判定
n = lambda v: int((np.array(v) > 1e-12).sum())
vtr = get(Em, 'short', 'TR', 'CAGR'); dstr = get(Em, 'w0.3', 'TR', 'dS')
vva = get(Em, 'short', 'VA', 'CAGR'); dsva = get(Em, 'w0.3', 'VA', 'dS'); dmva = get(Em, 'w0.3', 'VA', 'dM')
vfu = get(Em, 'short', 'FULL', 'CAGR'); dsfu = get(Em, 'w0.3', 'FULL', 'dS')
bm = {k: float(np.median(get(Em, 'w0.3', 'bears_dM', k))) for k in BEARS}
nb = sum(v > 1e-12 for v in bm.values()); nb6 = sum(v > 1e-12 for k, v in bm.items() if k != '2008')
Eb = {}
for bw in (0.0, 0.01, 0.03, 0.05):
    Eb[bw], nv, _ = variant(f'borrow{bw}', ROWS, LU3, LD3, b3, borrow=bw)
    OUT[f'borrow{int(bw * 100)}'] = summ(Eb[bw])
v4 = float(np.median(get(Eb[0.03], 'short', 'VA', 'CAGR')))
OUT['verdict'] = dict(T=bool(np.median(vtr) > 1e-12 and n(dstr) >= 14), V1=n(vva) >= 15, V2=n(dsva) >= 15, V3=bool(np.median(dmva) >= -0.02),
                      V4=v4 > 1e-12, F=bool(np.median(vfu) > 1e-12 and n(dsfu) >= 15), B=bool(nb >= 5 and nb6 >= 4),
                      nums=dict(T_med=float(np.median(vtr)), T_n=n(dstr), V1_n=n(vva), V2_n=n(dsva), V3_med=float(np.median(dmva)), V4_med=v4,
                                F_med=float(np.median(vfu)), F_n=n(dsfu), bears=bm, nb=nb, nb6=nb6))
# 成本 ×2（手續費、稅、XSLIP、融券手續費 ×2；半跳動點不變）
Ex, _, _ = variant('x2', ROWS, LU3, LD3, BASE['x2'], cm=2.0)
OUT['cost_x2'] = summ(Ex)
Ez, _, _ = variant('gross', ROWS, LU3, LD3, b3, borrow=0.0, cm=0.0)
OUT['gross'] = summ(Ez)
# E 可融券
ELIG, PROXY, REAL, t15, nf = elig_panels()
UE = U & ELIG
ROWS_E = {s: build_rows(RT, s, UE) for s in SH}
Ee, _, _ = variant('elig', ROWS_E, LU3, LD3, b3)
OUT['elig'] = summ(Ee)
# U 平盤
Eu, navu, tru = variant('uptick', ROWS, LU3, LDU, b3, keep=True)
OUT['uptick'] = summ(Eu)
viol = sum(1 for s in SH for r in tru[s].itertuples() if BAN[r.ent_t] and not (O[r.ent_t, r.j] >= REF[r.ent_t, r.j] - 1e-6))
nban = sum(1 for s in SH for r in tru[s].itertuples() if BAN[r.ent_t])
OUT['uptick_check'] = dict(entries_on_ban=nban, violations=viol)
Eeu, _, _ = variant('elig_uptick', ROWS_E, LU3, LDU, b3)
OUT['elig_uptick'] = summ(Eeu)
# v2
T._set_version('v2'); LU2, LD2 = P.LIMUP, P.LIMDN; T._set_version('v3')
Ev2, _, _ = variant('v2', ROWS, LU2, LD2, BASE['v2'])
OUT['v2'] = summ(Ev2)
# MASK
RTm = T.surge_rt('MASK')
ROWS_M = {s: build_rows(RTm, s, U) for s in SH}
Emk, _, _ = variant('mask', ROWS_M, LU3, LD3, b3)
OUT['mask'] = summ(Emk)
# 原切法對帳
taO = int(np.flatnonzero(IDX < pd.Timestamp('2016-02-01'))[-1]); tbO = int(np.flatnonzero(IDX < pd.Timestamp('2022-01-01'))[-1])
rc = []
for s in SH:
    rows_o = {k: v for k, v in ROWS[s].items() if k > taO}
    nav, _ = short_account(rows_o, LU3, LD3, ta=taO)
    yrs = (IDX[TE] - IDX[tbO]).days / 365.25
    rc.append(float((nav[TE] / nav[tbO]) ** (1 / yrs) - 1))
OUT['recon'] = dict(start=str(IDX[taO].date()), valid_from=str(IDX[tbO].date()), med=med(rc))
log('recon', OUT['recon'])

# ---------------------------------------------------------------- 主路徑描述
s0 = ser(navm[0]); cb0 = overlay(b3, s0, 0.3); cb05 = overlay(b3, s0, 0.5)
OUT['main_path'] = dict(short={k: stats(s0, k) for k in WIN}, w03={k: stats(cb0, k) for k in WIN}, w05={k: stats(cb05, k) for k in WIN},
                        base={k: stats(b3, k) for k in WIN}, bears_short=bear(s0), bears_w03=bear(cb0), bears_base=bear(b3))
ye = s0.groupby(s0.index.year).last(); prev = s0.iloc[0]; yr = {}
for y, v in ye.items():
    yr[int(y)] = float(v / prev - 1); prev = v
OUT['main_path']['yearly_short'] = yr
lr = np.log(s0 / s0.shift(1)).fillna(0)
inb = np.zeros(len(lr), bool)
for a, b in BEARS.values():
    inb |= (lr.index >= pd.Timestamp(a)) & (lr.index <= pd.Timestamp(b))
OUT['main_path']['logret'] = dict(total=float(lr.sum()), in_bears=float(lr[inb].sum()), outside=float(lr[~inb].sum()),
                                  by_year={int(y): float(v) for y, v in lr.groupby(lr.index.year).sum().items()})
# 水下期
uw = {}
for k, (a, b) in BEARS.items():
    seg = b3.loc[a:b]; trd = seg.idxmin()
    pk = b3.loc[:trd].idxmax(); pv = b3.loc[pk]
    aft = b3.loc[pk:]; rec = aft[aft >= pv].index
    rec = rec[1] if len(rec) > 1 else None
    span = b3.loc[pk:rec] if rec is not None else b3.loc[pk:]
    dep = float(span.min() / pv - 1)
    sr = []; dd = []
    for s in SH:
        x = ser(navm[s]).loc[pk:rec] if rec is not None else ser(navm[s]).loc[pk:]
        sr.append(float(x.iloc[-1] / x.iloc[0] - 1))
        c = overlay(b3, ser(navm[s]), 0.3); c = c.loc[pk:rec] if rec is not None else c.loc[pk:]
        dd.append(float((c / c.cummax() - 1).min()) - dep)
    uw[k] = dict(peak=str(pk.date()), trough=str(span.idxmin().date()), rec=str(rec.date()) if rec is not None else None, depth=dep,
                 short_ret=med(sr), combo_dd_diff=med(dd))
OUT['underwater'] = uw
# 交易
tr = trm[0].copy(); tr['code'] = [str(P.COLS[j]) for j in tr['j']]; tr['ent'] = [str(IDX[t].date()) for t in tr['ent_t']]; tr['exit'] = [str(IDX[t].date()) for t in tr['exit_t']]
tsrt = tr.sort_values('ret')
OUT['trades'] = dict(n=int(len(tr)), win=float((tr['ret'] > 0).mean()), mean=float(tr['ret'].mean()), median=float(tr['ret'].median()),
                     n_stocks=int(tr['code'].nunique()), why=tr['why'].value_counts().to_dict(),
                     worst5=tsrt.head(5)[['code', 'ent', 'exit', 'ret']].to_dict('records'), best5=tsrt.tail(5)[['code', 'ent', 'exit', 'ret']].to_dict('records'),
                     top5pct=float(tsrt.tail(len(tr) // 20)['ret'].clip(lower=0).sum() / tr['ret'].clip(lower=0).sum()))
trace = []
short_account(ROWS[0], LU3, LD3, trace=trace)
dfc = pd.DataFrame(trace, columns=['kind', 'j', 't'])
OUT['exec_trace'] = dict(counts=dfc['kind'].value_counts().to_dict(),
                         defer_cover=[(str(P.COLS[j]), str(IDX[t].date())) for k, j, t in trace if k == 'defer_cover'],
                         block_entry=[(str(P.COLS[j]), str(IDX[t].date())) for k, j, t in trace if k == 'block_entry'],
                         noopen=[(str(P.COLS[j]), str(IDX[t].date())) for k, j, t in trace if k == 'noopen'])
# E 校準
picks = [(k, j) for k, v in ROWS[0].items() if k >= t15 for j in v]
OUT['elig_cal'] = dict(n_files=nf, picks_2015=len(picks), real_no=int(sum(not REAL[k, j] for k, j in picks)),
                       proxy_yes_real_no=int(sum(PROXY[k, j] and not REAL[k, j] for k, j in picks)),
                       pre2015=int(sum(len(v) for k, v in ROWS[0].items() if k < t15)),
                       pre2015_proxy_no=int(sum(not PROXY[k, j] for k, v in ROWS[0].items() if k < t15 for j in v)))
# 與研究員 nav 檔逐日比
nk = pd.read_csv(HERE.parent / 'nav_k1_paths.csv.gz', index_col=0, parse_dates=True)
OUT['vs_researcher_paths_maxabs'] = {f's{s}': float(np.nanmax(np.abs(ser(navm[s]).round(6).to_numpy() - nk[f's{s}'].to_numpy()))) for s in SH}
nm = pd.read_csv(HERE.parent / 'nav_main.csv.gz', index_col=0, parse_dates=True)
OUT['vs_researcher_main'] = dict(uptick=float(np.nanmax(np.abs(ser(navu[0]).to_numpy() - nm['K1_short_uptick'].to_numpy()))),
                                 combo03=float(np.nanmax(np.abs(cb0.to_numpy() / nm['K1_combo_w0.3'].to_numpy() - 1))),
                                 base=float(np.nanmax(np.abs(b3.to_numpy() - nm['base_v3'].to_numpy()))))
# 事件逐日（給 m2 用）：存交易表
tr.to_csv(HERE / 'm1_trades_s0.csv', index=False)
OUT['runtime_s'] = round(time.time() - t00); OUT['maxrss_mb'] = rss()
(HERE / 'm1_out.json').write_text(json.dumps(OUT, ensure_ascii=False, indent=1, default=str))
log('done')
