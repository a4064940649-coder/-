#!/usr/bin/env python3
"""N07b 獨立重算：只能買整張的籃子買賣，與不收斂規則。只含規則，不讀任何資料檔、不算真實報酬。
依據：agents/n07b_bear_contra_cap/PREREG.txt 4.1～4.4、第五～七節；DECISIONS D-358（T2～T5）、D-463 ②、D-465～D-469。
沒有打開 n07blib.py、train.py、validate.py、k_checks.py、test_n07b.py、TRAIN_QUESTIONS.md 與稽核部的審查、意見檔。
括號內的 A7、D1 等是 AMBIGUITIES.md 的編號。"""
import math
from dataclasses import dataclass, field, replace
from statistics import median

import numpy as np

LOT, K, W_OFF, MIN_POOL, CAP_PCT = 1000, 5, 0.5, 20, 0.05
FEE, MIN_FEE, TAX, BASE_SLIP = 0.001425 * 0.28, 20.0, 0.003, 0.003
TAX50, SLIP50 = 0.001, 0.001      # 0050：COST_RULES 第三節（D-468 C5）
ROUNDS, TOL, SHARE, PER_PATH, SCALE_TOL = 4, 1e-4, 0.01, 2, 0.05
N_PATHS, N_GROUPS = 16, 50
EPS, LEPS = 1e-9, 1e-6            # LEPS＝張數的容差


@dataclass(frozen=True)
class Opt:
    flow: str = "index"           # A7：index＝籃子跟 0050 部位等比例動並計成本（主）；fixed＝張數不動（另跑一次）
    mult: float = 1.0             # 成本倍數（成本 ×2 用 2）
    extra: float = 0.0            # 壓力情境單邊再加 0.002
    delist_zero: bool = False     # 壓力情境：下市以最後成交價×0 出場


@dataclass(frozen=True)
class Quote:
    """一檔股票在成交日收盤的狀態。"""
    close: float
    value: float                  # 當日成交值（元）
    v60: float
    prev: float                   # 前收
    up: bool = False              # 收盤漲停
    down: bool = False            # 收盤跌停
    halted: bool = False          # 停牌或無成交
    r: float = None               # 當日含息報酬 R（除權息、減資已修正）；持有中的股票必填
    delisted: bool = False        # 已下市，close 填最後成交價
    open: float = None            # 當日開盤價；沒有就用前收估值、開盤不能賣
    open_down: bool = False       # 開盤跌停


def tick(p):
    for top, t in ((10, .01), (50, .05), (100, .1), (500, .5), (1000, 1.0)):
        if p < top - EPS:
            return t
    return 5.0


def slip_rate(q, opt=Opt()):
    """max(分級, 0.3%, 一個跳動單位÷前收)＋半個跳動單位÷收盤（C1）。持有後掉到 D 級要賣時用 C 級（C2）。"""
    tier = .0015 if q.v60 >= 5e8 else .003 if q.v60 >= 1e8 else .005
    return max(tier, BASE_SLIP, tick(q.prev) / q.prev) + 0.5 * tick(q.close) / q.close + opt.extra


def trade_cost(side, lots, q, opt=Opt()):
    g = lots * LOT * q.close
    if not g:
        return 0.0
    return opt.mult * (g * slip_rate(q, opt) + max(g * FEE, MIN_FEE) + (g * TAX if side == "S" else 0.0))


def whole(x):
    return int(math.floor(x + LEPS))


def leg_cost(cash, opt=Opt()):
    """籃子建籃、換股、出場時 0050 那一腿（C5）。cash＝籃子成交後流進（＋，買 0050）或流出（−，賣 0050）的淨額。"""
    g = abs(cash)
    if g < 1e-6:
        return 0.0
    return opt.mult * (g * SLIP50 + max(g * FEE, MIN_FEE) + (g * TAX50 if cash < 0 else 0.0))


def engine50_cost(g, sell, po, opt=Opt()):
    """衛星進出錢時 0050 的成本，照引擎：半個跳動單位＋手續費（最低 20 元）＋賣出稅 0.1%。po＝0050 原始開盤價。"""
    if g <= 0:
        return 0.0
    return opt.mult * (g * 0.5 * (0.01 if po < 50 else 0.05) / po + max(g * FEE, MIN_FEE) + (g * TAX50 if sell else 0.0))


