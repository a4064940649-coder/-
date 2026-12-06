#!/usr/bin/env python3
"""MON-34 獨立重算用的資料載入與引擎（不 import swinglib／run.py／cslib／longlib）。只讀原始檔。python3 -I -B。
依 PREREG.txt 文字自行實作：除權息修正、含息報酬、漲跌停、股池、E／T 訊號、日頻帳戶引擎（0050 閒置）、成績。"""
import glob, math
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection'); RAW = RS / 'raw'; AG = RS / 'agents'
CACHE = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont')
END = pd.Timestamp('2026-10-22'); START = pd.Timestamp('2014-04-30')


def tick(p):
    p = np.asarray(p, float)
    out = np.full(p.shape, 5.0)
    out = np.where(p < 1000, 1.0, out); out = np.where(p < 500, 0.5, out); out = np.where(p < 100, 0.1, out)
    out = np.where(p < 50, 0.05, out); out = np.where(p < 10, 0.01, out)
    return out


def load_price():
    z = np.load(CACHE / 'panel_cs.npz', allow_pickle=False)
    idx = pd.DatetimeIndex(z['IDX']); k = idx <= END
    P = dict(IDX=idx[k], COLS=z['COLS'].astype(str))
    for a in ('O', 'C', 'VOL', 'AMT', 'CHG', 'MK'):
        P[a] = z[a][k].astype(float) if a != 'MK' else z[a][k]
    T, N = P['C'].shape
    ci = {c: j for j, c in enumerate(P['COLS'])}; di = {d: i for i, d in enumerate(P['IDX'])}
    C, CHG, MK = P['C'], P['CHG'].copy(), P['MK']
    traded = np.isfinite(C) & (C > 0)
    lastC = pd.DataFrame(np.where(traded, C, np.nan)).ffill().to_numpy()
    pc = np.empty_like(lastC); pc[0] = np.nan; pc[1:] = lastC[:-1]
    chg0 = np.nan_to_num(CHG) == 0
    # 除權息（TWT49U，四碼普通股）
    fr = [pd.read_csv(f, dtype={'code': str}) for f in sorted(glob.glob(str(RAW / 'twt49u/twse-exright/*/*.csv.gz')))]
    ex = pd.concat(fr); ex['date'] = pd.to_datetime(ex['date'])
    ex = ex[ex['code'].str.match(r'^[1-9]\d{3}$')].drop_duplicates(['date', 'code'], keep='last')
    ex = ex[ex['code'].isin(ci) & ex['date'].isin(di)]
    XR = np.full((T, N), np.nan); XR[ex['date'].map(di).values, ex['code'].map(ci).values] = ex['ref_price'].values
    onx = np.isfinite(XR) & (MK == 1)
    m1 = onx & traded & chg0
    ref1 = XR.copy()
    with np.errstate(invalid='ignore', divide='ignore'):
        bad = m1 & ((C / XR < 0.899) | (C / XR > 1.101))
    ref1[bad] = pc[bad]
    CHG[m1] = C[m1] - ref1[m1]
    prevtr = np.zeros_like(traded); prevtr[1:] = traded[:-1]
    with np.errstate(invalid='ignore', divide='ignore'):
        m2 = traded & np.isfinite(pc) & chg0 & (np.abs(C - pc) > 1e-9) & ~onx & ~prevtr & (MK == 1) & (np.abs(C / pc - 1) <= 0.105)
    CHG[m2] = C[m2] - pc[m2]
    # 減資恢復買賣
    rd = pd.read_csv(RAW / 'twse_reduce/twse_reduce_events.csv', dtype={'code': str}); rd['date'] = pd.to_datetime(rd['date'])
    rd['ref_price'] = pd.to_numeric(rd['ref_price'], errors='coerce'); rd = rd.drop_duplicates(['date', 'code'], keep='last')
    rd = rd[rd['ref_price'] > 0]
    nred = 0
    for d, c, r in zip(rd['date'], rd['code'], rd['ref_price']):
        if d in di and c in ci:
            t, j = di[d], ci[c]
            if MK[t, j] == 1 and traded[t, j]:
                CHG[t, j] = C[t, j] - r; nred += 1
    ref = C - CHG; ref[~(ref > 0)] = np.nan
    with np.errstate(invalid='ignore', divide='ignore'):
        R = C / ref - 1
    R[np.abs(R) > 0.5] = np.nan
    with np.errstate(invalid='ignore', divide='ignore'):
        R = np.where(np.isfinite(R), R, np.where(traded, C / pc - 1, 0.0))
    R[~np.isfinite(R)] = 0.0
    REF = np.where(np.isfinite(ref), ref, pc)
    lim = np.where((P['IDX'] < pd.Timestamp('2015-06-01'))[:, None], 0.07, 0.10)
    up = REF * (1 + lim); dn = REF * (1 - lim)
    LU = np.floor(up / tick(up) + 1e-9) * tick(up); LD = np.ceil(dn / tick(dn) - 1e-9) * tick(dn)
    P.update(traded=traded, lastC=lastC, pc=pc, R=R, G=np.cumprod(1 + R, 0), REF=REF, LU=LU, LD=LD, ci=ci, di=di,
             n_m1=int(m1.sum()), n_bad=int(bad.sum()), n_m2=int(m2.sum()), n_red=nred, XR=XR)
    return P


