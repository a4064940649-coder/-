#!/usr/bin/env python3
"""LONG-S10 共用：S10 出場家族 11 種 × 2 格搬到 2008～2026 長期引擎（V_BRIDGE 連續帳戶）。一律 python3 -I -B。不寫任何檔（寫檔由 run_long_s10.py 決定）。

做法（PREREG.txt 第三節）：不用 longtool 掛勾，直接用 longtool 內的引擎副本 T.simulate_lt（無掛勾時＝s10lib.simulate_s10 逐位）＋原函式
s10lib.make_signal_s10／variant_S。出場定義全部照 s10lib.ENGINE；唯一修改＝DMA60 主口徑只在「當日有成交」時看每日季線（停牌日價格凍結不產生假出場），
原字面版叫 DMA60_lit（只描述）。訊號依 (rule, shift) 快取，各出場共用（只讀）。
"""
import sys, math, gc
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                            # noqa: E402
from longtool import s10lib, K, LB, COSTS                      # noqa: E402

EXITS = list(s10lib.EXITS)                                      # E0 R10 R15 R30 MA20 MANO DMA60 TS15 TS25 TS15M RQ6
NEW = [e for e in EXITS if e != 'E0']
CELLS = {'W10_70': 'W10', 'WN_70': 'WN'}
COSTD = {'strict': dict(COSTS['strict']), 'x125': dict(cmult=1.25, xslip=0.003, oddx=0.0), 'x2': dict(cmult=2.0, xslip=0.003, oddx=0.0)}
PATHS = [(s, c) for s in K.SHIFTS for c in K.CAPS]              # 20 條：位移 × 本金
MAIN = (0, 1e6)
SEGS = {'TR': ('2008-01', '2018-12'), 'VA': ('2019-01', '2026-10'), 'H1': ('2008-01', '2015-06'), 'H2': ('2015-07', '2018-12'),
        'V1': ('2019-01', '2023-12'), 'V2': ('2024-01', '2026-10'), 'FULL': ('2008-01', '2026-10'), 'D5': ('2010-03', '2018-12')}
SEG_NAME = {'TR': '訓練 2008-01～2018-12', 'VA': '驗證 2019-01～2026-10', 'H1': '2008-01～2015-06', 'H2': '2015-07～2018-12',
            'V1': '2019-01～2023-12', 'V2': '2024-01～2026-10', 'FULL': '全期', 'D5': 'DATA-05 訓練段 2010-03～2018-12'}
BEARS = dict(LB.BEARS)
ANN = 245
EPS = 1e-9

_C = {}


def setup():
    if 'P' not in _C:
        P, U = T.panel()
        _C['P'], _C['U'] = P, U
        _C['traded'] = np.isfinite(P.C) & (P.C > 0)
    return _C['P'], _C['U']


def get_sig(rule, shift):
    """make_signal_s10（原函式）＋主口徑 DMA60（有成交才看季線）。快取。"""
    key = ('sig', rule, shift)
    if key not in _C:
        P, U = setup()
        sg = s10lib.make_signal_s10(P, U, T.surge_rt(rule), shift=shift)
        sg['XV']['DMA60g'] = sg['XV']['E0'] | (~P.F_MA60 & _C['traded'])
        _C[key] = sg
    return _C[key]


def drop_sig(rule):
    for k in [k for k in _C if isinstance(k, tuple) and k[0] == 'sig' and k[1] == rule]:
        del _C[k]
    gc.collect()


def variant(sg, eid):
    """出場 id → (S', 引擎參數)。DMA60＝有成交才看季線；DMA60_lit＝原字面（s10lib 原樣）。"""
    if eid == 'DMA60':
        S2, kw = s10lib.variant_S(sg, 'E0'); S2['X'] = sg['XV']['DMA60g']; return S2, kw
    if eid == 'DMA60_lit':
        return s10lib.variant_S(sg, 'DMA60')
    return s10lib.variant_S(sg, eid)


SIM = {'f': None}                                               # 乾跑時換成假引擎


def myrun(eid, cell='W10_70', version='v3', cost='strict', rule='B2', shift=0, capital=1e6, min_frac=0.5, block=None, override=None):
    """跑一次，回傳 (nav Series, 交易明細 DataFrame（含 j）, 引擎計數 dict)。override：驗收 A3 用（替換引擎參數或 X）。"""
    P, U = setup()
    T._set_version(version)
    sg = get_sig(rule, shift)
    S2, ekw = variant(sg, eid)
    if override:
        ekw = dict(ekw); ov = dict(override)
        if 'X' in ov:
            S2 = dict(S2); S2['X'] = sg['XV'][ov.pop('X')]
        ekw.update(ov)
    f = SIM['f'] or T.simulate_lt
    kw = dict(cost=COSTD[cost], capital=capital, cap_pct=0.05, sat_w=0.7, sizing=CELLS[cell], lock=False, band=0.10, slots=10, ndiv=None, idle='e50', H=None,
              min_frac=min_frac, block=(block or {}))
    return f(P, S2, U, **kw, **ekw)


# ---------------------------------------------------------------- 統計（longlib.window／bears 口徑；驗收 A6 核對）
_B = {}