def day_cap(q, sold=0.0):
    """不超過當日成交值 5%，換成整張。sold＝籃子同一天開盤已被迫賣掉的金額，買、賣都要先扣掉（A13、A15）。"""
    return max(0, whole((CAP_PCT * q.value - sold) / (q.close * LOT)))


# ---------- 選股 ----------
def banned_in(ban, month):
    """ban＝{(代號, 買進月份)}；month＝建籃執行日的月份。那個月重建時，續抱股也視同不在新名單（B3）。"""
    return {c for c, m in ban if m == month}


def bought_back(ban, builds):
    """B3 必報：被禁後，下一次（不同月份的）建籃又選入的次數。builds＝依時間排的 [(執行月份, 名單)]。"""
    n = 0
    for i, (m, _) in enumerate(builds[:-1]):
        nxt, picks = builds[i + 1]
        if nxt != m:
            n += len(banned_in(ban, m) & set(picks))
    return n


def pick_losers(scores, held_by_e0=(), banned=()):
    """分數最低 5 檔，同分代號小的先，被禁者往後遞補。合格不到 20 檔回 None。scores 已是合格股票。"""
    s = {c: v for c, v in scores.items() if c not in set(held_by_e0) and v is not None and math.isfinite(v)}
    if len(s) < MIN_POOL:
        return None
    return [c for c in sorted(s, key=lambda c: (s[c], c)) if c not in set(banned)][:K]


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
    over: float = 0.0             # 當天收盤後仍超過 50% 的金額


def rebalance(held, picks, target, own_0050, mkt, opt=Opt(), sold={}):
    """held＝成交前張數（除權息、減資、資金進出後可能帶小數）；picks＝新名單；target＝E0 當日收盤 0050 部位×0.5；
    own_0050＝本格當時 0050 部位（含籃子）。買賣都是整張，只有整檔出清時連小數一起賣。mkt 缺任何一檔就 KeyError。
    賣不掉的舊股算進 50% 上限（A3）；減張時續抱股也減（A2）。"""
    if own_0050 < 0 or target < 0:
        raise ValueError("金額不可為負")
    if len(set(picks)) != len(picks) or len(picks) > K:
        raise ValueError("名單重複或超過 5 檔")
    each = target / K
    loss = dict(lot=0.0, limit=0.0, cap=0.0, trim=0.0)
    val = lambda c, n: n * LOT * mkt[c].close
    has = lambda c: held.get(c, 0) + d[c]
    d, room, pend = {}, {}, {}    # d＝淨張數變動；room＝當日能賣的張數；pend＝順延賣單
    for c in sorted(set(held) | set(picks)):
        q, h = mkt[c], held.get(c, 0)
        if q.delisted and h:
            raise ValueError(f"{c} 已下市，要先出場")
        shut = q.halted or q.delisted
        room[c] = 0 if q.down or shut else min(h, day_cap(q, sold.get(c, 0.0)))
        if c not in picks:
            d[c] = -room[c]
            if h - room[c] > LEPS:
                pend[c] = h - room[c]
            continue
        want = whole(each / (q.close * LOT))
        loss["lot"] += each - val(c, want)
        if want > h:
            need = whole(want - h)
            ok = 0 if q.up or shut else min(need, day_cap(q, sold.get(c, 0.0)))
            loss["limit" if q.up or shut else "cap"] += val(c, need - ok)
            d[c] = ok
        else:
            need = whole(h - want)
            d[c] = -min(need, whole(room[c]))
            if need + d[c] > 0:
                pend[c] = need + d[c]
    limit = own_0050 * W_OFF
    excess = lambda: sum(val(c, has(c)) for c in d) - limit
    order = sorted(picks, reverse=True)

    def take_turns(left, one):                   # 每檔輪流一張，代號大的先（D-358 T4）
        moved = True
        while moved and left() > LEPS:
            moved = False
            for c in order:
                if left() <= LEPS:
                    break
                moved = one(c) or moved

    def cut(c):
        if d[c] > 0 or (has(c) >= 1 - LEPS and room[c] + d[c] >= 1 - LEPS):
            d[c] -= 1
            loss["trim"] += val(c, 1)
            return True
        return False

    def defer(c):                                # 當天減不動的，記成順延賣單
        if has(c) - pend.get(c, 0) >= 1 - LEPS:
            pend[c] = pend.get(c, 0) + 1
            return True
        return False

    take_turns(excess, cut)
    over = max(0.0, excess())
    take_turns(lambda: excess() - sum(val(c, n) for c, n in pend.items()), defer)
    trades = [(c, "B" if n > 0 else "S", abs(n), mkt[c].close, trade_cost("B" if n > 0 else "S", abs(n), mkt[c], opt))
              for c, n in d.items() if n]
    return Fill({c: has(c) for c in d if has(c) > LEPS}, trades, pend, loss, over)


