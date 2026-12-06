#!/usr/bin/env python3
"""LONG-S17 共用：S17 的 7 個 SURGE 定義（STD、W12、W36、RATE、SM3、NOMU、ROB）搬到 2008～2026 長期引擎的 V_BRIDGE（B2）／V_MASK 口徑。
只讀 import（不改任何既有檔）：longtool → s75lib → s71lib（rev_table、scope_ratio、BREAK）→ s17lib（zscore、DEF_SPEC）、cslib（ins15_mask_row）。
一律 python3 -I -B。不寫任何檔。

定義（照原 S17 DEF_SPEC，每個只改一個維度；zscore＝s17lib.zscore 原函式，σ ≤ 1e-9×窗內|D|平均 → 缺值）：
  STD  D＝R(m)−R(m−12)；(D−μ)÷σ，μ、σ 用 D(m−1…m−24)
  W12  視窗 12；W36 視窗 36；RATE D＝R(m)÷R(m−12)−1；SM3 D＝3 個月合計年增金額；NOMU D÷σ；ROB (D−中位數)÷(1.4826×MAD)
IFRS 斷點（2013-01 起合併營收）：
  「跨斷點列」＝D 同時用到 2012-12（含）以前與 2013-01（含）以後營收的月份：單月定義＝2013 年；SM3＝2013-01～2014-02。
  MASK：跨斷點列 D 缺值（＝原 S17 寫法延伸到 2008 年；S71 rev_rule('MASK') 的 STD 逐格相同）。
  B2  ：S71 規則一般化——訊號列 ≤ 2012-12 照 MASK；營收月 2013-01 用 k_1、2013-02 用 k_2、2013-03 起用 k_3（k_n＝S71.scope_ratio，只用當時已公布月份），
        2012-12 以前營收 × k_n 後重算 D 與 z；k 缺值的公司，跨斷點列 D 缺值。STD 與 S71 rev_rule('B2') 逐格相同（驗收）。
  所有定義對「同一公司整段營收乘常數」不變（z 值不變），所以訊號列 ≤ 2012-12 用未校正營收即可。
2008 年前資料：營收檔 2005-01 起；不回填。z 值缺值的月份照算缺值；訊號月份 ≥ 2008-01（同 V_BRIDGE）。"""
import numpy as np, pandas as pd
import longtool as T
from longtool import K, cslib

S71 = K.S71
s17lib = K.s17lib
DEFS = ['STD', 'W12', 'W36', 'RATE', 'SM3', 'NOMU', 'ROB']
SPEC = {d: dict(s17lib.DEF_SPEC[d]) for d in DEFS}
assert [SPEC[d]['win'] for d in DEFS] == [24, 12, 36, 24, 24, 24, 24]
FIRST_MONTH = pd.Period('2008-01', 'M')
BREAK = S71.BREAK
assert str(BREAK) == '2013-01'


def d_of(R, d):
    """R：月份×股票營收（DataFrame）。回傳該定義的 D（未遮罩）。"""
    sp = SPEC[d]
    if sp['smooth'] == 3:
        R3 = R.rolling(3, min_periods=3).sum()
        return R3 - R3.shift(12)
    if sp['scale'] == 'rate':
        return (R / R.shift(12) - 1).replace([np.inf, -np.inf], np.nan)
    return R - R.shift(12)


def cross_rows(idx, d):
    """跨斷點列（布林，index＝月份）。"""
    if SPEC[d]['smooth'] == 3:
        return np.asarray((idx >= BREAK) & (idx <= pd.Period('2014-02', 'M')))
    return np.asarray(idx.year == 2013)


def z_of(D, d):
    return s17lib.zscore(D, SPEC[d]['win'], SPEC[d]['center'])


def family(P, rule, defs=DEFS, Rv=None):
    """回傳 dict(S={def: Z DataFrame（月份×P.COLS）}, n_sigma0={def: int}, Rv, k={n: Series})。rule＝'B2'｜'MASK'。"""
    assert rule in ('B2', 'MASK')
    if Rv is None:
        Rv = S71.rev_table(P.COLS)
    pre = np.asarray(Rv.index < BREAK)
    ks = {n: S71.scope_ratio(Rv, n)[0] for n in (1, 2, 3)} if rule == 'B2' else {}
    out, n0 = {}, {}
    for d in defs:
        cr = cross_rows(Rv.index, d)
        Dm = d_of(Rv, d); Dm[cr] = np.nan
        Z, nz = z_of(Dm, d)
        if rule == 'B2':
            for n in (1, 2, 3):
                kv = ks[n].reindex(Rv.columns).to_numpy(float)
                A = Rv.to_numpy(float).copy()
                A[pre] = A[pre] * np.where(np.isfinite(kv), kv, 1.0)[None, :]
                Dn = d_of(pd.DataFrame(A, index=Rv.index, columns=Rv.columns), d)
                Dv = np.array(Dn.to_numpy(float), copy=True)
                Dv[np.ix_(cr, ~np.isfinite(kv))] = np.nan
                Zn, _ = z_of(pd.DataFrame(Dv, index=Rv.index, columns=Rv.columns), d)
                rows = (Z.index == pd.Period(f'2013-{n:02d}', 'M')) if n < 3 else (Z.index >= pd.Period('2013-03', 'M'))
                Z.loc[rows] = Zn.loc[rows]
        Z[Z.index < FIRST_MONTH] = np.nan
        out[d] = Z; n0[d] = int(nz)
    return dict(S=out, n_sigma0=n0, Rv=Rv, k=ks)