def load_0050(P):
    s = pd.read_csv(AG / 's75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv', parse_dates=['date']).set_index('date')['adj']
    EC = s.reindex(P['IDX'].union(s.index)).ffill().reindex(P['IDX']).values
    e = pd.read_csv(CACHE / 'e50_ohlc.csv', parse_dates=['date']).set_index('date').reindex(P['IDX'])
    rat = (e['open'] / e['close']).values
    prev = np.r_[np.nan, EC[:-1]]
    EO = np.where(np.isfinite(rat), EC * rat, prev)
    return EC, EO, e['open'].values


def universe(P):
    T, N = P['C'].shape; IDX, ci, di = P['IDX'], P['ci'], P['di']
    codes = pd.Series(P['COLS'])
    common = (codes.str.match(r'^[1-9]\d{3}$') & ~codes.str.startswith('91')).values
    zi = np.load(CACHE / 'innov.npz'); assert (zi['COLS'].astype(str) == P['COLS']).all()
    innov = zi['A'].astype(bool)[:T]
    amt0 = np.where(P['traded'] & np.isfinite(P['AMT']), P['AMT'], 0.0)
    a60 = pd.DataFrame(amt0).rolling(60).mean().values
    nbar = np.cumsum(P['MK'] > 0, 0)
    with np.errstate(invalid='ignore'):
        U = (P['MK'] == 1) & common[None] & ~innov & P['traded'] & (P['C'] >= 10) & (a60 >= 3e7) & (nbar >= 120)
    # 處置：公告日起至處置迄日
    d = pd.read_csv(RAW / 'ext_ownership/upstream_tsd/data/meta/disposal.csv.gz', dtype={'stock_id': str})
    d = d[(d['market'] == 'twse') & d['stock_id'].isin(ci)].dropna(subset=['announce_date', 'start_date', 'end_date'])
    iv = IDX.values; X = np.zeros((T, N), bool)
    for c, a, s, e in zip(d['stock_id'], d['announce_date'], d['start_date'], d['end_date']):
        ia = np.searchsorted(iv, np.datetime64(pd.Timestamp(a)), 'left'); ie = np.searchsorted(iv, np.datetime64(pd.Timestamp(e)), 'right')
        i0 = np.searchsorted(iv, np.datetime64(pd.Timestamp(s)), 'left')
        X[min(ia, i0):ie, ci[c]] = True
    fd = pd.concat([pd.read_parquet(f, columns=['date', 'code']) for f in sorted(glob.glob(str(RAW / 'tsd_extra/fulldelivery_twse/*/*.parquet')))])
    fd['date'] = pd.to_datetime(fd['date']); fd['code'] = fd['code'].astype(str); fd = fd[fd['code'].isin(ci) & fd['date'].isin(di)]
    F = np.zeros((T, N), bool); F[fd['date'].map(di).values, fd['code'].map(ci).values] = True
    F2 = F.copy(); F2[:-1] |= F[1:]
    return U & ~X & ~F2, amt0


def events(P):
    ci, IDX = P['ci'], P['IDX']
    f = pd.read_parquet(AG / 'o_pead_margin_surprise_low_attention/data/fin_long.parquet', columns=['code', 'y', 'q', 'eps_s'])
    f['code'] = f['code'].astype(str); f = f[f['code'].isin(ci)]
    fd = pd.concat([pd.read_parquet(x, columns=['code', 'year', 'season', 'doc_type', 'uploaded_at']) for x in sorted(glob.glob(str(RAW / 'tsd_extra/filing_dates/*/*.parquet')))])
    fd['code'] = fd['code'].astype(str); fd = fd[~fd['doc_type'].astype(str).str.contains('英文')]
    first = fd.sort_values('uploaded_at').groupby(['code', 'year', 'season']).head(1).rename(columns={'year': 'y', 'season': 'q'})
    pv = f.copy(); pv['y'] += 1; pv = pv.rename(columns={'eps_s': 'eps4'})
    ev = f.merge(pv, on=['code', 'y', 'q']).merge(first, on=['code', 'y', 'q'])
    ev = ev.dropna(subset=['eps_s', 'eps4', 'uploaded_at'])
    ud = pd.to_datetime(ev['uploaded_at']).dt.normalize().values
    ev['s'] = np.searchsorted(IDX.values, ud, 'right'); ev['u0'] = ev['s'] - 1
    ev = ev[(ev['s'] < len(IDX)) & (ev['u0'] >= 1)].copy()
    ev['j'] = ev['code'].map(ci)
    G = P['G']
    ev['ear'] = G[ev['s'].values, ev['j'].values] / G[ev['u0'].values - 1, ev['j'].values] - 1
    ev['px'] = P['C'][ev['s'].values, ev['j'].values]
    ev['sue'] = (ev['eps_s'] - ev['eps4']) / ev['px']
    return ev.reset_index(drop=True)


