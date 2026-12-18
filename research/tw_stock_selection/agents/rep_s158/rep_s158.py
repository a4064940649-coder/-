#!/usr/bin/env python3
"""REP-S158：獨立重算 S158 失效監測指標（F1、F2 → M1、M2、M3、黃線）。執行：python3 -I -B rep_s158.py
不 import 任何既有研究程式庫（stlib／cslib／s17lib／s156 程式／rep_s156／rep_s154 皆不 import）。依 S156 SPEC 第一、六節與 S71 SPEC.json 的 B2 公式自寫。
資料：data_panel/panel（2005-01-03～2006-12-29 全部；2007～2014 補缺格）、raw/pre2015 長表（2007-01-02～2014-12-31）、
官方日 K 面板快取（2015-01-05～2026-10-22；既有檔，未重建）、raw/twt49u、raw/twse_reduce、raw/rev_deadline_exceptions、
營收策略用檔 tw_revenue.csv（2005-01 起）＋早期原檔 2003-01～2004-12。
輸出：monthly_rep.csv（逐營收月 F1、F2、檔數）、monitor_history_rep.csv（逐視窗 M1～M3）、rep_summary.json。
敏感度（事後追加，用來指認差異原因）：python3 -I -B rep_s158.py v60any → 60 日均成交值改把「上櫃期間的成交值」也算進去
（官方面板 MK>0，即上櫃轉上市的公司轉板前 60 日也計入），輸出檔名加 _v60any。
            加參數 fillxr → data_panel 補格（2007～2014 長表缺的格）若 ret＝0，也套用 TWT49U 除權息參考價等修補（主版本只對有漲跌價差的格修補）。
            主結果仍是不加參數的版本。"""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd
from scipy.stats import spearmanr

RS = Path('/home/user/-/research/tw_stock_selection')
OUT = RS / 'agents/rep_s158'
CACHE = Path('/tmp/claude-0/-home-user--/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/eng/cache')
REV = Path('/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv')
REV_EARLY = RS / 'raw/tsd_extra/revenue_raw/first/early/revenue'
FIRST_DAY, SEAM, END = pd.Timestamp('2005-01-03'), pd.Timestamp('2015-01-05'), pd.Timestamp('2026-10-22')
W = 36
ARGS = set(sys.argv[1:])
V60ANY = 'v60any' in ARGS
FILLXR = 'fillxr' in ARGS
SUF = ''.join('_' + a for a in sorted(ARGS))


def log(*a):
    print(*a, flush=True)