def sell_pending(held, pending, mkt, opt=Opt(), sold={}):
    """順延的賣單：每天收盤再賣，跌停或停牌不賣，仍受 5% 上限。"""
    held, left, trades = dict(held), {}, []
    for c, n in sorted(pending.items()):
        q = mkt[c]
        k = 0 if q.down or q.halted else min(n, held.get(c, 0), day_cap(q, sold.get(c, 0.0)))
        if k:
            trades.append((c, "S", k, q.close, trade_cost("S", k, q, opt)))
            held[c] -= k
            if held[c] <= LEPS:
                del held[c]
        if n - k > LEPS and c in held:
            left[c] = n - k
    return Fill(held, trades, left)


def rescale(held, pending, factor):
    """各檔張數乘上 factor[c]；順延賣單跟著調：要整檔賣的仍整檔賣，只賣幾張的取整張。"""
    out = {c: h if abs(factor[c] - 1) < LEPS else h * factor[c] for c, h in held.items()}
    pend = {c: out[c] if n >= held[c] - LEPS else whole(n * out[c] / held[c]) for c, n in pending.items()}
    return out, {c: n for c, n in pend.items() if n > LEPS}


def carry(held, pending, last, mkt):
    """用含息報酬 R 把持股帶到今天：等值張數＝昨天張數×(1+R)×昨收÷今收。
    沒有除權息、減資時張數不變；配息等於以今天收盤再投入，減資則張數變少，市值都照 R 走（A9）。"""
    f = {}
    for c in held:
        q = mkt[c]
        if q.r is None or not math.isfinite(q.r) or not (math.isfinite(q.close) and q.close > 0):
            raise ValueError(f"{c}：持有中的股票缺含息報酬或收盤價")
        if q.halted and abs(q.r) > EPS:
            raise ValueError(f"{c}：停牌日報酬應為 0")
        f[c] = (1 + q.r) * last[c] / q.close
    return rescale(held, pending, f)


def leave_delisted(held, pending, mkt, opt=Opt()):
    """下市：整檔以最後成交價出場，不受跌停與 5% 上限；壓力情境以 0 元出場。成本照一般賣出（A10）。"""
    gone = [c for c in sorted(held) if mkt[c].delisted]
    t = [(c, "S", held[c], 0.0, 0.0) if opt.delist_zero else
         (c, "S", held[c], mkt[c].close, trade_cost("S", held[c], mkt[c], opt)) for c in gone]
    return Fill({c: n for c, n in held.items() if c not in gone}, t, {c: n for c, n in pending.items() if c not in gone})


class Unfinished(Exception):
    """要停下、記「未完成」的情況。"""


