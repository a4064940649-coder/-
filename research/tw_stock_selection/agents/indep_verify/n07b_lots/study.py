#!/usr/bin/env python3
"""N07b 獨立重算：成績、各關卡、訓練與驗證的次序。依據 PREREG 第六、七節與 D-463～D-469。只收行情物件，不讀檔。
B-VOL（benchlib.judge）、DSR、PBO、Reality Check、SPA 由稽核部用正式程式產生，這裡只收結果；缺任何一項最多寫「暫定」。"""
import math
from statistics import median

import numpy as np

import account as A
import lots_indep as L

STEPS = (0, 100_000, 200_000, 300_000)
PATHS = [(s, k) for s in range(4) for k in range(4)]          # 位移為外層、資金為內層
CELL = {"CT12_HALF": "CT12", "CT1_HALF": "CT1"}


# ---------- 成績 ----------
def cagr(nav, dates, a, b):
    yrs = (dates[b] - dates[a]).astype(int) / 365.25
    return float((nav[b] / nav[a]) ** (1 / yrs) - 1)


def mdd(nav, a, b):
    x = nav[a:b + 1]
    return float(np.min(x / np.maximum.accumulate(x) - 1))


def sharpe(nav, a, b, rf=None):
    r = nav[a + 1:b + 1] / nav[a:b] - 1
    if rf is not None:
        r = r - rf[a + 1:b + 1]
    sd = r.std(ddof=1)
    return float(r.mean() / sd * math.sqrt(252)) if sd > 0 else math.nan


def memmel_se(n1, n2, a, b):
    """成對日 Sharpe 差與標準誤（Memmel 修正 Jobson–Korkie；只報告）。"""
    x, y = (n[a + 1:b + 1] / n[a:b] - 1 for n in (n1, n2))
    s, u, rho = x.mean() / x.std(ddof=1), y.mean() / y.std(ddof=1), np.corrcoef(x, y)[0, 1]
    v = (2 - 2 * rho + .5 * (s * s + u * u - 2 * s * u * rho * rho)) / len(x)
    return float(s - u), math.sqrt(max(v, 0.0))


# ---------- 關卡 ----------
def _sixteen(d):
    d = list(map(float, d))
    if len(d) != 16 or not all(map(math.isfinite, d)):
        raise ValueError("要 16 條路徑、都是有限數")
    return d


def count_gate(d, floor, strict):
    """≥ 12/16 條過門檻，而且四個位移各自的 4 條中位數都 > 0。"""
    d = _sixteen(d)
    n = sum(x > floor if strict else x >= floor for x in d)
    return n >= 12 and all(median(d[4 * s:4 * s + 4]) > 0 for s in range(4))


def t0_gate(d):
    """T0-E0、T0-MECH、T0-CUR：中位數 ≥ +1pp，≥ +0.25pp 的路徑 ≥ 12/16，四個位移中位數都 > 0。"""
    return median(_sixteen(d)) >= 0.01 and count_gate(d, 0.0025, False)


def v_group(d, ban, bears, v2):
    """V1～V4。d＝一般的年化差、ban＝禁買後的年化差、bears＝兩段空頭回撤差、v2＝中位數門檻。"""
    if len(bears) != 2:
        raise ValueError("要兩段空頭")
    return dict(V1=count_gate(d, 0.0, True), V2=median(_sixteen(d)) >= v2, V3=median(_sixteen(ban)) > 0,
                V4=all(median(_sixteen(x)) >= -0.02 for x in bears))


def s_criteria(nav, dates, a, b, rf):
    """S1～S5，驗證段。S2～S4 用月底淨值，期初當第一點；S3 每個日曆年（頭尾不足一年照算）。"""
    months, years = dates.astype("datetime64[M]"), dates.astype("datetime64[Y]")
    ends = [a] + [t for t in range(a + 1, b + 1) if t == b or months[t + 1] != months[t]]
    m = nav[ends]
    yr_end = [a] + [t for t in range(a + 1, b + 1) if t == b or years[t + 1] != years[t]]
    y = nav[yr_end][1:] / nav[yr_end][:-1] - 1
    r12 = m[12:] / m[:-12] - 1
    dd = float(np.min(m / np.maximum.accumulate(m) - 1))
    return dict(S1=cagr(nav, dates, a, b) >= .06, S2=dd >= -.20, S3=bool((y < 0).sum() <= 3 and y.min() >= -.10),
                S4=bool(len(r12) and (r12 > 0).mean() >= .80), S5=sharpe(nav, a, b, rf) >= .8)


