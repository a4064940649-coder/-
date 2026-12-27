#!/usr/bin/env python3
"""S-ROUND100 盲算引擎（獨立複核）。simulate_round＝agents/r109_replicate_s108/r109lib.py 的 simulate_lot 逐行複製，
只在原股數全部算完（含不足一半不買）之後多一個湊整百股的掛鉤（rule）；rule=None 時與原函式逐筆相同（test_round.py 驗）。賣出不動。
沒有打開 agents/s_round100/ 下的任何 .py 與結果檔。湊法逐條照定版登記 agents/s_round100/PREREG.txt（sha256 23e339f35dbb…）第四、五、九節。"""
import math
import sys
from dataclasses import dataclass

import numpy as np
import pandas as pd


EPS = 1e-9


@dataclass(frozen=True)
class Rule:
    """mode：up＝進位、near＝四捨五入（剛好一半往上；變 0 照原股數）、up10＝多買不超過原股數一成才進位。
    cap＝股價上限（元，剛好等於可以湊；None＝不看股價），比訊號日收盤（當天沒成交用最近一次成交日收盤）。
    fixed＝固定規模：單位 L＝100 × k（不取整），k＝買第一檔前帳戶總值 ÷ 起始本金；滾大時 k＝1。"""
    mode: str
    cap: float = None
    fixed: bool = False

    def __post_init__(self):
        assert self.mode in ('up', 'near', 'up10')

    def want(self, s, price, k=1.0):
        """原股數 s → (m, w)：想買 m 個單位、w 股（還沒看錢與 5% 上限）。照原股數時 m＝0。"""
        if self.cap is not None and not price <= self.cap:            # 沒有收盤價（nan）也走這裡；沒有上限的不看股價
            return 0, s
        x = s / (100.0 * k)
        if self.mode == 'near':
            m = math.floor(x + 0.5 + EPS)
            return (m, shares(m, k)) if m > 0 else (0, s)
        m = math.ceil(x - EPS)
        w = max(shares(m, k), s)
        if self.mode == 'up10' and (w - s) * 10 > s:
            return 0, s
        return m, w

    def fit(self, s, m, w, k, ok):
        """錢或 5% 上限有一條不符：m 每次減 1、重算 w，直到兩條都符合；m 到 0 照原股數。"""
        while m > 0 and not ok(w):
            m -= 1
            w = shares(m, k)
        return w if m > 0 and w > 0 else s


def shares(m, k):
    """m × 100k 四捨五入到 1 股。"""
    return int(math.floor(m * 100.0 * k + 0.5 + EPS))


SPEC = {'A100': ('up', 100), 'A200': ('up', 200), 'A300': ('up', 300), 'A500': ('up', 500), 'A無': ('up', None),
        'B200': ('near', 200), 'B500': ('near', 500), 'C10': ('up10', None)}
RULES = {(k, g): Rule(*v, fixed=g == '固定規模') for g in ('滾大', '固定規模') for k, v in SPEC.items()}