class Sleeve:
    """0050 部位（含籃子）的帳，逐日往前算。"""

    def __init__(self, cash50, opt=Opt()):
        if opt.flow not in ("index", "fixed"):
            raise ValueError(opt.flow)
        self.e50, self.held, self.pend, self.opt = float(cash50), {}, {}, opt
        self.mkt, self.log, self.po = {}, [], 100.0
        self.legs = []                    # 籃子買賣時 0050 那一腿：(日, 淨額, 成本)
        self.emptied = set()              # (代號, 日)：那天收盤後從有變成沒有
        self.parked = []                  # 衛星進出錢時 0050 的成本：(日, 金額, 成本)
        self.bits, self.forced = [], []   # 零碎進出、張數不動時被迫賣出：(日, 代號, 買賣, 張數, 金額, 成本)

    def basket(self):
        return sum(n * LOT * self.mkt[c].close for c, n in self.held.items())

    def total(self):
        return self.e50 + self.basket()

    def _book(self, day, f):
        for c, s, n, p, cost in f.trades:
            self.e50 += (n * LOT * p if s == "S" else -n * LOT * p) - cost
            self.log.append((day, c, s, n, p, cost))
        self.held, self.pend = f.held, f.pending

    def _open_px(self):
        return {c: self.mkt[c].open or self._old[c] / (n * LOT) for c, n in self.held.items()}

    def open_total(self):
        """開盤市值；沒有開盤價的檔用前收估值。"""
        px = self._open_px()
        return self.e50 + sum(n * LOT * px[c] for c, n in self.held.items())

    def _move_costs(self, x, side, t, px):
        """等比例動 x 元（t＝開盤市值）時：0050 的成本、籃內各檔 (張數, 成本)。"""
        c50 = engine50_cost(self.e50 * x / t, side == "S", self.po, self.opt)
        part = {c: (n * x / t, trade_cost(side, n * x / t, replace(self.mkt[c], close=px[c]), self.opt)) for c, n in self.held.items()}
        return c50, part

    def raisable(self):
        """開盤時最多能拿出多少現金（扣成本後），給衛星算可用資金。"""
        t = self.open_total()
        if t <= 0:
            return 0.0
        c50, part = self._move_costs(t, "S", t, self._open_px())
        return max(0.0, t - c50 - sum(v for _, v in part.values()))

    def flow(self, day, cash):
        """衛星在開盤買賣，錢也在開盤進出。cash＞0＝衛星多出的現金全部投入；＜0＝衛星要拿到的淨額，成本另由 0050 部位負擔。"""
        if not math.isfinite(cash):
            raise ValueError("進出金額不是有限數")
        if not cash:
            return
        side, px, t = "B" if cash > 0 else "S", self._open_px(), self.open_total()
        if self.opt.flow == "fixed" or not self.held:
            c50 = lambda x: engine50_cost(x, side == "S", self.po, self.opt)
            x = self._solve(cash, c50)
            if side == "B":
                self.e50 += x
            elif x <= self.e50 + EPS:
                self.e50 = max(0.0, self.e50 - x)
            elif not self.held:
                raise Unfinished("衛星要拿的錢超過整個 0050 部位")
            else:                                     # A12：0050 全賣仍不夠，賣籃子補足；多出的錢留在 0050
                x, net = self.e50, max(0.0, self.e50 - c50(self.e50))
                self.e50 = net
                self._sell_for_cash(day, -cash)
                self.e50 += cash
            self.parked.append((day, x, c50(x)))
            return
        cost = lambda x: (lambda a, b: a + sum(v for _, v in b.values()))(*self._move_costs(x, side, t, px))
        x = self._solve(cash, cost)
        if side == "S" and x > t + EPS:
            raise Unfinished("衛星要拿的錢超過整個 0050 部位")
        c50, part = self._move_costs(x, side, t, px)
        self.parked.append((day, self.e50 * x / t, c50))
        self.bits += [(day, c, side, k, k * LOT * px[c], v) for c, (k, v) in part.items()]
        g = 1 + x / t if side == "B" else max(0.0, 1 - x / t)
        self.e50 *= g
        self.held, self.pend = rescale(self.held, self.pend, dict.fromkeys(self.held, g))
        self.held = {c: n for c, n in self.held.items() if n > LEPS}

    @staticmethod
    def _solve(cash, cost):
        """投入：買進金額 x ＋成本＝現金；拿出：賣出金額 x −成本＝要拿的淨額。"""
        x = abs(cash)
        for _ in range(60):
            y = abs(cash) - cost(x) if cash > 0 else abs(cash) + cost(x)
            if y <= 0:
                raise ValueError("現金連成本都不夠付")
            if abs(y - x) < 1e-7:
                return y
            x = y
        raise ValueError("進出金額算不出來")

    def _sell_for_cash(self, day, need):
        """張數不動而 0050 不夠付（A12）：同一開盤賣籃子，代號大的先、每檔輪流一張，賣到夠付差額與成本為止。
        沒有開盤價、開盤跌停、停牌不賣，每檔不超過當日成交值 5%。除權息留下的不足一張尾數當作一張處理。"""
        q = {c: replace(self.mkt[c], close=self.mkt[c].open) for c in self.held
             if self.mkt[c].open and not self.mkt[c].open_down and not self.mkt[c].halted}
        cap, sold = {c: day_cap(v) for c, v in q.items()}, dict.fromkeys(q, 0)
        cash = lambda: self.e50 + sum(k * LOT * q[c].close - trade_cost("S", k, q[c], self.opt) for c, k in sold.items() if k)
        moved = True
        while cash() < need and moved:
            moved = False
            for c in sorted(q, reverse=True):
                if cash() >= need:
                    break
                one = min(1, self.held[c] - sold[c])
                if one > LEPS and sold[c] + one <= cap[c] + LEPS:
                    sold[c] += one
                    moved = True
        if cash() < need:
            raise Unfinished("張數不動時，賣籃子也湊不足衛星要拿的錢")
        for c, k in sold.items():
            if k:
                cost = trade_cost("S", k, q[c], self.opt)
                self.e50 += k * LOT * q[c].close - cost
                self.forced.append((day, c, "S", k, k * LOT * q[c].close, cost))
                self.held[c] -= k
                if c in self.pend:                   # 先抵掉原本就要順延賣的張數
                    self.pend[c] = max(0, self.pend[c] - k)
        self.held = {c: n for c, n in self.held.items() if n > LEPS}
        self.pend = {c: n for c, n in self.pend.items() if n > LEPS and c in self.held}

    def open_day(self, day, r50_open, mkt, po=100.0):
        """走到當天開盤：0050 估到開盤、持股照含息報酬換算張數、下市的出場。po＝0050 原始開盤價（算跳動單位用）。"""
        if not finite(r50_open) or not finite(po) or po <= 0:
            raise ValueError("0050 開盤報酬或開盤價不對")
        last = {c: q.close for c, q in self.mkt.items()}
        self._old = {c: n * LOT * last[c] for c, n in self.held.items()}
        self._had = set(self.held)
        self.held, self.pend = carry(self.held, self.pend, last, mkt)      # 缺報價會 KeyError，不沿用舊價
        self.e50 *= 1 + r50_open
        self.mkt, self.po = dict(mkt), po
        c0 = self.e50
        self._book(day, leave_delisted(self.held, self.pend, mkt, self.opt))
        self._gone = self.e50 - c0                 # 下市收回的錢，和當天收盤的買賣合成一筆 0050

    def close_day(self, day, r50_rest, action=None, picks=None, target=0.0):
        """從開盤走到收盤，再做收盤成交。r50_rest＝0050 今開到今收的報酬。
        action：None＝沒事（只處理順延賣單）、build＝建籃或月重建、exit＝轉強全賣。
        build 而 picks 是 None＝合格不到 20 檔：不建新籃、舊籃子賣掉（B1）。"""
        if action not in (None, "build", "exit"):
            raise ValueError(action)
        if not finite(r50_rest):
            raise ValueError("0050 報酬不是有限數")
        self.e50 *= 1 + r50_rest
        sold = {f[1]: f[4] for f in self.forced if f[0] == day}
        if action is None:
            f = sell_pending(self.held, self.pend, self.mkt, self.opt, sold)
        else:
            build = action == "build" and picks is not None
            f = rebalance(self.held, picks if build else [], target if build else 0.0, self.total(), self.mkt, self.opt, sold)
        c0 = self.e50
        self._book(day, f)
        net = self._gone + self.e50 - c0
        cost = leg_cost(net, self.opt)
        if cost:
            self.legs.append((day, net, cost))
            self.e50 -= cost
        self.emptied |= {(c, day) for c in self._had - set(self.held)}
        return f

    def close(self, day, r50, mkt, action=None, picks=None, target=0.0, flow=0.0, r50_open=None, po=100.0):
        """一天一次做完：open_day → flow → close_day。r50＝0050 昨收到今收；有 flow 時必須給昨收到今開的 r50_open。"""
        if not finite(r50):
            raise ValueError("0050 報酬不是有限數")
        if flow and not finite(r50_open):
            raise ValueError("有資金進出就要有 0050 開盤報酬")
        night = r50_open if flow else 0.0
        self.open_day(day, night, mkt, po)
        self.flow(day, flow)
        return self.close_day(day, (1 + r50) / (1 + night) - 1, action, picks, target)


