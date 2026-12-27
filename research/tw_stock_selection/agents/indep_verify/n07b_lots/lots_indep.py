#!/usr/bin/env python3
"""N07b 獨立重算：只能買整張的籃子買賣，與不收斂規則。只含規則，不讀任何資料檔、不算真實報酬。
依據：agents/n07b_bear_contra_cap/PREREG.txt 4.1～4.4、第五節；STATUS.md 第三節；DECISIONS D-358（T2～T5）、D-463 ②。
沒有看 n07blib.py、train.py、validate.py、k_checks.py、test_n07b.py、TRAIN_QUESTIONS.md 與稽核部的程式審查報告。
登記有兩種讀法的地方做成 Opt 開關，編號對應 AMBIGUITIES.md。"""
import math
from dataclasses import dataclass, field
from statistics import median

import numpy as np

LOT, K, W_OFF, MIN_POOL, CAP_PCT = 1000, 5, 0.5, 20, 0.05
FEE, MIN_FEE, TAX, BASE_SLIP = 0.001425 * 0.28, 20.0, 0.003, 0.003
ROUNDS, TOL, SHARE = 4, 1e-4, 0.01
EPS = 1e-9


@dataclass(frozen=True)
class Opt:
    trim_held: bool = True        # A2：超過 50% 時，續抱股也可減張（False＝只減這次新買的）
    count_stuck: bool = True      # A3：賣不掉的舊股算進 50% 上限（False＝不算）
    one_tick_floor: bool = False  # C1：分級滑價先取「不小於一個跳動單位÷前收」
    small_pool: str = "sell"      # B1：合格不到 20 檔時，舊籃子 sell＝全部賣掉、keep＝原封不動
    ct_refill: bool = True        # B2：V3 禁買時，輸家格由下一名遞補（False＝名額留 0050）
    pool_by: str = "scenario"     # D2：1% 的分母 scenario＝每種情境各自 800 組、path＝每條路徑 50 組、all＝全部合計


@dataclass(frozen=True)
class Quote:
    """一檔股票在成交日收盤的狀態。"""
    close: float
    value: float                  # 當日成交值（元）
    v60: float
    prev: float = 0.0
    up: bool = False              # 收盤漲停
    down: bool = False            # 收盤跌停
    halted: bool = False          # 停牌或無成交


def tick(p):
    for top, t in ((10, .01), (50, .05), (100, .1), (500, .5), (1000, 1.0)):
        if p < top - EPS:
            return t
    return 5.0


def slip_rate(q, opt=Opt(), extra=0.0):
    # 不到 3,000 萬的 D 級在買進時已被排除；持有後掉到 D 級要賣時用 C 級（C2）
    tier = .0015 if q.v60 >= 5e8 else .003 if q.v60 >= 1e8 else .005
    if opt.one_tick_floor:
        tier = max(tier, tick(q.prev or q.close) / (q.prev or q.close))
    return max(tier, BASE_SLIP) + 0.5 * tick(q.close) / q.close + extra


def trade_cost(side, lots, q, opt=Opt(), mult=1.0, extra=0.0):
    g = lots * LOT * q.close
    if not g:
        return 0.0
    return mult * (g * slip_rate(q, opt, extra) + max(g * FEE, MIN_FEE) + (g * TAX if side == "S" else 0.0))


def day_cap(q):
    """單筆不超過當日成交值 5%，換成整張。"""
    return int(math.floor(CAP_PCT * q.value / (q.close * LOT) + EPS))


# ---------- 選股 ----------
def pick_losers(scores, held_by_e0=(), banned=(), opt=Opt()):
    """分數最低 5 檔，同分代號小的先。合格不到 20 檔回 None。scores 已是合格股票（不含 None）。"""
    s = {c: v for c, v in scores.items() if c not in set(held_by_e0) and v is not None and math.isfinite(v)}
    if len(s) < MIN_POOL:
        return None
    order = sorted(s, key=lambda c: (s[c], c))
    return [c for c in order if c not in set(banned)][:K] if opt.ct_refill else [c for c in order[:K] if c not in set(banned)]


def rng_for(path, group):
    return np.random.default_rng(268 * 1000 + path * 50 + group)


