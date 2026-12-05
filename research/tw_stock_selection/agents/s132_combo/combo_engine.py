#!/usr/bin/env python3
"""S132 組合研究框架：多訊號合成（個股）＋多策略資金配置（部位報酬序列）的通用回測引擎。
（研究四席，2026-12-05；只是框架，沒有事前登記、沒有判定。）

設計重點
--------
一、個股訊號合成走「正式引擎」：
  - setup_official() 照 official_nav/run_official.py 的順序開五個開關（EXRIGHT_FIX、DEADLINE_FIX、INS15_MASK、REDUCE_FIX、E50 官方含息），
    載入同一個面板、同一個股池 U（上市、排除創新板）、同一個 SURGE 分數表 S、同一個 A10 換股日 avA。
  - make_signal_combo() 是 s10lib.make_signal_s10 的逐行推廣：
      mode='surge'  ：完全等於正式 E0（對帳用）。
      mode='zsum'   ：SURGE 與其他訊號在「當列股池且 SURGE 有值」的股票上各自做橫斷面 z 分數（去極值 ±3），依權重加總成新分數，
                      之後的進場（站上季線、前 depth 名、20 日漲幅 > mom_lo、取 nsel 檔）與出場（掉出前 20 名）都用新分數排序。
      mode='rerank' ：先用 SURGE 排出站上季線的前 pool_n 名（預設 20），再在這些股票裡用其他訊號的合成 z 分數重排，
                      之後同樣取前 depth 名、動能過濾、nsel 檔；出場規則仍是「掉出 SURGE 前 20 名」（與正式相同）。
    freq='monthly'（正式換股日）或 'weekly'（每週最後一個交易日；SURGE 分數用當時已公布的最新月份；週頻也走同一套成交規則）。
  - simulate() 直接呼叫 s10lib.simulate_s10（衛星 70%＋0050、W10、嚴成本、開盤成交、漲停買不到、跌停賣不掉、5% 成交值上限、零股規則），
    所以成本、漲跌停、資金規模與正式完全一致。
  - 其他訊號用 T×N 矩陣傳入（列＝P.IDX 交易日、欄＝P.COLS 股票），值＝「第 t 日收盤後已知」。訊號列 k 讀第 k 列，k+1 開盤成交。
    建矩陣的工具在 signals.py（每個訊號自己負責時點：盤後資料當日可用；集保資料日 d 只在 d 之後的交易日可用）。

二、多策略配置走「日報酬序列」：
  - allocate(R, rule, ...)：R＝各部位日報酬（DataFrame）。規則：'fixed'（固定比例）、'invvol'（過去 lookback 日波動倒數＝簡化風險平價），
    換手日預設每月第一個交易日（'M'）或每週（'W'）；兩次換手之間權重隨漲跌漂移；換手成本＝各部位 |目標−漂移後權重| × 單邊成本。
    權重只用換手日前一日（含）以前的報酬計算，不看未來。
  - component_returns()：SURGE（navs_official 正式日淨值）、0050 含息（同檔）、TX 買進持有、S119 加權 20 日線 TX 濾網（收盤／開盤成交）、
    0050＋加權跌破 20 日線時放空等名目 TX 避險。TX 部分用 s119lib 的模擬（換月、期交稅、手續費 50 元／口、滑價每邊 2 點）。

三、績效：metrics()（年化、波動、Sharpe［×√245，rf 0］、最大回撤、分段報酬與段內回撤）、dsr()（Deflated Sharpe Ratio）。

用法（python3 -I -B）：
  import combo_engine as CE
  ctx = CE.setup_official()                     # 約 15～60 秒、峰值約 1.5GB
  Sg  = CE.make_signal_combo(ctx)               # 正式 E0
  nav, lg, st = CE.simulate(ctx, Sg)
  Sg2 = CE.make_signal_combo(ctx, extra={'inst': M}, mode='zsum')       # M：T×N 矩陣
  R = CE.component_returns(['SURGE', '0050', 'TXMA20_open'], end='2021-12-31')
  port = CE.allocate(R, 'invvol', lookback=60, cost_bps={'SURGE': 0, '0050': 5, 'TXMA20_open': 1})
"""
import sys, math, hashlib, gc
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
REPO = Path('/home/user/-')
NAV = REPO / 'xq_scripts/site/navs_official.csv.gz'
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s132')
CACHE = SCR / 'cache'
ANN = 245
SURGE_COL = 'E0|W10_70'


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


