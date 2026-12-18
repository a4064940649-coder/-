#!/usr/bin/env python3
"""REP-S154 自寫引擎（獨立複核用）。一律 python3 -I -B。不 import 任何既有研究程式庫（cslib／stlib／s10lib／s71lib／s75lib／S154 的程式都不 import、不複製）。
規則來源：讀 S75 v3 正式長期引擎的文件與原始碼後，自己重寫（面板接合、參考價與含息報酬、漲跌停、股池、SURGE（MASK／B2）、F1 名單、E0 出場、
W10_70 底倉簿記、空位買 0050、嚴成本、整張限制、逐日結算）。所以「規則解讀」與正式引擎同源，「程式」是獨立的。
資料只讀本機檔案：
  raw/pre2015/asoul_twse_2007_2015H1.csv.gz、data_panel/panel/*.parquet、scratchpad/eng/cache（官方日 K 面板快取 2015-01-05 起、0050 開高低收、創新板旗標）、
  raw/twt49u、raw/twse_reduce、raw/rev_deadline_exceptions、jonatw 0050 含息、raw/e50_tr_official、tw_revenue.csv、raw/tsd_extra/revenue_raw/first/early/revenue。"""
import math, glob
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/rep_s154')
OFF = Path('/tmp/claude-0/-home-user--/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/eng/cache')
REV_CSV = Path('/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv')
REV_EARLY = RS / 'raw/tsd_extra/revenue_raw/first/early/revenue'
E50_OLD = Path('/home/user/jonatw/finlab-txd/data/raw/etf_0050.csv')
E50_OFF = RS / 'raw/e50_tr_official/etf_0050_tr.csv'
END = pd.Timestamp('2026-10-22')
SEAM = pd.Timestamp('2015-01-05')
ODD = pd.Timestamp('2020-10-26')
LIM10 = pd.Timestamp('2015-06-01')
HALF = (pd.Timestamp('2008-10-13'), pd.Timestamp('2008-10-24'))
FEE, TAX, MINFEE, TAX_ETF, XSLIP = 0.001425 * 0.28, 0.003, 20.0, 0.001, 0.003


class Obj:
    pass


