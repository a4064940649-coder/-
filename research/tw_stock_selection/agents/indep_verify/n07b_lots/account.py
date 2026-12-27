#!/usr/bin/env python3
"""N07b 獨立重算：日期排程、選籃子、整個帳戶逐日往前算。不讀任何資料檔；行情由呼叫端以 Market 傳入。
依據：PREREG 第三～七節、N04 PREREG 第三、四節（登記引用）、DECISIONS D-331 ③、D-358、D-463～D-469。
衛星規則照登記指定的共用引擎 agents/s10_exit_details/s10lib.py 的 simulate_s10（讀過後自己重寫，不呼叫它；測試時拿它來對）。
與「替換 0050 指數再迭代」不同：這裡 0050 部位、籃子、衛星同一天一起算，當天的 0050 部位金額直接知道，所以不需要迭代。
括號內編號見 AMBIGUITIES.md。"""
import math
from dataclasses import dataclass, field

import numpy as np

import lots_indep as L

SLOTS, SAT, BAND, SWEEP, MIN_FRAC, XSLIP = 10, 0.7, 0.10, 20000.0, 0.5, 0.003
BIG = 3e7


# ---------- 行情 ----------
@dataclass
class Market:
    """列＝交易日、欄＝股票。欄位意義同共用面板：O 開盤（無成交 NaN）、C 收盤（無成交 NaN）、CF 收盤（沿用前收）、
    R 含息日報酬、REF 參考價、AMT 成交值、LIMUP／LIMDN 漲跌停價、MK 在官方日 K 內（0＝不在）、V60、G 含息累積指數、
    NBAR 已有幾根日 K、UA 流動性池、E50／E50O 0050 含息收盤與開盤、PO 0050 原始開盤價、PC 0050 原始收盤價。"""
    dates: np.ndarray             # datetime64[D]
    codes: list
    O: np.ndarray
    C: np.ndarray
    CF: np.ndarray
    R: np.ndarray
    REF: np.ndarray
    AMT: np.ndarray
    LIMUP: np.ndarray
    LIMDN: np.ndarray
    MK: np.ndarray
    V60: np.ndarray
    G: np.ndarray
    NBAR: np.ndarray
    UA: np.ndarray
    E50: np.ndarray
    E50O: np.ndarray
    PO: np.ndarray
    PC: np.ndarray

    def __post_init__(self):
        self.T, self.N = self.C.shape
        if list(self.codes) != sorted(set(self.codes)):
            raise ValueError("代號要由小到大、不重複")
        for x in (self.E50, self.E50O):
            if not (np.all(np.isfinite(x)) and np.all(x > 0)):
                raise ValueError("0050 價格有缺")
        self.col = {c: j for j, c in enumerate(self.codes)}
        self.month = self.dates.astype("datetime64[M]").astype(str)
        self.odd_t = int(np.searchsorted(self.dates, np.datetime64("2020-10-26")))
        last = np.where(self.MK > 0, np.arange(self.T)[:, None], -1).max(axis=0)
        self.gone_t = last + 1                       # 最後在日 K 內的次一交易日

    def quote(self, t, c):
        j = self.col[c]
        has = np.isfinite(self.C[t, j]) and self.C[t, j] > 0
        o = self.O[t, j]
        o = float(o) if np.isfinite(o) and o > 0 else None
        amt = self.AMT[t, j]
        return L.Quote(close=float(self.CF[t, j]), value=float(amt) if np.isfinite(amt) else 0.0,
                       v60=float(self.V60[t - 1, j]),                         # C3：成交日前一個交易日
                       prev=float(self.CF[t - 1, j]),
                       up=bool(has and self.C[t, j] >= self.LIMUP[t, j] - 1e-9), down=bool(has and self.C[t, j] <= self.LIMDN[t, j] + 1e-9),
                       halted=not has, r=float(self.R[t, j]), delisted=bool(t >= self.gone_t[j]),
                       open=o, open_down=bool(o is not None and o <= self.LIMDN[t, j] + 1e-9))


# ---------- 日期排程 ----------
def ma200b(closes):
    """加權指數收盤（全部歷史、缺的日子先刪）→ 每天的狀態，True＝on；MA200 還沒有值的日子是 None。"""
    x = np.asarray(closes, float)
    if not (np.all(np.isfinite(x)) and np.all(x > 0)):
        raise ValueError("指數收盤有缺值")
    out, state = [None] * len(x), None
    s = np.concatenate([[0.0], np.cumsum(x)])
    for i in range(199, len(x)):
        ma = (s[i + 1] - s[i - 199]) / 200
        if state is None:
            state = bool(x[i] >= ma)
        elif state and x[i] < ma * 0.98:
            state = False
        elif not state and x[i] > ma * 1.02:
            state = True
        out[i] = state
    return out


