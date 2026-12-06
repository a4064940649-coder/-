#!/usr/bin/env python3
"""LONG-S20 共用：S20「持續成長」篩選（μ÷σ 等 7 條＋安慰劑）搬到 2008～2026 長期引擎（S75 V_BRIDGE 連續帳戶）。一律 python3 -I -B。不寫任何檔。

做法（PREREG.txt 第三節）：
- 引擎：longtool 內的引擎副本 T.simulate_lt（無掛勾時＝s10lib.simulate_s10 逐位）＋原函式 s10lib.make_signal_s10／variant_S（E0）。
  不用 longtool 掛勾；規則直接在 make_signal_s10 的 F1 名單（sig／rank）上拿掉不合規則的股票（＝原 s20lib.apply_rule 的寫法），不遞補、不改出場與名額，
  空出的錢照引擎掃進 0050。訊號依 (IFRS 口徑, 位移) 快取，各規則共用（只讀）。
- 特徵（只用訊號日已公布的月營收；與 SURGE 同一份 D＝營收(m)−營收(m−12)）：
    μ、σ＝D(m−1…m−24) 的平均與樣本標準差（24 個全有值；兩段式；σ ≤ 1e-9×(窗內|D|平均＋1e-12) 當缺值，同 s17lib.zscore／原 s20lib.growth_features）
    MS＝μ÷σ；MU＝1.0（μ>0）／0.0；NPOS12＝D(m−1…m−12) > 0 的個數（12 個全有值）。只在該口徑 SURGE 有值的格子給值。
- IFRS 斷點（2013-01 起合併營收）：
    MASK：2013 年的 D 缺值（原 s20lib 寫法延伸到 2008）。
    B2（主，同 V_BRIDGE＝s71lib.rev_rule('B2')）：營收月 ≤ 2012-12 照 MASK；營收月 2013-01 用 k_1、2013-02 用 k_2、2013-03 起用 k_3
        （k_n＝s71lib.scope_ratio，只用 2013 年前 n 個月以前已公布的營收），2012-12 以前營收 × k_n 後重算 D（s71lib._d_b2：k 缺值公司 2013 年 D 缺值），
        再算 μ、σ、NPOS12。μ÷σ 對「同公司整段營收乘常數」不變，NPOS12 也不變（D 同乘），所以營收月 ≤ 2012-12 用未校正營收即可。
        營收月 ≥ 2016-01 的視窗（D(m−24) 起）不含任何 2012 年以前營收，B2＝MASK（驗收）。
"""
import sys, math, gc
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                            # noqa: E402
from longtool import s10lib, K, LB, COSTS, cslib               # noqa: E402

S71 = K.S71
s17lib = K.s17lib
BREAK = S71.BREAK
FIRST_MONTH = pd.Period('2008-01', 'M')
TRAIN_LAST_MONTH = pd.Period('2018-11', 'M')                    # 訓練：營收月份 ≤ 2018-11（訊號日 2008-02～2018-12）
VALID_FIRST_MONTH = pd.Period('2018-12', 'M')                   # 驗證：營收月份 ≥ 2018-12（訊號日 2019-01～2026-10）

# 原 S20 PREREG.json 的 7 條候選＋安慰劑（門檻數字原樣，不重算）
RULES = [
    dict(id='MS33', feat='MS', op='>=', thr=-0.005505430893077396),
    dict(id='MS50', feat='MS', op='>=', thr=0.23619318639113435),
    dict(id='MS67', feat='MS', op='>=', thr=0.48267890943270125),
    dict(id='MU', feat='MU', op='>', thr=0.5),
    dict(id='NP6', feat='NPOS12', op='>=', thr=6.0),
    dict(id='NP8', feat='NPOS12', op='>=', thr=8.0),
    dict(id='NP9', feat='NPOS12', op='>=', thr=9.0),
]
PLACEBO = dict(id='LOW', feat='MS', op='<', thr=0.23619318639113435)
RULE = {r['id']: r for r in RULES + [PLACEBO]}
CAND = [r['id'] for r in RULES]
CELLS = ['CUR'] + CAND + ['LOW']
ALLPASS = dict(id='ALLPASS', feat='MS', op='>=', thr=-np.inf)  # 驗收 A2：MS ≥ −∞（有值就通過）