# ------------------------------------------------------------------ 1. 價格面板
def build_panel():
    oc = np.load(CACHE / 'panel_cs.npz')
    oidx = pd.DatetimeIndex(oc['IDX']); keep = (oidx >= SEAM) & (oidx <= END)
    ocodes = oc['COLS'].astype(str)
    ever_twse = (oc['MK'] == 1).any(0)
    lt = pd.read_csv(RS / 'raw/pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str},
                     usecols=['date', 'code', 'close', 'amount', 'change'], parse_dates=['date'])
    lt = lt[lt['date'] < SEAM]
    dpC = pd.read_parquet(RS / 'data_panel/panel/close_raw.parquet')
    dpV = pd.read_parquet(RS / 'data_panel/panel/value.parquet')
    dpR = pd.read_parquet(RS / 'data_panel/panel/ret.parquet')
    d_lt = pd.DatetimeIndex(np.sort(lt['date'].unique()))
    d_early = dpC.index[(dpC.index >= FIRST_DAY) & (dpC.index < d_lt[0])]
    pidx = d_early.append(d_lt)
    IDX = pidx.append(oidx[keep])
    codes = sorted(set(lt['code']) | set(dpC.columns[dpC.reindex(pidx).notna().any()]) | set(ocodes[ever_twse]))
    codes = np.array(codes); cj = {c: j for j, c in enumerate(codes)}
    T, N, npre = len(IDX), len(codes), len(pidx)
    C = np.full((T, N), np.nan); AMT = np.full((T, N), np.nan); CHG = np.full((T, N), np.nan); RET = np.full((T, N), np.nan)
    LISTED = np.zeros((T, N), bool); INNOV = np.zeros((T, N), bool); ANYMK = np.zeros((T, N), bool)
    ti = pidx.get_indexer(lt['date']); tj = lt['code'].map(cj).to_numpy()
    C[ti, tj] = lt['close'].to_numpy(float); AMT[ti, tj] = lt['amount'].to_numpy(float)
    ch = lt['change'].to_numpy(float); ch = np.where(np.isnan(ch) & (lt['close'].to_numpy(float) > 0), 0.0, ch)
    CHG[ti, tj] = ch; LISTED[ti, tj] = True
    del lt
    dcols = [c for c in dpC.columns if c in cj]; dj = np.array([cj[c] for c in dcols])
    c2 = dpC.reindex(pidx)[dcols].to_numpy(float); v2 = dpV.reindex(pidx)[dcols].to_numpy(float); r2 = dpR.reindex(pidx)[dcols].to_numpy(float)
    sub = LISTED[:npre][:, dj]
    fill = np.isfinite(c2) & ~sub
    for A, src in ((C, c2), (AMT, v2), (RET, r2)):
        blk = A[:npre][:, dj]; blk[fill] = src[fill]; A[:npre, dj] = blk
    blk = LISTED[:npre][:, dj]; blk |= fill; LISTED[:npre, dj] = blk
    oj = np.array([cj[c] for c in ocodes[ever_twse]]); sel = np.flatnonzero(ever_twse)
    C[npre:, oj] = oc['C'][keep][:, sel]; AMT[npre:, oj] = oc['AMT'][keep][:, sel]; CHG[npre:, oj] = oc['CHG'][keep][:, sel]
    LISTED[npre:, oj] = (oc['MK'][keep][:, sel] == 1); ANYMK[npre:, oj] = (oc['MK'][keep][:, sel] > 0)
    zi = np.load(CACHE / 'innov.npz')
    iidx = pd.DatetimeIndex(zi['IDX']); icodes = zi['COLS'].astype(str)
    assert np.array_equal(icodes, ocodes)
    rows = iidx.get_indexer(IDX[npre:]); okr = rows >= 0
    tmp = np.zeros((T - npre, len(sel)), bool); tmp[okr] = zi['A'][rows[okr]][:, sel]
    INNOV[npre:, oj] = tmp
    log('panel', T, N, IDX[0].date(), IDX[-1].date(), 'pre rows', npre, 'innov rows matched', int(okr.sum()), '/', len(okr))
    return dict(IDX=IDX, codes=codes, cj=cj, C=C, AMT=AMT, CHG=CHG, RET=RET, LISTED=LISTED, INNOV=INNOV, ANYMK=ANYMK, npre=npre)


