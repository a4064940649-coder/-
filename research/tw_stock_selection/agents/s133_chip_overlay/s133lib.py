#!/usr/bin/env python3
"""S133 SURGE 籌碼確認層（研究席 S133，2026-12-05）。規格見 PREREG.txt（sha256 在 PREREG.sha256）。

建在 agents/s132_combo/combo_engine.py 之上（正式引擎、已和官方淨值逐日對上）。只改「進場」：
  excl   ：在 SURGE 站上 60MA 的順序裡剔除籌碼轉壞股，下一名遞補；
  rerank ：SURGE 站上 60MA 前 20 名內，z(SURGE)＋λ×籌碼分數 重排取前 10；
  tilt   ：名單不變，每檔目標金額 ×m（當月平均 1）。
出場規則一律不變（掉出 SURGE 前 20 或 ≤60MA）。

給其他研究席（例如 S134）合併用的介面：
  import s133lib as L
  ctx   = L.setup()                                   # 正式引擎面板（約 70 秒，快取在 scratchpad/s133/cache）
  chips = L.build_chips(ctx)                          # {k: {名稱: N 向量}}，k＝訊號列（含位移 0～3），嚴格 PIT
  Sg, WM = L.make_overlay(ctx, chips, mode, sig, param, end=None, shift=0)
  nav, lg, st = L.simulate(ctx, Sg, WM, cost='strict')
"""
import sys, math, glob, inspect
from pathlib import Path
import numpy as np, pandas as pd
from scipy.special import ndtri

HERE = Path(__file__).resolve().parent
AG = HERE.parent
sys.path.insert(0, str(AG / 's132_combo'))
import combo_engine as CE                                      # noqa: E402

SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s133')
META = AG.parent / 'raw/ext_ownership/upstream_tsd/data/meta'
MKT_TRADE = {'general', 'block', 'afterhours', 'auction'}
TRAIN_END = '2021-12-31'
VAL_START = '2022-01-01'
SIGNALS = ('FH', 'DSNET', 'PLEDGE', 'PDSELL')

# ---------------------------------------------------------------- 事前登記的參數格（PREREG 第五節）
GRID = []
for sig, ths in (('FH', [('FH', 'le', -0.5), ('FH', 'le', -1.0), ('FH', 'le', -2.0)]),
                 ('DSNET', [('DSNET', 'le', -0.1), ('DSNET', 'le', -0.5), ('DSNET', 'le', -1.0)]),
                 ('PLEDGE', [('PLV', 'ge', 40.0), ('PLV', 'ge', 60.0), ('PCH', 'ge', 10.0)]),
                 ('PDSELL', [('PD30', 'ge', 1.0), ('PD90', 'ge', 1.0), ('PDPCT90', 'ge', 0.5)])):
    for th in ths:
        GRID.append(('excl', sig, th))
    for lam in (0.25, 0.5, 1.0):
        GRID.append(('rerank', sig, lam))
    for a in (0.25, 0.5):
        GRID.append(('tilt', sig, a))
assert len(GRID) == 32


def trial_id(mode, sig, param):
    if mode == 'excl':
        return f'excl|{sig}|{param[0]}{"<=" if param[1] == "le" else ">="}{param[2]:g}'
    return f'{mode}|{sig}|{param:g}'


# ---------------------------------------------------------------- 引擎
def setup():
    (SCR / 'cache').mkdir(parents=True, exist_ok=True)
    CE.CACHE = SCR / 'cache'
    return CE.setup_official()


def _tilt_sim(ctx):
    """s10lib.simulate_s10 的原樣複本，只把每檔目標金額 target＝u 改成 target＝u × _WM.get((訊號列, j), 1.0)。"""
    if getattr(ctx, '_tsim', None) is not None:
        return ctx._tsim
    s10 = ctx.s10lib
    src = inspect.getsource(s10.simulate_s10)
    assert src.count('            target = u\n') == 1
    src = src.replace('            target = u\n', '            target = u * _WM.get((t - 1, j), 1.0)\n')
    g = dict(s10.__dict__); g['_WM'] = {}
    exec(compile(src, '<s133_tilt_sim>', 'exec'), g)
    ctx._tsim = (g['simulate_s10'], g)
    return ctx._tsim


def simulate(ctx, Sg, WM=None, cost='strict', capital=1e6):
    fn, g = _tilt_sim(ctx)
    g['_WM'] = WM or {}
    try:
        return fn(ctx.P, Sg, ctx.U, sat_w=0.7, sizing='W10', lock=False, cost=ctx.COSTS[cost], capital=capital)
    finally:
        g['_WM'] = {}


