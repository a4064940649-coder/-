#!/usr/bin/env python3
"""MON-38 自寫：美股對齊報酬、牽動統計、訊號、日頻帳戶引擎（含續抱）、成績與 DSR。只依 PREREG.txt 文字寫；不 import uslib／run.py／cslib／longlib。python3 -I -B
資料載入用 mlib38_data.py（取自監控組 MON-34 自寫版）。"""
import math
from statistics import NormalDist
import sys
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parent))
import numpy as np, pandas as pd
from mlib38_data import tick, load_price, load_0050, universe, RAW, AG, END

T_START = pd.Timestamp('2007-12-31')
ODD = pd.Timestamp('2020-10-26')
FEE, TAX, MINF, ETAX, XS = 0.001425 * 0.28, 0.003, 20.0, 0.001, 0.003
TRAIN = ('2008-01', '2019-04'); VALID = ('2019-05', '2026-10'); FULL = ('2008-01', '2026-10')


def us_closes(ser):
    b = pd.read_csv(RAW / f'ext_usmkt/tables/best/{ser}.csv.gz', usecols=['date', 'close'])
    return pd.Series(b['close'].values.astype(float), index=pd.to_datetime(b['date'])).dropna().sort_index()


def us_ret_mine(IDX, px):
    """自建對齊（不讀對齊表）：台股日 D 可用的最新美股收盤＝美股日期 < D 的最後一筆（美股 D−1 日 16:00 ET＝台北 D 日 04:00／05:00，早於 09:00 開盤；
    台股 13:30 收盤時美股 D 日尚未開盤）。u[D]＝收盤(last<D) ÷ 收盤(last<前一台股日) − 1；兩者同一天 → 0。"""
    d = px.index.values
    k1 = np.searchsorted(d, IDX.values, 'left') - 1               # 嚴格小於 D 的最後一筆
    prevD = np.r_[np.datetime64('1900-01-01'), IDX.values[:-1]]
    k0 = np.searchsorted(d, prevD, 'left') - 1
    c1 = px.values[k1]; c0 = px.values[np.maximum(k0, 0)]
    u = np.where(k1 > k0, c1 / c0 - 1, 0.0)
    u[0] = 0.0
    return u, pd.DatetimeIndex(d[k1]), pd.DatetimeIndex(d[np.maximum(k0, 0)]), (k1 - k0)


def link(P, u, w=240, nmin=180):
    """過去 w 個台股日（含 t）中該股有成交的日子，R 對 u 的單變數迴歸 β 與相關（pandas rolling 寫法）。"""
    M = (P['traded'] & (P['MK'] > 0)).astype(float)
    r = np.where(M > 0, P['R'], 0.0); x = u[:, None] * M
    rs = lambda a: pd.DataFrame(a).rolling(w, min_periods=w).sum().values
    n = rs(M); sx = rs(x); sr = rs(r); sxx = rs(x * x); srr = rs(r * r); sxr = rs(x * r)
    with np.errstate(invalid='ignore', divide='ignore'):
        cxx = sxx - sx * sx / n; crr = srr - sr * sr / n; cxr = sxr - sx * sr / n
        b = cxr / cxx; c = cxr / np.sqrt(cxx * crr)
    bad = ~(np.isfinite(b) & np.isfinite(c) & (n >= nmin) & (cxx > 0) & (crr > 0))
    b[bad] = np.nan; c[bad] = np.nan
    return b, c, n


def pctrank(c, U, kmin=20):
    out = np.full(c.shape, np.nan); nsmall = 0
    for t in range(c.shape[0]):
        m = U[t] & np.isfinite(c[t]); k = m.sum()
        if k < kmin:
            nsmall += 1; continue
        out[t, m] = pd.Series(c[t, m]).rank(method='average').values / k
    return out, nsmall