def pick_random(codes, rng, held_by_e0=(), banned=()):
    """依代號排序後做一次 permutation 取前 5；被禁者跳過、照同一排列往後補。不足 20 檔回 None，且不耗用亂數（B4）。"""
    pool = sorted(set(codes) - set(held_by_e0))
    if len(pool) < MIN_POOL:
        return None
    return [c for c in (pool[i] for i in rng.permutation(len(pool))) if c not in set(banned)][:K]


# ---------- 一次建籃或換股 ----------
@dataclass
class Fill:
    held: dict                    # 成交後各檔張數
    trades: list                  # (代號, B/S, 張數, 價, 成本)
    pending: dict                 # 還要再賣幾張
    loss: dict = field(default_factory=dict)   # 目標金額沒買到的三種原因＋減張
    over: float = 0.0             # 減到不能再減仍超過 50% 的金額


def rebalance(held, picks, target, own_0050, mkt, opt=Opt(), mult=1.0, extra=0.0):
    """held＝成交前張數；picks＝新名單；target＝E0 當日收盤 0050 部位×0.5；own_0050＝本格當時 0050 部位（含籃子）。"""
    if own_0050 < 0 or target < 0:
        raise ValueError("金額不可為負")
    if len(set(picks)) != len(picks) or len(picks) > K:
        raise ValueError("名單重複或超過 5 檔")
    each = target / K
    loss = dict(lot=0.0, limit=0.0, cap=0.0, trim=0.0)
    val = lambda c, n: n * LOT * mkt[c].close
    d, room = {}, {}              # d＝淨張數變動；room＝當日還能賣到的張數上限
    for c in sorted(set(held) | set(picks)):
        q, h = mkt[c], held.get(c, 0)
        want = int(math.floor(each / (q.close * LOT) + EPS)) if c in picks else 0
        room[c] = 0 if q.down or q.halted else min(h, day_cap(q))
        if want > h:
            ok = 0 if q.up or q.halted else min(want - h, day_cap(q))
            loss["limit" if q.up or q.halted else "cap"] += val(c, want - h - ok)
            d[c] = ok
        else:
            d[c] = -min(h - want, room[c])
        if c in picks:
            loss["lot"] += each - val(c, want)
    pend = {c: h + d[c] for c, h in held.items() if c not in picks and h + d[c] > 0}
    # 重選到、但張數該減而當天賣不完的，也要順延
    for c in picks:
        want = int(math.floor(each / (mkt[c].close * LOT) + EPS))
        if held.get(c, 0) + d[c] > want:
            pend[c] = held.get(c, 0) + d[c] - want
    counted = lambda: sum(val(c, held.get(c, 0) + d[c]) for c in d if opt.count_stuck or c in picks)
    limit = own_0050 * W_OFF
    order = sorted(picks, reverse=True)
    while counted() > limit + 1e-6:              # 每檔輪流減一張，代號大的先（D-358 T4）
        moved = False
        for c in order:
            if counted() <= limit + 1e-6:
                break
            if d[c] > 0 or (opt.trim_held and held.get(c, 0) + d[c] > 0 and -d[c] < room[c]):
                d[c] -= 1
                loss["trim"] += val(c, 1)
                moved = True
        if not moved:
            break
    trades = [(c, "B" if n > 0 else "S", abs(n), mkt[c].close, trade_cost("B" if n > 0 else "S", abs(n), mkt[c], opt, mult, extra))
              for c, n in d.items() if n]
    out = {c: held.get(c, 0) + n for c, n in d.items() if held.get(c, 0) + n > 0}
    return Fill(out, trades, {c: n for c, n in pend.items() if n > 0}, loss, max(0.0, counted() - limit))


def sell_pending(held, pending, mkt, opt=Opt(), mult=1.0, extra=0.0):
    """順延的賣單：每天收盤再賣，跌停或停牌不賣，仍受 5% 上限。"""
    held, left, trades = dict(held), {}, []
    for c, n in sorted(pending.items()):
        q = mkt[c]
        k = 0 if q.down or q.halted else min(n, held.get(c, 0), day_cap(q))
        if k:
            trades.append((c, "S", k, q.close, trade_cost("S", k, q, opt, mult, extra)))
            held[c] -= k
            if not held[c]:
                del held[c]
        if n - k > 0:
            left[c] = n - k
    return Fill(held, trades, left)