def forced_summary(sleeves):
    """A12 必報。sleeves＝{路徑: Sleeve}：發生次數（天）、路徑數、賣出金額。"""
    days = {(p, f[0]) for p, x in sleeves.items() for f in x.forced}
    return dict(times=len(days), paths=len({p for p, _ in days}), amount=sum(f[4] for x in sleeves.values() for f in x.forced))


# ---------- 不收斂 ----------
def _paths(*names):
    return {(n, p) for n in names for p in range(N_PATHS)}


CELLS = ("CT12_HALF", "CT1_HALF")


def deciding(phase, flow, cell=None):
    """進入任何一關的組都算判定用（D7）。K7 與 B-VOL 用的全期連續跑只有主跑（路徑 0）。
    E0、CUR、RB_HALF 沒有籃子、不用迭代，差距填 0。
    訓練窗「張數不動」只核「等比例動」選出的那一格 cell，不得帶另一格（D-466 ①）。"""
    if flow not in ("index", "fixed"):
        raise ValueError(flow)
    if phase == "train":
        if (flow == "fixed" and cell not in CELLS) or (flow == "index" and cell is not None):
            raise ValueError("張數不動要指定候選凍結格；等比例動兩格都跑、不指定")
        cells = (cell,) if flow == "fixed" else CELLS
        return _paths("E0", "CUR", "RB_HALF", *cells) | {(c + ":K7", 0) for c in cells}
    if phase == "validate":
        return _paths("E0", "CUR", "GRID", "GRID:ban5", "CUR:ban5", "GRID:cost2", "E0:cost2") | {("GRID:K7", 0), ("GRID:full", 0)}
    raise ValueError(phase)


