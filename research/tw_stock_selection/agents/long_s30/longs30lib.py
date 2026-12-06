#!/usr/bin/env python3
"""LONG-S30 規則程式庫：S30「底倉＋空位改成低 β 組合（LOWB）」搬到 2008-01～2026-10 長期連續帳戶（LONG-TOOL）。一律 python3 -I -B。
只讀，不寫任何檔（寫檔由 run_long_s30.py 決定）；不改 longtool／s10lib／任何既有檔。

組合（照原 S30 s30lib.py 的 LOWB 定義逐項搬過來；差別只在起點與股池來源，見 PREREG 第三節）
  形成日 d＝每季（3、6、9、12 月）最後一個交易日，2007-12-31 起到 2026-09-30（76 次）；成交＝d 的下一個交易日收盤再平衡成等權。
  股池：上市（MK＝1）、d 當天有成交、非 91 開頭、非創新板（s4lib.innov_panel）、PIT 市值有值且 > 0、β 有值；
        PIT 市值＝63 交易日前股數 × 收盤（同 s24／原 s30lib.mcap；股數檔 o_lc_sector_rotation_pit/data/shares_full.parquet）；
        市值前 150 名中 β 最低 30 檔等權（同 β 依欄號）。
  β＝過去 252 列（t−251…t）日報酬對 0050 含息日報酬的 OLS 斜率（只用股票有成交的日子；剔除 0050 分割停牌 2025-06-11～17）；有效日 < 200 → 無值。
  代理敏感度 size='amt'：市值換成「過去 60 列有成交日平均成交值（至少 40 天）」排名前 150（不需股數檔；只當代理誤差檢查）。
  指數：第一次成交列＝回測第一天 P.t0（2008-01-02）收盤，之前＝0050（不使用；引擎從 P.t0 才開始）。成分股停牌或下市 → 報酬 0（R 已是 0），
        價值凍結到下次再平衡。開盤指數 Do 用成分股真開盤價（O÷REF，無開盤＝1）。
  內部換手成本（strict）：買＝手續費 FEE＋滑價；賣＝FEE＋證交稅 0.3%＋滑價；滑價＝半個跳動點÷價＋0.3%（同原 s30lib）。成本 ×2：三項都 ×2（同引擎 cmult）。
引擎包裝 base_swap()：模擬期間把 P.E50／E50O 換成組合指數、E50O_raw／E50C_raw 換成 100，並把引擎內 0050 進出成本換成組合成本
  （longtool 引擎副本的全域 TAX_ETF→0.3%；stlib.etf_tick→每邊滑價 0.4%），離開時還原（含例外）。B＝None 完全不動。
  底倉與空位一起換（引擎把兩者當同一個部位，無法分開；同原 S30）。衛星選股、出場、每檔金額、帶狀拉回全部不動。
"""
import sys, math
from contextlib import contextmanager
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                          # noqa: E402
LB = T.LB
K = T.K
stlib = T._G['stlib']
cslib = T.cslib
SHARES = AG / 'o_lc_sector_rotation_pit' / 'data' / 'shares_full.parquet'
TOPN, NB, WIN, MINOBS, LAG = 150, 30, 252, 200, 63
XSLIP = 0.003
FEE = float(T._G['FEE'])                                      # 0.001425 × 0.28
TAX_STK = 0.003
TAX_ETF0 = float(T._G['TAX_ETF'])                             # 0.001（原 0050）
SB_BASKET = 0.004                                             # 引擎資金進出組合：每邊滑價（0.3% 額外＋約 0.1% 半個跳動點；同原 S30）
SUSP = K.s17lib.SUSP                                         # 0050 分割停牌 2025-06-11～17


# ---------------------------------------------------------------- 形成日與特徵
def formation_rows(P):
    idx = pd.DatetimeIndex(P.IDX)
    me = pd.Series(np.arange(P.T), index=idx).groupby(idx.to_period('M')).max()
    out = []
    for m, t in me.items():
        if m.month in (3, 6, 9, 12) and m >= pd.Period('2007-12', 'M') and t + 1 < P.T:
            out.append((int(t), int(t + 1)))
    assert out[0][1] == P.t0, '第一次成交列必須是回測第一天'
    return out


def mcap(P):
    sh = pd.read_parquet(SHARES)
    sh = sh.reindex(sh.index.union(P.IDX)).ffill().reindex(P.IDX).reindex(columns=P.COLS).to_numpy(np.float64)
    now = sh * P.CF
    MC = np.full((P.T, P.N), np.nan)
    MC[LAG:] = now[:-LAG] * (P.G[LAG:] / P.G[:-LAG])
    return np.where(np.isfinite(MC), MC, now)


def amt60(P):
    a = np.where(P.has, P.AMT, np.nan)
    return pd.DataFrame(a).rolling(60, min_periods=40).mean().to_numpy()


def e50_ret(P, E50):
    r = np.r_[np.nan, E50[1:] / E50[:-1] - 1]
    idx = pd.DatetimeIndex(P.IDX)
    r[(idx >= pd.Timestamp(SUSP[0])) & (idx <= pd.Timestamp(SUSP[1]))] = np.nan
    return r