def daily_returns(P):
    """含息日報酬。來源有漲跌價差（長表、官方）：R＝收÷(收−漲跌價差)−1；data_panel 補格直接用其 ret。
    修補（2014 起 TWT49U 有參考價）：漲跌價差記 0 但當日是除權息日 → 用 TWT49U 參考價（參考價與收盤差超過 ±10% 視為錯配，改用前一有成交收盤）；
    漲跌價差 0、收盤卻變了、前一日沒成交 → 用前一有成交收盤；減資恢復買賣日 → 用減資參考價。
    無成交日 R＝0；|R|>50% 或算不出來 → 退回收盤÷前一有成交收盤−1。"""
    IDX, cj, C, CHG = P['IDX'], P['cj'], P['C'], P['CHG'].copy()
    if FILLXR:                                       # 敏感度：補格 ret＝0 視為漲跌價差 0，讓下面的修補也作用
        CHG[np.isnan(CHG) & (P['RET'] == 0)] = 0.0
    T, N = C.shape
    traded = np.isfinite(C) & (C > 0)
    lastC = pd.DataFrame(np.where(traded, C, np.nan)).ffill().shift(1).to_numpy()   # 前一個有成交日的收盤
    ev = pd.concat([pd.read_csv(f, dtype={'code': str}) for f in sorted(glob.glob(str(RS / 'raw/twt49u/twse-exright/*/*.csv.gz')))])
    ev['date'] = pd.to_datetime(ev['date'])
    ev = ev[ev['code'].isin(cj.keys()) & ev['date'].isin(IDX)].drop_duplicates(['date', 'code'], keep='last')
    XR = np.full((T, N), np.nan); XR[IDX.get_indexer(ev['date']), ev['code'].map(cj).to_numpy()] = ev['ref_price'].to_numpy(float)
    chg0 = np.isfinite(CHG) & (CHG == 0)
    with np.errstate(invalid='ignore', divide='ignore'):
        a = traded & chg0 & np.isfinite(XR) & P['LISTED']
        bad = a & ((C / XR < 0.899) | (C / XR > 1.101))
        XR[bad] = lastC[bad]
        prev_tr = np.vstack([np.zeros((1, N), bool), traded[:-1]])
        b = traded & chg0 & ~np.isfinite(XR) & np.isfinite(lastC) & (np.abs(C - lastC) > 1e-9) & ~prev_tr & P['LISTED'] & (np.abs(C / lastC - 1) <= 0.105)
    CHG[a] = C[a] - XR[a]; CHG[b] = C[b] - lastC[b]
    rd = pd.read_csv(RS / 'raw/twse_reduce/twse_reduce_events.csv', dtype={'code': str}, parse_dates=['date'])
    rd['ref_price'] = pd.to_numeric(rd['ref_price'], errors='coerce'); rd = rd[rd['ref_price'] > 0].drop_duplicates(['date', 'code'], keep='last')
    nr = 0
    for d, c, rp in zip(rd['date'], rd['code'], rd['ref_price']):
        if c in cj and d in IDX:
            t = IDX.get_loc(d); j = cj[c]
            if traded[t, j] and P['LISTED'][t, j]:
                CHG[t, j] = C[t, j] - rp; nr += 1
    with np.errstate(invalid='ignore', divide='ignore'):
        ref = C - CHG
        R = np.where(ref > 0, C / ref - 1, np.nan)
        R = np.where(np.isfinite(R), R, P['RET'])                       # data_panel 補格
        R[np.abs(R) > 0.5] = np.nan
        fb = traded & ~np.isfinite(R)
        R[fb] = C[fb] / lastC[fb] - 1
    R[~traded] = 0.0
    R[~np.isfinite(R)] = 0.0
    log('fixes: exright', int(a.sum()), 'far', int(bad.sum()), 'prev-untraded', int(b.sum()), 'reduce', nr, 'fallback', int(fb.sum()))
    return R, traded


def universe(P, traded):
    inmk = (P['LISTED'] | P['ANYMK']) if V60ANY else P['LISTED']
    amt = np.where(inmk, np.nan_to_num(P['AMT']), np.nan)          # 上市期間無成交記 0；不在上市面板＝缺值（v60any：上櫃期間也算）
    v60 = pd.DataFrame(amt).rolling(60, min_periods=60).mean().to_numpy()
    not91 = ~np.char.startswith(P['codes'].astype(str), '91')
    with np.errstate(invalid='ignore'):
        U = (v60 >= 1e7) & (P['C'] >= 10) & traded & P['LISTED'] & ~P['INNOV'] & not91[None, :]
    return U


# ------------------------------------------------------------------ 2. 營收、SURGE（B2）
def revenue(codes):
    r = pd.read_csv(REV, dtype={'code': str}, usecols=['month', 'market', 'code', 'revenue_k_twd'], parse_dates=['month'])
    parts = []
    for f in sorted(glob.glob(str(REV_EARLY / '*.csv.gz'))):
        ym = Path(f).name[:7]
        if '2003-01' <= ym <= '2004-12':
            d = pd.read_csv(f, dtype={'stock_id': str})
            parts.append(pd.DataFrame({'month': pd.Timestamp(ym + '-01'), 'market': d['market'].map({'twse': 'sii', 'tpex': 'otc'}),
                                       'code': d['stock_id'], 'revenue_k_twd': pd.to_numeric(d['當月營收'], errors='coerce')}))
    r = pd.concat(parts + [r], ignore_index=True)
    r['pri'] = (r['market'] != 'sii').astype(int)                       # 同月同代號重複：上市列優先
    r = r.sort_values(['month', 'code', 'pri']).drop_duplicates(['month', 'code'])
    M = r.pivot(index='month', columns='code', values='revenue_k_twd')
    M.index = M.index.to_period('M')
    M = M.reindex(pd.period_range(M.index.min(), M.index.max(), freq='M')).reindex(columns=codes)
    return M.where(M > 0)