def bounds(idx):
    key = (len(idx), idx[0], idx[-1])
    if key in _B:
        return _B[key]
    out = {}
    for k, (a, b) in SEGS.items():
        d0, w0, w1 = LB._bounds(idx, a, b)
        out[k] = (int(idx.get_loc(d0)), int(idx.get_loc(w1)))
    br = {}
    for k, (a, b) in BEARS.items():
        m = (idx >= pd.Timestamp(a)) & (idx <= pd.Timestamp(b))
        ii = np.flatnonzero(m)
        br[k] = (int(ii[0]), int(ii[-1]))
    mid = (len(idx) - 1) // 2
    _B[key] = (out, br, mid)
    return _B[key]


def mdd_arr(x):
    return float((x / np.maximum.accumulate(x) - 1).min())


def underwater(x, i0, i1):
    """完整水下期：段內谷底那天的歷史前高 → 前高到回前高之間的最低點 → 回前高日（索引）；沒回到 = None。"""
    seg = x[i0:i1 + 1]
    dd = seg / np.maximum.accumulate(seg) - 1
    tr = i0 + int(np.argmin(dd))
    pk = int(np.argmax(x[:tr + 1])); pv = x[pk]
    after = np.flatnonzero(x[tr:] >= pv)
    rec = (tr + int(after[0])) if len(after) else None
    end = rec if rec is not None else len(x) - 1
    trf = pk + int(np.argmin(x[pk:end + 1]))
    return dict(depth=float(x[trf] / pv - 1), peak=pk, trough=trf, rec=rec)


def stats(nav):
    """每條淨值：各段 CAGR（245 日）、MDD（含段前一天）；七段段內跌幅；完整水下期深度；前半／後半年化。"""
    idx = nav.index; x = nav.to_numpy(float)
    sb, br, mid = bounds(idx)
    o = {}
    for k, (i0, i1) in sb.items():
        n = i1 - i0
        o[k] = dict(cagr=float((x[i1] / x[i0]) ** (ANN / n) - 1), mdd=mdd_arr(x[i0:i1 + 1]))
    o['bears'] = {k: mdd_arr(x[i0:i1 + 1]) for k, (i0, i1) in br.items()}
    uw = {}
    for k, (i0, i1) in br.items():
        u = underwater(x, i0, i1)
        uw[k] = dict(depth=u['depth'], peak=str(idx[u['peak']].date()), trough=str(idx[u['trough']].date()),
                     recovered=(str(idx[u['rec']].date()) if u['rec'] is not None else None))
    o['uw'] = uw
    n1 = mid; n2 = len(x) - 1 - mid
    o['half1'] = float((x[mid] / x[0]) ** (ANN / n1) - 1); o['half2'] = float((x[-1] / x[mid]) ** (ANN / n2) - 1)
    o['full_cal'] = float((x[-1] / x[0]) ** (365.25 / (idx[-1] - idx[0]).days) - 1)
    o['final'] = float(x[-1])
    return o


# ---------------------------------------------------------------- 標籤（PREREG 第七節）
def pair(va, vb):
    d = (np.asarray(va, float) - np.asarray(vb, float)) * 100
    return d


def ret_label(d):
    npos = int((d > EPS).sum()); med = float(np.median(d))
    if npos >= 15 and med >= 2:
        lab = '好'
    elif npos <= 5 and med <= -2:
        lab = '差'
    else:
        lab = '差不多'
    return dict(npos=npos, med=med, label=lab, edge=bool(min(abs(med - 2), abs(med + 2)) < 0.005))


def dd_label(dd, da):
    nsh = int((dd > EPS).sum()); med = float(np.median(dd)); meda = float(np.median(da))
    can = nsh >= 15 and med >= 2
    lab = ('有效率地壓回撤' if meda >= -2 else '能壓回撤') if can else '不能'
    return dict(nshallow=nsh, med=med, label=lab)


def bear_label(d):
    nsh = int((d > EPS).sum()); med = float(np.median(d))
    lab = '較淺' if (nsh >= 15 and med >= 1) else ('較深' if (nsh <= 5 and med <= -1) else '差不多')
    return dict(nshallow=nsh, med=med, label=lab)


def rank_of(vals, key, larger_better=True):
    """名次＝1＋嚴格優於 key 的個數。"""
    v0 = vals[key]
    return 1 + sum(1 for k, v in vals.items() if k != key and ((v > v0) if larger_better else (v < v0)))


def spearman(a, b):
    ra = pd.Series(a).rank().to_numpy(); rb = pd.Series(b).rank().to_numpy()
    return float(np.corrcoef(ra, rb)[0, 1])


# ---------------------------------------------------------------- 驗收 A4／A5 用：每日型出場標記日獨立重算
def first_sellable(P, m):
    """標記日 m 之後第一個可賣日列表的函式（回傳 callable）。"""
    def f(j):
        u = m + 1
        while u < P.T:
            o = P.O[u, j]
            if np.isfinite(o) and o > 0 and o > P.LIMDN[u, j] + 1e-9:
                return u
            u += 1
        return None
    return f