def beta_at(P, t, rm):
    a = max(0, t - WIN + 1)
    X = np.where(P.has[a:t + 1], P.R[a:t + 1], np.nan)
    y = rm[a:t + 1][:, None]
    ok = np.isfinite(X) & np.isfinite(y)
    n = ok.sum(0).astype(float)
    with np.errstate(invalid='ignore', divide='ignore'):
        xm = np.where(ok, X, 0).sum(0) / n
        ym = np.where(ok, y, 0).sum(0) / n
        dx = np.where(ok, X - xm, 0); dy = np.where(ok, y - ym, 0)
        beta = (dx * dy).sum(0) / (dy * dy).sum(0)
    beta[n < MINOBS] = np.nan
    return beta, n


def holdings(P, size='mcap'):
    """每個形成日的 LOWB 持股（欄號）。回傳 (H{t_form: array}, info list, FR)。"""
    FR = formation_rows(P)
    INNOV, _ = K.s4lib.innov_panel(P)
    SZ = mcap(P) if size == 'mcap' else amt60(P)
    rm = e50_ret(P, P.E50)
    H = {}; info = []
    for t, te in FR:
        beta, n = beta_at(P, t, rm)
        sz = SZ[t]
        elig = (P.MK[t] == 1) & P.has[t] & P.not91 & ~INNOV[t] & np.isfinite(sz) & (sz > 0) & np.isfinite(beta)
        cand = np.flatnonzero(elig)
        top = cand[np.argsort(-sz[cand], kind='stable')][:TOPN]
        ob = top[np.lexsort((top, beta[top]))]
        H[t] = np.sort(ob[:NB])
        info.append(dict(form=str(P.IDX[t].date()), trade=str(P.IDX[te].date()), n_elig=int(elig.sum()), n_top=int(len(top)), n_hold=int(len(H[t])),
                         beta_mean=float(np.mean(beta[H[t]])), beta_med_top=float(np.median(beta[top]))))
    return H, info, FR


# ---------------------------------------------------------------- 組合指數
def _slip(px, cm):
    px = np.asarray(px, float)
    with np.errstate(invalid='ignore', divide='ignore'):
        s = 0.5 * cslib.tick(px) / px + XSLIP
    return cm * np.where(np.isfinite(s), s, SB_BASKET)


def basket_index(P, H, FR, cm=1.0):
    """等權、每季於成交列收盤再平衡；P.t0 收盤建倉（建倉成本由引擎的資金進出成本負擔，指數本身不另扣）。
    回傳 dict(Dc, Do, turns)。P.t0 之前＝0050（引擎不使用）。"""
    Tn = P.T; t0 = P.t0
    fee, tax = FEE * cm, TAX_STK * cm
    Dc = np.array(P.E50, float).copy(); Do = np.array(P.E50O, float).copy()
    Dc[t0 + 1:] = np.nan; Do[t0 + 1:] = np.nan
    tes = {te: t for t, te in FR}
    hold = H[FR[0][0]]
    W = float(Dc[t0])
    v = np.full(len(hold), W / len(hold))
    turns = [dict(date=str(P.IDX[t0].date()), turnover=1.0, cost=0.0)]
    for t in range(t0 + 1, Tn):
        o = P.O[t, hold]; ref = P.REF[t, hold]
        ro = np.where(np.isfinite(o) & (o > 0) & np.isfinite(ref) & (ref > 0), o / ref, 1.0)
        tot0 = v.sum()
        Do[t] = Dc[t - 1] * float((v * ro).sum() / tot0)
        r = np.nan_to_num(P.R[t, hold], nan=0.0)
        v = v * (1 + r)
        Dc[t] = Dc[t - 1] * float(v.sum() / tot0)
        if t in tes:
            new = H[tes[t]]
            Wt = float(v.sum())
            cur = dict(zip(hold.tolist(), v.tolist()))
            allj = sorted(set(cur) | set(new.tolist()))
            sl = dict(zip(allj, _slip(P.CF[t, allj], cm).tolist()))
            newset = set(new.tolist())
            cost = 0.0
            for _ in range(3):
                tgt = (Wt - cost) / len(new)
                cost = 0.0; to = 0.0
                for j in allj:
                    d = (tgt if j in newset else 0.0) - cur.get(j, 0.0)
                    if d < 0:
                        cost += -d * (fee + tax + sl[j]); to += -d
                    else:
                        cost += d * (fee + sl[j])
            tgt = (Wt - cost) / len(new)
            hold = new; v = np.full(len(new), tgt)
            turns.append(dict(date=str(P.IDX[t].date()), turnover=to / Wt, cost=cost / Wt))
            Dc[t] = Dc[t] * (v.sum() / Wt)
        else:
            v = v * (Dc[t] / v.sum())
    assert np.isfinite(Dc[t0:]).all() and np.isfinite(Do[t0 + 1:]).all(), '組合指數有 NaN'
    return dict(Dc=Dc, Do=Do, turns=turns)


def swap_arrays(P, D):
    return dict(E50=np.array(D['Dc'], float), E50O=np.array(D['Do'], float), E50O_raw=np.full(P.T, 100.0), E50C_raw=np.full(P.T, 100.0),
                sb=SB_BASKET, tax=TAX_STK)


