#!/usr/bin/env python3
"""MON-42：獨立重算 NEW-07（GIFT 內部人贈與申報後買進）。只依 PREREG.txt 文字自寫，不 import new07 的 giftlib／run／evlib_orig_copy，
也不 import cslib（除權息、減資修正規則自寫）；2015-08 前減資恢復日重建參考價取 MON-39 監控員自寫的 rebuilt_mine.csv（資料）。
python3 -I -B mon42_recompute.py → mon42/recompute_*.txt／.csv"""
import glob, json, math, sys
from pathlib import Path
from statistics import NormalDist
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection'); AG = RS / 'agents'; RAW = RS / 'raw'
META = RAW / 'ext_ownership/upstream_tsd/data/meta'
OUT = Path(__file__).resolve().parent
CACHE = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont')
END = pd.Timestamp('2026-10-22'); T_START = pd.Timestamp('2007-12-31'); ODD = pd.Timestamp('2020-10-26'); LIMCUT = pd.Timestamp('2015-06-01')
FEE, TAX, MINFEE, TAXETF, XS = 0.001425 * 0.28, 0.003, 20.0, 0.001, 0.003
SLOTS = 20; CAPPCT = 0.05; ANN = 245
TRAIN = ('2008-01', '2019-03'); VALID = ('2019-04', '2026-10'); FULL = ('2008-01', '2026-10')
NTR = 4563


def tick(p):
    p = np.asarray(p, float)
    return np.select([p < 10, p < 50, p < 100, p < 500, p < 1000], [0.01, 0.05, 0.1, 0.5, 1.0], 5.0)


def lim(ref, pct):
    u = ref * (1 + pct); tu = tick(u); u = np.floor(u / tu + 1e-9) * tu
    d = ref * (1 - pct); td = tick(d); d = np.ceil(d / td - 1e-9) * td
    return u, d


