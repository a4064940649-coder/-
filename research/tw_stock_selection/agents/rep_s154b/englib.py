#!/usr/bin/env python3
"""REP-S154B 包裝引擎（自寫）。以稽核部自己的 rep_s154/replib.py（面板、訊號、統計）為底；simulate2＝replib.simulate 的流程重寫一次，只多：
  imp_fn（衝擊掛鉤）、fix_cap（FIX 口徑：每筆委託乘 s_t＝K÷當時權益後算衝擊與 5% 上限）、odd_buy／odd_sell（零股部分額外成本）、odd_all（現行制度回推：全期可買零股）。
公式來源：o_cap2 SPEC 第四、五節與其 Impact 類別定義（讀懂後自己重寫）；S153 SPEC 第二節。沒有讀、沒有複製 S154 的任何程式。
全部掛鉤關閉時必須與 replib.simulate（＝S75 v3 淨值）逐日相同（c_capacity.py 開頭驗收）。"""
import sys, math, json
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'rep_s154'))
import replib as L                                                 # noqa: E402
FEE, TAX, MINFEE, TAX_ETF, XSLIP = L.FEE, L.TAX, L.MINFEE, L.TAX_ETF, L.XSLIP
tick = L.tick; lot_fee = L.lot_fee


class Impact:
    """cap2 SPEC 第四節。σ＝前一日 60 日日報酬標準差（≥40 筆；缺或 0 用當日全體中位數）；V60＝前一日 60 日平均成交金額（≥40 筆；不足退 20 日 ≥5 筆）。
    LOW 0.36·σ·√(Q÷V60)；MID 0.483897·σ·(Q÷V60)^0.48；HIGH κ_H·σ·√(Q÷OA_hat)，OA_hat＝κ·exp(coef·x)·V60（o5 model_spec，pick＝drop＝0）。
    V60 缺 → 1%。"""
    def __init__(self, P, o5, kH):
        R = pd.DataFrame(P.R); A = pd.DataFrame(np.where(np.isfinite(P.AMT) & (P.AMT > 0), P.AMT, np.nan))
        sig = R.rolling(60, min_periods=40).std().shift(1).to_numpy()
        v60 = A.rolling(60, min_periods=40).mean().shift(1); v20 = A.rolling(20, min_periods=5).mean().shift(1)
        v60 = v60.where(v60.notna(), v20).to_numpy()
        with np.errstate(all='ignore'):
            med = np.nanmedian(np.where(sig > 0, sig, np.nan), axis=1)
        self.sig = np.where(np.isfinite(sig) & (sig > 0), sig, med[:, None]); self.v60 = v60
        C1 = pd.DataFrame(P.C).shift(1).to_numpy()
        with np.errstate(invalid='ignore'):
            base = np.isfinite(v60) & (v60 >= 1e7) & np.isfinite(C1) & (C1 >= 10)
        self.vrank = pd.DataFrame(np.where(base, v60, np.nan)).rank(axis=1, ascending=False, method='first').to_numpy()
        self.P = P; self.oa = o5['oa']; self.kH = kH; self.mode = 'ZERO'; self.log = []; self.n_missing = 0

    def oa_hat(self, t, j):
        P = self.P; o = P.O[t, j]; ref = P.REF[t, j]
        gap = (o / ref - 1.0) if np.isfinite(o) and np.isfinite(ref) and ref > 0 else 0.0
        rk = self.vrank[t, j]; rk = rk if np.isfinite(rk) else 300.0
        x = dict(const=1.0, lnrank=math.log(max(rk, 1.0)), lnprice=math.log(ref if np.isfinite(ref) and ref > 0 else o), lnsig=math.log(max(self.sig[t, j], 1e-4)), absgap=abs(gap), pick=0.0, drop=0.0)
        return self.oa['kappa'] * math.exp(sum(c * x[v] for c, v in zip(self.oa['coef'], self.oa['vars']))) * self.v60[t, j]

    def __call__(self, t, j, Q, side):
        if self.mode == 'ZERO' or Q <= 0:
            return 0.0
        s = self.sig[t, j]; v = self.v60[t, j]
        if not (np.isfinite(v) and v > 0 and np.isfinite(s)):
            self.n_missing += 1; imp = 0.01; pv = po = np.nan
        else:
            pv = Q / v; po = Q / self.oa_hat(t, j)
            imp = {'LOW': 0.36 * s * math.sqrt(pv), 'MID': 0.483897 * s * pv ** 0.48, 'HIGH': self.kH * s * math.sqrt(po)}[self.mode]
        self.log.append((t, j, side, Q, pv, po, imp))
        return float(imp)


