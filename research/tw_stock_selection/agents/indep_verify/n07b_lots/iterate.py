#!/usr/bin/env python3
"""把「混合指數」迭代做法用自己的零件重寫一遍，只在假行情上量它要幾輪才收斂（例會題 N07b 迭代輪數）。
一輪＝(1) 用上一輪的 0050 部位金額（第 1 輪用 E0 的）走一遍籃子帳，算出 0050 部位每天的單位報酬；
      (2) 用這條單位報酬當 0050，重跑整個帳戶，得到新的 0050 部位金額與淨值。
差距照登記補充檔一丙 1：建籃日 0050 部位金額與逐日淨值，各取最大相對差，取大的。
對照＝逐日往前一起算（account.simulate），不用迭代。用法：python3 -I -B iterate.py [每種條件的條數] → 印表"""
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import account as A
import lots_indep as L

ROUNDS, LIMIT = (4, 6, 8, 12), 60


class Index:
    """單位報酬已知的 0050 部位：只有一個數字 v，衛星進出照引擎的比例成本。介面同 lots_indep.Sleeve。"""

    def __init__(self, unit, opt):
        self.unit, self.opt, self.v = unit, opt, 0.0
        self.held, self.log, self.flows, self.pre, self.opened = {}, [], {}, {}, {}

    def total(self):
        return self.v

    open_total = total

    def _cost(self, g, sell):
        return L.engine50_cost(g, sell, self.po, self.opt)

    def raisable(self):
        return max(0.0, self.v - self._cost(self.v, True))

    def open_day(self, day, r, mkt, po):
        self.v, self.po = self.v * (1 + self.unit[day, 0]), po
        self.opened[day] = self.v

    def flow(self, day, cash):
        x = L.Sleeve._solve(cash, lambda g: self._cost(g, cash < 0))
        if x > self.v + L.EPS and cash < 0:
            raise L.Unfinished("拿超過整個部位")
        self.v = max(0.0, self.v + (x if cash > 0 else -x))
        self.flows[day] = x if cash > 0 else -x

    def close_day(self, day, rest, action=None, picks=None, target=0.0):
        self.v *= 1 + self.unit[day, 1]


def units(M, t0, amount, flows, actions, picks, e0, opt):
    """(1)：amount(t)＝上一輪當天開盤、衛星進出後的 0050 部位金額。回傳單位報酬與被迫賣籃子的次數。"""
    S, u, forced = L.Sleeve(0.0, opt), np.zeros((M.T, 2)), 0
    for t in range(t0 + 1, M.T):
        prev = S.total()
        mkt = {c: M.quote(t, c) for c in sorted(set(S.held) | set(picks.get(t) or ()))}
        S.open_day(t, M.E50O[t] / M.E50[t - 1] - 1, mkt, float(M.PO[t]))
        u[t, 0] = (S.open_total() / prev if prev > 0 else M.E50O[t] / M.E50[t - 1]) - 1
        now, want, extra = S.open_total(), amount[t], 0.0
        if S.held and opt.flow == "index":                      # 等比例動：整包縮放到上一輪的金額，籃子那一份另計成本
            x = flows.get(t, 0.0)
            if x:
                before = want - x
                part = S._move_costs(abs(x), "B" if x > 0 else "S", before, S._open_px())[1]
                extra = max(0.0, sum(v for _, v in part.values()) + L.engine50_cost(abs(x) * S.e50 / now, x < 0, S.po, opt) - L.engine50_cost(abs(x), x < 0, S.po, opt))
            g = want / now
            S.e50 *= g
            S.held, S.pend = L.rescale(S.held, S.pend, dict.fromkeys(S.held, g))
        elif S.held:                                             # 張數不動：差額全由 0050 吸收
            S.e50 += want - now
            if S.e50 < 0:
                forced += 1
                S._sell_for_cash(t, 0.0)
        else:
            S.e50 = want
        mid = S.open_total()
        S.e50 -= extra
        what = actions.get(t, (None,))[0]
        S.close_day(t, M.E50[t] / M.E50O[t] - 1, what, picks.get(t), e0.part[t] * L.W_OFF if what == "build" else 0.0)
        u[t, 1] = S.total() / mid - 1 if mid > 0 else M.E50[t] / M.E50O[t] - 1
    return u, forced


def rel(a, b):
    return float(np.max(np.abs(b / a - 1))) if len(a) else 0.0


def rounds(M, sig, t0, cap, actions, picks, e0, opt, limit=LIMIT):
    """跑到兩輪完全相同（相對差 < 1e-12）或 limit 輪。回傳每輪的差距、淨值、第幾輪起每個建籃日不再變。"""
    days = [d for d, (w, _) in sorted(actions.items()) if w == "build"]
    plain = Index(np.c_[M.E50O / np.r_[1, M.E50[:-1]] - 1, M.E50 / M.E50O - 1], opt)
    S, r = plain, A.simulate(M, sig, t0, cap, opt, sleeve=plain)
    own, gaps, navs, forced, owns = np.array([r.part[d] for d in days]), [], [r.nav[t0:]], [], []
    for _ in range(limit):
        amount = {t: S.opened[t] + S.flows.get(t, 0.0) for t in range(t0 + 1, M.T)}
        u, f = units(M, t0, amount, S.flows, actions, picks, e0, opt)
        S = Index(u, opt)
        r = A.simulate(M, sig, t0, cap, opt, sleeve=S)
        new = np.array([S.opened[d] + S.flows.get(d, 0.0) for d in days])
        gaps.append(max(rel(own, new), rel(navs[-1], r.nav[t0:])))
        own = new
        navs.append(r.nav[t0:]); forced.append(f); owns.append(new)
        if gaps[-1] < 1e-12:
            break
    return gaps, navs, forced, np.array(owns)