COSTD = {'strict': dict(COSTS['strict']), 'x125': dict(cmult=1.25, xslip=0.003, oddx=0.0), 'x2': dict(cmult=2.0, xslip=0.003, oddx=0.0)}
PATHS = [(s, c) for s in K.SHIFTS for c in K.CAPS]              # 20 條：位移 0～3 × 本金 60／80／100／150／200 萬
PKEY = lambda s, c: f'{int(c / 1e4)}萬|+{s}'
MAIN = (0, 1e6)
SEGS = {'TR': ('2008-01', '2018-12'), 'VA': ('2019-01', '2026-10'), 'H1': ('2008-01', '2015-06'), 'H2': ('2015-07', '2018-12'),
        'V1': ('2019-01', '2023-12'), 'V2': ('2024-01', '2026-10'), 'FULL': ('2008-01', '2026-10'), 'D5': ('2010-03', '2018-12')}
SEG_NAME = {'TR': '訓練 2008-01～2018-12', 'VA': '驗證 2019-01～2026-10', 'H1': '2008-01～2015-06', 'H2': '2015-07～2018-12',
            'V1': '2019-01～2023-12', 'V2': '2024-01～2026-10', 'FULL': '全期', 'D5': 'DATA-05 訓練段 2010-03～2018-12'}
BEARS = dict(LB.BEARS)
VBEARS = ['2020上半', '2022', '2024-07～2025-04']                 # 驗證段涵蓋的空頭（V4）
ANN = 245
EPS = 1e-9
_C = {}


# ---------------------------------------------------------------- 特徵
def _msnp(A):
    """A：月份×股票的 D（ndarray）。回傳 (MU, SG, NP)：同原 s20lib.growth_features 的逐窗兩段式。"""
    MU = np.full(A.shape, np.nan); SG = np.full(A.shape, np.nan); NP = np.full(A.shape, np.nan)
    for i0 in range(0, A.shape[1], 400):
        a = A[:, i0:i0 + 400]
        V = s17lib._windows(a, 24)
        full = np.isfinite(V).all(axis=2)
        with np.errstate(invalid='ignore'):
            mu = V.mean(axis=2)
            s = np.sqrt(((V - mu[:, :, None]) ** 2).sum(axis=2) / 23)
            scale = np.abs(V).mean(axis=2)
            pos = full & np.isfinite(s) & (s > 1e-9 * (scale + 1e-12))
            MU[:, i0:i0 + 400] = np.where(pos, mu, np.nan)
            SG[:, i0:i0 + 400] = np.where(pos, s, np.nan)
            V12 = V[:, :, 12:]
            f12 = np.isfinite(V12).all(axis=2)
            NP[:, i0:i0 + 400] = np.where(f12, (V12 > 0).sum(axis=2), np.nan)
        del V
    return MU, SG, NP


def features(P, rule, Rv=None):
    """回傳 dict(MS, MU, NPOS12, mu, sigma：DataFrame（營收月份×P.COLS），Rv, k, ok_rows)。只在 T.surge_rt(rule)['S'] 有值的格子給值。"""
    assert rule in ('B2', 'MASK')
    if Rv is None:
        Rv = S71.rev_table(P.COLS)
    Dm = Rv - Rv.shift(12); Dm[Dm.index.year == 2013] = np.nan
    MU, SG, NP = _msnp(Dm.to_numpy(float))
    ks = {}
    if rule == 'B2':
        for n in (1, 2, 3):
            k, _ = S71.scope_ratio(Rv, n); ks[n] = k
            mu_n, sg_n, np_n = _msnp(S71._d_b2(Rv, k).to_numpy(float))
            rows = (Rv.index == pd.Period(f'2013-{n:02d}', 'M')) if n < 3 else (Rv.index >= pd.Period('2013-03', 'M'))
            rows = np.asarray(rows)
            MU[rows] = mu_n[rows]; SG[rows] = sg_n[rows]; NP[rows] = np_n[rows]
            del mu_n, sg_n, np_n
    S = T.surge_rt(rule)['S']
    assert S.index.equals(Rv.index) and list(S.columns) == list(Rv.columns), 'SURGE 表與營收表格式不同'
    ok = np.isfinite(S.to_numpy(float))
    mk = lambda x: pd.DataFrame(np.where(ok, x, np.nan), index=Rv.index, columns=Rv.columns)
    with np.errstate(invalid='ignore', divide='ignore'):
        MS = MU / SG
    MUb = np.where(np.isfinite(MU), (MU > 0).astype(float), np.nan)
    return dict(MS=mk(MS), MU=mk(MUb), NPOS12=mk(NP), mu=mk(MU), sigma=mk(SG), Rv=Rv, k=ks, Dm=Dm)