class Sleeve:
    """0050 部位（含籃子）的帳：給 E0 部位金額與狀態，逐日往前算。每一步只用到當天，所以不需要迭代；
    接到整個帳戶引擎後，部位大小會受衛星影響，才需要 fixed_point。沒有外部資金流（A7）。"""

    def __init__(self, cash50, opt=Opt(), mult=1.0, extra=0.0):
        self.e50, self.held, self.pend, self.log = float(cash50), {}, {}, []
        self.opt, self.mult, self.extra, self.px = opt, mult, extra, {}

    def basket(self):
        return sum(n * LOT * self.px[c] for c, n in self.held.items())

    def total(self):
        return self.e50 + self.basket()

    def _book(self, day, f):
        for c, s, n, p, cost in f.trades:
            self.e50 += (n * LOT * p if s == "S" else -n * LOT * p) - cost
            self.log.append((day, c, s, n, p, cost))
        self.held, self.pend = f.held, f.pending

    def close(self, day, r50, mkt, action=None, picks=None, target=0.0):
        """action：None＝沒事（只處理順延賣單）、build＝建籃或月重建、exit＝轉強全賣。先計當天報酬再成交。"""
        self.e50 *= 1 + r50
        self.px.update({c: q.close for c, q in mkt.items()})
        a = (self.opt, self.mult, self.extra)
        if action == "build" and picks is None:
            if self.opt.small_pool == "keep":
                action = None
            else:
                action = "exit"
        if action is None:
            f = sell_pending(self.held, self.pend, mkt, *a)
        elif action in ("build", "exit"):
            f = rebalance(self.held, picks if action == "build" else [], target if action == "build" else 0.0, self.total(), mkt, *a)
        else:
            raise ValueError(action)
        self._book(day, f)
        return f


# ---------- 不收斂 ----------
def fixed_point(step, x0):
    """固定 4 輪，不提早停；回傳最後結果與最後兩輪的最大相對差（D1：量的是逐日淨值）。"""
    x = np.asarray(x0, float)
    gap = math.nan
    for _ in range(ROUNDS):
        y = np.asarray(step(x), float)
        gap = float(np.max(np.abs(y / x - 1))) if np.all(np.isfinite(y)) and np.all(np.isfinite(x)) and np.all(x) else math.inf
        x = y
    return x, gap


def failed(gap):
    return gap is None or not math.isfinite(gap) or gap > TOL


def convergence(deciding, random_groups, n_paths=16, n_groups=50, opt=Opt()):
    """deciding＝{名稱: 差距}，任一超過就停。random_groups＝{情境: {(路徑, 組): 差距}}，超過的組數 > 1% 才停。
    組數不齊直接報錯：不准有人先把不收斂的拿掉。"""
    need = {(p, g) for p in range(n_paths) for g in range(n_groups)}
    for s, d in random_groups.items():
        if set(d) != need:
            raise ValueError(f"{s}：隨機組不齊，應有 {len(need)}，實有 {len(d)}")
    if not deciding:
        raise ValueError("沒有判定用的組")
    stop = [f"判定用的組不收斂：{k}（差距 {v}）" for k, v in deciding.items() if failed(v)]
    listed = {s: sorted(k for k, v in d.items() if failed(v)) for s, d in random_groups.items()}
    if opt.pool_by == "scenario":
        buckets = {s: (len(v), len(need)) for s, v in listed.items()}
    elif opt.pool_by == "path":
        buckets = {f"{s}／路徑 {p}": (sum(k[0] == p for k in v), n_groups) for s, v in listed.items() for p in range(n_paths)}
    elif opt.pool_by == "all":
        buckets = {"全部": (sum(map(len, listed.values())), len(need) * len(listed))} if listed else {}
    else:
        raise ValueError(opt.pool_by)
    stop += [f"隨機組不收斂超過 1%：{b}（{n}／{m}）" for b, (n, m) in buckets.items() if n > SHARE * m + EPS]
    return dict(stop=bool(stop), reasons=stop, listed=listed)


def control_medians(values, listed, n_paths=16, n_groups=50):
    """每條路徑的隨機對照值：含（判定用，全部 50 組）與不含（只並列）。"""
    bad = set(listed)
    out = []
    for p in range(n_paths):
        v = [values[(p, g)] for g in range(n_groups)]          # 少一組會直接 KeyError
        keep = [values[(p, g)] for g in range(n_groups) if (p, g) not in bad]
        out.append(dict(path=p, all=median(v), without=median(keep) if keep else None, dropped=n_groups - len(keep)))
    return out