def zs(D):
    """(D(m) − 前 24 個月 D 平均) ÷ 前 24 個月 D 樣本標準差；24 個月與當月都要有值、σ>0。"""
    a = D.to_numpy(float); out = np.full(a.shape, np.nan)
    for m in range(24, len(a)):
        w = a[m - 24:m]; ok = np.isfinite(w).all(0) & np.isfinite(a[m])
        if ok.any():
            mu = w[:, ok].mean(0); sd = w[:, ok].std(0, ddof=1)
            z = np.where(sd > 1e-12 * (np.abs(w[:, ok]).mean(0) + 1e-12), (a[m, ok] - mu) / np.where(sd > 0, sd, 1), np.nan)
            out[m, ok] = z
    return pd.DataFrame(out, index=D.index, columns=D.columns)


def surge_b2(M):
    pm = lambda s: pd.Period(s, 'M')
    D = M - M.shift(12)
    Dm = D.copy(); Dm[Dm.index.year == 2013] = np.nan
    Z = zs(Dm)                                                           # 營收月 ≤ 2012-12 及 ≥ 2016-01 與 MASK 相同

    def j(y, n):
        num = M.loc[pm(f'{y}-01'):pm(f'{y}-{n:02d}')].sum(min_count=n)
        den = M.loc[pm(f'{y-1}-{13-n:02d}'):pm(f'{y-1}-12')].sum(min_count=n)
        return np.log(num / den)
    for n in (1, 2, 3):
        hist = pd.concat([j(y, n) for y in range(2008, 2013)], axis=1)
        a = j(2013, n) - hist.median(axis=1)
        a[hist.notna().sum(axis=1) < 3] = np.nan
        k = np.maximum(1.0, np.exp(a))                                   # k_n＝max(1, exp(a_n))；a 缺值 → k 缺值
        Madj = M.copy()
        pre = Madj.index <= pm('2012-12')
        Madj.loc[pre] = Madj.loc[pre].mul(k.fillna(1.0), axis=1)
        Dn = Madj - Madj.shift(12)
        miss = k.index[k.isna()]
        Dn.loc[Dn.index.year == 2013, miss] = np.nan                     # k 缺值的公司 2013 年 D 缺值
        Zn = zs(Dn)
        rows = (Z.index == pm(f'2013-{n:02d}')) if n < 3 else ((Z.index >= pm('2013-03')) & (Z.index <= pm('2015-12')))
        Z.loc[rows] = Zn.loc[rows]
    Z[Z.index < pm('2006-01')] = np.nan
    return Z


# ------------------------------------------------------------------ 3. 訊號日、F1、F2
def signal_rows(IDX, months):
    ex = pd.read_csv(RS / 'raw/rev_deadline_exceptions/deadline_exceptions.csv', dtype=str)
    ex = {pd.Period(a, 'M'): pd.Timestamp(b) for a, b, f in zip(ex['rev_month'], ex['actual_deadline'], ex['apply']) if f.strip() == '1'}
    out = {}
    for m in months:
        dl = pd.Timestamp(year=(m + 1).year, month=(m + 1).month, day=10)
        if m in ex:
            dl = max(dl, ex[m])
        t = int(IDX.searchsorted(dl))            # 期限日（遇假日順延）＝期限當日或之後第一個交易日
        out[m] = t + 1                           # 其下一個交易日＝訊號日
    return out


def ins15_hidden(IDX, codes_cj, m, k):
    d = pd.read_csv(RS / 'raw/rev_deadline_exceptions/ins15_list.csv', dtype=str).fillna('')
    hid = []
    for c, a, b, dd in zip(d['code'], d['start_month'], d['end_month'], d['deadline_day']):
        c = c.strip()
        if m < pd.Period(a, 'M') or (b.strip() and m > pd.Period(b, 'M')):
            continue
        due = pd.Timestamp(year=(m + 1).year, month=(m + 1).month, day=int(dd))
        if IDX[k] < due and c in codes_cj:       # 訊號日早於該公司的延長期限 → 當時還看不到
            hid.append(codes_cj[c])
    return hid