def keep_value(F, rule, month, code):
    v = F[rule['feat']].at[month, code]
    if not np.isfinite(v):
        return False
    op = rule['op']
    return bool(v >= rule['thr']) if op == '>=' else (bool(v > rule['thr']) if op == '>' else bool(v < rule['thr']))


# ---------------------------------------------------------------- 訊號與規則
def setup():
    if 'P' not in _C:
        P, U = T.panel()
        _C['P'], _C['U'] = P, U
    return _C['P'], _C['U']


def get_sig(rule, shift):
    key = ('sig', rule, shift)
    if key not in _C:
        P, U = setup()
        _C[key] = s10lib.make_signal_s10(P, U, T.surge_rt(rule), shift=shift)
    return _C[key]


def get_feat(rule):
    key = ('feat', rule)
    if key not in _C:
        P, _ = setup()
        _C[key] = features(P, rule, _C.get('Rv'))
        _C['Rv'] = _C[key]['Rv']
    return _C[key]


def apply_rule(P, sg, F, rule, fresh_from=None):
    """sg＝make_signal_s10 結果。rule＝None（現行）或 RULE dict。fresh_from＝營收月份（之前的訊號列整列清空＝重新起跑）。
    回傳 (S'＝E0 版、sig／rank 複製後拿掉不合規則的 F1 目標；removed＝[(month, code)]；kept＝[(month, code)]）。出場 X、info 不動。"""
    S2, ekw = s10lib.variant_S(sg, 'E0'); assert not ekw
    if rule is None and fresh_from is None:
        return S2, [], [(x['month'], c) for x in sg['info'] for c in x['targets']]
    sig = sg['sig'].copy(); rank = sg['rank'].copy()
    removed, kept = [], []
    for x in sg['info']:
        m = pd.Period(x['month'], 'M'); k = x['k']
        if fresh_from is not None and m < fresh_from:
            sig[k, :] = False; rank[k, :] = np.nan
            continue
        for c in x['targets']:
            if rule is not None and not keep_value(F, rule, m, c):
                j = P.ci[c]
                sig[k, j] = False; rank[k, j] = np.nan
                removed.append((x['month'], c))
            else:
                kept.append((x['month'], c))
    S2 = dict(S2); S2['sig'] = sig; S2['rank'] = rank
    return S2, removed, kept


SIM = {'f': None}                                               # 乾跑時換成假引擎


def myrun(cell, version='v3', cost='strict', rule='B2', shift=0, capital=1e6, fresh=False, block=None, min_frac=0.5):
    """cell＝'CUR'｜規則 id｜'ALLPASS'｜RULE dict。回傳 (nav, lg（含 j）, st, removed)。fresh＝True：只保留營收月份 ≥ 2018-12 的訊號。"""
    P, U = setup()
    T._set_version(version)
    sg = get_sig(rule, shift)
    r = None if cell == 'CUR' else (ALLPASS if cell == 'ALLPASS' else (cell if isinstance(cell, dict) else RULE[cell]))
    F = get_feat(rule) if r is not None else None
    S2, removed, _ = apply_rule(P, sg, F, r, VALID_FIRST_MONTH if fresh else None)
    f = SIM['f'] or T.simulate_lt
    kw = dict(cost=COSTD[cost], capital=capital, cap_pct=0.05, sat_w=0.7, sizing='W10', lock=False, band=0.10, slots=10, ndiv=None, idle='e50', H=None,
              min_frac=min_frac, block=(block or {}))
    nav, lg, st = f(P, S2, U, **kw)
    return nav, lg, st, removed


# ---------------------------------------------------------------- 統計（longlib.window／bears 口徑；驗收核對）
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
        ii = np.flatnonzero((idx >= pd.Timestamp(a)) & (idx <= pd.Timestamp(b)))
        br[k] = (int(ii[0]), int(ii[-1]))
    mid = (len(idx) - 1) // 2
    _B[key] = (out, br, mid)
    return _B[key]


def mdd_arr(x):
    return float((x / np.maximum.accumulate(x) - 1).min())


def underwater(x, i0, i1):
    """完整水下期：段內谷底那天的歷史前高 → 前高到回前高之間的最低點 → 回前高日（索引；沒回到＝None）。"""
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


def pairdiff(a, b):
    return (np.asarray(a, float) - np.asarray(b, float)) * 100


def summ(d):
    d = np.asarray(d, float)
    return dict(npos=int((d > EPS).sum()), med=float(np.median(d)), min=float(d.min()), max=float(d.max()))


