#!/usr/bin/env python3
"""MON-38：資料載入（逐字取自監控組 MON-34 的 agents/swing01/monitor/mlib.py 之 tick／load_price／load_0050／universe；
那是監控員自寫、不 import 研究程式的版本，MON-34 已用它把 swing01 六格淨值重算到 ≤1.3e-7）。不 import uslib／run.py／cslib／longlib。python3 -I -B"""
import glob, math
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection'); RAW = RS / 'raw'; AG = RS / 'agents'
CACHE = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont')
END = pd.Timestamp('2026-10-22')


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