# ---------------------------------------------------------------- 籌碼資料（嚴格 PIT：公開日 < 訊號日）
def _read(pattern, **kw):
    fs = sorted(glob.glob(str(META / pattern)))
    fs = [f for f in fs if f[-11:-7] >= '2013']
    return pd.concat([pd.read_csv(f, dtype={'stock_id': str}, **kw) for f in fs], ignore_index=True)


def load_raw():
    fh = _read('foreign_holding/foreign_holding_*.csv.gz', usecols=['date', 'market', 'stock_id', 'issued_shares', 'foreign_pct'])
    fh = fh[fh['market'] == 'twse'].copy(); fh['date'] = pd.to_datetime(fh['date'])
    i110 = _read('insider_holding/irb110_*.csv.gz')
    i110 = i110[i110['market'] == 'sii'].copy()
    i130 = _read('insider_holding/irb130_*.csv.gz')
    i130 = i130[i130['market'] == 'sii'].copy()
    for d in (i110, i130):
        d['published'] = pd.to_datetime(d['published']); d['ym'] = pd.PeriodIndex(d['data_ym'], freq='M')
    pdx = _read('insider_predeclare/insider_predeclare_*.csv.gz', usecols=['market', 'declare_date', 'stock_id', 'method', 'shares'])
    pdx = pdx[(pdx['market'] == 'sii') & pdx['method'].fillna('').str.split('+').apply(lambda s: all(x in MKT_TRADE for x in s))].copy()
    pdx['declare_date'] = pd.to_datetime(pdx['declare_date']); pdx['shares'] = pd.to_numeric(pdx['shares'], errors='coerce').fillna(0.0)
    return dict(fh=fh, i110=i110, i130=i130, pd=pdx)


def build_chips(ctx, raw=None, shifts=(0, 1, 2, 3), end=None):
    """回傳 {k: {'FH','DSNET','PLV','PCH','PD30','PD90','PDPCT90': N 向量}}，k 涵蓋所有位移的訊號列。"""
    P = ctx.P
    raw = raw or load_raw()
    cols = pd.Index([str(c) for c in P.COLS])
    ks = sorted({k for sh in shifts for _, k in CE.signal_rows(ctx, 'monthly', sh)})
    if end is not None:
        ks = [k for k in ks if P.IDX[k] <= pd.Timestamp(end)]
    fh, i110, i130, pdx = raw['fh'], raw['i110'], raw['i130'], raw['pd']
    FP = fh.pivot_table(index='date', columns='stock_id', values='foreign_pct', aggfunc='last').reindex(columns=cols)
    FI = fh.pivot_table(index='date', columns='stock_id', values='issued_shares', aggfunc='last').reindex(columns=cols)
    fdates = FP.index
    i110 = i110.assign(net=i110['ds_increase'] - i110['ds_decrease'])
    NET = i110.pivot_table(index='ym', columns='stock_id', values='net', aggfunc='last').reindex(columns=cols)
    ISS = i110.pivot_table(index='ym', columns='stock_id', values='issued_shares', aggfunc='last').reindex(columns=cols)
    pub110 = i110.groupby('ym')['published'].max()
    PLp = i130.pivot_table(index='ym', columns='stock_id', values='ds_pledged_pct', aggfunc='last').reindex(columns=cols)
    pub130 = i130.groupby('ym')['published'].max()
    pdx = pdx[pdx['stock_id'].isin(set(cols))]
    out = {}
    for k in ks:
        D = pd.Timestamp(P.IDX[k])
        v = {}
        # S1 外資持股月變化
        j = int(np.searchsorted(fdates.values, D.to_datetime64(), side='left')) - 1      # 最近一個 < D 的月底
        fhv = np.full(len(cols), np.nan); iss_f = np.full(len(cols), np.nan)
        if j >= 1:
            e1, e0 = fdates[j], fdates[j - 1]
            iss_f = FI.loc[e1].to_numpy(float)
            if (D - e1).days <= 45 and (e1.to_period('M') - e0.to_period('M')).n == 1:
                fhv = (FP.loc[e1] - FP.loc[e0]).to_numpy(float)
        v['FH'] = fhv
        # S2 董監淨增減（最新連續 3 個資料月）
        okm = pub110[pub110 < D]
        dn = np.full(len(cols), np.nan)
        if len(okm):
            ym = okm.index.max()
            need = [ym - 2, ym - 1, ym]
            if (D - okm.loc[ym]).days <= 60 and all(x in NET.index for x in need):
                s3 = NET.loc[need].to_numpy(float)
                ok = np.isfinite(s3).all(axis=0)
                iss = ISS.loc[ym].to_numpy(float)
                dn = np.where(ok & (iss > 0), s3.sum(axis=0) / np.where(iss > 0, iss, np.nan) * 100, np.nan)
        v['DSNET'] = dn
        # S3 質押水準與 3 個月變化
        okm = pub130[pub130 < D]
        plv = np.full(len(cols), np.nan); pch = np.full(len(cols), np.nan)
        if len(okm):
            ym = okm.index.max()
            if (D - okm.loc[ym]).days <= 60:
                plv = PLp.loc[ym].to_numpy(float)
                if (ym - 3) in PLp.index:
                    pch = plv - PLp.loc[ym - 3].to_numpy(float)
        v['PLV'], v['PCH'] = plv, pch
        # S4 事前申報（市場交易類）
        for L, nm in ((30, 'PD30'), (90, 'PD90')):
            w = pdx[(pdx['declare_date'] < D) & (pdx['declare_date'] >= D - pd.Timedelta(days=L))]
            cnt = w.groupby('stock_id').size().reindex(cols).fillna(0.0).to_numpy(float)
            v[nm] = cnt
            if L == 90:
                sh = w.groupby('stock_id')['shares'].sum().reindex(cols).fillna(0.0).to_numpy(float)
                v['PDPCT90'] = np.where(iss_f > 0, sh / np.where(iss_f > 0, iss_f, np.nan) * 100, np.where(sh > 0, np.nan, 0.0))
        out[k] = v
    return out