def best_segment(M, cell, e0, segs, a, b):
    """對 E0 貢獻最大的一段 off：從建籃成交日收盤到出場成交日收盤，淨值比（格÷E0）的對數變化，只算窗 (a, b] 內（A19）。"""
    q = np.log(cell.nav[a:b + 1] / e0.nav[a:b + 1])
    gain = {}
    for i, s in enumerate(segs):
        x, y = max(s.first + 1, a), min(s.back + 1 if s.back is not None else b, b)
        if x < y:
            gain[i] = float(q[y - a] - q[x - a])
    if not gain:
        raise L.Unfinished("窗內沒有 off 期間")
    return max(gain, key=lambda i: (gain[i], -i))


# ---------- 一組路徑的模擬 ----------
class Lab:
    """sigs＝四個位移的衛星名單；on＝每天的轉弱狀態；t0＝帳戶起始日；a、b、c＝2016-01-29、2021-12-30、資料最後一天；
    base＝C*；rf＝定存日報酬；bears＝兩段空頭 [(起, 迄)]；groups 只有測試時可改小。"""

    def __init__(self, M, sigs, on, t0, a, b, c, base, rf, bears, groups=L.N_GROUPS):
        if len(sigs) != 4:
            raise ValueError("要四個位移")
        self.M, self.sigs, self.on, self.t0, self.a, self.b, self.c = M, sigs, on, t0, a, b, c
        self.base, self.rf, self.bears, self.groups = base, rf, bears, groups
        self.actions, self.segs = A.schedule(on, M.month, t0)
        self.e0s, self.scale = {}, {}

    def go(self, kind, i, *, phase, opt=L.Opt(), ban=(), g=None, on=None, ban_key=""):
        """第 i 條路徑跑一種。phase＝train（不縮放、跑到 b）、validate（縮放使 b 日淨值＝名目）、full（不縮放、跑到底）。"""
        s, k = PATHS[i]
        cap, end = self.base + STEPS[k], self.b if phase == "train" else self.c
        acts = self.actions if on is None else A.schedule(on, self.M.month, self.t0)[0]
        sig = A.Signals({}, {}) if kind == "CUR" else self.sigs[s]
        plain = kind in ("E0", "CUR")
        e0 = None if plain or kind == "RB_HALF" else self.e0(i, phase, opt.mult, ban if ban_key else (), ban_key)
        picks = {}
        if e0 is not None:
            rs = self.b + 1 if phase == "validate" and kind == "RND" else None
            picks = A.baskets(self.M, acts, e0, CELL.get(kind, "RND"), ban, i, g, rs)

        def at(x, stop=end):
            sl = A.HalfCash(opt, self.rf) if kind == "RB_HALF" else None
            return A.simulate(self.M, sig, self.t0, x, opt, {} if plain else acts, picks, e0, ban, sl, stop)

        if phase != "validate":
            return at(cap)
        _, x, err = A.scale_capital(lambda z: at(z, self.b), cap, self.b)
        self.scale[(kind, i, g, opt, ban_key, on is not None)] = err
        if abs(err) > L.SCALE_TOL:
            raise L.Unfinished(f"資金縮放超過 ±5%：{kind} 路徑 {i} 組 {g}（{err:.2%}）")
        return at(x)

    def e0(self, i, phase, mult=1.0, ban=(), ban_key=""):
        """籃子的目標金額與排除名單用的 E0：同資金、同位移、同階段、同成本倍數、同禁買（A18）。"""
        key = (i, phase, mult, ban_key)
        if key not in self.e0s:
            self.e0s[key] = self.go("E0", i, phase=phase, opt=L.Opt(mult=mult), ban=ban)
        return self.e0s[key]

    def ann(self, r, a, b):
        return cagr(r.nav, self.M.dates, a, b)

    def random(self, i, f, **kw):
        """第 i 條路徑全部隨機組的 f(Run)。"""
        return [f(self.go("RND", i, g=g, **kw)) for g in range(self.groups)]

    def control(self, rows, listed):
        """16 條路徑×各組的值 → (含全部的中位數, 排除不收斂組後的中位數)。listed＝{(路徑, 組)}。"""
        bad = set(listed)
        for r in rows:
            if len(r) != self.groups or not all(map(L.finite, r)):
                raise ValueError("隨機組不齊或有不是有限數的值")
        keep = [[v for g, v in enumerate(r) if (i, g) not in bad] for i, r in enumerate(rows)]
        if not all(keep):
            raise ValueError("有路徑的隨機組全部不收斂")
        return dict(all=[median(r) for r in rows], without=[median(r) for r in keep])