# =============================================================== 1. 面板接合
def assemble(first_day):
    """first_day='2007-01-02'（S75 口徑）或 '2005-01-03'（延伸）。回傳 dict：IDX、COLS、O、H、C、AMT、CHG、MK、INNOV、info。
    2005-01-03～2006-12-29：data_panel（收盤、開盤、最高、成交金額；漲跌價差＝收−收÷(1＋ret) 四捨五入到 4 位）。
    2007-01-02～2014-12-31：raw/pre2015 長表（空白漲跌價差且有成交→0）；長表沒有而 data_panel 有收盤的格用 data_panel 補。
    2015-01-05 起：官方面板快取原值。欄＝各段代號聯集中「曾為上市」者，字串排序。"""
    first_day = pd.Timestamp(first_day)
    z = np.load(OFF / 'panel_cs.npz', allow_pickle=False)
    oidx = pd.DatetimeIndex(z['IDX']); okeep = oidx <= END; oidx = oidx[okeep]
    ocols = np.array(z['COLS']).astype(str); OMK = z['MK'][okeep]
    assert oidx[0] == SEAM
    osel = np.flatnonzero((z['MK'] == 1).any(0))                  # 曾經上市（用完整檔判斷，與 S75 相同）

    a = pd.read_csv(RS / 'raw/pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, parse_dates=['date'])
    a = a[a['date'] < SEAM]
    a.loc[(a['close'] > 0) & a['change'].isna(), 'change'] = 0.0
    mid_idx = pd.DatetimeIndex(sorted(a['date'].unique()))
    dp = {k: pd.read_parquet(RS / 'data_panel/panel' / f'{f}.parquet') for k, f in (('C', 'close_raw'), ('O', 'open'), ('H', 'high'), ('AMT', 'value'), ('ret', 'ret'))}
    dp_idx = dp['C'].index
    early_idx = dp_idx[(dp_idx >= first_day) & (dp_idx < mid_idx[0])]
    pre_idx = early_idx.append(mid_idx)
    assert pre_idx.is_monotonic_increasing and pre_idx.is_unique
    # data_panel 在 2007～2014 的列必須與長表的交易日相同
    assert dp_idx[(dp_idx >= mid_idx[0]) & (dp_idx < SEAM)].equals(mid_idx), 'data_panel 與 pre2015 長表交易日不同'
    dpC = dp['C'].reindex(pre_idx)
    pre_codes = sorted(set(a['code']) | set(dpC.columns[dpC.notna().any()]))
    COLS = np.array(sorted(set(pre_codes) | set(ocols[osel])), dtype=str)
    cj = {c: j for j, c in enumerate(COLS)}
    IDX = pre_idx.append(oidx); T, N, npre = len(IDX), len(COLS), len(pre_idx)
    A = {k: np.full((T, N), np.nan) for k in ('O', 'H', 'C', 'AMT', 'CHG')}
    MK = np.zeros((T, N), np.int8)
    # 長表
    ti = pre_idx.get_indexer(a['date']); tj = a['code'].map(cj).to_numpy()
    for k, c in (('O', 'open'), ('H', 'high'), ('C', 'close'), ('AMT', 'amount'), ('CHG', 'change')):
        A[k][ti, tj] = a[c].to_numpy(float)
    seen = np.zeros((npre, N), bool); seen[ti, tj] = True
    n_long = len(a); del a
    # data_panel（2005～2006 全部；2007～2014 只補長表沒有的格）
    dj = np.array([cj[c] for c in dpC.columns if c in cj]); dcols = [c for c in dpC.columns if c in cj]
    Cd = dpC[dcols].to_numpy(float); rd = dp['ret'].reindex(pre_idx)[dcols].to_numpy(float)
    fill = np.isfinite(Cd) & ~seen[:, dj]
    with np.errstate(invalid='ignore', divide='ignore'):
        chg = np.round(Cd - Cd / (1 + rd), 4)
    chg[~np.isfinite(chg)] = np.nan
    for k, src in (('C', Cd), ('O', dp['O'].reindex(pre_idx)[dcols].to_numpy(float)), ('H', dp['H'].reindex(pre_idx)[dcols].to_numpy(float)),
                   ('AMT', dp['AMT'].reindex(pre_idx)[dcols].to_numpy(float)), ('CHG', chg)):
        blk = A[k][:npre][:, dj]; blk[fill] = src[fill]; A[k][:npre, dj] = blk
    sb = seen[:, dj]; sb |= fill; seen[:, dj] = sb
    MK[:npre] = seen.astype(np.int8)
    n_fill_early = int(fill[:len(early_idx)].sum()); n_fill_mid = int(fill[len(early_idx):].sum())
    # 官方
    oj = np.array([cj[c] for c in ocols[osel]])
    for k in A:
        A[k][npre:, oj] = z[k][okeep][:, osel]
    MK[npre:, oj] = OMK[:, osel]
    zi = np.load(OFF / 'innov.npz', allow_pickle=False)
    assert (pd.DatetimeIndex(zi['IDX']) == oidx).all() and np.array_equal(zi['COLS'].astype(str), ocols)
    INNOV = np.zeros((T, N), bool); INNOV[npre:, oj] = zi['A'][:, osel]
    info = dict(first=str(IDX[0].date()), last=str(IDX[-1].date()), T=T, N=N, n_rows_2005_2006=int(len(early_idx)), n_rows_2007_2014=int(len(mid_idx)), n_rows_official=int(len(oidx)),
                n_long_rows=int(n_long), n_fill_cells_2005_2006=n_fill_early, n_fill_cells_2007_2014=n_fill_mid,
                n_codes_traded_2005_2006=int(np.isfinite(A['C'][:len(early_idx)]).any(0).sum()) if len(early_idx) else 0)
    return dict(IDX=IDX, COLS=COLS, MK=MK, INNOV=INNOV, info=info, **A)


# =============================================================== 2. 衍生欄位
def tick(p):
    p = np.asarray(p, float)
    return np.select([p < 10, p < 50, p < 100, p < 500, p < 1000], [0.01, 0.05, 0.1, 0.5, 1.0], 5.0)


def price_limits(ref, up, dn):
    u = ref * (1 + up); u = np.floor(u / tick(u) + 1e-9) * tick(u)
    d = ref * (1 - dn); d = np.ceil(d / tick(d) - 1e-9) * tick(d)
    return u, d


def e50_total_return():
    """0050 含息：2015-01-05 起官方自建檔；之前 jonatw，整段乘上接縫日比例。"""
    old = pd.read_csv(E50_OLD, parse_dates=['date']).set_index('date')['adj'].sort_index()
    new = pd.read_csv(E50_OFF, parse_dates=['date']).set_index('date')['adj'].sort_index()
    s0 = new.index[0]; assert s0 == SEAM and s0 in old.index
    return pd.concat([old[old.index < s0] * float(new.loc[s0] / old.loc[s0]), new])


def derive(raw, start, limit_regime='v3'):
    """raw＝assemble() 的輸出。算參考價、含息日報酬、漲跌停、股池、季線、20 日漲幅、0050 序列。start＝帳戶起日。"""
    P = Obj()
    P.IDX, P.COLS, P.MK, P.O, P.AMT = raw['IDX'], raw['COLS'], raw['MK'], raw['O'], raw['AMT']
    C = raw['C']; CHG = raw['CHG'].copy(); T, N = C.shape; P.T, P.N = T, N; P.C = C
    P.cj = {c: j for j, c in enumerate(P.COLS)}
    has = np.isfinite(C) & (C > 0); P.has = has
    CFh = pd.DataFrame(np.where(has, C, np.nan)).ffill().to_numpy()
    prevh = np.vstack([np.full((1, N), np.nan), CFh[:-1]])
    twse = P.MK == 1
    # ---- 除權息參考價（TWT49U，2014 起）＋前一日無成交
    ev = pd.concat([pd.read_csv(f, dtype={'code': str}) for f in sorted(glob.glob(str(RS / 'raw/twt49u/twse-exright/*/*.csv.gz')))], ignore_index=True)
    ev['date'] = pd.to_datetime(ev['date']); ev = ev[ev['code'].str.fullmatch(r'[1-9]\d{3}')].drop_duplicates(['date', 'code'], keep='last')
    ev = ev[ev['code'].isin(P.cj) & ev['date'].isin(P.IDX)]
    XR = np.full((T, N), np.nan); XR[P.IDX.get_indexer(ev['date']), ev['code'].map(P.cj).to_numpy()] = ev['ref_price'].to_numpy(float)
    zero = np.nan_to_num(CHG) == 0
    inx = np.isfinite(XR) & twse
    with np.errstate(invalid='ignore', divide='ignore'):
        moved = has & np.isfinite(prevh) & zero & (np.abs(C - prevh) > 1e-9)
        ma = has & inx & zero
        far = ma & ~((C / XR >= 0.899) & (C / XR <= 1.101))
        XR[far] = prevh[far]
        prev_traded = np.vstack([np.zeros((1, N), bool), has[:-1]])
        mb = moved & ~inx & ~prev_traded & twse & (np.abs(C / prevh - 1) <= 0.105)
    CHG[ma] = C[ma] - XR[ma]; CHG[mb] = C[mb] - prevh[mb]
    # ---- 減資／面額變更恢復買賣日
    rd = pd.read_csv(RS / 'raw/twse_reduce/twse_reduce_events.csv', dtype={'code': str}, parse_dates=['date'])
    rd['ref_price'] = pd.to_numeric(rd['ref_price'], errors='coerce'); rd = rd.drop_duplicates(['date', 'code'], keep='last'); rd = rd[rd['ref_price'] > 0]
    nred = 0
    for d, c, rp in zip(rd['date'], rd['code'], rd['ref_price']):
        if c in P.cj and d in P.IDX:
            t = P.IDX.get_loc(d); j = P.cj[c]
            if twse[t, j] and has[t, j]:
                CHG[t, j] = C[t, j] - rp; nred += 1
    P.fix_info = dict(exright_twt49u=int(ma.sum()), exright_far=int(far.sum()), prev_untraded=int(mb.sum()), reduce=nred)
    # ---- 參考價、含息報酬
    with np.errstate(invalid='ignore', divide='ignore'):
        ref = C - CHG; ref[~(ref > 0)] = np.nan
        R = C / ref - 1; R[np.abs(R) > 0.5] = np.nan
        CF = pd.DataFrame(C).ffill().to_numpy(); prevC = np.vstack([np.full((1, N), np.nan), CF[:-1]])
        R = np.where(np.isfinite(R), R, np.where(has, C / prevC - 1, 0.0)); R = np.where(np.isfinite(R), R, 0.0)
    P.R, P.CF = R, CF
    P.REF = np.where(np.isfinite(ref), ref, prevC)
    P.G = np.cumprod(1 + R, axis=0)
    # ---- 漲跌停
    P.LIMUP, P.LIMDN = price_limits(P.REF, 0.10, 0.10)
    if limit_regime == 'v3':
        cut = int(P.IDX.searchsorted(LIM10)); u, d = price_limits(P.REF[:cut], 0.07, 0.07); P.LIMUP[:cut] = u; P.LIMDN[:cut] = d
        h0, h1 = int(P.IDX.searchsorted(HALF[0])), int(P.IDX.searchsorted(HALF[1], side='right'))
        P.LIMDN[h0:h1] = price_limits(P.REF[h0:h1], 0.07, 0.035)[1]
    # ---- 股池、技術條件
    amt = np.where(P.MK > 0, np.nan_to_num(P.AMT), np.nan)
    V60 = pd.DataFrame(amt).rolling(60, min_periods=60).mean().to_numpy()
    not91 = np.array([not c.startswith('91') for c in P.COLS])
    with np.errstate(invalid='ignore'):
        P.U = (V60 >= 1e7) & (C >= 10) & has & not91[None, :] & twse & ~raw['INNOV']
        P.ABOVE60 = P.G > pd.DataFrame(P.G).rolling(60, min_periods=60).mean().to_numpy()
        P.RET20 = np.full((T, N), np.nan); P.RET20[20:] = P.G[20:] / P.G[:-20] - 1
    # ---- 0050
    e = e50_total_return()
    P.E50 = e.reindex(P.IDX.union(e.index)).ffill().reindex(P.IDX).to_numpy()
    P.e50_missing = int(e.reindex(P.IDX).isna().sum())
    oh = pd.read_csv(OFF / 'e50_ohlc.csv', parse_dates=['date']).set_index('date').reindex(P.IDX)
    P.E50O_raw = oh['open'].to_numpy(float).copy(); craw = oh['close'].to_numpy(float)
    with np.errstate(invalid='ignore', divide='ignore'):
        ratio = P.E50O_raw / craw
    P.E50O = P.E50 * np.where(np.isfinite(ratio) & (ratio > 0), ratio, 1.0)
    for t in np.flatnonzero((P.IDX >= '2025-06-11') & (P.IDX <= '2025-06-17')):       # 0050 分割停牌：開盤用前一日收盤
        if not (np.isfinite(P.E50O_raw[t]) and P.E50O_raw[t] > 0):
            tt = t - 1
            while tt > 0 and not (np.isfinite(craw[tt]) and craw[tt] > 0):
                tt -= 1
            P.E50O_raw[t] = craw[tt]; P.E50O[t] = P.E50[t - 1]
    P.t0 = int(P.IDX.searchsorted(pd.Timestamp(start)))
    assert P.IDX[P.t0] == pd.Timestamp(start), f'起日 {start} 不是交易日'
    P.odd_t = int(P.IDX.searchsorted(ODD))
    return P


# =============================================================== 3. 營收與 SURGE
def revenue_long(with_early):
    """策略用檔（2005-01 起）；with_early＝True 時前面接早期原檔 2003-01～2004-12（twse→sii、tpex→otc；當月營收，千元）。"""
    r = pd.read_csv(REV_CSV, dtype={'code': str}, parse_dates=['month'])[['month', 'market', 'code', 'revenue_k_twd']]
    if with_early:
        fr = []
        for f in sorted(glob.glob(str(REV_EARLY / '*.csv.gz'))):
            ym = Path(f).name[:7]
            if not ('2003-01' <= ym <= '2004-12'):
                continue
            d = pd.read_csv(f, dtype={'stock_id': str})
            assert (d['period'] == ym).all()
            fr.append(pd.DataFrame(dict(month=pd.Timestamp(ym + '-01'), market=d['market'].map({'twse': 'sii', 'tpex': 'otc'}), code=d['stock_id'],
                                        revenue_k_twd=pd.to_numeric(d['當月營收'], errors='coerce'))))
        e = pd.concat(fr, ignore_index=True)
        assert e['market'].notna().all() and r['month'].min() == pd.Timestamp('2005-01-01')
        r = pd.concat([e, r], ignore_index=True)
    return r


def revenue_matrix(P, with_early):
    r = revenue_long(with_early)
    r['otc'] = (r['market'] != 'sii').astype(int)
    r = r.sort_values(['month', 'code', 'otc']).drop_duplicates(['month', 'code'], keep='first')
    M = r.pivot(index='month', columns='code', values='revenue_k_twd')
    M.index = pd.PeriodIndex(M.index, freq='M')
    M = M.reindex(pd.period_range(M.index.min(), M.index.max(), freq='M')).reindex(columns=P.COLS)
    return M.where(M > 0)


def zscore24(D):
    """(D(m) − 前 24 個月平均) ÷ 前 24 個月樣本標準差；24 個月都要有值；σ ≤ 1e-9×(|D| 平均＋1e-12) 當缺值。"""
    a = D.to_numpy(float); M, N = a.shape; out = np.full((M, N), np.nan); w = 24
    for m in range(w, M):
        win = a[m - w:m]
        ok = np.isfinite(win).all(0) & np.isfinite(a[m])
        if not ok.any():
            continue
        x = win[:, ok]; mu = x.mean(0); sd = np.sqrt(((x - mu) ** 2).sum(0) / (w - 1)); sc = np.abs(x).mean(0)
        good = sd > 1e-9 * (sc + 1e-12)
        zz = np.full(ok.sum(), np.nan); zz[good] = (a[m, ok][good] - mu[good]) / sd[good]
        out[m, ok] = zz
    return pd.DataFrame(out, index=D.index, columns=D.columns)


def surge(P, rule, first_month, with_early):
    """rule＝'MASK'（2013 年年增量缺值）或 'B2'（2012-12 以前營收 × 每家公司口徑比例 k_n，n＝訊號月當時已公布的 2013 年月數，上限 3）。"""
    M = revenue_matrix(P, with_early)
    per = lambda s: pd.Period(s, 'M')
    D0 = M - M.shift(12); D0[D0.index.year == 2013] = np.nan
    Z = zscore24(D0)
    if rule == 'B2':
        def jump(y, n):
            num = M.loc[per(f'{y}-01'):per(f'{y}-{n:02d}')].sum(min_count=n); den = M.loc[per(f'{y - 1}-{13 - n:02d}'):per(f'{y - 1}-12')].sum(min_count=n)
            return np.log(num / den)
        for n in (1, 2, 3):
            pri = pd.concat([jump(y, n) for y in (2008, 2009, 2010, 2011, 2012)], axis=1)
            a = jump(2013, n) - pri.median(axis=1, skipna=True); a[pri.notna().sum(axis=1) < 3] = np.nan
            k = np.exp(a.clip(lower=0)).reindex(M.columns).to_numpy(float)
            A = M.to_numpy(float).copy(); pre = np.asarray(M.index < per('2013-01'))
            A[pre] *= np.where(np.isfinite(k), k, 1.0)[None, :]
            Ad = pd.DataFrame(A, index=M.index, columns=M.columns); Dn = (Ad - Ad.shift(12)).copy()
            Dn.loc[Dn.index.year == 2013, ~np.isfinite(k)] = np.nan
            Zn = zscore24(Dn)
            rows = (Z.index == per(f'2013-{n:02d}')) if n < 3 else (Z.index >= per('2013-03'))
            Z.loc[rows] = Zn.loc[rows]
    else:
        assert rule == 'MASK'
    Z[Z.index < per(first_month)] = np.nan
    return Z, M


def avail_rows(P, months):
    """營收月 m 的訊號列：次月 10 日（含）以後第一個交易日的下一個交易日；2019-01、2023-03 期限延後（例外表 apply＝1）。"""
    ex = pd.read_csv(RS / 'raw/rev_deadline_exceptions/deadline_exceptions.csv', dtype=str); ex = ex[ex['apply'].str.strip() == '1']
    ext = {pd.Period(a, 'M'): pd.Timestamp(b) for a, b in zip(ex['rev_month'], ex['actual_deadline'])}
    out = {}
    for m in months:
        d = (m + 1).to_timestamp() + pd.Timedelta(days=9)
        if m in ext:
            d = max(d, ext[m])
        out[m] = int(P.IDX.searchsorted(d)) + 1
    return out


def ins15(P):
    d = pd.read_csv(RS / 'raw/rev_deadline_exceptions/ins15_list.csv', dtype=str).fillna('')
    return [(c.strip(), pd.Period(a, 'M'), pd.Period(b, 'M') if b.strip() else None, int(dd)) for c, a, b, dd in zip(d['code'], d['start_month'], d['end_month'], d['deadline_day'])]


def signals(P, Z, shift=0):
    """每月一次。L_MA＝訊號列股池內、SURGE 有值、還原收盤 > 60 日均線，依 SURGE 由大到小。買進名單＝L_MA 前 10 名中 20 日漲幅 > 10% 者。
    出場（E0）＝不在 L_MA 前 20 名。回傳 dict(k → dict(buy=[欄號…依名次], keep=set(欄號), score={欄號: SURGE}, month))。"""
    av = avail_rows(P, list(Z.index)); il = ins15(P); out = {}
    for m in Z.index:
        k0 = av[m]
        if k0 >= P.T or k0 < 61:
            continue
        s = Z.loc[m].to_numpy(float)
        if int((P.U[k0] & np.isfinite(s)).sum()) < 50:
            continue
        k = k0 + shift
        if k >= P.T:
            continue
        hide = [c for c, m0, m1, dd in il if m >= m0 and (m1 is None or m <= m1) and int(P.IDX.searchsorted((m + 1).to_timestamp() + pd.Timedelta(days=dd - 1))) > k]
        if hide:
            s = s.copy()
            for c in hide:
                if c in P.cj:
                    s[P.cj[c]] = np.nan
        ok = P.U[k] & np.isfinite(s) & P.ABOVE60[k]
        cols = np.flatnonzero(ok); order = cols[np.argsort(-s[cols], kind='stable')]
        top10 = order[:10]
        buy = [int(j) for j in top10 if P.RET20[k, j] > 0.10]
        out[k] = dict(month=str(m), buy=buy, keep=set(int(j) for j in order[:20]), score={int(j): float(s[j]) for j in buy}, n_ma=int(len(order)))
    return out


# =============================================================== 4. 模擬
def lot_fee(sh, px):
    full = (sh // 1000) * 1000; odd = sh - full; f = 0.0
    if full > 0:
        f += max(MINFEE, full * px * FEE)
    if odd > 0:
        f += max(MINFEE, odd * px * FEE)
    return f


def simulate(P, SG, capital=1e6, sat_w=0.7, band=0.10, slots=10, cap_pct=0.05, sweep_min=20000.0, min_frac=0.5):
    """訊號列 k 收盤後決定，k＋1 開盤：先賣（跌停或無開盤價順延；超過當日成交金額 5% 分日賣）→ 換股日檢查底倉（0050）簿記帶狀 ±10 個百分點 →
    依 SURGE 名次買（每檔＝(淨值 − 底倉) ÷ 10；漲停或無開盤價不買不遞補；2020-10-26 前整張；不足目標一半不買）→ 現金 ≥ 2 萬掃進 0050、現金為負賣 0050 補。
    成本：手續費 0.1425%×0.28（最低 20 元）、證交稅 0.3%（0050 0.1%）、每邊滑價＝半個跳動點＋0.3%（0050 只有半個跳動點）。"""
    T, t0 = P.T, P.t0
    O, CF, R, REF, AMT, MK = P.O, P.CF, P.R, P.REF, P.AMT, P.MK
    last_listed = np.where(MK.any(0), T - 1 - np.argmax(MK[::-1] > 0, axis=0), -1)
    cash = float(capital); v50 = 0.0; base = (1 - sat_w) * capital; pos = {}
    nav = np.full(T, np.nan); nav[t0] = capital; stock_w = np.full(T, np.nan); npos = np.full(T, np.nan)
    trades = []; cnt = dict(skip_limup=0, defer_limdn=0, defer_noopen=0, skip_noopen=0, n_buy=0, delist=0)
    exec_rows = {k + 1 for k in SG}
    etf_tk = lambda p: 0.01 if p < 50 else 0.05

    def slip(o):
        return 0.5 * float(tick(o)) / o + XSLIP

    def open_equity(t):
        s = cash + v50
        for j, p in pos.items():
            o = O[t, j]
            s += p['v'] * (o / REF[t, j] if np.isfinite(o) and o > 0 else 1.0)
        return s

    for t in range(t0 + 1, T):
        g_on = P.E50O[t] / P.E50[t - 1]
        if v50 > 0:
            v50 *= g_on
        base *= g_on
        sold = set()
        # ---- 賣
        for j in list(pos):
            p = pos[j]
            if last_listed[j] < t:
                cash += p['v']; cnt['delist'] += 1
                trades.append((j, p['k'], p['e'], t, p['cost'], p['got'] + p['v'], 'delist', p['sh0'])); del pos[j]; sold.add(j); continue
            if not p['out']:
                continue
            o = O[t, j]
            if not (np.isfinite(o) and o > 0):
                cnt['defer_noopen'] += 1; continue
            if o <= P.LIMDN[t, j] + 1e-9:
                cnt['defer_limdn'] += 1; continue
            val = p['v'] * o / REF[t, j]; frac = 1.0
            if np.isfinite(AMT[t, j]) and val > cap_pct * AMT[t, j]:
                frac = cap_pct * AMT[t, j] / val
            sh = int(round(p['sh'] * frac))
            gross = val * frac * (1 - slip(o))
            net = gross - lot_fee(max(sh, 1), gross / max(sh, 1)) - gross * TAX
            cash += net; sold.add(j)
            if frac >= 1.0:
                trades.append((j, p['k'], p['e'], t, p['cost'], p['got'] + net, 'rule', p['sh0'])); del pos[j]
            else:
                p['got'] += net; p['v'] *= (1 - frac); p['sh'] = max(p['sh'] - sh, 0)
        # ---- 換股日：底倉簿記
        if t in exec_rows and sat_w < 1.0:
            eq = open_equity(t)
            if eq > 0:
                dev = (eq - base) / eq - sat_w
                if abs(dev) > band + 1e-12:
                    tgt = (1 - sat_w) * eq
                    if dev < 0:
                        base = tgt
                    else:
                        need = tgt - (cash + v50)
                        if need > 1e-6:
                            can = {}
                            for j, p in pos.items():
                                o = O[t, j]
                                if p['out'] or not (np.isfinite(o) and o > 0) or o <= P.LIMDN[t, j] + 1e-9:
                                    continue
                                can[j] = p['v'] * o / REF[t, j]
                            tv = sum(can.values())
                            if tv > 0:
                                fa = min(1.0, need / tv)
                                for j, vo in can.items():
                                    p = pos[j]; o = O[t, j]
                                    sh = int(math.floor(p['sh'] * fa))
                                    if t < P.odd_t:
                                        sh = (sh // 1000) * 1000
                                    if np.isfinite(AMT[t, j]):
                                        mx = int(cap_pct * AMT[t, j] / o)
                                        if t < P.odd_t:
                                            mx = (mx // 1000) * 1000
                                        sh = min(sh, mx)
                                    if sh <= 0 or p['sh'] <= 0:
                                        continue
                                    fr = sh / p['sh']; gross = vo * fr * (1 - slip(o))
                                    net = gross - lot_fee(sh, gross / sh) - gross * TAX
                                    cash += net; p['got'] += net; p['v'] *= (1 - fr); p['sh'] -= sh
                        base = min(tgt, cash + v50)
        # ---- 買
        po = P.E50O_raw[t] if np.isfinite(P.E50O_raw[t]) and P.E50O_raw[t] > 0 else 100.0
        sl50 = 0.5 * etf_tk(po) / po
        sg = SG.get(t - 1)
        if sg is not None:
            cand = [j for j in sg['buy'] if P.U[t - 1, j] and j not in pos and j not in sold]
            free = slots - len(pos)
            if cand and free > 0:
                liq = max(v50 * (1 - sl50) * (1 - FEE - TAX_ETF) - (MINFEE if v50 > 0 else 0.0), 0.0)
                cs = cash
                unit = max(open_equity(t) - base, 0.0) / 10.0
                for j in cand:                                   # 已依 SURGE 由大到小
                    if free <= 0:
                        continue
                    o = O[t, j]
                    if not (np.isfinite(o) and o > 0):
                        cnt['skip_noopen'] += 1; continue
                    if o >= P.LIMUP[t, j] - 1e-9:
                        cnt['skip_limup'] += 1; continue
                    px = o * (1 + slip(o)); avail = max(cs, 0.0) + liq; budget = min(unit, avail)
                    sh = int(budget / (px * (1 + FEE)))
                    if t < P.odd_t:
                        sh = (sh // 1000) * 1000
                    if sh <= 0:
                        continue
                    if np.isfinite(AMT[t, j]):
                        mx = int(cap_pct * AMT[t, j] / o)
                        if t < P.odd_t:
                            mx = (mx // 1000) * 1000
                        sh = min(sh, mx)
                        if sh <= 0:
                            continue
                    f = lot_fee(sh, px)
                    while sh > 0 and sh * px + f > avail + 1e-6:
                        sh -= 1000 if t < P.odd_t else 1
                        f = lot_fee(sh, px) if sh > 0 else 0.0
                    if sh <= 0 or sh * o < min_frac * unit:
                        continue
                    cost = sh * px + f
                    if cs < cost:
                        liq -= cost - max(cs, 0.0)
                    cash -= cost; cs -= cost; cnt['n_buy'] += 1
                    pos[j] = dict(v=sh * o, sh=sh, sh0=sh, e=t, k=t - 1, cost=cost, got=0.0, out=False, new=True)
                    free -= 1
        # ---- 0050：補現金或掃入
        if cash < -1e-6 and v50 > 0:
            need = -cash
            x = min(v50, (need + MINFEE) / ((1 - sl50) * (1 - FEE - TAX_ETF)))
            for _ in range(3):
                g = x * (1 - sl50); net = g - max(MINFEE, g * FEE) - g * TAX_ETF
                if net >= need or x >= v50:
                    break
                x = min(v50, x + (need - net) * 1.002)
            g = x * (1 - sl50); net = g - max(MINFEE, g * FEE) - g * TAX_ETF
            v50 -= x; cash += net
        elif cash >= sweep_min:
            v50 += (cash - max(MINFEE, cash * FEE)) / (1 + sl50); cash = 0.0
        # ---- 收盤結算
        g_day = P.E50[t] / P.E50O[t]
        v50 *= g_day; base *= g_day
        tot = 0.0
        for j, p in pos.items():
            if p['new']:
                p['v'] *= CF[t, j] / O[t, j]; p['new'] = False
            else:
                p['v'] *= 1 + R[t, j]
            tot += p['v']
        sg_t = SG.get(t)
        if sg_t is not None:
            for j, p in pos.items():
                if j not in sg_t['keep']:
                    p['out'] = True
        if base > cash + v50:
            base = max(cash + v50, 0.0)
        nav[t] = cash + v50 + tot; stock_w[t] = tot / nav[t]; npos[t] = len(pos)
    for j, p in pos.items():
        trades.append((j, p['k'], p['e'], T - 1, p['cost'], p['got'] + p['v'], 'open_end', p['sh0']))
    idx = P.IDX[t0:]
    tr = pd.DataFrame(trades, columns=['j', 'sig_t', 'ent_t', 'exit_t', 'cost', 'proceeds', 'why', 'shares'])
    tr['code'] = P.COLS[tr['j'].to_numpy()]; tr['ret'] = tr['proceeds'] / tr['cost'] - 1; tr['pnl'] = tr['proceeds'] - tr['cost']
    tr['ent_date'] = P.IDX[tr['ent_t'].to_numpy()]; tr['exit_date'] = P.IDX[tr['exit_t'].to_numpy()]
    return pd.Series(nav[t0:], index=idx), tr, dict(cnt=cnt, stock_w=pd.Series(stock_w[t0:], index=idx), npos=pd.Series(npos[t0:], index=idx))


# =============================================================== 5. 統計
def cagr(s, a=None, b=None):
    s = s.dropna()
    if a is not None:
        s = s[s.index >= pd.Timestamp(a)]
    if b is not None:
        s = s[s.index <= pd.Timestamp(b)]
    return float((s.iloc[-1] / s.iloc[0]) ** (365.25 / (s.index[-1] - s.index[0]).days) - 1)


def drawdown(s):
    s = s.dropna(); dd = s / s.cummax() - 1; tr = dd.idxmin(); pk = s.loc[:tr].idxmax(); rec = s.loc[tr:][s.loc[tr:] >= s.loc[pk]]
    return dict(maxdd=float(dd.min()), peak=str(pk.date()), trough=str(tr.date()), recovered=str(rec.index[0].date()) if len(rec) else None)


def yearly(s, b):
    out = []; ps, pb = s.iloc[0], b.iloc[0]
    for y, g in s.groupby(s.index.year):
        es, eb = g.iloc[-1], b.loc[g.index[-1]]
        out.append(dict(year=int(y), strat=float(es / ps - 1), e0050=float(eb / pb - 1), win=bool(es / ps > eb / pb))); ps, pb = es, eb
    return out