# ------------------------------------------------------------------ 面板（自寫修正）
def panel():
    z = np.load(CACHE / 'panel_cs.npz', allow_pickle=False)
    idx = pd.DatetimeIndex(z['IDX']); k = idx <= END
    IDX = idx[k]; COLS = np.array(z['COLS']).astype(str); T, N = int(k.sum()), len(COLS)
    O, C, AMT, CHG, MK = z['O'][k], z['C'][k], z['AMT'][k], z['CHG'][k].astype(float).copy(), z['MK'][k]
    ci = {c: j for j, c in enumerate(COLS)}; di = {d: i for i, d in enumerate(IDX)}
    has = np.isfinite(C) & (C > 0)
    CF = pd.DataFrame(np.where(has, C, np.nan)).ffill().to_numpy()
    prevC = np.vstack([np.full((1, N), np.nan), CF[:-1]])
    # TWT49U
    fr = [pd.read_csv(f, dtype={'code': str}) for f in sorted(glob.glob(str(RAW / 'twt49u/twse-exright/*/*.csv.gz')))]
    tw = pd.concat(fr, ignore_index=True); tw['date'] = pd.to_datetime(tw['date'])
    tw = tw[tw['code'].str.fullmatch(r'[1-9]\d{3}', na=False)].drop_duplicates(['date', 'code'], keep='last')
    tw = tw[tw['code'].isin(ci) & tw['date'].isin(di)]
    RX = np.full((T, N), np.nan); RX[tw['date'].map(di).to_numpy(), tw['code'].map(ci).to_numpy()] = tw['ref_price'].to_numpy(float)
    zero = np.nan_to_num(CHG) == 0
    inx = np.isfinite(RX) & (MK == 1)
    prevtr = np.vstack([np.zeros((1, N), bool), has[:-1]])
    na = 0; nb = 0; nfb = 0
    with np.errstate(invalid='ignore', divide='ignore'):
        ma = has & inx & zero
        rr = C / RX
        bad = ma & ~((rr >= 0.899) & (rr <= 1.101))
        RX2 = np.where(bad, prevC, RX)
        mb = has & np.isfinite(prevC) & zero & (np.abs(C - prevC) > 1e-9) & ~inx & ~prevtr & (MK == 1) & (np.abs(C / prevC - 1) <= 0.105)
    CHG = np.where(ma, C - RX2, CHG); CHG = np.where(mb, C - prevC, CHG)
    na, nfb, nb = int(ma.sum()), int(bad.sum()), int(mb.sum())
    # 官方減資表
    rd = pd.read_csv(RAW / 'twse_reduce/twse_reduce_events.csv', dtype={'code': str})
    rd['date'] = pd.to_datetime(rd['date']); rd['ref_price'] = pd.to_numeric(rd['ref_price'], errors='coerce')
    rd = rd.drop_duplicates(['date', 'code'], keep='last'); rd = rd[rd['ref_price'] > 0]
    nc = 0
    for d, c, r in zip(rd['date'], rd['code'], rd['ref_price']):
        if d in di and c in ci:
            t, j = di[d], ci[c]
            if MK[t, j] == 1 and has[t, j]:
                CHG[t, j] = C[t, j] - r; nc += 1
    # 2015-08 前重建（MON-39 自寫表）
    rb = pd.read_csv(AG / 'data_monitor/mon39/rebuilt_mine.csv', dtype={'code': str}); rb['date'] = pd.to_datetime(rb['date'])
    nr = nz = 0
    for c, d, r, ok in zip(rb['code'], rb['date'], rb['ref'], rb['ok']):
        if d in di and c in ci:
            t, j = di[d], ci[c]
            if has[t, j]:
                if bool(ok):
                    CHG[t, j] = C[t, j] - r; nr += 1
                else:
                    CHG[t, j] = 0.0; nz += 1
    ref = C - CHG; ref[~(ref > 0)] = np.nan
    with np.errstate(invalid='ignore', divide='ignore'):
        R = C / ref - 1
    R[np.abs(R) > 0.5] = np.nan
    with np.errstate(invalid='ignore', divide='ignore'):
        R = np.where(np.isfinite(R), R, np.where(has, C / prevC - 1, 0.0))
    R = np.where(np.isfinite(R), R, 0.0)
    REF = np.where(np.isfinite(ref), ref, prevC)
    cut = int(np.searchsorted(IDX.values, np.datetime64(LIMCUT), 'left'))
    LU = np.full((T, N), np.nan); LD = LU.copy()
    LU[:cut], LD[:cut] = lim(REF[:cut], 0.07); LU[cut:], LD[cut:] = lim(REF[cut:], 0.10)
    AMT0 = np.where(has & np.isfinite(AMT), AMT, 0.0)
    amt60 = pd.DataFrame(AMT0).rolling(60, min_periods=60).mean().to_numpy()
    nbar = np.cumsum(MK > 0, axis=0)
    INN = np.load(CACHE / 'innov.npz')['A'][:T].astype(bool)
    codes = pd.Series(COLS); common = (codes.str.fullmatch(r'[1-9]\d{3}') & ~codes.str.startswith('91')).to_numpy()
    dp = pd.read_csv(META / 'disposal.csv.gz', dtype={'stock_id': str})
    dp = dp[(dp['market'] == 'twse') & dp['stock_id'].isin(ci)].dropna(subset=['announce_date', 'start_date', 'end_date'])
    DX = np.zeros((T, N), bool); iv = IDX.values
    for c, a_, s_, e_ in zip(dp['stock_id'], dp['announce_date'], dp['start_date'], dp['end_date']):
        ia = np.searchsorted(iv, np.datetime64(pd.Timestamp(a_)), 'left'); i0 = np.searchsorted(iv, np.datetime64(pd.Timestamp(s_)), 'left')
        i1 = np.searchsorted(iv, np.datetime64(pd.Timestamp(e_)), 'right')
        DX[i0:i1, ci[c]] = True; DX[ia:i0, ci[c]] = True
    fd = pd.concat([pd.read_parquet(f, columns=['date', 'code']) for f in glob.glob(str(RAW / 'tsd_extra/fulldelivery_twse/*/*.parquet'))])
    fd['date'] = pd.to_datetime(fd['date']); fd['code'] = fd['code'].astype(str); fd = fd[fd['code'].isin(ci) & fd['date'].isin(di)]
    FD = np.zeros((T, N), bool); FD[fd['date'].map(di).to_numpy(), fd['code'].map(ci).to_numpy()] = True
    FDX = FD.copy(); FDX[:-1] |= FD[1:]
    with np.errstate(invalid='ignore'):
        U = (MK == 1) & common[None, :] & ~INN & has & (amt60 >= 3e7) & (nbar >= 60) & ~DX & ~FDX
    s = pd.read_csv(AG / 's75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv', parse_dates=['date']).set_index('date')['adj'].sort_index()
    E50C = s.reindex(IDX.union(s.index)).ffill().reindex(IDX).to_numpy()
    eo = pd.read_csv(CACHE / 'e50_ohlc.csv', parse_dates=['date']).set_index('date').reindex(IDX)
    ratio = (eo['open'] / eo['close']).to_numpy()
    E50O = np.where(np.isfinite(ratio), E50C * ratio, np.r_[np.nan, E50C[:-1]])
    info = dict(twt49u=na, fallback=nfb, rule_b=nb, total=na + nb, reduce=nc, rebuilt_ok=nr, rebuilt_zero=nz)
    return dict(IDX=IDX, COLS=COLS, ci=ci, O=O, C=C, CF=CF, AMT=AMT, MK=MK, R=R, REF=REF, LU=LU, LD=LD, U=U, amt60=amt60,
                E50C=E50C, E50O=E50O, E50raw=eo['open'].to_numpy(), info=info, has=has, G=np.cumprod(1 + R, axis=0))