def sig_E(P, U, ev):
    T, N = P['C'].shape
    ok = (ev['eps_s'] > 0) & (ev['sue'] >= 0.005) & (ev['ear'] > 0) & np.isfinite(ev['sue'])
    ok &= U[ev['s'].values, ev['j'].values]
    e = ev[ok].sort_values('sue')
    S = np.zeros((T, N), bool); K = np.full((T, N), np.nan)
    S[e['s'].values, e['j'].values] = True; K[e['s'].values, e['j'].values] = e['sue'].values
    return S, K


def load_inst(P):
    fs = sorted(glob.glob(str(RAW / 'tsd_extra/inst_twse_early/*/*.parquet'))) + sorted(glob.glob(str(RAW / 'tsd_extra/inst_twse/*/*.parquet')))
    d = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'foreign', 'trust']) for f in fs])
    d['date'] = pd.to_datetime(d['date']); d['code'] = d['code'].astype(str)
    d = d.groupby(['date', 'code'])[['foreign', 'trust']].sum().reset_index()
    d = d[d['code'].isin(P['ci']) & d['date'].isin(P['di'])]
    T, N = P['C'].shape
    FO = np.zeros((T, N)); TR = np.zeros((T, N))
    ii, jj = d['date'].map(P['di']).values, d['code'].map(P['ci']).values
    FO[ii, jj] = d['foreign'].values; TR[ii, jj] = d['trust'].values
    return FO, TR, d['date'].min()


def sig_T(P, U, TR, first):
    vol0 = np.where(P['traded'] & np.isfinite(P['VOL']), P['VOL'], 0.0)
    r = lambda a, n: pd.DataFrame(a).rolling(n).sum().values
    v5, t5, n5 = r(vol0, 5), r(TR, 5), r((TR > 0).astype(float), 5)
    av = (P['IDX'] >= first).astype(float)
    av5 = pd.Series(av).rolling(5).sum().values >= 5
    G = P['G']; ma20 = pd.DataFrame(G).rolling(20).mean().values
    g5 = np.full(G.shape, np.nan); g5[5:] = G[:-5]
    with np.errstate(invalid='ignore', divide='ignore'):
        ratio = np.where(v5 > 0, t5 / v5, np.nan)
        S = U & av5[:, None] & (ratio >= 0.05) & (n5 >= 4) & (TR > 0) & (G >= ma20) & (G / g5 - 1 <= 0.10)
    return S, ratio


FEE, TAX, MINF, ETAX, XS = 0.001425 * 0.28, 0.003, 20.0, 0.001, 0.003