def signals(P, U, b, cp, u, K, need_up=True, beta0=False, top=40):
    G = P['G']; T, N = G.shape
    UK = pd.Series(np.log1p(u)).rolling(K, min_periods=K).sum().pipe(np.expm1).values
    RK = np.full((T, N), np.nan); RK[K:] = G[K:] / G[:-K] - 1
    with np.errstate(invalid='ignore'):
        L = U & (b > 0) & (cp >= 0.70)
        gap = -RK if beta0 else b * UK[:, None] - RK
        ok = L & (gap > 0)
        if need_up:
            ok &= (UK > 0)[:, None]
    S = np.zeros((T, N), bool); KK = np.full((T, N), np.nan)
    for t in range(T):
        js = np.flatnonzero(ok[t])
        if not len(js):
            continue
        g = gap[t, js]
        o = sorted(range(len(js)), key=lambda i: (-g[i], js[i]))[:top]
        S[t, js[o]] = True; KK[t, js[o]] = g[o]
    return S, KK, UK, RK, gap, L


def run(P, E50, S, K, H=20, cap=1e7, cm=1.0, slots=20, ban=None, ext=True):
    EC, EO, Eraw = E50
    if ban is not None:
        S = S & ~ban
    IDX = P['IDX']; T = len(IDX); t0 = int(np.where(IDX == T_START)[0][0])
    O, C, R, REF, AMT, MK, LU, LD = P['O'], P['lastC'], P['R'], P['REF'], P['AMT'], P['MK'], P['LU'], P['LD']
    fee, tax, mf, xs = FEE * cm, TAX * cm, MINF * cm, XS * cm
    oddt = int(np.searchsorted(IDX.values, np.datetime64(ODD)))
    e50 = cap; cash = 0.0; book = {}; trades = []; nav = np.full(T, np.nan); nav[t0] = cap
    cnt = dict(buy=0, limup=0, cap=0, defer_dn=0, defer_no=0, partial=0, ext=0)
    for t in range(t0 + 1, T):
        rp = Eraw[t] if (np.isfinite(Eraw[t]) and Eraw[t] > 0) else 100.0
        es = 0.5 * cm * (0.01 if rp < 50 else 0.05) / rp
        e50 *= EO[t] / EC[t - 1]
        gone = set()
        for j in list(book):
            bk = book[j]
            if MK[t, j] == 0 and MK[t:, j].sum() == 0:
                cash += bk['val']; trades.append((j, bk['st'], bk['et'], t, bk['paid'], bk['got'] + bk['val'], 'delist', bk['next'])); gone.add(j); del book[j]; continue
            if not bk['exit']:
                continue
            o = O[t, j]
            if not (o > 0):
                cnt['defer_no'] += 1; continue
            if o <= LD[t, j] + 1e-9:
                cnt['defer_dn'] += 1; continue
            vo = bk['val'] * o / REF[t, j]
            part = 1.0
            if np.isfinite(AMT[t, j]) and vo > 0.05 * AMT[t, j]:
                part = 0.05 * AMT[t, j] / vo; cnt['partial'] += 1
            s = 0.5 * cm * float(tick(o)) / o + xs
            g = vo * part * (1 - s)
            f = max(mf, g * fee) if cm > 0 else 0.0
            net = max(g - f - g * tax, 0.0)
            cash += net; gone.add(j)
            if part >= 1.0:
                trades.append((j, bk['st'], bk['et'], t, bk['paid'], bk['got'] + net, 'time', bk['next'])); del book[j]
            else:
                bk['got'] += net; bk['val'] *= 1 - part
        cands = [j for j in np.flatnonzero(S[t - 1]) if j not in book and j not in gone]
        if cands:
            cands.sort(key=lambda j: (-(K[t - 1, j] if np.isfinite(K[t - 1, j]) else -1e18), j))
            eq = cash + e50 + sum(b_['val'] * (O[t, k] / REF[t, k] if O[t, k] > 0 else 1.0) for k, b_ in book.items())
            tgt = eq / slots
            room = cash + e50 * (1 - es - fee - ETAX * cm)
            nfree = slots - len(book)
            for j in cands:
                if nfree <= 0:
                    break
                o = O[t, j]
                if not (o > 0):
                    continue
                if o >= LU[t, j] - 1e-9:
                    cnt['limup'] += 1; continue
                s = 0.5 * cm * float(tick(o)) / o + xs
                px = o * (1 + s)
                n = int(min(tgt, room) / (px * (1 + fee)))
                if t < oddt:
                    n = n // 1000 * 1000
                if n <= 0:
                    continue
                if np.isfinite(AMT[t, j]):
                    mx = int(0.05 * AMT[t, j] / o)
                    if t < oddt:
                        mx = mx // 1000 * 1000
                    if n > mx:
                        n = mx; cnt['cap'] += 1
                        if n <= 0:
                            continue
                f = max(mf, n * px * fee) if cm > 0 else 0.0
                paid = n * px + f
                if paid > room + 1e-6:
                    continue
                room -= paid; cash -= paid; cnt['buy'] += 1
                book[j] = dict(val=n * o, et=t, st=t - 1, ec=t, paid=paid, exit=False, got=0.0, fresh=True, next=0, sh=n, px=o)
                nfree -= 1
        if cash < 0:
            e50 -= -cash / (1 - es - fee - ETAX * cm); cash = 0.0
        elif cash > 0:
            e50 += cash * (1 - es - fee); cash = 0.0
        e50 *= EC[t] / EO[t]
        sv = 0.0
        for j, bk in book.items():
            bk['val'] = bk['val'] * C[t, j] / O[t, j] if bk['fresh'] else bk['val'] * (1 + R[t, j]); bk['fresh'] = False
            sv += bk['val']
        nav[t] = e50 + sv
        if ext:                                   # 續抱：未掛出場單、當天又在訊號名單 → 時間鐘從明日重算
            for j, bk in book.items():
                if not bk['exit'] and S[t, j]:
                    bk['ec'] = t + 1; bk['next'] += 1; cnt['ext'] += 1
        for j, bk in book.items():
            if not bk['exit'] and t - bk['ec'] + 1 >= H:
                bk['exit'] = True
    for j, bk in book.items():
        trades.append((j, bk['st'], bk['et'], T - 1, bk['paid'], bk['got'] + bk['val'], 'open_end', bk['next']))
    tr = pd.DataFrame(trades, columns=['j', 'st', 'et', 'xt', 'paid', 'got', 'why', 'n_ext'])
    tr['code'] = P['COLS'][tr['j'].values]; tr['ent_date'] = IDX[tr['et'].values]; tr['exit_date'] = IDX[tr['xt'].values]
    tr['pnl'] = tr['got'] - tr['paid']; tr['ret'] = tr['got'] / tr['paid'] - 1
    return pd.Series(nav[t0:], index=IDX[t0:]), tr, cnt