# ====================================================================== 一、正式引擎
class Ctx:
    pass


def setup_official(keep=('G', 'AMT')):
    """照 run_official.py 開五個開關並載入面板。面板快取放本題 scratchpad（不用共用快取）。"""
    CACHE.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(AG / 's19_xq_threshold'))
    import s19lib
    from s19lib import s10lib, s9lib, s8lib, s7lib, s6lib, s5lib, s4lib, s3lib, s2lib, stlib, cslib, COSTS
    for mod, attr in ((s19lib, 'S19'), (s10lib, 'S10'), (s9lib, 'S9'), (s8lib, 'S8'), (s7lib, 'S7'), (s6lib, 'S6'), (s5lib, 'S5'),
                      (s4lib, 'S4'), (s3lib, 'S3'), (s2lib, 'S2'), (stlib, 'S1'), (cslib, 'TMP')):
        setattr(mod, attr, CACHE)
    assert cslib.EXRIGHT_FIX is False and cslib.DEADLINE_FIX is False and cslib.INS15_MASK is False
    assert cslib.REDUCE_FIX is False and cslib.E50_SOURCE is None
    cslib.EXRIGHT_FIX = True; cslib.DEADLINE_FIX = True; cslib.INS15_MASK = True
    cslib.REDUCE_FIX = True; cslib.E50_SOURCE = cslib.E50_OFFICIAL_CSV
    P = s19lib.load()
    assert P.exright_fix and P.reduce_fix and P.e50_source == str(cslib.E50_OFFICIAL_CSV)
    s19lib.e50_fix_suspension(P)
    INNOV, _ = s4lib.innov_panel(P)
    U = stlib.universe(P, 'twse') & ~INNOV
    S, _ = s19lib.rev_std(P)
    months = list(S.index)
    avA = s19lib.a10_rows(P, months)
    for a in ('H', 'L', 'VOL', 'CHG', 'HF', 'VOLF', 'adjH', 'HI240', 'MA60', 'nbar', 'F_HI', 'IDXC', 'listed', 'NEARHI', 'V60', 'liq', 'has'):
        if hasattr(P, a) and a not in keep:
            delattr(P, a)
    del INNOV; gc.collect()
    c = Ctx()
    c.P, c.U, c.S, c.av, c.months = P, U, S, avA, months
    c.s10lib, c.stlib, c.cslib, c.COSTS = s10lib, stlib, cslib, COSTS
    c.D0, c.DE = P.IDX[P.t0], P.IDX[-1]
    c.D19 = P.IDX[P.IDX < pd.Timestamp('2019-01-01')][-1]
    return c


def signal_rows(ctx, freq='monthly', shift=0):
    """回傳 [(月份 m, 訊號列 k)]。monthly＝正式 A10 換股日（＋shift）；weekly＝每週最後一個交易日，m＝當時已公布（av[m] ≤ k）的最新月份。"""
    P, S, av = ctx.P, ctx.S, ctx.av
    if freq == 'monthly':
        out = []
        for m in S.index:
            k0 = av[m]
            if k0 >= P.T or k0 < 61:
                continue
            if int((ctx.U[k0] & np.isfinite(S.loc[m].to_numpy())).sum()) < 50:
                continue
            if k0 + shift < P.T:
                out.append((m, k0 + shift))
        return out
    if freq == 'weekly':
        idx = pd.DatetimeIndex(P.IDX)
        wk = pd.Series(np.arange(P.T), index=idx).groupby(idx.to_period('W-FRI')).max().values
        avs = sorted((av[m], m) for m in S.index if av[m] < P.T)
        out = []; j = -1
        for k in wk:
            while j + 1 < len(avs) and avs[j + 1][0] <= k:
                j += 1
            if j < 0 or k < 61:
                continue
            m = avs[j][1]
            if int((ctx.U[k] & np.isfinite(S.loc[m].to_numpy())).sum()) < 50:
                continue
            out.append((m, int(k)))
        return out
    raise ValueError(freq)