def simulate2(P, SG, capital=1e6, sat_w=0.7, band=0.10, slots=10, cap_pct=0.05, sweep_min=20000.0, min_frac=0.5,
              imp_fn=None, fix_cap=None, odd_buy=0.0, odd_sell=0.0, odd_all=False):
    T, t0 = P.T, P.t0
    O, CF, R, REF, AMT, MK = P.O, P.CF, P.R, P.REF, P.AMT, P.MK
    odd_t = 0 if odd_all else P.odd_t
    last_listed = np.where(MK.any(0), T - 1 - np.argmax(MK[::-1] > 0, axis=0), -1)
    cash = float(capital); v50 = 0.0; base = (1 - sat_w) * capital; pos = {}
    nav = np.full(T, np.nan); nav[t0] = capital
    trades = []; st = dict(n_buy=0, buy_val=0.0, odd_buy_val=0.0, odd_cost=0.0, blk_cap=0, sell_partial_cap=0, buy_val_y={}, odd_val_y={})
    exec_rows = {k + 1 for k in SG}
    etf_tk = lambda p: 0.01 if p < 50 else 0.05

    def eq_now(t):
        s = cash + v50
        for j, p in pos.items():
            o = O[t, j]
            s += p['v'] * (o / REF[t, j] if np.isfinite(o) and o > 0 else 1.0)
        return s

    def scale(t):
        return (fix_cap / max(eq_now(t), 1.0)) if fix_cap else 1.0

    def slip(t, j, o, val, side):
        b = 0.5 * float(tick(o)) / o + XSLIP
        if imp_fn is None:
            return b
        imp = imp_fn(t, j, val * scale(t), side)
        s = b - XSLIP + max(XSLIP, 0.001 + imp)
        lim = (P.LIMUP[t, j] / o - 1.0) if side > 0 else (1.0 - P.LIMDN[t, j] / o)
        if np.isfinite(lim):
            s = max(b, min(s, lim))
        return s

    def phi(sh, sc):
        n = int(round(sh * sc))
        return 1.0 if n <= 0 else (n % 1000) / n

    for t in range(t0 + 1, T):
        g_on = P.E50O[t] / P.E50[t - 1]
        if v50 > 0:
            v50 *= g_on
        base *= g_on
        sold = set()
        for j in list(pos):
            p = pos[j]
            if last_listed[j] < t:
                cash += p['v']
                trades.append((j, p['k'], p['e'], t, p['cost'], p['got'] + p['v'], 'delist', p['sh0'])); del pos[j]; sold.add(j); continue
            if not p['out']:
                continue
            o = O[t, j]
            if not (np.isfinite(o) and o > 0) or o <= P.LIMDN[t, j] + 1e-9:
                continue
            val = p['v'] * o / REF[t, j]; frac = 1.0; sc = scale(t)
            if np.isfinite(AMT[t, j]) and val * sc > cap_pct * AMT[t, j]:
                frac = cap_pct * AMT[t, j] / (val * sc); st['sell_partial_cap'] += 1
            sh = int(round(p['sh'] * frac))
            sl = slip(t, j, o, val * frac, -1)
            if odd_sell > 0 and sh > 0 and t >= odd_t:
                oc = odd_sell * phi(sh, p['sc']); sl += oc; st['odd_cost'] += val * frac * oc
            gross = val * frac * (1 - sl)
            net = gross - lot_fee(max(sh, 1), gross / max(sh, 1)) - gross * TAX
            cash += net; sold.add(j)
            if frac >= 1.0:
                trades.append((j, p['k'], p['e'], t, p['cost'], p['got'] + net, 'rule', p['sh0'])); del pos[j]
            else:
                p['got'] += net; p['v'] *= (1 - frac); p['sh'] = max(p['sh'] - sh, 0)
        if t in exec_rows and sat_w < 1.0:
            eq = eq_now(t)
            if eq > 0:
                dev = (eq - base) / eq - sat_w
                if abs(dev) > band + 1e-12:
                    tgt = (1 - sat_w) * eq
                    if dev < 0:
                        base = tgt
                    else:
                        need = tgt - (cash + v50)
                        if need > 1e-6:
                            can = {}
                            for j, p in pos.items():
                                o = O[t, j]
                                if p['out'] or not (np.isfinite(o) and o > 0) or o <= P.LIMDN[t, j] + 1e-9:
                                    continue
                                can[j] = p['v'] * o / REF[t, j]
                            tv = sum(can.values())
                            if tv > 0:
                                fa = min(1.0, need / tv)
                                for j, vo in can.items():
                                    p = pos[j]; o = O[t, j]
                                    sh = int(math.floor(p['sh'] * fa))
                                    if t < odd_t:
                                        sh = (sh // 1000) * 1000
                                    if np.isfinite(AMT[t, j]):
                                        mx = int(cap_pct * AMT[t, j] / (o * scale(t)))
                                        if t < odd_t:
                                            mx = (mx // 1000) * 1000
                                        sh = min(sh, mx)
                                    if sh <= 0 or p['sh'] <= 0:
                                        continue
                                    fr = sh / p['sh']; sl = slip(t, j, o, vo * fr, -1)
                                    if odd_sell > 0 and t >= odd_t:
                                        oc = odd_sell * phi(sh, p['sc']); sl += oc; st['odd_cost'] += vo * fr * oc
                                    gross = vo * fr * (1 - sl)
                                    net = gross - lot_fee(sh, gross / sh) - gross * TAX
                                    cash += net; p['got'] += net; p['v'] *= (1 - fr); p['sh'] -= sh
                        base = min(tgt, cash + v50)
        po = P.E50O_raw[t] if np.isfinite(P.E50O_raw[t]) and P.E50O_raw[t] > 0 else 100.0
        sl50 = 0.5 * etf_tk(po) / po
        sg = SG.get(t - 1)
        if sg is not None:
            cand = [j for j in sg['buy'] if P.U[t - 1, j] and j not in pos and j not in sold]
            free = slots - len(pos)
            if cand and free > 0:
                liq = max(v50 * (1 - sl50) * (1 - FEE - TAX_ETF) - (MINFEE if v50 > 0 else 0.0), 0.0)
                cs = cash
                unit = max(eq_now(t) - base, 0.0) / 10.0
                for j in cand:
                    if free <= 0:
                        continue
                    o = O[t, j]
                    if not (np.isfinite(o) and o > 0) or o >= P.LIMUP[t, j] - 1e-9:
                        continue
                    avail = max(cs, 0.0) + liq; budget = min(unit, avail); sc = scale(t)
                    sl = slip(t, j, o, min(budget, (cap_pct * AMT[t, j] / sc) if np.isfinite(AMT[t, j]) else np.inf), 1)
                    px = o * (1 + sl)
                    sh = int(budget / (px * (1 + FEE)))
                    if t < odd_t:
                        sh = (sh // 1000) * 1000
                    if sh <= 0:
                        continue
                    if np.isfinite(AMT[t, j]):
                        mx = int(cap_pct * AMT[t, j] / (o * sc))
                        if t < odd_t:
                            mx = (mx // 1000) * 1000
                        if sh > mx:
                            sh = mx; st['blk_cap'] += 1
                        if sh <= 0:
                            continue
                    ob = odd_buy if t >= odd_t else 0.0
                    f = lot_fee(sh, px); oc = ob * phi(sh, sc) * sh * o
                    while sh > 0 and sh * px + f + oc > avail + 1e-6:
                        sh -= 1000 if t < odd_t else 1
                        f = lot_fee(sh, px) if sh > 0 else 0.0; oc = ob * phi(sh, sc) * sh * o if sh > 0 else 0.0
                    if sh <= 0 or sh * o < min_frac * unit:
                        continue
                    cost = sh * px + f + oc
                    if cs < cost:
                        liq -= cost - max(cs, 0.0)
                    cash -= cost; cs -= cost; st['n_buy'] += 1; st['buy_val'] += sh * o; st['odd_cost'] += oc
                    y = int(P.IDX[t].year); st['buy_val_y'][y] = st['buy_val_y'].get(y, 0.0) + sh * o * sc      # FIX 口徑金額（乘 s_t）
                    st['buy_val_fix'] = st.get('buy_val_fix', 0.0) + sh * o * sc
                    if t >= odd_t:
                        ov = phi(sh, sc) * sh * o * sc; st['odd_buy_val'] += ov; st['odd_val_y'][y] = st['odd_val_y'].get(y, 0.0) + ov
                    pos[j] = dict(v=sh * o, sh=sh, sh0=sh, e=t, k=t - 1, cost=cost, got=0.0, out=False, new=True, sc=sc)
                    free -= 1
        if cash < -1e-6 and v50 > 0:
            need = -cash
            x = min(v50, (need + MINFEE) / ((1 - sl50) * (1 - FEE - TAX_ETF)))
            for _ in range(3):
                g = x * (1 - sl50); net = g - max(MINFEE, g * FEE) - g * TAX_ETF
                if net >= need or x >= v50:
                    break
                x = min(v50, x + (need - net) * 1.002)
            g = x * (1 - sl50); net = g - max(MINFEE, g * FEE) - g * TAX_ETF
            v50 -= x; cash += net
        elif cash >= sweep_min:
            v50 += (cash - max(MINFEE, cash * FEE)) / (1 + sl50); cash = 0.0
        g_day = P.E50[t] / P.E50O[t]
        v50 *= g_day; base *= g_day
        tot = 0.0
        for j, p in pos.items():
            if p['new']:
                p['v'] *= CF[t, j] / O[t, j]; p['new'] = False
            else:
                p['v'] *= 1 + R[t, j]
            tot += p['v']
        sg_t = SG.get(t)
        if sg_t is not None:
            for j, p in pos.items():
                if j not in sg_t['keep']:
                    p['out'] = True
        if base > cash + v50:
            base = max(cash + v50, 0.0)
        nav[t] = cash + v50 + tot
    for j, p in pos.items():
        trades.append((j, p['k'], p['e'], T - 1, p['cost'], p['got'] + p['v'], 'open_end', p['sh0']))
    tr = pd.DataFrame(trades, columns=['j', 'sig_t', 'ent_t', 'exit_t', 'cost', 'proceeds', 'why', 'shares'])
    return pd.Series(nav[t0:], index=P.IDX[t0:]), tr, st


def load():
    raw = L.assemble('2007-01-02'); P = L.derive(raw, '2008-01-02'); del raw
    Z, M = L.surge(P, 'B2', '2008-01', with_early=False)
    SG = {s: L.signals(P, Z, shift=s) for s in range(4)}
    return P, SG


def cagr(s, a=None, b=None):
    if a is not None: s = s[s.index >= a]
    if b is not None: s = s[s.index <= b]
    return float((s.iloc[-1] / s.iloc[0]) ** (365.25 / (s.index[-1] - s.index[0]).days) - 1)

def mret(nav):
    g = nav.groupby([nav.index.year, nav.index.month]); m = g.last(); d = g.apply(lambda s: s.index[-1])
    return pd.Series(m.to_numpy(), index=pd.DatetimeIndex(d.to_numpy())).pct_change().dropna()

def tstat(x):
    x = np.asarray(x, float); return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x))))