def rank_of(vals, key, larger_better=True):
    v0 = vals[key]
    return 1 + sum(1 for k, v in vals.items() if k != key and ((v > v0) if larger_better else (v < v0)))


def block_from(lg, n=5):
    """同 s2lib.block_from：已平倉交易中損益金額最大的 n 筆 → {j: [(進場列, 出場列)]}。"""
    x = lg[lg['why'] != 'open_end'].sort_values('pnl', ascending=False).head(n)
    out = {}
    for r in x.itertuples():
        out.setdefault(int(r.j), []).append((int(r.ent_t), int(r.exit_t)))
    return out, x


def merge_block(a, b):
    out = {}
    for d in (a, b):
        for j, v in d.items():
            for iv in v:
                if iv not in out.setdefault(j, []):
                    out[j].append(iv)
    return out


# ---------------------------------------------------------------- 事後描述：E0 持有期超額（逐字同原 s20lib.outcomes／s13lib）
def outcomes(P, X, sig_ks, cand, end_t):
    O, CF, G, REF, E50, E50O, MK, LIMDN, LIMUP = P.O, P.CF, P.G, P.REF, P.E50, P.E50O, P.MK, P.LIMDN, P.LIMUP
    sig_ks = np.array(sorted(sig_ks))
    res = []
    for k, j in zip(cand['k'].to_numpy(), cand['j'].to_numpy()):
        e = k + 1
        if e > end_t or not (np.isfinite(O[e, j]) and O[e, j] > 0):
            res.append((np.nan, np.nan, -1, 'noopen', False)); continue
        lu = bool(O[e, j] >= LIMUP[e, j] - 1e-9)
        base = CF[e, j] / O[e, j]
        nxt = sig_ks[(sig_ks > k) & (sig_ks <= end_t)]
        flag = next((kk for kk in nxt if X[kk, j]), None)
        lst = np.flatnonzero(MK[e:, j] > 0)
        last_listed = e + int(lst[-1]) if len(lst) else e
        delisted = last_listed < P.T - 1
        x = None; how = None
        if flag is not None:
            t = flag + 1
            while t <= end_t and t <= last_listed and not (np.isfinite(O[t, j]) and O[t, j] > 0 and O[t, j] > LIMDN[t, j] + 1e-9):
                t += 1
            if t <= end_t and t <= last_listed:
                x = t; how = 'rule'
        if x is None and delisted and last_listed <= end_t:
            r = base * G[last_listed, j] / G[e, j] - 1
            r50 = E50[last_listed] / E50O[e] - 1
            res.append((r, r50, last_listed, 'delist', lu)); continue
        if x is None:
            r = base * G[end_t, j] / G[e, j] - 1
            r50 = E50[end_t] / E50O[e] - 1
            res.append((r, r50, end_t, 'truncated', lu)); continue
        r = base * (G[x - 1, j] / G[e, j]) * O[x, j] / REF[x, j] - 1
        r50 = E50O[x] / E50O[e] - 1
        res.append((r, r50, x, how, lu))
    o = pd.DataFrame(res, columns=['ret', 'r50', 'exit_t', 'how', 'limup_open'], index=cand.index)
    o['excess'] = o['ret'] - o['r50']
    return o


def indep_feature(Rv, kser, rule, mi, code):
    """純 Python 獨立重算單一格的 (μ, σ, NPOS12)（驗收 A5）；不合條件回傳 None。"""
    import statistics
    rv = Rv[code]; months = rv.index
    m_t = months[mi]
    use_k = rule == 'B2' and m_t >= BREAK
    kk = None
    if use_k:
        n = 1 if m_t == pd.Period('2013-01', 'M') else (2 if m_t == pd.Period('2013-02', 'M') else 3)
        v = kser[n].get(code, float('nan'))
        kk = float(v) if v == v else None

    def rev(i):
        if i < 0:
            return None
        x = rv.iat[i]
        if not (x == x and x > 0):
            return None
        x = float(x)
        if use_k and months[i] < BREAK and kk is not None:
            x *= kk
        return x

    def dval(i):
        if months[i].year == 2013 and (not use_k or kk is None):
            return None
        a, b = rev(i), rev(i - 12)
        if a is None or b is None:
            return None
        return a - b
    hist = [dval(mi - q) for q in range(1, 25)]
    if any(v is None for v in hist):
        return None
    mu = statistics.fmean(hist); s = statistics.stdev(hist)
    if not s > 1e-9 * (statistics.fmean([abs(v) for v in hist]) + 1e-12):
        return None
    return mu, s, sum(1 for v in hist[:12] if v > 0)