def _minus(x, y):
    return [p - q for p, q in zip(x, y)]


def train(lab, listed=None, fixed=False):
    """第六節。先只用「等比例動」跑兩格、選一格；fixed＝True 才再用「張數不動」核選出的那一格（D-466）。
    listed＝{index/fixed: 不收斂的隨機組}，由策略端的迭代結果給（這支程式不用迭代，自己沒有不收斂的組）。"""
    a, b, listed = lab.a, lab.b, listed or {}
    ann = lambda r: lab.ann(r, a, b)
    n = range(16)
    e0 = [lab.e0(i, "train") for i in n]
    cur = [ann(lab.go("CUR", i, phase="train")) for i in n]
    rb = [sharpe(lab.go("RB_HALF", i, phase="train").nav, a, b) for i in n]
    segs = [s for s in lab.segs if s.first + 1 <= b and (s.back is None or s.back + 1 > a)]
    off = int((~lab.on[a:b + 1]).sum())
    enough = len(segs) >= 2 and off >= 20
    drop = {}

    def cell_gates(cell, flow, ctl):
        opt = L.Opt(flow=flow)
        runs = [lab.go(cell, i, phase="train", opt=opt) for i in n]
        x = [ann(r) for r in runs]
        d = _minus(x, [ann(r) for r in e0])
        if enough and flow == "index":
            drop[cell] = lab.segs[best_segment(lab.M, runs[0], e0[0], lab.segs, a, b)]
        gates = {"T0-E0": t0_gate(d) and mdd(runs[0].nav, a, b) - mdd(e0[0].nav, a, b) >= -0.02,
                 "T0-MECH": all(t0_gate(_minus(x, ctl[k])) for k in ("all", "without")),
                 "T0-RB": median(_minus([sharpe(r.nav, a, b) for r in runs], rb)) >= 0,
                 "T0-CUR": t0_gate(_minus(x, cur)), "T0-OFF": enough}
        if enough:
            k7 = lab.go(cell, 0, phase="train", opt=opt, on=A.drop_segment(lab.on, drop[cell]))
            gates["T0-K7"] = ann(k7) - ann(e0[0]) > 0
        return gates, median(d), sum(v >= .0025 for v in d), runs[0]

    def controls(flow):
        rows = [lab.random(i, ann, phase="train", opt=L.Opt(flow=flow)) for i in n]
        return lab.control(rows, listed.get(flow, ()))

    ctl = controls("index")
    res = {c: cell_gates(c, "index", ctl) for c in CELL}
    ok = [c for c in CELL if all(res[c][0].values())]
    out = dict(gates={c: res[c][0] for c in CELL}, frozen=None, off_segments=len(segs), off_days=off)
    if not ok:
        return out | dict(status="不通過" if enough else "資料不足")
    best = min(ok, key=lambda c: (-res[c][1], -res[c][2], list(CELL).index(c)))      # 同分依路徑數，再依登記順序
    out["candidate"] = best
    if not fixed:
        return out | dict(status="只算了等比例動，張數不動待策略端")
    out["fixed_gates"] = g = cell_gates(best, "fixed", controls("fixed"))[0]
    if not all(g.values()):
        return out | dict(status="不通過")
    r = res[best][3].nav[a:b + 1]
    return out | dict(status="凍結", frozen=best, sigma=float(np.diff(np.log(r)).std(ddof=1) * math.sqrt(252)))