RANDOM = {"train": ("base",), "validate": ("base", "ban5", "cost2")}     # 隨機組進判定的情境
GROUPS = {(p, g) for p in range(N_PATHS) for g in range(N_GROUPS)}


def _rel(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    if a.shape != b.shape or not a.size:
        raise ValueError("兩輪的長度不同或是空的")
    if not (np.all(np.isfinite(a)) and np.all(np.isfinite(b)) and np.all(a)):
        return math.inf
    return float(np.max(np.abs(b / a - 1)))


def fixed_point(step, amounts0, nav0):
    """固定 4 輪，不提早停。step(建籃日 0050 部位金額) → (新金額, 逐日淨值)。
    差距＝兩樣各自最大相對差取大的（D1）。"""
    amounts, nav, gap = amounts0, nav0, math.nan
    for _ in range(ROUNDS):
        a, n = step(amounts)
        gap = max(_rel(amounts, a), _rel(nav, n))
        amounts, nav = a, n
    return amounts, nav, gap


def finite(v):
    return v is not None and math.isfinite(v)


def convergence(phase, gaps, random_groups, scale_errors, flow="index", cell=None):
    """gaps＝{(名稱, 路徑): 差距}，任一超過 1e-4 就停。
    random_groups＝{情境: {(路徑, 組): 差距}}：同情境超過 8 組（1%，D2）或同情境同路徑超過 2 組（D8）就停。
    scale_errors＝{鍵: 資金縮放誤差}，隨機組鍵為 (情境, 路徑, 組)、判定用為 (名稱, 路徑)；任一組超過 ±5% 就停（D4）。
    訓練窗不縮放，傳空的。名單不齊直接報錯：不准有人先把不收斂的拿掉。不是有限值代表算壞了，直接停。"""
    names = deciding(phase, flow, cell)
    if set(gaps) != names:
        raise ValueError(f"判定用名單不符：{sorted(set(gaps) ^ names)[:5]}")
    if set(random_groups) != set(RANDOM[phase]):
        raise ValueError(f"隨機組情境不齊：應有 {RANDOM[phase]}，實有 {sorted(random_groups)}")
    for s, d in random_groups.items():
        if set(d) != GROUPS:
            raise ValueError(f"{s}：隨機組不齊，應有 {len(GROUPS)}，實有 {len(set(d) & GROUPS)}")
    # 全期連續跑不重新起跑，所以沒有縮放
    need = set() if phase == "train" else {k for k in names if k != ("GRID:full", 0)} | {(s, *k) for s in RANDOM[phase] for k in GROUPS}
    if set(scale_errors) != need:
        raise ValueError(f"縮放誤差不齊：應有 {len(need)}，實有 {len(scale_errors)}")
    stop = [f"判定用的組不收斂：{k}（{v}）" for k, v in gaps.items() if not finite(v) or v > TOL]
    stop += [f"資金縮放超過 ±5%：{k}（{v}）" for k, v in scale_errors.items() if not finite(v) or abs(v) > SCALE_TOL]
    listed = {}
    for s, d in random_groups.items():
        listed[s] = bad = sorted(k for k, v in d.items() if not finite(v) or v > TOL)
        stop += [f"隨機組差距不是有限值：{s} {k}" for k in bad if not finite(d[k])]
        if len(bad) > SHARE * len(GROUPS) + EPS:
            stop.append(f"隨機組不收斂超過 1%：{s}（{len(bad)}／{len(GROUPS)}）")
        for p in range(N_PATHS):
            n = sum(k[0] == p for k in bad)
            if n > PER_PATH:
                stop.append(f"隨機組不收斂集中：{s} 路徑 {p}（{n} 組）")
    return dict(stop=bool(stop), reasons=stop, listed=listed)


def control_values(values, listed):
    """每條路徑的隨機對照值：含全部 50 組、不含不收斂的組。兩者都要拿去過關（D3）。"""
    if set(values) != GROUPS:
        raise ValueError("隨機組不齊")
    for k, v in values.items():
        if not finite(v):
            raise ValueError(f"隨機組 {k} 的值不是有限數")
    bad = set(listed)
    if not bad <= GROUPS:
        raise ValueError("名單外的組")
    full = [median(values[(p, g)] for g in range(N_GROUPS)) for p in range(N_PATHS)]
    keep = [median(values[(p, g)] for g in range(N_GROUPS) if (p, g) not in bad) for p in range(N_PATHS)]
    return full, keep


NEEDED = {(flow, ctl) for flow in ("index", "fixed") for ctl in ("with", "without")}


def verdict(runs, gate):
    """runs＝{index/fixed: 函式 convergence 的結果}；gate(資金進出口徑, 含或不含)→布林，只在兩種口徑都沒停時才呼叫（X1）。
    四種組合都要過才算通過（A7、D3）。"""
    if set(runs) != {"index", "fixed"}:
        raise ValueError("兩種資金進出口徑都要跑")
    reasons = [f"{k}：{r}" for k, v in runs.items() for r in v["reasons"]]
    if any(v["stop"] for v in runs.values()):
        return dict(status="未完成", reasons=reasons)
    ok = {k: gate(*k) for k in sorted(NEEDED)}
    if not all(isinstance(v, (bool, np.bool_)) for v in ok.values()):
        raise ValueError("關卡結果必須是布林值")
    return dict(status="通過" if all(ok.values()) else "不通過", failed=[k for k, v in ok.items() if not v])


def compare(run, mine, theirs, tol):
    """獨立複核對帳用：只比「等比例動」的數字，永遠不下「通過」（D-466 ②：張數不動只由策略端跑）。
    run＝我這邊 convergence 的結果；mine、theirs＝{鍵: 數字}，鍵必須一樣；tol 由呼叫端事先寫明。"""
    if run["stop"]:
        return dict(status="未完成", reasons=run["reasons"])
    if not mine or set(mine) != set(theirs):
        raise ValueError("兩邊的項目不同或是空的")
    if not finite(tol) or tol < 0 or not all(map(finite, [*mine.values(), *theirs.values()])):
        raise ValueError("有不是有限數的值")
    diff = {k: abs(mine[k] - theirs[k]) for k in mine if abs(mine[k] - theirs[k]) > tol}
    return dict(status="不相符" if diff else "相符", diff=diff)