def one(M, on, sig, cap, kind, path, group, opt, t0=5):
    acts, segs = A.schedule(on, M.month, t0)
    e0 = A.simulate(M, sig, t0, cap, opt)
    pk = A.baskets(M, acts, e0, kind, path=path, group=group)
    gaps, navs, forced, owns = rounds(M, sig, t0, cap, acts, pk, e0, opt)
    exact = A.simulate(M, sig, t0, cap, opt, acts, pk, e0).nav[t0:]
    base = e0.nav[t0:]
    yrs = len(base) / 252
    ann = lambda n: (n[-1] / n[0]) ** (1 / yrs) - 1
    g = lambda k: gaps[k - 1] if k <= len(gaps) else 0.0
    n = lambda k: navs[min(k, len(navs) - 1)]
    return dict(gap={k: g(k) for k in range(2, LIMIT + 1)}, builds=sum(w == "build" for w, _ in acts.values()), used=len(gaps), ended=gaps[-1] < 1e-12, forced=max(forced),
                dann={k: ann(n(k)) - ann(navs[-1]) for k in ROUNDS}, vs_exact=ann(navs[-1]) - ann(exact), maxnav_exact=rel(exact, navs[-1]),
                diff=ann(exact) - ann(base))


def table(name, rows):
    bad = lambda k: [r for r in rows if r["gap"][k] > 1e-4]
    sh = "  ".join(f"{len(bad(k)) / len(rows):6.1%}" for k in ROUNDS)
    err = "  ".join(f"{max(abs(r['dann'][k]) for r in rows) * 1e4:6.2f}" for k in (4, 8))
    b4 = bad(4)
    ok4 = [r for r in rows if r["gap"][4] <= 1e-4]
    med = lambda x: f"{np.median([r['diff'] for r in x]) * 100:+6.2f}" if x else "   —  "
    print(f"{name:<34}{len(rows):4d} | {sh} | 不動點 {sum(r['ended'] for r in rows) / len(rows):4.0%} 最多 {max(r['used'] for r in rows):2d} 輪 建籃 {np.median([r['builds'] for r in rows]):3.0f}"
          f" | 年化誤差bp(4,8輪) {err} | 成對差pp 收斂{med(ok4)} 不收斂{med(b4)} | 對逐日版bp {max(abs(r['vs_exact']) for r in rows) * 1e4:5.2f} 被迫賣 {sum(r['forced'] > 0 for r in rows)}", flush=True)


CONDITIONS = {                                       # 名稱: (資金, 行情參數, 名單種類, 選項)
    "基準：220 萬、隨機籃": (2.2e6, {}, "RND", {}),
    "主格名單 CT12": (2.2e6, {}, "CT12", {}),
    "CT1 名單": (2.2e6, {}, "CT1", {}),
    "張數不動": (2.2e6, {}, "RND", dict(flow="fixed")),
    "成本 ×2": (2.2e6, {}, "RND", dict(mult=2.0)),
    "100 萬": (1e6, {}, "RND", {}),
    "500 萬": (5e6, {}, "RND", {}),
    "2000 萬": (2e7, {}, "RND", {}),
    "個股波動小（日 1.0%）": (2.2e6, dict(vol=.010), "RND", {}),
    "個股波動大（日 3.0%）": (2.2e6, dict(vol=.030), "RND", {}),
    "股價低（12～60 元）": (2.2e6, dict(top=60), "RND", {}),
    "全期只能整張（2015～2019）": (2.2e6, dict(start="2015-01-01", end="2019-12-31"), "RND", {}),
    "全期可零股（2021～2025）": (2.2e6, dict(start="2021-01-01", end="2025-12-31"), "RND", {}),
    "空頭少（只有一段）": (2.2e6, dict(bears=((.62, .75),)), "RND", {}),
}


def main():
    import pickle
    import test_account as T
    n, out = int(sys.argv[1]) if len(sys.argv) > 1 else 100, {}
    print("條件 / 條數 | 第 4、6、8、12 輪不收斂比例 | …")
    worlds = {}
    for name, (cap, kw, kind, o) in CONDITIONS.items():
        rows, t = [], time.time()
        for i in range(n):
            seed = i % 20
            key = (seed, repr(kw))
            if key not in worlds:
                if len(worlds) >= 20:
                    worlds.clear()
                worlds[key] = T.fake(seed, **kw)[:2]
            M, on = worlds[key]
            shift = i // 20 % 4 if kind == "RND" else i // 20 % 4
            rows.append(dict(one(M, on, T.signals(M, seed, shift), cap + 1e5 * (i // 80 % 4), kind, i % 16, i // 20, L.Opt(**o)), seed=seed))
        out[name] = rows
        table(name, rows)
        if len(sys.argv) > 2:
            Path(sys.argv[2]).write_bytes(pickle.dumps(out))


if __name__ == "__main__":
    main()