def validate(lab, cell, listed=None, external=None, fixed=False):
    """第七節。external＝稽核部給的 {'B-VOL','DSR','PBO','RC','SPA'}: 布林或 None。
    先算「等比例動」，不過就停；fixed＝True 才再算「張數不動」。"""
    if cell not in CELL:
        raise ValueError("沒有凍結格，不得跑驗證窗")
    a, b, listed, n = lab.b, lab.c, listed or {}, range(16)
    ann = lambda r: lab.ann(r, a, b)
    bear = lambda r: [mdd(r.nav, *w) for w in lab.bears]
    V = dict(phase="validate")
    x2 = L.Opt(mult=2.0)
    e0, cur = [lab.e0(i, "validate") for i in n], [lab.go("CUR", i, **V) for i in n]
    e2 = [ann(lab.e0(i, "validate", 2.0)) for i in n]
    keep = {}

    def one(flow):
        opt, o2, ls = L.Opt(flow=flow), L.Opt(flow=flow, mult=2.0), listed.get(flow, {})
        runs = [lab.go(cell, i, opt=opt, **V) for i in n]
        if flow == "index":                                  # 張數不動沿用這裡取的 5 筆與那一段（D-467）
            keep["ban"] = frozenset((c, m) for _, c, m, _ in A.episodes(lab.M, runs[0], a + 1)[:5])
            keep["seg"] = lab.segs[best_segment(lab.M, runs[0], e0[0], lab.segs, a, b)]
        ban = keep["ban"]
        x, dd = [ann(r) for r in runs], [bear(r) for r in runs]
        xb = [ann(lab.go(cell, i, opt=opt, ban=ban, ban_key="ban5", **V)) for i in n]
        xc = [ann(lab.go(cell, i, opt=o2, **V)) for i in n]
        col = lambda rows, w: [r[w] for r in rows]
        g = {"0050-" + k: v for k, v in v_group(_minus(x, map(ann, cur)), _minus(xb, map(ann, cur)),
                                                [_minus(col(dd, w), col([bear(r) for r in cur], w)) for w in (0, 1)], .02).items()}
        rnd = [lab.random(i, lambda r: (ann(r), *bear(r)), opt=opt, **V) for i in n]
        part = [lab.control([[v[w] for v in r] for r in rnd], ls.get("base", ())) for w in range(3)]
        cb = lab.control([lab.random(i, ann, opt=opt, ban=ban, ban_key="ban5", **V) for i in n], ls.get("ban5", ()))
        c2 = lab.control([lab.random(i, ann, opt=o2, **V) for i in n], ls.get("cost2", ()))
        for k in ("all", "without"):                         # 含與不含都要過（D3）
            vg = v_group(_minus(x, part[0][k]), _minus(xb, cb[k]), [_minus(col(dd, w), part[w + 1][k]) for w in (0, 1)], .02)
            g |= {f"機制-{v}-{k}": z for v, z in vg.items()} | {f"成本×2-機制V2-{k}": median(_minus(xc, c2[k])) > 0}
        de = _minus(x, map(ann, e0))
        g["V-E0"] = count_gate(de, 0.0, True) and median(de) >= .01 and all(
            median(_minus(col(dd, w), col([bear(r) for r in e0], w))) >= -.02 for w in (0, 1))
        g["V-K7"] = ann(lab.go(cell, 0, opt=opt, on=A.drop_segment(lab.on, keep["seg"]), **V)) - ann(e0[0]) > 0
        g["成本×2-V-E0"] = median(_minus(xc, e2)) > 0
        g |= s_criteria(runs[0].nav, lab.M.dates, a, b, lab.rf)
        return g

    out = dict(gates=one("index"))
    if not all(out["gates"].values()):
        return out | dict(status="不通過")
    if not fixed:
        return out | dict(status="只算了等比例動，張數不動待策略端")
    out["fixed_gates"] = one("fixed")
    ext = {k: (external or {}).get(k) for k in ("B-VOL", "DSR", "PBO", "RC", "SPA")}
    if not all(out["fixed_gates"].values()) or any(v is False for v in ext.values()):
        return out | dict(status="不通過")
    return out | dict(status="通過" if all(v is True for v in ext.values()) else "暫定", external=ext)