def nscore(x, mask):
    """橫斷面常態分數：mask 內非缺值的平均名次 → Φ⁻¹((r−0.5)/n)；其他（缺值）＝0；mask 外 nan。"""
    c = np.full(x.shape, np.nan)
    c[mask] = 0.0
    ok = mask & np.isfinite(x)
    n = int(ok.sum())
    if n >= 5:
        r = pd.Series(x[ok]).rank(method='average').to_numpy()
        c[ok] = ndtri((r - 0.5) / n)
    return c


def chip_score(v, sig, fin):
    if sig == 'FH':
        return nscore(v['FH'], fin)
    if sig == 'DSNET':
        return nscore(v['DSNET'], fin)
    if sig == 'PLEDGE':
        return 0.5 * nscore(-v['PLV'], fin) + 0.5 * nscore(-v['PCH'], fin)
    if sig == 'PDSELL':
        return nscore(-v['PDPCT90'], fin)
    raise ValueError(sig)


def bad_mask(v, param):
    col, op, th = param
    x = v[col]
    with np.errstate(invalid='ignore'):
        b = (x <= th) if op == 'le' else (x >= th)
    return b & np.isfinite(x)


# ---------------------------------------------------------------- 訊號（s10lib.make_signal_s10／combo_engine mode='surge' 逐行推廣）
def make_overlay(ctx, chips, mode='surge', sig=None, param=None, end=None, shift=0, depth=10, mom_lo=0.10, nsel=10,
                 exit_n=20, pool_n=20, rng=None, placebo_counts=None):
    """mode：'surge'（原版）、'excl'、'rerank'、'tilt'、'placebo'（隨機剔除 placebo_counts[k] 檔，rng 給亂數）。
    回傳 (Sg, WM)；WM＝{(訊號列 k, j): 目標金額倍數}（只有 tilt 有）。"""
    P, U = ctx.P, ctx.U
    sigm = np.zeros((P.T, P.N), bool); rank = np.full((P.T, P.N), np.nan); X = np.zeros((P.T, P.N), bool)
    info = []; RQ = {}; WM = {}; nflag = {}
    endk = P.T if end is None else int(np.searchsorted(P.IDX.values, np.datetime64(pd.Timestamp(end)), side='right'))
    for m, k in CE.signal_rows(ctx, 'monthly', shift):
        if k >= endk:
            continue
        s = ctx.S.loc[m].to_numpy()
        s = ctx.cslib.ins15_mask_row(P, m, k, s)
        fin = U[k] & np.isfinite(s)
        ok_ma = fin & P.F_MA60[k]
        cand = np.flatnonzero(ok_ma)
        o_ma = cand[np.lexsort((-np.nan_to_num(s[cand], nan=-1e18), -s[cand]))]
        rk = s.copy()
        r20 = P.RET20[k]
        if mode in ('surge', 'tilt'):
            pool = o_ma[:depth]
        elif mode == 'excl':
            b = bad_mask(chips[k], param)
            nflag[k] = int(b[o_ma[:pool_n]].sum())
            pool = o_ma[~b[o_ma]][:depth]
        elif mode == 'placebo':
            n = placebo_counts.get(k, 0)
            b = np.zeros(P.N, bool)
            if n > 0:
                b[rng.choice(o_ma[:pool_n], size=min(n, len(o_ma[:pool_n])), replace=False)] = True
            pool = o_ma[~b[o_ma]][:depth]
        elif mode == 'rerank':
            top = o_ma[:pool_n]
            zs = CE.xs_z(s, fin)
            c = chip_score(chips[k], sig, fin)
            ns = zs[top] + param * c[top]
            order = top[np.lexsort((-s[top], -ns))]
            pool = order[:depth]
            rk = np.full(P.N, np.nan); rk[top] = ns
        else:
            raise ValueError(mode)
        tgt = pool[r20[pool] > mom_lo][:nsel]
        if mode == 'tilt' and len(tgt):
            c = chip_score(chips[k], sig, fin)
            mm = 1.0 + param * np.clip(c[tgt] / 2.0, -1.0, 1.0)
            mm = mm / mm.mean()
            for j, x in zip(tgt, mm):
                WM[(int(k), int(j))] = float(x)
        sigm[k, tgt] = True; rank[k, tgt] = rk[tgt]
        RQ[k] = set(int(j) for j in tgt)
        X[k, :] = True; X[k, o_ma[:exit_n]] = False                # 出場不變：掉出 SURGE（站上 60MA）前 20 名
        info.append(dict(month=str(m), k=int(k), sig_date=str(P.IDX[k].date()), n_ma=int(ok_ma.sum()), n_tgt=int(len(tgt)),
                         targets=[str(P.COLS[j]) for j in tgt]))
    sigrows = np.zeros(P.T, bool); sigrows[[x['k'] for x in info]] = True
    Sg = dict(sig=sigm, rank=rank, X=X, SD=None, max_hold=None, info=info, RQ=RQ, sigrows=sigrows, nflag=nflag)
    return Sg, WM


