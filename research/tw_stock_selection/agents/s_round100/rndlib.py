#!/usr/bin/env python3
"""S-ROUND100 引擎：S108 引擎原始碼（s108lib._SRC）加上「買進股數湊成 100 股的倍數」開關；不開時與 S108 逐位相同。條文見 PREREG.txt 第四、九節。"""
import sys, math
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 's108_whole_lot_flex'))
import s108lib as L                                         # noqa: E402

INF = float('inf')
VARIANTS = {'A100': ('up', 100.0), 'A200': ('up', 200.0), 'A300': ('up', 300.0), 'A500': ('up', 500.0), 'A無': ('up', INF),
            'B200': ('near', 200.0), 'B500': ('near', 500.0), 'C10': ('ten', INF)}
CLASSES = dict(A=['A100', 'A200', 'A300', 'A500', 'A無'], B=['B200', 'B500'], C=['C10'])


def lots(m, L_):
    return int(math.floor(m * L_ + 0.5))


def wanted(s, mode, L_=100.0):
    """湊整後想買的股數與倍數 m（L_＝100 × k 股；k＝1 時就是 100 股）。照 s 時 m＝0。"""
    n = s / L_; up = math.ceil(n - 1e-9)
    m = math.floor(n + 0.5 + 1e-9) if mode == 'near' else up
    if mode not in ('up', 'near', 'ten'):
        raise ValueError(mode)
    if m <= 0:
        return s, 0
    w = lots(m, L_)
    if mode != 'near' and w < s:                            # 只因取整小於 s
        return s, 0
    if mode == 'ten' and w - s > 0.1 * s + 1e-9:
        return s, 0
    return w, m


def round_shares(s, mode, cap, pc, unit, ok):
    """s＝原股數；pc＝訊號日收盤（無成交沿用最近收盤）；ok(股數)＝付得起且在 5% 以內。回傳（股數, 狀態）：
    skip＝不湊（超過上限、沒有收盤價）、same＝股數不變、done＝照 w、cut＝減過、back＝減到 0 退回 s。"""
    if cap != INF and not (math.isfinite(pc) and pc <= cap + 1e-9):
        return s, 'skip'
    w, m = wanted(s, mode, unit)
    if w == s:
        return s, 'same'
    m0 = m
    while m > 0 and not ok(lots(m, unit)):
        m -= 1
    if m <= 0:
        return s, 'back'
    return lots(m, unit), ('done' if m == m0 else 'cut')


_R = [
    ("def simulate_s108(", "def simulate_rnd("),
    ("track=False, amt=0.0):", "track=False, amt=0.0, rnd=None, fixed=False):"),
    ("            cst = sh * px + f + oc\n",
     "            if rnd is not None:\n"
     "                s0 = sh; c0 = sh * px + f + oc\n"
     "                unit = 100.0 * (eq / capital) if fixed else 100.0\n"
     "                mxs = int(cap_pct * AMT[t, j] / o) if cap_pct and np.isfinite(AMT[t, j]) else float('inf')\n"
     "                costf = lambda q: q * px + _fee(q, px, fee, minfee) + (q % 1000) * o * ox\n"
     "                sh, why_ = round_shares(s0, rnd[0], rnd[1], float(C[t - 1, j]), unit, lambda q: q <= mxs and costf(q) <= avail + 1e-6)\n"
     "                f = _fee(sh, px, fee, minfee); oc = (sh % 1000) * o * ox\n"
     "                rlog.append((int(t), int(j), int(s0), int(sh), why_, float(C[t - 1, j]), float(o), float(c0), float(sh * px + f + oc), float(cash0), float(eq)))\n"
     "            cst = sh * px + f + oc\n"),
    ("        eq = eq_now(t)\n        sv = max(eq - B, 0.0)\n", "        eq = eq_now(t); cash0 = max(cash, 0.0)\n        sv = max(eq - B, 0.0)\n"),
    ("    aband = []; flows", "    rlog = []; aband = []; flows"),
    ("        st['wmax'] = pd.Series", "        st['rlog'] = rlog\n        st['wmax'] = pd.Series"),
]
SRC = L._SRC
for _a, _b in _R:
    assert SRC.count(_a) == 1, (SRC.count(_a), _a[:50])
    SRC = SRC.replace(_a, _b)
_G = dict(L._G); _G['round_shares'] = round_shares
exec(compile(SRC, '<s_round100 simulate_rnd>', 'exec'), _G)
simulate_rnd = _G['simulate_rnd']


def sim(P, S, U, cap, var, start_t, fixed=False):
    """var＝None 為對照組（S108 的 Z0）。"""
    return simulate_rnd(P, S, U, capital=cap, start_t=start_t, sweep_min=L.SWEEP_FRAC * cap, track=True, odd_from='all',
                        rnd=(None if var is None else VARIANTS[var]), fixed=fixed, **L.KW)


# ---- 判讀（PREREG 第六、七節）
LIMITS = dict(cagr=0.010, dd_med=0.010, dd_worst=0.020, wmax=0.030)
TOL = 1e-9


def judge(v, c):
    """v、c＝dict(cagr, dd_med, dd_worst, wmax)；回撤為負值。回傳（各項差, 各項是否在界線內）。"""
    d = {k: v[k] - c[k] for k in LIMITS}
    assert all(math.isfinite(x) for x in d.values())
    ok = {k: (d[k] <= LIMITS[k] + TOL if k == 'wmax' else d[k] >= -LIMITS[k] - TOL) for k in LIMITS}
    return d, ok


def recommend(inb):
    """inb＝{代號: 是否在界線內}；須 8 種齊全。"""
    assert set(inb) == set(VARIANTS)
    def top(cl):
        r = None
        for v in CLASSES[cl]:
            if not inb[v]:
                break
            r = v
        return r
    a, b = top('A'), top('B')
    if a or b:
        pick = max([x for x in (a, b) if x], key=lambda x: (VARIANTS[x][1], x[0] == 'A'))
    else:
        pick = 'C10' if inb['C10'] else None
    return dict(A=a, B=b, C='C10' if inb['C10'] else None, pick=pick or '不建議湊')