def dsr(sr_ann, n, ntr, sk, ku, var=0.25):
    nd = NormalDist(); g = 0.5772156649
    sd = math.sqrt(var / 245)
    emax = sd * ((1 - g) * nd.inv_cdf(1 - 1 / ntr) + g * nd.inv_cdf(1 - 1 / (ntr * math.e)))
    srd = sr_ann / math.sqrt(245)
    den = math.sqrt(max(1 - sk * srd + (ku - 1) / 4 * srd ** 2, 1e-12))
    return nd.cdf((srd - emax) * math.sqrt(n - 1) / den)


def stats(nav, a, b, ntr=4525):
    nav = nav.dropna()
    a0 = pd.Timestamp(a + '-01'); b1 = pd.Period(b, 'M').to_timestamp(how='end')
    w = nav[(nav.index >= a0) & (nav.index <= b1)]; pre = nav[nav.index < a0]
    s = pd.concat([pre.iloc[-1:], w]) if len(pre) else w
    r = s.pct_change().dropna(); g = (1 + r).prod()
    sh = r.mean() / r.std() * math.sqrt(245)
    sk, ku = float(r.skew()), float(r.kurt() + 3)
    return dict(CAGR=g ** (245 / len(r)) - 1, MDD=float((s / s.cummax() - 1).min()), sharpe=float(sh), n=len(r), dsr=dsr(sh, len(r), ntr, sk, ku))