def panel_states(tx_dates, tx_closes, dates):
    """TAIEX 有、面板沒有的日子先刪再算（3.3）；面板開始以前的歷史全部保留。"""
    tx = np.asarray(tx_dates, "datetime64[D]")
    if np.any(np.diff(tx) <= np.timedelta64(0, "D")):
        raise ValueError("指數日期要遞增")
    keep = (tx < dates[0]) | np.isin(tx, dates)
    kd, st = tx[keep], ma200b(np.asarray(tx_closes, float)[keep])
    m = dict(zip(kd.tolist(), st))
    out = [m.get(d) for d in dates.tolist()]
    if any(v is None for v in out):
        raise ValueError("面板裡有日子算不出狀態")
    return np.array(out, bool)


@dataclass
class Segment:
    """一段 off 期間。first＝第一個 off 日（形成日）、back＝轉回 on 的那天（沒有就 None）。成交都在隔天收盤。"""
    first: int
    back: int
    days: int


def schedule(on, months, t0):
    """→ (動作 {成交日: (build/exit, 形成日)}, off 段)。t0＝起始日（帳戶第一次成交在 t0+1）。
    on→off 的那天、off 期間每月最後一個交易日形成；資料最後一個月不完整，不當成月底。轉弱執行日剛好月底時隔天再建（B7）。"""
    T, act, segs = len(on), {}, []
    cur = None
    for t in range(t0, T):
        turned = not on[t] and (t == t0 or on[t - 1])
        month_end = t + 1 < T and months[t + 1] != months[t]
        if turned:
            cur = Segment(t, None, 0)
            segs.append(cur)
        if not on[t]:
            cur.days += 1
            if (turned or month_end) and t + 1 < T:
                act[t + 1] = ("build", t)
        elif cur is not None:
            cur.back, cur = t, None
            if t + 1 < T:
                act[t + 1] = ("exit", t)
    return act, segs


def drop_segment(on, seg):
    """拿掉一段 off（改成 on），用在 T0-K7、V-K7。"""
    out = on.copy()
    out[seg.first:seg.back if seg.back is not None else len(on)] = True
    return out


# ---------- 選籃子 ----------
def scores(M, t, kind):
    """形成日 t 的合格股票與分數（還沒排除 E0 持股）。只用 t 以前的資料。"""
    if t < 252:
        return {}
    g0, g1, g12 = M.G[t], M.G[t - 21], M.G[t - 252]
    ok = M.UA[t] & (np.nan_to_num(M.V60[t]) >= BIG) & (M.NBAR[t] >= 253)
    for g in (g0, g1, g12):
        ok = ok & np.isfinite(g) & (np.nan_to_num(g) > 0)
    js = np.flatnonzero(ok)
    s = g1[js] / g12[js] - 1 if kind == "CT12" else g0[js] / g1[js] - 1 if kind == "CT1" else np.zeros(len(js))
    return {M.codes[j]: float(v) for j, v in zip(js, s)}


def baskets(M, actions, e0, kind, ban=(), path=None, group=None, reseed_from=None):
    """每次建籃的名單 {成交日: 5 檔或 None}。kind＝CT12、CT1、RND。
    RND：一條路徑一組一個亂數產生器，依成交日先後連續用；reseed_from＝驗證窗第一個交易日，從那天起第一次建籃重新用同一種子。"""
    out, rng, again = {}, None, False
    for d in sorted(actions):
        what, t = actions[d]
        if what != "build":
            continue
        s, own = scores(M, t, kind), e0.after[t]
        bad = L.banned_in(ban, M.month[d])
        if kind == "RND":
            if rng is None or (reseed_from is not None and d >= reseed_from and not again):
                rng = L.rng_for(path, group)
                again = reseed_from is not None and d >= reseed_from
            out[d] = L.pick_random(s, rng, own, bad)
        else:
            out[d] = L.pick_losers(s, own, bad)
    return out