# ------------------------------------------------------------------ 贈與事件（自寫）
def gifts():
    fs = sorted(glob.glob(str(META / 'insider_predeclare/insider_predeclare_*.csv.gz')))
    P = pd.concat([pd.read_csv(f, dtype=str) for f in fs], ignore_index=True)
    P = P[(P['market'] == 'sii') & P['stock_id'].str.fullmatch(r'\d{4}', na=False) & (P['method'] == 'gift')].copy()
    P['d'] = pd.to_datetime(P['declare_date'])
    P['q'] = pd.to_numeric(P['plan_own'], errors='coerce').fillna(0) + pd.to_numeric(P['plan_trust'], errors='coerce').fillna(0)
    sh = []
    for f in sorted(glob.glob(str(META / 'foreign_holding/foreign_holding_*.csv.gz'))):
        x = pd.read_csv(f, dtype={'stock_id': str}, usecols=['date', 'market', 'stock_id', 'issued_shares'])
        sh.append(x[(x['market'] == 'twse') & (x['issued_shares'] > 0)])
    sh = pd.concat(sh); sh['date'] = pd.to_datetime(sh['date'])
    shg = {c: (g['date'].to_numpy(), g['issued_shares'].to_numpy(float)) for c, g in sh.sort_values('date').groupby('stock_id')}
    rows = []
    for c, g in P.groupby('stock_id'):
        dd = g['d'].to_numpy(); hk = g['holder_key'].to_numpy(); qq = g['q'].to_numpy()
        for d in np.unique(dd):
            m = dd == d
            w = (dd >= d - np.timedelta64(30, 'D')) & (dd <= d)
            iss = np.nan; sd = None
            if c in shg:
                a, v = shg[c]; k = np.searchsorted(a, d, 'left') - 1   # 嚴格早於
                if k >= 0:
                    iss = v[k]; sd = a[k]
            q = qq[m].sum()
            rows.append((c, pd.Timestamp(d), q, len(set(hk[m])), len(set(hk[w])), iss, sd, q / iss * 100 if np.isfinite(iss) else np.nan))
    return pd.DataFrame(rows, columns=['stock_id', 'declare_date', 'q', 'n_holder', 'n30', 'issued', 'sh_date', 'pct'])