def make_selector(Z, P, U, depth=10, mom_lo=0.10, nsel=10, keep_n=20, log=None, ties=None):
    """工廠：每次 run 重建（閉包不存決策狀態；log 只記錄）。訊號列 k、營收月 m：
       s＝該定義 Z[m] 經 cslib.ins15_mask_row（15 日期限公司在期限前看不到當月營收）；
       若 U[k0]（k0＝未位移的訊號列）內 s 有值 < 50 檔 →「該月不換股」：targets＝[]、keep＝全部（持股不因 E0 出場；引擎照樣做底倉拉回）；
       否則 L_MA＝U[k] & s 有值 & 還原收盤 > 60 日線，依 s 由高到低（stable）；targets＝L_MA 前 depth 名中 RET20[k] > 10% 者最多 nsel 檔；keep＝L_MA 前 20 名。
       （與 s10lib.make_signal_s10 逐行同邏輯，只換分數。）"""
    Zv = Z.to_numpy(float); row = {p: i for i, p in enumerate(Z.index)}
    allcols = list(range(P.N))

    def sel(c):
        m = pd.Period(c.month, 'M')
        s = Zv[row[m]] if m in row else np.full(P.N, np.nan)
        k = c.k; k0 = k - c.shift
        if int((U[k0] & np.isfinite(s)).sum()) < 50:
            if log is not None:
                log.append(dict(month=str(m), sig_date=str(c.date.date()), n_valid=int((U[k0] & np.isfinite(s)).sum())))
            return dict(targets=[], keep=allcols)
        s = cslib.ins15_mask_row(P, m, k, s)
        fin = U[k] & np.isfinite(s)
        ok_ma = fin & P.F_MA60[k]
        o_ma = np.flatnonzero(ok_ma)[np.argsort(-s[ok_ma], kind='stable')]
        if ties is not None:                                    # 只記錄：L_MA 前 21 名內分數完全相同（stable 排序＝欄號小者在前，同引擎）
            top = s[o_ma[:keep_n + 1]]
            if len(np.unique(top)) < len(top):
                ties.append(dict(month=str(m), sig_date=str(c.date.date()), shift=int(c.shift)))
        pool = o_ma[:depth]
        tgt = pool[P.RET20[k, pool] > mom_lo][:nsel]
        return dict(targets=[int(j) for j in tgt], keep=[int(j) for j in o_ma[:keep_n]])
    return sel


def indep_value(Rv, kser, rule, d, mi, code):
    """純 Python 獨立重算單一格（驗收 A5）。kser：{n: Series}（B2 用）。回傳 float 或 nan。"""
    import statistics
    sp = SPEC[d]; rv = Rv[code]; months = rv.index
    m_t = months[mi]
    if m_t < FIRST_MONTH:
        return float('nan')
    if rule == 'B2' and m_t >= BREAK:
        n = 1 if m_t == pd.Period('2013-01', 'M') else (2 if m_t == pd.Period('2013-02', 'M') else 3)
        kk = kser[n].get(code, float('nan'))
        kk = float(kk) if kk == kk else None
    else:
        kk = None; n = None
    use_k = rule == 'B2' and m_t >= BREAK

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

    def is_cross(i):
        m = months[i]
        if sp['smooth'] == 3:
            return BREAK <= m <= pd.Period('2014-02', 'M')
        return m.year == 2013

    def dval(i):
        if is_cross(i) and (not use_k or kk is None):
            return None
        if sp['smooth'] == 3:
            a = [rev(i - q) for q in range(3)]; b = [rev(i - 12 - q) for q in range(3)]
            if any(v is None for v in a + b):
                return None
            return sum(a) - sum(b)
        a, b = rev(i), rev(i - 12)
        if a is None or b is None:
            return None
        return a / b - 1 if sp['scale'] == 'rate' else a - b
    cur = dval(mi)
    w = sp['win']
    hist = [dval(mi - q) for q in range(1, w + 1)]
    if cur is None or any(v is None for v in hist):
        return float('nan')
    if sp['center'] == 'median':
        c = statistics.median(hist); s = 1.4826 * statistics.median([abs(v - c) for v in hist])
    else:
        mu = statistics.fmean(hist); s = statistics.stdev(hist); c = mu if sp['center'] == 'mean' else 0.0
    if not s > 1e-9 * (statistics.fmean([abs(v) for v in hist]) + 1e-12):
        return float('nan')
    return (cur - c) / s