# ---------- 對照用的 0050 部位 ----------
class HalfCash:
    """RB_HALF：off 時一半改定存。照 N04 第四節：0050 部位＝w×0050＋(1−w)×定存，每天維持 w；
    w 改變那天收盤計一次移轉成本；衛星進出錢時滑價與 ETF 稅按 w 縮放、手續費不縮放。"""

    def __init__(self, opt=L.Opt(), rf=None):
        self.v, self.w, self.opt, self.rf = 0.0, 1.0, opt, rf
        self.held, self.forced, self.log, self.bits = {}, [], [], []

    def total(self):
        return self.v

    open_total = total

    def _cost(self, g, sell):
        if g <= 0:
            return 0.0
        half = 0.5 * (0.01 if self.po < 50 else 0.05) / self.po
        return self.opt.mult * (g * self.w * (half + (L.TAX50 if sell else 0.0)) + max(g * L.FEE, L.MIN_FEE))

    def raisable(self):
        return max(0.0, self.v - self._cost(self.v, True))

    def open_day(self, day, r_open, mkt, po):
        self.po, self._f = po, 1 + self.w * r_open
        self._ro = r_open
        self.v *= self._f

    def flow(self, day, cash):
        if not cash:
            return
        x = L.Sleeve._solve(cash, lambda g: self._cost(g, cash < 0))
        if cash < 0 and x > self.v + L.EPS:
            raise L.Unfinished("衛星要拿的錢超過整個 0050 部位")
        self.v = max(0.0, self.v + (x if cash > 0 else -x))

    def close_day(self, day, r_rest, action=None, picks=None, target=0.0, pc=None):
        whole = 1 + self.w * ((1 + self._ro) * (1 + r_rest) - 1) + (1 - self.w) * self.rf[day]
        self.v *= whole / self._f
        new = {"build": L.W_OFF, "exit": 1.0}.get(action, self.w)
        if new != self.w:
            half = 0.5 * (0.01 if pc < 50 else 0.05) / pc
            self.v -= self.opt.mult * self.v * abs(new - self.w) * (L.FEE + half + (L.TAX50 if new < self.w else 0.0))
            self.w = new


# ---------- 整個帳戶 ----------
@dataclass
class Signals:
    """衛星名單（事先算好，與 0050 無關）。buy＝{訊號日: [(代號, SURGE)]}，已依規則篩過、最多 10 檔；
    keep＝{訊號日: 可續抱的代號}（E0：站上季線的前 20 名）。每個有 keep 的日子都是換股訊號日。"""
    buy: dict
    keep: dict


@dataclass
class Run:
    nav: np.ndarray               # 起始日以前是 NaN
    part: np.ndarray              # 0050 部位（含籃子）收盤金額
    own: dict                     # {建籃成交日: 成交前本格 0050 部位金額}
    after: list                   # 每天收盤後衛星持股（代號集合）
    trades: list                  # 衛星：dict(code, ent, exit, cost, back, why)
    unit: np.ndarray              # 0050 部位的單位報酬：[昨收→今開, 今開→今收]（含籃子與籃子買賣成本，不含衛星進出）
    sleeve: object = None
    same_day: int = 0             # C6：衛星與籃子同一天交易同一檔的次數
    dup: int = 0                  # B5：E0 當天才買進、與籃子重複的次數
    actions: dict = field(default_factory=dict)


def _fee(sh, px, mult):
    """衛星的手續費：整張與零股各自最低 20 元（照引擎）。"""
    rnd = sh // 1000 * 1000
    return sum(max(L.MIN_FEE * mult, k * px * L.FEE * mult) for k in (rnd, sh - rnd) if k > 0) if mult else 0.0