def run(P, E50, S, K, H, stop, cap=1e6, cm=1.0, slots=10):
    EC, EO, Eraw = E50
    IDX = P['IDX']; T = len(IDX); t0 = int(np.where(IDX == START)[0][0])
    O, C, R, REF, AMT, MK, LU, LD = P['O'], P['lastC'], P['R'], P['REF'], P['AMT'], P['MK'], P['LU'], P['LD']
    fee, tax, mf, xs = FEE * cm, TAX * cm, MINF * cm, XS * cm
    oddt = int(np.searchsorted(IDX.values, np.datetime64('2020-10-26')))
    e50 = cap; cash = 0.0; book = {}; trades = []; nav = {IDX[t0]: cap}
    for t in range(t0 + 1, T):
        rp = Eraw[t] if (np.isfinite(Eraw[t]) and Eraw[t] > 0) else 100.0
        es = 0.5 * cm * (0.01 if rp < 50 else 0.05) / rp
        e50 = e50 * EO[t] / EC[t - 1]
        out_today = set()
        for j in list(book):
            b = book[j]
            if MK[t, j] == 0 and MK[t:, j].sum() == 0:
                cash += b['val']; trades.append((j, b['et'], t, b['paid'], b['got'] + b['val'], 'delist')); out_today.add(j); del book[j]; continue
            if not b['exit']:
                continue
            o = O[t, j]
            if not (o > 0) or o <= LD[t, j] + 1e-9:
                continue
            vo = b['val'] * o / REF[t, j]
            part = 1.0
            if np.isfinite(AMT[t, j]) and vo > 0.05 * AMT[t, j]:
                part = 0.05 * AMT[t, j] / vo
            s = 0.5 * cm * tick(o) / o + xs
            g = vo * part * (1 - s)
            f = max(mf, g * fee) if cm > 0 else 0.0
            net = max(g - f - g * tax, 0.0)
            cash += net; out_today.add(j)
            if part >= 1.0:
                trades.append((j, b['et'], t, b['paid'], b['got'] + net, b['why'])); del book[j]
            else:
                b['got'] += net; b['val'] *= 1 - part
        cands = [j for j in np.flatnonzero(S[t - 1]) if j not in book and j not in out_today]
        if cands:
            cands.sort(key=lambda j: (-(K[t - 1, j] if np.isfinite(K[t - 1, j]) else -1e18), P['COLS'][j]))
            eq = cash + e50 + sum(b['val'] * (O[t, k] / REF[t, k] if O[t, k] > 0 else 1.0) for k, b in book.items())
            tgt = eq / slots
            room = cash + e50 * (1 - es - fee - ETAX * cm)
            nfree = slots - len(book)
            for j in cands:
                if nfree <= 0:
                    break
                o = O[t, j]
                if not (o > 0) or o >= LU[t, j] - 1e-9:
                    continue
                s = 0.5 * cm * tick(o) / o + xs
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
                        n = mx
                        if n <= 0:
                            continue
                f = max(mf, n * px * fee) if cm > 0 else 0.0
                paid = n * px + f
                if paid > room + 1e-6:
                    continue
                room -= paid; cash -= paid
                book[j] = dict(val=n * o, buy=n * o, et=t, paid=paid, exit=False, why='', got=0.0, fresh=True)
                nfree -= 1
        if cash < 0:
            e50 -= -cash / (1 - es - fee - ETAX * cm); cash = 0.0
        elif cash > 0:
            e50 += cash * (1 - es - fee); cash = 0.0
        e50 *= EC[t] / EO[t]
        sv = 0.0
        for j, b in book.items():
            b['val'] = b['val'] * C[t, j] / O[t, j] if b['fresh'] else b['val'] * (1 + R[t, j]); b['fresh'] = False
            sv += b['val']
        nav[IDX[t]] = e50 + sv
        for j, b in book.items():
            if b['exit']:
                continue
            if t - b['et'] + 1 >= H:
                b['exit'] = True; b['why'] = 'time'
            elif b['val'] <= b['buy'] * (1 - stop):
                b['exit'] = True; b['why'] = 'stop'
    for j, b in book.items():
        trades.append((j, b['et'], T - 1, b['paid'], b['got'] + b['val'], 'open_end'))
    tr = pd.DataFrame(trades, columns=['j', 'et', 'xt', 'paid', 'got', 'why'])
    tr['code'] = P['COLS'][tr['j'].values]; tr['ent_date'] = IDX[tr['et'].values]; tr['exit_date'] = IDX[tr['xt'].values]
    tr['pnl'] = tr['got'] - tr['paid']; tr['ret'] = tr['got'] / tr['paid'] - 1
    return pd.Series(nav), tr


def stats(nav, a, b):
    nav = nav.dropna()
    a0 = pd.Timestamp(a + '-01'); b1 = pd.Period(b, 'M').to_timestamp(how='end')
    w = nav[(nav.index >= a0) & (nav.index <= b1)]
    pre = nav[nav.index < a0]
    s = pd.concat([pre.iloc[-1:], w]) if len(pre) else w
    r = s.pct_change().dropna(); g = (1 + r).prod()
    dd = (s / s.cummax() - 1).min()
    return dict(CAGR=g ** (245 / len(r)) - 1, MDD=dd, sharpe=r.mean() / r.std() * math.sqrt(245), n=len(r),
                skew=float(r.skew()), kurt=float(r.kurt() + 3))


def dsr(sr, n, ntr, sk, ku, var=0.25):
    """Bailey & López de Prado DSR，年化 Sharpe 變異 var（每期換算）。自行實作。"""
    from statistics import NormalDist
    nd = NormalDist(); g = 0.5772156649
    sd = math.sqrt(var / 245)                     # 每日 Sharpe 標準差
    emax = sd * ((1 - g) * nd.inv_cdf(1 - 1 / ntr) + g * nd.inv_cdf(1 - 1 / (ntr * math.e))) if ntr > 1 else 0.0
    srd = sr / math.sqrt(245)
    den = math.sqrt(max(1 - sk * srd + (ku - 1) / 4 * srd ** 2, 1e-12))
    return nd.cdf((srd - emax) * math.sqrt(n - 1) / den)