def signal(D, G, cond):
    IDX, ci, U = D['IDX'], D['ci'], D['U']; T, N = U.shape
    e = np.searchsorted(IDX.values, G['declare_date'].values.astype('datetime64[ns]'), 'right')
    ok = G['stock_id'].isin(ci).to_numpy() & (e >= 1) & (e < T)
    j = np.array([ci.get(c, -1) for c in G['stock_id']])
    inu = np.zeros(len(G), bool); inu[ok] = U[e[ok] - 1, j[ok]]
    if cond == 'ALL':
        cm = np.ones(len(G), bool)
    elif cond == 'BIG':
        cm = (G['pct'] >= 0.05).to_numpy()
    else:
        cm = (G['n30'] >= 2).to_numpy()
    X = G.assign(e=e, j=j, inu=inu & ok, cm=cm)
    X = X[X['cm'] & X['inu']].sort_values(['stock_id', 'declare_date'])
    sig = np.zeros((T, N), bool); rk = np.full((T, N), np.nan); last = {}; kept = []
    for i, c, d, ee, jj, p in zip(X.index, X['stock_id'], X['declare_date'], X['e'], X['j'], X['pct']):
        if c in last and (d - last[c]).days <= 365:
            continue
        last[c] = d; kept.append(i)
        sig[ee - 1, jj] = True; rk[ee - 1, jj] = p if np.isfinite(p) else -1e9
    return sig, rk, X.loc[kept]