def xs_z(v, mask, clip=None):
    """橫斷面 z 分數（只在 mask 內計算；mask 外與缺值回傳 nan）。clip＝None 不去極值（預設）：
    去極值會讓最高分的幾檔並列，而選股正好發生在最高分那一端（對帳 R3 實測 ±3 去極值會改變 SURGE 名單）。"""
    z = np.full(v.shape, np.nan)
    ok = mask & np.isfinite(v)
    if ok.sum() < 5:
        return z
    x = v[ok]; sd = x.std()
    if not sd > 0:
        z[ok] = 0.0; return z
    zz = (x - x.mean()) / sd
    z[ok] = np.clip(zz, -clip, clip) if clip else zz
    return z


def make_signal_combo(ctx, extra=None, weights=None, mode='surge', freq='monthly', shift=0, depth=10, mom_lo=0.10, nsel=10,
                      pool_n=20, exit_n=20, missing='zero', end=None, clip=None):
    """推廣自 s10lib.make_signal_s10（mode='surge' 時逐行等價；E0 出場＝掉出前 exit_n 名）。
    extra：{名稱: T×N 矩陣}；weights：{名稱: 權重}，'SURGE' 為 SURGE 的權重（zsum 預設全部等權；rerank 不用 SURGE 權重）。
    missing：'zero'＝其他訊號缺值時該項 z 記 0（中性）；'drop'＝缺值股票不入選。end：訊號列晚於 end 不產生（訓練期只算到 end）。"""
    P, U = ctx.P, ctx.U
    extra = extra or {}
    names = list(extra)
    if weights is None:
        weights = {n: 1.0 for n in ['SURGE'] + names}
    sig = np.zeros((P.T, P.N), bool); rank = np.full((P.T, P.N), np.nan)
    X = np.zeros((P.T, P.N), bool)
    info = []; RQ = {}
    endk = P.T if end is None else int(np.searchsorted(P.IDX.values, np.datetime64(pd.Timestamp(end)), side='right'))
    for m, k in signal_rows(ctx, freq, shift):
        if k >= endk:
            continue
        s = ctx.S.loc[m].to_numpy()
        s = ctx.cslib.ins15_mask_row(P, m, k, s)           # INS15_MASK：15 日期限公司訊號日看不到當月營收 → 缺值
        fin = U[k] & np.isfinite(s)
        if mode == 'surge':
            sc = s
        else:
            zx = {}
            for n in names:
                v = np.asarray(extra[n][k], dtype=float)
                z = xs_z(v, fin, clip)
                if missing == 'zero':
                    z = np.where(fin & ~np.isfinite(z), 0.0, z)
                zx[n] = z
            if mode == 'zsum':
                acc = weights.get('SURGE', 0.0) * xs_z(s, fin, clip); wsum = weights.get('SURGE', 0.0)
                for n in names:
                    acc = acc + weights.get(n, 0.0) * zx[n]; wsum += weights.get(n, 0.0)
                sc = np.where(fin, acc / wsum, np.nan)
            elif mode == 'rerank':
                acc = np.zeros(P.N); wsum = 0.0
                for n in names:
                    acc = acc + weights.get(n, 1.0) * zx[n]; wsum += weights.get(n, 1.0)
                sc2 = acc / wsum
            else:
                raise ValueError(mode)
        if mode == 'rerank':
            ok_ma = fin & P.F_MA60[k]
            o_s = np.flatnonzero(ok_ma)[np.argsort(-s[ok_ma], kind='stable')]   # SURGE 排序
            top = o_s[:pool_n]
            v2 = sc2[top]
            keep = np.isfinite(v2)
            top = top[keep]; v2 = v2[keep]
            o_ma = top[np.argsort(-v2, kind='stable')]
            exit_order = o_s
            rk = np.full(P.N, np.nan); rk[o_ma] = len(o_ma) - np.arange(len(o_ma))   # 名次越前、數值越大（買進順序）
        else:
            fin2 = fin & np.isfinite(sc)
            ok_ma = fin2 & P.F_MA60[k]
            cand = np.flatnonzero(ok_ma)
            o_ma = cand[np.lexsort((-np.nan_to_num(s[cand], nan=-1e18), -sc[cand]))]   # 合成分數同分時以 SURGE 分數決定
            exit_order = o_ma
            rk = sc
        r20 = P.RET20[k]
        pool = o_ma[:depth]
        tgt = pool[r20[pool] > mom_lo][:nsel]
        sig[k, tgt] = True; rank[k, tgt] = rk[tgt]
        RQ[k] = set(int(j) for j in tgt)
        X[k, :] = True; X[k, exit_order[:exit_n]] = False
        info.append(dict(month=str(m), k=int(k), sig_date=str(P.IDX[k].date()), n_ma=int(ok_ma.sum()), n_tgt=int(len(tgt)),
                         targets=[str(P.COLS[j]) for j in tgt]))
    sigrows = np.zeros(P.T, bool); sigrows[[x['k'] for x in info]] = True
    return dict(sig=sig, rank=rank, X=X, SD=None, max_hold=None, info=info, RQ=RQ, sigrows=sigrows)