# ---------------------------------------------------------------- 績效
def perf(nav, lg, st, a=None, b=None):
    r = nav.pct_change().dropna()
    if a:
        r = r.loc[a:]
    if b:
        r = r.loc[:b]
    m = CE.metrics(r)
    lgx = lg
    if a:
        lgx = lgx[lgx['ent_date'] >= pd.Timestamp(a)]
    if b:
        lgx = lgx[lgx['ent_date'] <= pd.Timestamp(b)]
    m['n_trades_closed'] = int((lgx['why'] != 'open_end').sum())
    m['n_entries'] = int(len(lgx))
    m['avg_npos_fullrun'] = float(st['avg_npos'])
    return m


def eqw_pool_returns(ctx, buy_cost=0.0045, sell_cost=0.0075):
    """基準 B2：每個換股日 k，把股池內、SURGE 有值、站上 60MA 的股票等權持有（k+1 到下一個換股日，日報酬用面板 R），
    衛星 70%＋0050 30%（每個換股日調回）；成本＝換手量 × 買／賣成本（近似）。回傳日報酬 Series。"""
    P, U = ctx.P, ctx.U
    rows = CE.signal_rows(ctx, 'monthly', 0)
    R = np.nan_to_num(np.asarray(P.R, dtype=float), nan=0.0)
    E = np.asarray(P.E50, dtype=float)
    r50 = np.r_[np.nan, E[1:] / E[:-1] - 1]
    out = np.full(P.T, np.nan)
    w_prev = np.zeros(P.N)
    for i, (m, k) in enumerate(rows):
        s = ctx.S.loc[m].to_numpy(); s = ctx.cslib.ins15_mask_row(P, m, k, s)
        sel = np.flatnonzero(U[k] & np.isfinite(s) & P.F_MA60[k])
        w = np.zeros(P.N); w[sel] = 1.0 / max(len(sel), 1)
        k_next = rows[i + 1][1] if i + 1 < len(rows) else P.T - 1
        dw = w - w_prev
        cost = 0.7 * (np.clip(dw, 0, None).sum() * buy_cost + np.clip(-dw, 0, None).sum() * sell_cost)
        ww = w.copy()
        for t in range(k + 1, k_next + 1):
            rs = float((ww * R[t]).sum() / ww.sum()) if ww.sum() > 0 else 0.0
            out[t] = 0.7 * rs + 0.3 * r50[t] - (cost if t == k + 1 else 0.0)
            ww = ww * (1 + R[t])
        w_prev = ww / ww.sum() if ww.sum() > 0 else ww
    ser = pd.Series(out, index=P.IDX).dropna()
    return ser