# ------------------------------------------------------------------ 引擎（自寫，照 PREREG 第六節）
def sim(D, sig, rk, H, cm=1.0, cap=1e7, idle='e50', ban=None):
    if ban is not None:
        sig = sig & ~ban
    IDX, O, C, R, REF, AMT, MK, LU, LD = D['IDX'], D['O'], D['CF'], D['R'], D['REF'], D['AMT'], D['MK'], D['LU'], D['LD']
    E50C, E50O, E50raw = D['E50C'], D['E50O'], D['E50raw']; T = len(IDX); iv = IDX.values
    fee, tax, mf, xs = FEE * cm, TAX * cm, MINFEE * cm, XS * cm
    t0 = int(np.searchsorted(iv, np.datetime64(T_START), 'left')); odd = int(np.searchsorted(iv, np.datetime64(ODD), 'left'))
    u50 = idle == 'e50'
    cash = 0.0 if u50 else cap; v50 = cap if u50 else 0.0; pos = {}; nav = np.full(T, np.nan); nav[t0] = cap; log = []
    st = dict(buy=0.0, cost=0.0, blk_cap=0, part=0, frac=0.0, npos=0)
    for t in range(t0 + 1, T):
        po = E50raw[t] if np.isfinite(E50raw[t]) and E50raw[t] > 0 else 100.0
        s50 = 0.5 * cm * (0.01 if po < 50 else 0.05) / po
        if u50:
            v50 *= E50O[t] / E50C[t - 1]
        sold = set()
        for j in list(pos):
            p = pos[j]
            if MK[t, j] == 0 and not MK[t:, j].any():
                cash += p['v']; log.append((j, p['s'], p['e'], t, p['c'], p['pr'] + p['v'], 'delist')); del pos[j]; sold.add(j); continue
            if not p['f']:
                continue
            o = O[t, j]
            if not (np.isfinite(o) and o > 0) or o <= LD[t, j] + 1e-9:
                continue
            vo = p['v'] * o / REF[t, j]; fr = 1.0
            if np.isfinite(AMT[t, j]) and vo > CAPPCT * AMT[t, j]:
                fr = CAPPCT * AMT[t, j] / vo; st['part'] += 1
            sl = 0.5 * cm * float(tick(o)) / o + xs
            g = vo * fr * (1 - sl); f = max(mf, g * fee) if fee > 0 else 0.0; tx = g * tax
            net = max(g - f - tx, 0.0); cash += net; sold.add(j)
            st['cost'] += (g - net) + vo * fr * sl
            if fr >= 1.0:
                log.append((j, p['s'], p['e'], t, p['c'], p['pr'] + net, 'time')); del pos[j]
            else:
                p['pr'] += net; p['v'] *= 1 - fr
        cand = [j for j in np.flatnonzero(sig[t - 1]) if j not in pos and j not in sold]
        if cand:
            free = SLOTS - len(pos)
            order = sorted(cand, key=lambda j: (-(rk[t - 1, j] if np.isfinite(rk[t - 1, j]) else -1e18), j))
            eq = cash + v50 + sum(p['v'] * (O[t, q] / REF[t, q] if np.isfinite(O[t, q]) and O[t, q] > 0 else 1.0) for q, p in pos.items())
            tgt = eq / SLOTS; avail = cash + v50 * (1 - s50 - fee - TAXETF * cm) if u50 else cash
            for j in order:
                if free <= 0:
                    continue
                o = O[t, j]
                if not (np.isfinite(o) and o > 0) or o >= LU[t, j] - 1e-9:
                    continue
                sl = 0.5 * cm * float(tick(o)) / o + xs; px = o * (1 + sl)
                n = int(min(tgt, avail) / (px * (1 + fee)))
                if t < odd:
                    n = n // 1000 * 1000
                if n <= 0:
                    continue
                if np.isfinite(AMT[t, j]):
                    mx = int(CAPPCT * AMT[t, j] / o)
                    if t < odd:
                        mx = mx // 1000 * 1000
                    if n > mx:
                        n = mx; st['blk_cap'] += 1
                        if n <= 0:
                            continue
                f = max(mf, n * px * fee) if fee > 0 else 0.0
                cst = n * px + f
                if cst > avail + 1e-6:
                    continue
                avail -= cst; cash -= cst; st['buy'] += n * o; st['cost'] += f + n * o * sl
                pos[j] = dict(v=n * o, e=t, s=t - 1, c=cst, f=False, pr=0.0, new=True)
                free -= 1
        if u50:
            if cash < 0:
                g = -cash / (1 - s50 - fee - TAXETF * cm); v50 -= g; st['cost'] += g * (s50 + fee + TAXETF * cm); cash = 0.0
            elif cash > 0:
                v50 += cash * (1 - s50 - fee); st['cost'] += cash * (s50 + fee); cash = 0.0
            v50 *= E50C[t] / E50O[t]
        tot = 0.0
        for j, p in pos.items():
            if p['new']:
                p['v'] *= C[t, j] / O[t, j]; p['new'] = False
            else:
                p['v'] *= 1 + R[t, j]
            tot += p['v']
        nav[t] = v50 + cash + tot; st['frac'] += tot / nav[t]; st['npos'] += len(pos)
        for j, p in pos.items():
            if not p['f'] and t - p['e'] + 1 >= H:
                p['f'] = True
    for j, p in pos.items():
        log.append((j, p['s'], p['e'], T - 1, p['c'], p['pr'] + p['v'], 'open_end'))
    lg = pd.DataFrame(log, columns=['j', 'sig_t', 'ent_t', 'exit_t', 'cost', 'proceeds', 'why'])
    lg['code'] = D['COLS'][lg['j'].to_numpy()]; lg['pnl'] = lg['proceeds'] - lg['cost']; lg['ret'] = lg['proceeds'] / lg['cost'] - 1
    lg['ent_date'] = IDX[lg['ent_t'].to_numpy()]; lg['exit_date'] = IDX[lg['exit_t'].to_numpy()]
    nd = T - 1 - t0; st['frac'] /= nd; st['npos'] /= nd
    return pd.Series(nav[t0:], index=IDX[t0:]), lg, st


def dsr(sh, n, ntr, sk, ku):
    nd = NormalDist(); sr = sh / math.sqrt(ANN); v = 0.25 / ANN; g = 0.5772156649
    em = math.sqrt(v) * ((1 - g) * nd.inv_cdf(1 - 1 / ntr) + g * nd.inv_cdf(1 - 1 / (ntr * math.e)))
    return nd.cdf((sr - em) * math.sqrt(n - 1) / math.sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4 * sr * sr)))