def simulate(ctx, Sg, capital=1e6, cost='strict', sat_w=0.7):
    """正式設定：衛星 70%＋0050、W10、無鎖、嚴成本、開盤成交。回傳 (nav, 交易明細, 統計)。"""
    return ctx.s10lib.simulate_s10(ctx.P, Sg, ctx.U, sat_w=sat_w, sizing='W10', lock=False, cost=ctx.COSTS[cost], capital=capital)


# ====================================================================== 二、多策略配置
def _rebal_flags(idx, rebal):
    idx = pd.DatetimeIndex(idx)
    if rebal == 'M':
        p = idx.to_period('M')
    elif rebal == 'W':
        p = idx.to_period('W-FRI')
    elif rebal == 'D':
        return np.ones(len(idx), bool)
    else:
        raise ValueError(rebal)
    f = np.r_[True, p[1:] != p[:-1]]
    return f


def allocate(R, rule='fixed', weights=None, lookback=60, rebal='M', cost_bps=None, min_hist=None):
    """R：DataFrame（日期 × 部位）日報酬，必須沒有缺值（先 dropna 對齊）。
    rule='fixed'：weights＝{部位: 比例}（合計可 < 1，剩下視為 0 利率現金）。
    rule='invvol'：換手日權重 ∝ 1／過去 lookback 日（到換手前一日）報酬標準差，合計 1；歷史不足 min_hist（預設 lookback）日時用等權。
    換手日（每月／每週第一個交易日）開盤前調回目標權重：成本＝Σ|目標−漂移權重|×單邊成本（bps），記在換手日。
    回傳 DataFrame：ret（組合日報酬，已扣成本）、cost、以及各部位當日開盤前權重 w_<名稱>。"""
    R = R.dropna()
    cols = list(R.columns); n = len(cols)
    cost = np.array([(cost_bps or {}).get(c, 0.0) / 1e4 for c in cols])
    min_hist = lookback if min_hist is None else min_hist
    F = _rebal_flags(R.index, rebal)
    A = R.values
    w = np.zeros(n); out_r = np.zeros(len(R)); out_c = np.zeros(len(R)); W = np.zeros((len(R), n))
    for i in range(len(R)):
        if F[i] or i == 0:
            if rule == 'fixed':
                tgt = np.array([weights[c] for c in cols], dtype=float)
            elif rule == 'invvol':
                if i >= min_hist:
                    sd = A[max(0, i - lookback):i].std(axis=0, ddof=1)
                    inv = np.where(sd > 0, 1 / sd, 0.0)
                    tgt = inv / inv.sum() if inv.sum() > 0 else np.full(n, 1 / n)
                else:
                    tgt = np.full(n, 1 / n)
            else:
                raise ValueError(rule)
            c = float((np.abs(tgt - w) * cost).sum())     # 第一天 w＝0：建倉成本也算
            out_c[i] = c; w = tgt.copy()
        W[i] = w
        g = float((w * A[i]).sum())
        out_r[i] = g - out_c[i]
        cashw = 1 - w.sum()
        tot = (w * (1 + A[i])).sum() + cashw
        w = w * (1 + A[i]) / tot if tot > 0 else w
    df = pd.DataFrame({'ret': out_r, 'cost': out_c}, index=R.index)
    for j, c in enumerate(cols):
        df['w_' + c] = W[:, j]
    return df


# ---------------------------------------------------------------------- 部位日報酬
def _s119():
    sys.path.insert(0, str(AG / 's119_tx_trend_filter'))
    import s119lib
    return s119lib