def audit_daily(P, lg, eid, sg, ma60, ex_day):
    """每日型出場（DMA60／DMA60_lit：why='ma_daily'；TS15／TS25：why='trail'）逐筆用 G 重算。
    回傳 dict：n、cond_bad（標記日條件不成立或之前已成立）、late（出場日晚於第一個可賣日，原因另列）、on_suspend、on_exright、明細（前 50 筆）。"""
    G, C, O = P.G, P.C, P.O
    traded = _C['traded']
    sigrows = sg['sigrows']
    trail = {'TS15': 0.15, 'TS25': 0.25}.get(eid)
    why = 'trail' if trail else 'ma_daily'
    X0 = sg['XV']['E0']
    rows = []
    x = lg[lg['why'] == why]
    for r in x.itertuples():
        j, e, xt = int(r.j), int(r.ent_t), int(r.exit_t)
        cand = None
        gmis = False
        if trail:
            # 主：用 G 獨立重算；另用引擎同式（CF÷O 再連乘 1+R）核對，兩者標記日不同時記 g_mismatch（不算觸發錯）
            g = (P.CF[e, j] / O[e, j]) * G[e:xt, j] / G[e, j]
            pk = np.maximum.accumulate(g)
            hit = np.flatnonzero(g <= pk * (1 - trail) * (1 + 1e-6))
            cand = (e + int(hit[0])) if len(hit) else None
            gr = (P.CF[e, j] / O[e, j]) * np.cumprod(np.r_[1.0, 1 + P.R[e + 1:xt, j]])
            pr = np.maximum.accumulate(gr)
            hr = np.flatnonzero(gr <= pr * (1 - trail) * (1 + 1e-9))   # 1e-9：連乘順序不同的浮點誤差（正式跑第 1 次停在 1 筆恰好 0.750000 的邊界）
            cr = (e + int(hr[0])) if len(hr) else None
            if cr != cand:
                gmis = True
                cand = cr
        else:
            # 引擎在進場日收盤就看 X（含進場日）；訊號日的標記原因會是 'rule'，所以只看非訊號日
            ok = (G[e:xt, j] <= ma60[e:xt, j]) & np.isfinite(ma60[e:xt, j]) & ~sigrows[e:xt]
            if eid == 'DMA60':
                ok &= traded[e:xt, j]
            hit = np.flatnonzero(ok)
            cand = (e + int(hit[0])) if len(hit) else None
        bad = cand is None
        # 標記日之前不能有 E0 訊號日標記（否則原因會是 rule）
        if not bad:
            pre = np.flatnonzero(sigrows[e + 1:cand + 1] & X0[e + 1:cand + 1, j])
            if len(pre):
                bad = True
        su = first_sellable(P, cand)(j) if not bad else None
        late = (not bad) and (su != xt)
        rows.append(dict(code=str(P.COLS[j]), ent=str(P.IDX[e].date()), mark=(str(P.IDX[cand].date()) if cand is not None else None),
                         exit=str(P.IDX[xt].date()), cond_bad=bool(bad), late=bool(late),
                         late_cap=bool(late and su is not None and np.isfinite(P.AMT[su, j]) and r.shares * O[su, j] > 0.05 * P.AMT[su, j]),
                         on_suspend=bool(cand is not None and not traded[cand, j]), on_exright=bool(cand is not None and ex_day[cand, j]),
                         g_mismatch=bool(gmis), mark_t=cand, j=j))
    df = pd.DataFrame(rows)
    if not len(df):
        return dict(n=0, cond_bad=0, late=0, late_cap=0, on_suspend=0, on_exright=0, g_mismatch=0, rows=[])
    return dict(n=int(len(df)), cond_bad=int(df['cond_bad'].sum()), late=int(df['late'].sum()), late_cap=int(df['late_cap'].sum()), g_mismatch=int(df['g_mismatch'].sum()),
                on_suspend=int(df['on_suspend'].sum()), on_exright=int(df['on_exright'].sum()),
                exright_rows=df[df['on_exright']].drop(columns=['mark_t', 'j']).to_dict('records'),
                late_rows=df[df['late']].drop(columns=['mark_t', 'j']).to_dict('records')[:30], _df=df)


def exright_mask(P):
    """推定除權息日：(1+R)÷(C÷前一日 CF)−1 > 2%（還原把除權息的跌幅補回去）。"""
    with np.errstate(invalid='ignore', divide='ignore'):
        raw = np.full(P.C.shape, np.nan); raw[1:] = P.C[1:] / P.CF[:-1]
        adj = (1 + P.R) / raw - 1
    m = np.isfinite(adj) & (adj > 0.02)
    return m


def show_days(P, j, t, ma60, n=3):
    out = []
    for u in range(max(t - n, 0), min(t + n + 1, P.T)):
        out.append(dict(date=str(P.IDX[u].date()), O=float(P.O[u, j]), C=float(P.C[u, j]), R=round(float(P.R[u, j]), 6), G=round(float(P.G[u, j]), 6),
                        MA60=round(float(ma60[u, j]), 6), F60=bool(P.F_MA60[u, j]), traded=bool(_C['traded'][u, j])))
    return out