def win(nav, a, b):
    nav = nav.dropna(); pa = pd.Period(a, 'M').to_timestamp(); pb = pd.Period(b, 'M').to_timestamp(how='end')
    w = nav.index[(nav.index >= pa) & (nav.index <= pb)]; pre = nav.index[nav.index < w[0]]
    s = nav.loc[(pre[-1] if len(pre) else w[0]):w[-1]]; r = s.pct_change().iloc[1:]
    g = (1 + r).prod(); cagr = g ** (ANN / len(r)) - 1
    sh = r.mean() / r.std() * math.sqrt(ANN)
    return dict(CAGR=cagr, MDD=float((s / s.cummax() - 1).min()), sharpe=sh, dsr=dsr(sh, len(r), NTR, r.skew(), r.kurt() + 3))


def tstats(lg, a, b):
    x = lg[(lg['ent_date'] >= pd.Period(a, 'M').to_timestamp()) & (lg['ent_date'] <= pd.Period(b, 'M').to_timestamp(how='end'))]
    tot = x['pnl'].sum(); rt = x['ret'].sum()
    return dict(n=len(x), pnl=tot, top10=x['pnl'].nlargest(10).sum() / tot if tot > 0 else np.nan,
                top10_ret=x['ret'].nlargest(10).sum() / rt if rt > 0 else np.nan)