def component_returns(names, start=None, end=None, slip=2.0):
    """回傳日報酬 DataFrame（只到 end）。可用名稱：
    SURGE（正式 E0|W10_70 日淨值）、0050（同檔含息）、TXBH（TX 買進持有，名目 1 倍）、
    TXMA20_close／TXMA20_open（S119 G1：加權收盤 > 含當日 20 日均線才持有 TX 多單；收盤／隔日開盤成交）、
    E50HEDGE_close／E50HEDGE_open（0050 含息＋加權跌破 20 日線時放空等名目 TX；0050 不動）。
    TX 系列與 0050 的日期以 TX 交易日為準；TX 資料 2016-10-05 起。"""
    out = {}
    nav = pd.read_csv(NAV, parse_dates=['date']).set_index('date')
    if 'SURGE' in names:
        out['SURGE'] = nav[SURGE_COL].pct_change()
    if '0050' in names or any(n.startswith('E50HEDGE') for n in names):
        r50 = nav['0050'].pct_change()
        if '0050' in names:
            out['0050'] = r50
    txn = [n for n in names if n.startswith('TX') or n.startswith('E50HEDGE')]
    if txn:
        L = _s119()
        near, allc = L.load_tx()
        tw = L.load_taiex(near['date'])
        mk = L.Market(near, allc)
        p20 = L.target_pos(tw['close'], 20, 0).reindex(mk.dates).values
        for n in txn:
            if n == 'TXBH':
                p = np.ones(len(mk.dates)); ex = 'close'
            elif n.startswith('TXMA20'):
                p = p20; ex = n.split('_')[1]
            else:
                p = p20 - 1.0; ex = n.split('_')[1]          # 站上 0、跌破 −1（放空 TX）
            sim = L.simulate(mk, p, ex, slip=slip, end=end)
            r = sim['net']
            if n.startswith('E50HEDGE'):
                r = r50.reindex(r.index) + r
            out[n] = r
    df = pd.DataFrame(out)
    if start:
        df = df.loc[start:]
    if end:
        df = df.loc[:end]
    return df.iloc[1:] if len(df) and df.iloc[0].isna().all() else df


# ====================================================================== 三、績效
def metrics(r, segments=None):
    r = pd.Series(r).dropna()
    if len(r) < 5:
        return {'n_days': int(len(r))}
    eq = (1 + r).cumprod(); yrs = len(r) / ANN
    dd = eq / eq.cummax() - 1
    out = dict(n_days=int(len(r)), start=str(r.index[0].date()), end=str(r.index[-1].date()),
               CAGR=float(eq.iloc[-1] ** (1 / yrs) - 1), vol=float(r.std(ddof=1) * math.sqrt(ANN)),
               sharpe=float(r.mean() / r.std(ddof=1) * math.sqrt(ANN)) if r.std() > 0 else float('nan'),
               maxDD=float(dd.min()), skew=float(r.skew()), kurt=float(r.kurt() + 3))
    for name, (a, b) in (segments or {}).items():
        x = r.loc[a:b]
        if len(x) > 1:
            e = (1 + x).cumprod()
            out['seg_' + name] = dict(ret=float(e.iloc[-1] - 1), maxDD=float((e / e.cummax() - 1).min()))
    return out


def dsr(sr_ann, n_obs, n_trials, skew=0.0, kurt=3.0, sr_var_ann=None):
    """Deflated Sharpe Ratio（Bailey & López de Prado 2014）。sr_ann：年化 Sharpe；n_obs：日數；n_trials：試驗數；
    sr_var_ann：各試驗年化 Sharpe 的變異數（未知時用 0.5² 當保守預設，於報告註明）。回傳機率（0～1）。"""
    from statistics import NormalDist
    nd = NormalDist()
    sr = sr_ann / math.sqrt(ANN)
    v = (sr_var_ann if sr_var_ann is not None else 0.25) / ANN
    g = 0.5772156649
    e_max = math.sqrt(v) * ((1 - g) * nd.inv_cdf(1 - 1 / n_trials) + g * nd.inv_cdf(1 - 1 / (n_trials * math.e)))
    den = math.sqrt(max(1e-12, 1 - skew * sr + (kurt - 1) / 4 * sr * sr))
    return float(nd.cdf((sr - e_max) * math.sqrt(n_obs - 1) / den))