@contextmanager
def base_swap(P, B):
    """B＝None：完全不動。B＝dict：暫時換 0050 陣列與引擎的 0050 進出成本，離開時還原（含例外）。
    B['sb'] 為 None：只換陣列、不換成本（驗收「包裝本身不改結果」用）。"""
    if B is None:
        yield
        return
    keys = ('E50', 'E50O', 'E50O_raw', 'E50C_raw')
    old = {k: getattr(P, k) for k in keys}
    old_tick, old_tax = stlib.etf_tick, T._G['TAX_ETF']
    try:
        for k in keys:
            setattr(P, k, B[k])
        if B.get('sb') is not None:
            sb = float(B['sb'])
            stlib.etf_tick = lambda p, _sb=sb: 2.0 * _sb * p          # 引擎：sl50＝0.5 × cm × etf_tick(po) ÷ po＝cm × sb
            T._G['TAX_ETF'] = float(B['tax'])
        yield
    finally:
        for k in keys:
            setattr(P, k, old[k])
        stlib.etf_tick = old_tick; T._G['TAX_ETF'] = old_tax


def run(B, **kw):
    P, _ = T.panel()
    with base_swap(P, B):
        return T.run(**kw)


# ---------------------------------------------------------------- V3：禁買最賺 5 筆（selector 掛勾；無狀態）
def ban_windows(res, a, b, n=5):
    """主跑已出場交易中、進場日在 [a 月, b 月] 的損益金額最大 n 筆 → {欄號: [(進場列, 出場列)]}（同 s2lib.block_from）。"""
    lg = res.trades_j
    pa, pb = pd.Period(a, 'M').to_timestamp(), pd.Period(b, 'M').to_timestamp(how='end')
    x = lg[(lg['why'] != 'open_end') & (lg['ent_date'] >= pa) & (lg['ent_date'] <= pb)].sort_values('pnl', ascending=False).head(n)
    out = {}
    for r in x.itertuples():
        out.setdefault(int(r.j), []).append((int(r.ent_t), int(r.exit_t)))
    top = [dict(code=str(r.code), ent=str(r.ent_date.date()), exit=str(r.exit_date.date()), pnl=float(r.pnl), ret=float(r.ret)) for r in x.itertuples()]
    return out, top


def make_ban_selector(blk):
    """執行日 t＝k＋1 落在禁買窗內的股票從名單拿掉（等同引擎 block：該日不買，不遞補）；其餘照原名單、依原 SURGE 分數排序。
    沒有要拿掉的股票時回傳 None（＝原版）。只用訊號列 k 當時的名單與分數；禁買窗是事後選的（V3 本來就是事後壓力測試）。"""
    def sel(c):
        t = c.t_exec
        drop = [j for j in c.default_targets if any(a <= t <= b for a, b in blk.get(int(j), ()))]
        if not drop:
            return None
        keep = [j for j in c.default_targets if j not in drop]
        sc = np.array([c.score[j] for j in keep], float)
        order = np.lexsort((np.arange(len(keep)), -np.nan_to_num(sc, nan=-1e18)))
        return [int(keep[i]) for i in order]
    return sel


def make_identity_selector():
    """驗收用：回傳原名單（依分數排序），應與不掛勾逐位相同。"""
    def sel(c):
        keep = list(c.default_targets)
        sc = np.array([c.score[j] for j in keep], float)
        order = np.lexsort((np.arange(len(keep)), -np.nan_to_num(sc, nan=-1e18)))
        return [int(keep[i]) for i in order]
    return sel


# ---------------------------------------------------------------- 成績
SEGJ = {'訓練_2008-01～2018-12': ('2008-01', '2018-12'), '驗證_2019-01～2026-10': ('2019-01', '2026-10'),
        '2008-01～2015-06': ('2008-01', '2015-06'), '2015-07～2018-12': ('2015-07', '2018-12'), '全期': ('2008-01', '2026-10')}


def seg_metrics(n):
    o = {}
    for k, (a, b) in SEGJ.items():
        w = LB.window(n, a, b)
        o[k] = dict(CAGR=w['CAGR'], CAGR_cal=w['CAGR_cal'], maxDD=w['maxDD'], sharpe=w['sharpe'], calmar=w['calmar'])
    o['bears'] = {k: v['mdd'] for k, v in LB.bears(n).items()}
    return o


def capm_beta(nav, bench, a=None, b=None):
    x = nav.loc[a:b].dropna(); y = bench.reindex(x.index)
    rx = x.pct_change().dropna(); ry = y.pct_change().reindex(rx.index)
    ok = np.isfinite(rx.to_numpy()) & np.isfinite(ry.to_numpy()) & (ry.to_numpy() != 0)
    X = ry.to_numpy()[ok]; Y = rx.to_numpy()[ok]
    bt = float(np.cov(X, Y)[0, 1] / np.var(X, ddof=1))
    return dict(beta=bt, alpha_ann=float(np.mean(Y) - bt * np.mean(X)) * 245, n=int(ok.sum()))