def main():
    D = panel(); G = gifts()
    out = open(OUT / 'recompute_summary.txt', 'w')
    def P(*a):
        s = ' '.join(str(x) for x in a); print(s, flush=True); out.write(s + '\n')
    P('MON-42 獨立重算 NEW-07', pd.Timestamp.now('UTC'))
    P('面板修正', D['info'], '交易日', len(D['IDX']), D['IDX'][0].date(), D['IDX'][-1].date(), '2025-06-12 在曆:', pd.Timestamp('2025-06-12') in D['IDX'])
    P('贈與事件', len(G), 'pct 缺值', int(G['pct'].isna().sum()))
    G.to_csv(OUT / 'events_mine.csv.gz', index=False)
    off = pd.read_csv(AG / 'new07/events_gift.csv.gz', dtype={'stock_id': str}, parse_dates=['declare_date'])
    m = G.merge(off, on=['stock_id', 'declare_date'], how='outer', indicator=True, suffixes=('', '_o'))
    P('事件表比對：', m['_merge'].value_counts().to_dict(),
      ' q 最大差', float((m['q'] - m['q_o']).abs().max()), ' n30 不同', int((m['n30'] != m['n30_o']).sum()),
      ' pct 最大差', float((m['pct'] - m['pct_o']).abs().max()), ' pct 缺值不同', int((m['pct'].isna() != m['pct_o'].isna()).sum()))
    e50 = pd.Series(D['E50C'], index=D['IDX']).loc[T_START:]; e50 = e50 / e50.iloc[0] * 1e7
    offnav = pd.read_csv(AG / 'new07/nav_main.csv.gz', parse_dates=['date']).set_index('date')
    offtr = pd.read_csv(AG / 'new07/trades_main.csv.gz', dtype={'code': str}, parse_dates=['ent_date', 'exit_date'])
    for k, s in (('train', TRAIN), ('valid', VALID), ('full', FULL)):
        P(f'0050 {k}', {a: round(float(b), 6) for a, b in win(e50, *s).items()})
    P('0050 e50 對正式檔最大相對差', float((e50 / offnav['e50'] - 1).abs().max()))
    cells = {'ALL_H60': ('ALL', 60), 'ALL_H120': ('ALL', 120), 'ALL_H250': ('ALL', 250), 'BIG_H120': ('BIG', 120), 'BIG_H250': ('BIG', 250), 'MULTI_H120': ('MULTI', 120)}
    navs = {}; sigs = {}; res = {}
    for name, (cond, H) in cells.items():
        sig, rk, kept = signal(D, G, cond); sigs[name] = (sig, rk, H, kept)
        for cm, tag in ((1.0, ''), (2.0, '_x2')):
            nv, lg, st = sim(D, sig, rk, H, cm)
            navs[name + tag] = nv
            d = float((nv / offnav[name + tag] - 1).abs().max())
            w = {k: win(nv, *s) for k, s in (('train', TRAIN), ('valid', VALID), ('full', FULL))}
            ts = tstats(lg, *TRAIN), tstats(lg, *VALID)
            res[name + tag] = dict(w=w, ts=ts, st=st, lg=lg)
            P(f'{name+tag:14s} 淨值最大相對差 {d:.2e} ｜訓練 {w["train"]["CAGR"]:.4%} Sh {w["train"]["sharpe"]:.4f} MDD {w["train"]["MDD"]:.2%} 交易 {ts[0]["n"]}'
              f' ｜驗證 {w["valid"]["CAGR"]:.4%} Sh {w["valid"]["sharpe"]:.4f} MDD {w["valid"]["MDD"]:.4%} DSR {w["valid"]["dsr"]:.4f} 交易 {ts[1]["n"]} 前10 {ts[1]["top10"]:.4f}'
              f' ｜全期 {w["full"]["CAGR"]:.4%} MDD {w["full"]["MDD"]:.2%} ｜股票部位 {st["frac"]:.3f} 檔數 {st["npos"]:.1f} 保留事件 {len(kept)}')
    # 選中格交易逐筆
    lg = res['MULTI_H120']['lg'].copy(); lg['sig_date'] = D['IDX'][lg['sig_t'].to_numpy()]
    a = lg[['code', 'ent_date', 'exit_date', 'why', 'pnl', 'ret']].sort_values(['ent_date', 'code']).reset_index(drop=True)
    b = offtr[['code', 'ent_date', 'exit_date', 'why', 'pnl', 'ret']].sort_values(['ent_date', 'code']).reset_index(drop=True)
    same = len(a) == len(b) and (a[['code', 'ent_date', 'exit_date', 'why']].values == b[['code', 'ent_date', 'exit_date', 'why']].values).all()
    P('MULTI_H120 交易逐筆：我', len(a), '正式', len(b), '代號／進出日／出場原因全同', bool(same),
      'pnl 最大差（元）', float((a['pnl'] - b['pnl']).abs().max()) if same else None, 'ret 最大差', float((a['ret'] - b['ret']).abs().max()) if same else None)
    lg.drop(columns=['j']).to_csv(OUT / 'recompute_trades_MULTI_H120.csv', index=False, float_format='%.6f')
    # 判定
    e = {k: win(e50, *s) for k, s in (('train', TRAIN), ('valid', VALID))}
    ok = {k: v for k, v in res.items() if not k.endswith('_x2') and v['ts'][0]['n'] >= 40}
    sel = max(ok, key=lambda k: (ok[k]['w']['train']['sharpe'], ok[k]['w']['train']['CAGR']))
    v = res[sel]['w']['valid']; vx = res[sel + '_x2']['w']['valid']; tv = res[sel]['ts'][1]
    K = dict(K1=v['CAGR'] > e['valid']['CAGR'], K2=vx['CAGR'] - e['valid']['CAGR'] > 0, K3=v['MDD'] >= e['valid']['MDD'] - 0.05,
             K4=v['dsr'] >= 0.95, K5=tv['pnl'] > 0 and tv['top10'] <= 0.5)
    P('選中', sel, 'K', K, '驗證損益', round(tv['pnl'], 2), '前10', round(tv['top10'], 6), '報酬率口徑', round(tv['top10_ret'], 6))
    # 描述：零成本、閒置現金、容量
    sig, rk, H, kept = sigs[sel]
    for tag, kw in (('zero', dict(cm=0.0)), ('cash_idle', dict(idle='cash')), ('cap_3e7', dict(cap=3e7)), ('cap_1e8', dict(cap=1e8))):
        nv, lgx, st = sim(D, sig, rk, H, **kw)
        if tag == 'cash_idle':
            P('  cash_idle 淨值對正式最大相對差', f'{float((nv / offnav[sel + "_cash"] - 1).abs().max()):.2e}')
        w = {k: win(nv, *s) for k, s in (('train', TRAIN), ('valid', VALID), ('full', FULL))}
        P(f'  {tag:10s} 訓練 {w["train"]["CAGR"]:.4%} 驗證 {w["valid"]["CAGR"]:.4%} 全期 {w["full"]["CAGR"]:.4%} MDD全期 {w["full"]["MDD"]:.2%} 股票部位 {st["frac"]:.3f} 少買 {st["blk_cap"]} 分批 {st["part"]}')
    # D4
    lv = lg[lg['ent_date'] >= pd.Timestamp('2019-04-01')]
    for key in ('pnl', 'ret'):
        for k in (5, 10):
            top = lv.sort_values(key, ascending=False).head(k)
            ban = np.zeros_like(sig)
            for j, s0, x0 in zip(top['j'], top['sig_t'], top['exit_t']):
                ban[int(s0):int(x0) + 1, int(j)] = True
            nv, lgx, _ = sim(D, sig, rk, H, ban=ban)
            hit = sum(bool(ban[int(s0), int(j)]) for j, s0 in zip(lgx['j'], lgx['sig_t']))
            P(f'  D4 禁前 {k}（{key}）驗證 {win(nv, *VALID)["CAGR"]:.4%} 全期 {win(nv, *FULL)["CAGR"]:.4%} 禁買期進場 {hit} 名單 {list(top["code"])}')
    # 同池對照
    Gc, U = D['G'], D['U']; rows = []
    for j, e_, x_, dt in zip(lg['j'], lg['ent_t'], lg['exit_t'], lg['ent_date']):
        a_, b_ = e_ - 1, max(x_ - 1, e_); u = np.flatnonzero(U[a_])
        rows.append((dt, Gc[b_, j] / Gc[a_, j] - 1 - float(np.nanmean(Gc[b_, u] / Gc[a_, u] - 1))))
    pe = pd.DataFrame(rows, columns=['d', 'x']).set_index('d')['x']
    for nm, (a_, b_) in (('train', TRAIN), ('valid', VALID), ('full', FULL)):
        x = pe[(pe.index >= pd.Period(a_, 'M').to_timestamp()) & (pe.index <= pd.Period(b_, 'M').to_timestamp(how='end'))]
        gg = x.groupby(x.index.to_period('M')); m_ = x.mean(); kk = gg.ngroups
        uu = gg.apply(lambda v: (v - m_).sum()).to_numpy(); se = math.sqrt(kk / (kk - 1) * (uu ** 2).sum()) / len(x)
        P(f'  同池對照 {nm} n {len(x)} 平均 {m_:.4%} 中位 {x.median():.4%} 勝 {(x > 0).mean():.3f} 叢集t {m_ / se:.3f}')
    # 相關
    surge = pd.read_csv(AG / 'long_base_v3/base_daily_v3.csv.gz', parse_dates=['date']).set_index('date')['navC'].reindex(D['IDX'][D['IDX'] >= T_START]).ffill()
    sel_nav = navs[sel]
    for nm, (a_, b_) in (('train', TRAIN), ('valid', VALID), ('full', FULL)):
        df = pd.concat([sel_nav.pct_change(), e50.pct_change(), surge.pct_change()], axis=1, keys=['s', 'e', 'g']).dropna()
        pa = pd.Period(a_, 'M').to_timestamp(); pb = pd.Period(b_, 'M').to_timestamp(how='end'); df = df[(df.index >= pa) & (df.index <= pb)]
        P(f'  相關 {nm}: 選中 vs 0050 {df["s"].corr(df["e"]):.4f} vs SURGE {df["s"].corr(df["g"]):.4f} 0050 vs SURGE {df["e"].corr(df["g"]):.4f}'
          f' 超額 vs SURGE 超額 {(df["s"] - df["e"]).corr(df["g"] - df["e"]):.4f}')
    pd.DataFrame({k: v for k, v in navs.items()}).assign(e50=e50).to_csv(OUT / 'recompute_nav.csv.gz', float_format='%.4f')
    out.close()


if __name__ == '__main__':
    main()