def simulate_round(P, S, univ, lot='Z0all', start_t=None, sat_w=0.7, band=0.10, cost=None, block=None, capital=1e6, slots=10,
                 cap_pct=0.05, sweep_min=20000.0, min_frac=0.5, w2_minfrac=True, trim_lot=False, w2_denom='px', rule=None):
    s10lib, stlib, cslib = sys.modules['s10lib'], sys.modules['stlib'], sys.modules['cslib']
    assert lot in ('Z0', 'Z0all', 'W1', 'W2') and (rule is None or lot == 'Z0all')
    FEE, TAX, MINFEE, TAX_ETF = stlib.FEE, stlib.TAX, stlib.MINFEE, stlib.TAX_ETF
    cost = cost or s10lib.COSTS['strict']; block = block or {}
    cm = cost['cmult']; xs = cost['xslip'] * cm; ox = cost['oddx'] * cm
    sig, rank, X = S['sig'], S['rank'], S['X']
    assert S.get('max_hold') is None
    sigrows = S['sigrows']
    exec_days = set(int(x['k']) + 1 for x in S['info'])
    T = P.T
    t0 = P.t0 if start_t is None else int(start_t)
    O, C, R, REF, AMT = P.O, P.CF, P.R, P.REF, P.AMT
    fee, tax, minfee = FEE * cm, TAX * cm, MINFEE * cm
    tick = cslib.tick; _fee = stlib._fee; etf_tick = stlib.etf_tick
    odd_t = int(np.searchsorted(P.IDX.values, np.datetime64(cslib.ODD_DATE), side='left'))
    whole = lot in ('W1', 'W2')
    if lot == 'Z0all':
        odd_t = 0
    elif whole:
        odd_t = T + 1          # 買進：全期只能整張
    sell_odd_t = int(np.searchsorted(P.IDX.values, np.datetime64(cslib.ODD_DATE), side='left'))
    if lot == 'Z0all':
        sell_odd_t = 0
    if trim_lot:
        sell_odd_t = T + 1
    cash = float(capital); v50 = 0.0; pos = {}
    B = (1.0 - sat_w) * capital
    nav = np.full(T, np.nan); nav[t0] = capital
    log = []
    st = dict(n_buy=0, blk_lot=0, blk_nocash=0, blk_min=0, blk_cap=0, blk_limup=0, blk_noopen=0, noslot=0, w2_up=0, w2_down=0,
              buy_val=0.0, maxw=0.0, maxw_date=None, maxw_code=None, odd_buys=0,
              n_up=0, n_down=0, n_same=0, cut_cap=0, cut_cash=0, fills=[], days=[])

    def banned(j, t):
        for a, b in block.get(j, ()):
            if a <= t <= b:
                return True
        return False

    def e50_net(po):
        nonlocal cash, v50
        sl50 = 0.5 * cm * etf_tick(po) / po
        if cash < -1e-6 and v50 > 0:
            need = -cash
            x = min(v50, (need + minfee) / ((1 - sl50) * (1 - fee - TAX_ETF * cm)))
            for _ in range(3):
                g = x * (1 - sl50); f = max(minfee, g * fee); net = g - f - g * TAX_ETF * cm
                if net >= need or x >= v50:
                    break
                x = min(v50, x + (need - net) * 1.002)
            g = x * (1 - sl50); f = max(minfee, g * fee); net = g - f - g * TAX_ETF * cm
            v50 -= x; cash += net
        elif cash >= sweep_min:
            f = max(minfee, cash * fee)
            val = (cash - f) / (1 + sl50)
            v50 += val; cash = 0.0

    def eq_now(t):
        return cash + v50 + sum(p['v'] * (O[t, k] / REF[t, k] if np.isfinite(O[t, k]) and O[t, k] > 0 else 1.0) for k, p in pos.items())

    def rebalance(t):
        nonlocal cash, B
        eq = eq_now(t)
        if eq <= 0:
            return
        sv = eq - B
        dev = sv / eq - sat_w
        if abs(dev) <= band + 1e-12:
            return
        Bt = (1.0 - sat_w) * eq
        if dev < 0:
            B = Bt; return
        idle = cash + v50
        need = Bt - idle
        if need > 1e-6:
            vals = {}
            for k, p in pos.items():
                if p['flag']:
                    continue
                o = O[t, k]
                if not (np.isfinite(o) and o > 0) or o <= P.LIMDN[t, k] + 1e-9:
                    continue
                vals[k] = p['v'] * O[t, k] / REF[t, k]
            tv = sum(vals.values())
            if tv > 0:
                frac_all = min(1.0, need / tv)
                for k, vo in vals.items():
                    p = pos[k]; o = O[t, k]
                    sh = int(math.floor(p['sh'] * frac_all))
                    if t < sell_odd_t:
                        sh = (sh // 1000) * 1000
                    if cap_pct and np.isfinite(AMT[t, k]):
                        mx = int(cap_pct * AMT[t, k] / o)
                        if t < sell_odd_t:
                            mx = (mx // 1000) * 1000
                        sh = min(sh, mx)
                    if sh <= 0 or p['sh'] <= 0:
                        continue
                    frac = sh / p['sh']
                    sl = 0.5 * cm * float(tick(o)) / o + xs
                    if ox > 0 and t >= sell_odd_t:
                        sl += ox * (sh % 1000) / sh
                    gross = vo * frac * (1 - sl)
                    f = _fee(sh, gross / sh, fee, minfee); tx = gross * tax
                    cash += gross - f - tx
                    p['proc'] += gross - f - tx; p['v'] *= (1 - frac); p['sh'] -= sh
        B = min(Bt, cash + v50)

    def buys(t, cand, po):
        nonlocal cash
        free = slots - len(pos)
        if free <= 0 or not cand:
            return
        rk = rank[t - 1, cand]
        order = [cand[i] for i in np.lexsort((np.arange(len(cand)), -np.nan_to_num(rk, nan=-1e18)))]
        e50_liq = v50 * (1 - 0.5 * cm * etf_tick(po) / po) * (1 - fee - TAX_ETF * cm) - (minfee if v50 > 0 else 0.0)
        cash_s = cash
        e50_liq = max(e50_liq, 0.0)
        eq = eq_now(t)
        sv = max(eq - B, 0.0)
        u = sv / 10.0
        k = eq / capital if rule is not None and rule.fixed else 1.0
        cash_before, spent, spent0 = max(cash, 0.0), 0.0, 0.0
        for j in order:
            target = u
            if free <= 0:
                st['noslot'] += 1; continue
            if banned(j, t):
                continue
            o = O[t, j]
            if not (np.isfinite(o) and o > 0):
                st['blk_noopen'] += 1; continue
            if o >= P.LIMUP[t, j] - 1e-9:
                st['blk_limup'] += 1; continue
            sl = 0.5 * cm * float(tick(o)) / o + xs
            px = o * (1 + sl)
            avail = max(cash_s, 0.0) + e50_liq
            if lot == 'W2':
                ts = target / (px * (1 + fee)) if w2_denom == 'px' else target / o   # 目標股數（'px'＝含滑價與手續費的成交價；'open'＝開盤價）
                sh = max(1000, int(math.floor(ts / 1000.0 + 0.5)) * 1000)
                st['w2_up' if sh > ts else 'w2_down'] += 1
                budget = target
            else:
                budget = min(target, avail)
                sh = int(budget / (px * (1 + fee) + (o * ox if t >= odd_t else 0.0)))
                if t < odd_t:
                    sh = (sh // 1000) * 1000
            if sh <= 0:
                st['blk_lot' if budget >= 0.5 * target else 'blk_nocash'] += 1
                continue
            if cap_pct and np.isfinite(AMT[t, j]):
                mx = int(cap_pct * AMT[t, j] / o)
                if t < odd_t:
                    mx = (mx // 1000) * 1000
                if sh > mx:
                    sh = mx; st['blk_cap'] += 1
                    if sh <= 0:
                        continue
            f = _fee(sh, px, fee, minfee); oc = (sh % 1000) * o * ox
            while sh > 0 and sh * px + f + oc > avail + 1e-6:
                sh -= 1000 if t < odd_t else 1
                f = _fee(sh, px, fee, minfee) if sh > 0 else 0.0; oc = (sh % 1000) * o * ox
            if sh <= 0:
                st['blk_nocash'] += 1
                continue
            mf = min_frac if (lot != 'W2' or w2_minfrac) else 0.0
            if mf > 0 and sh * o < mf * target:
                st['blk_min'] += 1
                continue
            sh0 = sh                                                # 原股數：目標、資金、5% 上限、不足一半不買都套完
            pay = lambda q: q * px + _fee(q, px, fee, minfee) + (q % 1000) * o * ox
            cut = False
            if rule is not None:                                    # 湊整只在這裡；之後不再檢查「不足一半」
                m, w = rule.want(sh0, float(C[t - 1, j]), k)
                if w != sh0:
                    room = cap_pct * AMT[t, j] / o if cap_pct and np.isfinite(AMT[t, j]) else math.inf
                    st['cut_cap'] += int(w > room); st['cut_cash'] += int(pay(w) > avail + 1e-6)
                    sh = rule.fit(sh0, m, w, k, lambda q: q <= room and pay(q) <= avail + 1e-6)
                    cut = sh != w
                    f = _fee(sh, px, fee, minfee); oc = (sh % 1000) * o * ox
                st['n_up' if sh > sh0 else 'n_down' if sh < sh0 else 'n_same'] += 1
            cst = sh * px + f + oc
            if cash_s < cst:
                e50_liq -= (cst - max(cash_s, 0.0))
            cash -= cst; cash_s -= cst
            st['buy_val'] += sh * o; st['n_buy'] += 1
            spent += cst; spent0 += pay(sh0)
            st['fills'].append(dict(t=t, j=int(j), s=sh0, sh=sh, open=float(o), close=float(C[t - 1, j]), cut=bool(cut), extra=float((sh - sh0) * o / eq)))
            if sh % 1000:
                st['odd_buys'] += 1
            pos[j] = dict(v=sh * o, sh=sh, sh0=sh, e=t, sig=t - 1, cost=cst, flag=False, why='', proc=0.0, new=True)
            free -= 1
        if spent > 0:                                               # 多賣的 0050（第八節 1(b)）÷ 買進前帳戶總值
            st['days'].append((max(0.0, spent - cash_before) - max(0.0, spent0 - cash_before)) / eq)

    for t in range(t0 + 1, T):
        if v50 > 0:
            v50 *= P.E50O[t] / P.E50[t - 1]
        B *= P.E50O[t] / P.E50[t - 1]
        sold_today = set()
        for j in list(pos):
            p = pos[j]
            if P.MK[t, j] == 0 and not P.MK[t:, j].any():
                cash += p['v']
                log.append((j, p['sig'], p['e'], t, p['cost'], p['proc'] + p['v'], 'delist', p['sh0'])); del pos[j]; sold_today.add(j); continue
            if not p['flag']:
                continue
            o = O[t, j]
            if not (np.isfinite(o) and o > 0):
                continue
            if o <= P.LIMDN[t, j] + 1e-9:
                continue
            vopen = p['v'] * O[t, j] / REF[t, j]
            frac = 1.0
            if cap_pct and np.isfinite(AMT[t, j]) and vopen > cap_pct * AMT[t, j]:
                frac = cap_pct * AMT[t, j] / vopen
            sh = int(round(p['sh'] * frac))
            sl = 0.5 * cm * float(tick(o)) / o + xs
            if ox > 0 and sh > 0 and t >= sell_odd_t:
                sl += ox * (sh % 1000) / sh
            gross = vopen * frac * (1 - sl)
            f = _fee(max(sh, 1), gross / max(sh, 1), fee, minfee); tx = gross * tax
            cash += gross - f - tx; sold_today.add(j)
            if frac >= 1.0:
                log.append((j, p['sig'], p['e'], t, p['cost'], p['proc'] + gross - f - tx, p['why'], p['sh0'])); del pos[j]
            else:
                p['proc'] += gross - f - tx; p['v'] *= (1 - frac); p['sh'] = max(p['sh'] - sh, 0)
        if sat_w < 1.0 and t in exec_days:
            rebalance(t)
        cand = np.flatnonzero(sig[t - 1] & univ[t - 1])
        if len(cand):
            held = set(pos) | sold_today
            cand = [j for j in cand if j not in held]
        else:
            cand = []
        po_o = P.E50O_raw[t] if np.isfinite(P.E50O_raw[t]) and P.E50O_raw[t] > 0 else 100.0
        if cand:
            buys(t, cand, po_o)
        e50_net(po_o)
        v50 *= P.E50[t] / P.E50O[t]
        B *= P.E50[t] / P.E50O[t]
        for j, p in pos.items():
            if p['new']:
                p['v'] = p['v'] * (C[t, j] / O[t, j]); p['new'] = False
            else:
                p['v'] *= (1 + R[t, j])
        tot = 0.0
        is_sig = bool(sigrows[t])
        for j, p in pos.items():
            tot += p['v']
            if not p['flag'] and X[t, j]:
                p['flag'] = True; p['why'] = 'rule' if is_sig else 'ma_daily'
        nav[t] = cash + v50 + tot
        if pos and nav[t] > 0:
            jm = max(pos, key=lambda k: pos[k]['v']); w = pos[jm]['v'] / nav[t]
            if w > st['maxw']:
                st['maxw'] = float(w); st['maxw_date'] = str(P.IDX[t].date()); st['maxw_code'] = str(P.COLS[jm])
        idle_now = cash + v50
        if B > idle_now:
            B = max(idle_now, 0.0)
        if B < 0:
            B = 0.0
    for j, p in pos.items():
        log.append((j, p['sig'], p['e'], T - 1, p['cost'], p['proc'] + p['v'], 'open_end', p['sh0']))
    navs = pd.Series(nav[t0:T], index=P.IDX[t0:T])
    lg = pd.DataFrame(log, columns=['j', 'sig_t', 'ent_t', 'exit_t', 'cost', 'proceeds', 'why', 'shares'])
    return navs, lg, st