def simulate(M, sig, t0, capital, opt=L.Opt(), actions=None, picks=None, e0=None, ban=(), sleeve=None, end=None):
    """一條路徑從 t0 收盤（現金 capital）逐日算到 end（預設資料最後一天）。
    actions、picks 不給就是 E0（或 CUR：名單空的）。有籃子時要給 e0（同資金、同位移的 E0），目標金額＝它當天 0050 部位×0.5。"""
    actions, picks, T, cm = actions or {}, picks or {}, (end + 1 if end is not None else M.T), opt.mult
    if picks and e0 is None:
        raise ValueError("有籃子就要給同路徑的 E0")
    S = sleeve or L.Sleeve(0.0, opt)
    cash, base, pos, trades = float(capital), (1 - SAT) * capital, {}, []
    nav, part, after, own = np.full(M.T, np.nan), np.full(M.T, np.nan), [frozenset()] * M.T, {}
    nav[t0], part[t0] = capital, 0.0
    unit = np.zeros((M.T, 2))
    run = Run(nav, part, own, after, trades, unit, S, actions=actions)
    lot = lambda t, sh: sh // 1000 * 1000 if t < M.odd_t else sh

    for t in range(t0 + 1, T):
        o, ref, lu, ld, amt = M.O[t], M.REF[t], M.LIMUP[t], M.LIMDN[t], M.AMT[t]
        prev = S.total()
        need = set(S.held) | set(picks.get(t) or ())
        mkt = {c: M.quote(t, c) for c in sorted(need)}
        S.open_day(t, M.E50O[t] / M.E50[t - 1] - 1, mkt, float(M.PO[t]) if np.isfinite(M.PO[t]) and M.PO[t] > 0 else 100.0)
        unit[t, 0] = (S.open_total() / prev if prev > 0 else M.E50O[t] / M.E50[t - 1]) - 1
        base *= 1 + unit[t, 0]
        slot_sold = set()
        ok = lambda j: np.isfinite(o[j]) and o[j] > 0
        cap = lambda j, px: int(0.05 * amt[j] / px) if np.isfinite(amt[j]) else 10 ** 12

        # 一、下市出場與已標記要賣的
        for j in list(pos):
            p = pos[j]
            if t >= M.gone_t[j]:
                cash += p["v"]
                trades.append(dict(code=M.codes[j], ent=p["ent"], exit=t, cost=p["cost"], back=p["back"] + p["v"], why="delist"))
                del pos[j]
                slot_sold.add(j)
                continue
            if not p["out"] or not ok(j) or o[j] <= ld[j] + 1e-9:
                continue
            v = p["v"] * o[j] / ref[j]
            f = min(1.0, 0.05 * amt[j] / v) if np.isfinite(amt[j]) and v > 0.05 * amt[j] else 1.0
            sh = int(round(p["sh"] * f))
            gross = v * f * (1 - 0.5 * cm * L.tick(o[j]) / o[j] - XSLIP * cm)
            net = gross - _fee(max(sh, 1), gross / max(sh, 1), cm) - gross * L.TAX * cm
            cash += net
            p["back"] += net
            slot_sold.add(j)
            if f >= 1.0:
                trades.append(dict(code=M.codes[j], ent=p["ent"], exit=t, cost=p["cost"], back=p["back"], why="rule"))
                del pos[j]
            else:
                p["v"] *= 1 - f
                p["sh"] = max(p["sh"] - sh, 0)

        at_open = lambda: sum(p["v"] * (o[k] / ref[k] if ok(k) else 1.0) for k, p in pos.items())
        # 二、換股日：衛星占比離 70% 超過 10 個百分點就拉回
        if t - 1 in sig.keep:
            idle = cash + S.open_total()
            eq = idle + at_open()
            dev = (eq - base) / eq - SAT if eq > 0 else 0.0
            if abs(dev) > BAND + 1e-12:
                want = (1 - SAT) * eq
                if dev < 0:
                    base = want
                else:
                    vals = {k: p["v"] * o[k] / ref[k] for k, p in pos.items() if not p["out"] and ok(k) and o[k] > ld[k] + 1e-9}
                    tv = sum(vals.values())
                    f0 = min(1.0, (want - idle) / tv) if want - idle > 1e-6 and tv > 0 else 0.0
                    for k, v in vals.items():
                        p = pos[k]
                        sh = min(lot(t, int(math.floor(p["sh"] * f0))), lot(t, cap(k, o[k])))
                        if sh <= 0 or p["sh"] <= 0:
                            continue
                        f = sh / p["sh"]
                        gross = v * f * (1 - 0.5 * cm * L.tick(o[k]) / o[k] - XSLIP * cm)
                        net = gross - _fee(sh, gross / sh, cm) - gross * L.TAX * cm
                        cash += net
                        p["back"] += net
                        p["v"] *= 1 - f
                        p["sh"] -= sh
                    base = min(want, cash + S.open_total())

        # 三、買進：依 SURGE 由高到低，每檔＝衛星÷10
        no = L.banned_in(ban, M.month[t])
        cand = [(M.col[c], s) for c, s in sig.buy.get(t - 1, ()) if M.col[c] not in pos and M.col[c] not in slot_sold]
        free, bought = SLOTS - len(pos), set()
        if cand and free > 0:
            liquid = S.raisable()
            each = max(cash + S.open_total() + at_open() - base, 0.0) / 10
            for j, _ in sorted(cand, key=lambda x: (-x[1], x[0])):
                if free <= 0:
                    break
                if M.codes[j] in no or not ok(j) or o[j] >= lu[j] - 1e-9:
                    continue
                px = o[j] * (1 + 0.5 * cm * L.tick(o[j]) / o[j] + XSLIP * cm)
                avail = max(cash, 0.0) + liquid
                sh = min(lot(t, int(min(each, avail) / (px * (1 + L.FEE * cm)))), lot(t, cap(j, o[j])))
                while sh > 0 and sh * px + _fee(sh, px, cm) > avail + 1e-6:
                    sh -= 1000 if t < M.odd_t else 1
                if sh <= 0 or sh * o[j] < MIN_FRAC * each:
                    continue
                paid = sh * px + _fee(sh, px, cm)
                if cash < paid:
                    liquid -= paid - max(cash, 0.0)
                cash -= paid
                pos[j] = dict(v=sh * o[j], sh=sh, ent=t, cost=paid, back=0.0, out=False, new=True)
                bought.add(j)
                free -= 1

        # 四、現金與 0050：不夠就賣 0050 部位，滿 2 萬元就全部買進
        if cash < -1e-6:
            S.flow(t, cash)
            cash = 0.0
        elif cash >= SWEEP:
            S.flow(t, cash)
            cash = 0.0

        # 五、走到收盤，籃子在收盤成交
        mid = S.open_total()
        what, _ = actions.get(t, (None, None))
        rest = M.E50[t] / M.E50O[t] - 1
        if isinstance(S, HalfCash):
            S.close_day(t, rest, what, pc=float(M.PC[t]))
        else:
            before = len(S.log)
            if what == "build":
                own[t] = _peek(S, rest)
            S.close_day(t, rest, what, picks.get(t), e0.part[t] * L.W_OFF if what == "build" else 0.0)
            done = {x[1] for x in S.log[before:]}
            sat = {M.codes[j] for j in slot_sold | bought}
            run.same_day += len(done & sat)
            if what == "build" and picks.get(t):
                run.dup += len(set(picks[t]) & {M.codes[j] for j in bought})
        unit[t, 1] = S.total() / mid - 1 if mid > 0 else rest
        base *= 1 + unit[t, 1]
        for j, p in pos.items():
            p["v"] *= M.CF[t, j] / o[j] if p["new"] else 1 + M.R[t, j]
            p["new"] = False

        # 六、收盤後看要不要賣
        if t in sig.keep:
            for j, p in pos.items():
                if M.codes[j] not in sig.keep[t]:
                    p["out"] = True
        base = min(max(base, 0.0), max(cash + S.total(), 0.0))
        part[t], nav[t] = S.total(), cash + S.total() + sum(p["v"] for p in pos.values())
        after[t] = frozenset(M.codes[j] for j in pos)
    for j, p in pos.items():
        trades.append(dict(code=M.codes[j], ent=p["ent"], exit=T - 1, cost=p["cost"], back=p["back"] + p["v"], why="open_end"))
    return run