def main():
    P = build_panel()
    R, traded = daily_returns(P)
    U = universe(P, traded)
    IDX = P['IDX']; T = len(IDX)
    M = revenue(P['codes'])
    Z = surge_b2(M)
    months = [m for m in Z.index if m >= pd.Period('2005-01', 'M')]
    ks = signal_rows(IDX, months + [months[-1] + 1])
    rows = []
    for m in months:
        k, k2 = ks[m], ks[m + 1]
        if k >= T or k < 61:
            continue
        z = Z.loc[m].to_numpy(float).copy()
        n_raw = int((U[k] & np.isfinite(z)).sum())
        if n_raw < 50:
            continue
        for j in ins15_hidden(IDX, P['cj'], m, k):
            z[j] = np.nan
        if k2 >= T:                               # 沒有完整持有期
            continue
        sel = np.flatnonzero(U[k] & np.isfinite(z))
        zz = z[sel]; r = np.prod(1 + R[k + 1:k2 + 1][:, sel], axis=0) - 1     # r＝Π_{t=k+1..k2}(1＋R)−1
        lo, hi = np.quantile(zz, 0.2), np.quantile(zz, 0.8)
        F1 = r[zz >= hi].mean() - r[zz <= lo].mean()
        F2 = spearmanr(zz, r).correlation
        rows.append(dict(month=str(m), sig_date=str(IDX[k].date()), next_sig_date=str(IDX[k2].date()), k=k, k2=k2,
                         n_A=len(sel), n_valid_check=n_raw, n_top=int((zz >= hi).sum()), n_bot=int((zz <= lo).sum()), F1=F1, F2=F2))
    mon = pd.DataFrame(rows)
    mon.to_csv(OUT / f'monthly_rep{SUF}.csv', index=False)
    log('months', len(mon), mon['month'].iloc[0], mon['month'].iloc[-1])
    # 連續性檢查：月份必須連續，視窗＝連續 36 個訊號月
    per = pd.PeriodIndex(mon['month'], freq='M')
    assert (np.diff(per.asi8) == 1).all(), '訊號月不連續'
    f1, f2 = mon['F1'].to_numpy(), mon['F2'].to_numpy()
    hist = []
    for i in range(W - 1, len(mon)):
        a, b = f1[i - W + 1:i + 1], f2[i - W + 1:i + 1]
        hist.append(dict(end_month=mon['month'].iloc[i], end_sig_date=mon['sig_date'].iloc[i],
                         M1=a.mean() / (a.std(ddof=1) / np.sqrt(W)), M2=b.mean(), M3=(a > 0).sum() / W))
    H = pd.DataFrame(hist)
    H = H[pd.to_datetime(H['end_sig_date']) <= pd.Timestamp('2026-09-30')]     # 視窗結尾訊號月 ≤ 2026-09
    H.to_csv(OUT / f'monitor_history_rep{SUF}.csv', index=False)
    red = dict(M1=0.0, M2=0.0, M3=0.5)
    summ = {}
    for x in ('M1', 'M2', 'M3'):
        v = H[x].to_numpy(); p10 = float(np.percentile(v, 10))
        imin = int(np.argmin(v))
        yellow = p10 if p10 > red[x] else None
        summ[x] = dict(red=red[x], p10=p10, yellow=yellow, hist_min=float(v[imin]), hist_min_end=H['end_month'].iloc[imin],
                       hist_median=float(np.median(v)), last=float(v[-1]), last_end=H['end_month'].iloc[-1],
                       n_windows=len(v), n_at_or_below_red=int((v <= red[x]).sum()),
                       n_at_or_below_yellow=None if yellow is None else int((v <= yellow + 1e-12).sum()),
                       yellow_windows=None if yellow is None else list(H['end_month'][v <= yellow + 1e-12]),
                       first_end=H['end_month'].iloc[0])
    json.dump(summ, open(OUT / f'rep_summary{SUF}.json', 'w'), ensure_ascii=False, indent=1)
    for x in summ:
        s = summ[x]; log(x, {k: s[k] for k in s if k != 'yellow_windows'})


if __name__ == '__main__':
    main()