def _peek(S, rest):
    """收盤成交前的 0050 部位金額（含籃子）。"""
    return S.e50 * (1 + rest) + S.basket()


def scale_capital(run_at, nominal, at):
    """驗證窗重新起跑：找起始資金，使 at 那天的淨值＝名目資金。最多 6 次，取誤差最小的一次（D-331 ③、D-358）。
    run_at(資金)→Run。回傳 (Run, 資金, 誤差)。"""
    cap, best = float(nominal), None
    for _ in range(6):
        r = run_at(cap)
        err = r.nav[at] / nominal - 1
        if not math.isfinite(err):
            raise L.Unfinished("縮放時淨值不是有限數")
        if best is None or abs(err) < abs(best[2]):
            best = (r, cap, float(err))
        if err == 0:
            break
        cap /= 1 + err
    return best


def episodes(M, run, start):
    """V3 用：start 之後才買進的個股交易，衛星與籃子合併。籃子一檔從 0 張買進到全部賣完算一筆，月中加減都算在內（A20）。
    → [(損益, 代號, 買進月份, 來源)]，損益大的在前。"""
    out = [(x["back"] - x["cost"], x["code"], M.month[x["ent"]], "衛星") for x in run.trades if x["ent"] >= start]
    S = run.sleeve
    ev = [(d, c, s, n * L.LOT * p, k) for d, c, s, n, p, k in S.log] + [(d, c, s, a, k) for d, c, s, _, a, k in S.bits + S.forced]
    live, days = {}, {}
    for d, c, s, a, k in ev:
        days.setdefault(d, []).append((c, (a if s == "S" else -a) - k))
    for d in sorted(days):
        for c, x in days[d]:
            live.setdefault(c, [d, 0.0])[1] += x
        for c in [c for c in live if (c, d) in S.emptied]:
            first, pnl = live.pop(c)
            if first >= start:
                out.append((pnl, c, M.month[first], "籃子"))
    for c, (first, pnl) in live.items():
        if first >= start:
            out.append((pnl + S.held[c] * L.LOT * S.mkt[c].close, c, M.month[first], "籃子"))
    return sorted(out, key=lambda x: (-x[0], x[1], x[2]))
