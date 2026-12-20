#!/usr/bin/env python3
"""MON　N04 的 0050 成本縮放機制：在自造的極小假面板上直接呼叫原引擎 s10lib.simulate_s10 做實證（不載入任何真實資料、不算任何真實績效）。
假面板：8 個交易日、1 檔假股票（從不入選）、0050 假價格；名單永遠空白，所以引擎只做「現金掃入 0050」。另一情境放一檔會被買進的假股票，逼引擎賣 0050（用到證交稅）。
檢查：(1) f≡1（成本替換開著）與不替換逐位元相同；(2) f＝0.5、0 時引擎記的 0050 成本等於手算；(3) 賣 0050 那一步用到的稅率等於當日的 f×0.1%（求值順序）；
(4) 每次用到 TAX_ETF 之前，同一天是否都先呼叫過 etf_tick（以計數器直接量）。用法：python3 -I -B n04_cost_scale_check.py"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'n04_regime_base'))
import n04lib as L
from n04lib import s10lib, stlib, COSTS

class FP: pass
def panel(T=8, px50=150.0):
    P = FP(); P.T, P.N, P.t0 = T, 1, 0
    P.IDX = pd.bdate_range('2027-03-01', periods=T); P.COLS = np.array(['1101'])
    one = np.full((T, 1), 20.0)
    P.O = one.copy(); P.C = one.copy(); P.CF = one.copy(); P.REF = one.copy(); P.R = np.zeros((T, 1)); P.G = np.ones((T, 1))
    P.AMT = np.full((T, 1), 1e12); P.MK = np.ones((T, 1), np.int8); P.LIMUP = one * 1.1; P.LIMDN = one * 0.9
    P.E50 = np.full(T, 1000.0); P.E50O = np.full(T, 1000.0); P.E50O_raw = np.full(T, px50); P.E50C_raw = np.full(T, px50)
    return P
def empty(P):
    return L.empty_signal(P)
def buy_signal(P, k=3):
    S = L.empty_signal(P); S['sig'][k, 0] = True; S['rank'][k, 0] = 1.0; S['info'] = [dict(month='2027-02', k=k, n_tgt=1)]; S['sigrows'][k] = True
    return S
U1 = lambda P: np.ones((P.T, P.N), bool)
run = lambda P, S: s10lib.simulate_s10(P, S, U1(P), sat_w=0.7, sizing='W10', lock=False, cost=COSTS['strict'], capital=1e6)
out = {}
FEE = s10lib.FEE
# ---- (1) f≡1：替換開著 vs 不替換
P = panel(); base = run(P, buy_signal(P))
mix1 = dict(identity=False, E50=P.E50, E50O=P.E50O, f_open=np.ones(P.T))
with L.swapped(P, mix1, scale_costs=True):
    a = run(P, buy_signal(P))
out['f1_bitwise_same'] = bool(np.array_equal(base[0].to_numpy(), a[0].to_numpy()) and base[1].equals(a[1]) and base[2]['e50_cost'] == a[2]['e50_cost'] and base[2]['e50_orders'] == a[2]['e50_orders'])
# ---- (2) 只掃入（買 0050）：成本＝手續費＋滑價 f×0.0002；無稅
for f in (0.5, 0.0, 0.25):
    P = panel()
    with L.swapped(P, dict(identity=False, E50=P.E50, E50O=P.E50O, f_open=np.full(P.T, f)), scale_costs=True):
        nav, lg, st = run(P, empty(P))
    cash = 1e6; fee = max(20.0, cash * FEE); val = (cash - fee) / (1 + f * 0.0002)
    out[f'sweep_f{f}'] = dict(orders=int(st['e50_orders']), cost_engine_minus_expected=float(st['e50_cost'] - (cash - val)), nav1_minus_expected=float(nav.iloc[1] - val))
P = panel(); nav, lg, st = run(P, empty(P))                       # 不替換：真實跳動點（150 元 → 0.05）
sl = 0.5 * 0.05 / 150.0; val = (1e6 - max(20.0, 1e6 * FEE)) / (1 + sl)
out['sweep_real_price'] = dict(cost_engine_minus_expected=float(st['e50_cost'] - (1e6 - val)))
# ---- (3)(4) 有買股：引擎先算可動用的 0050（用到稅），再賣 0050 補現金（用到稅）。以計數器量求值順序，並以手算核對賣出淨得款。
calls = []
class Probe(L._WTax):
    def __mul__(self, o):
        calls.append(('tax', L._Cur.w)); return super().__mul__(o)
    __rmul__ = __mul__
def tick_probe(p):
    r = L._tick(p); calls.append(('tick', L._Cur.w)); return r
res3 = {}
for f in (0.5, 0.0, 1.0):
    P = panel(); calls.clear()
    fo = np.full(P.T, f)
    keep = (P.E50O_raw, P.E50C_raw, stlib.etf_tick, s10lib.TAX_ETF)
    try:
        if f < 1.0:
            P.E50O_raw = np.full(P.T, L.ENC * (1 + f)); P.E50C_raw = P.E50O_raw.copy()
        stlib.etf_tick = tick_probe; s10lib.TAX_ETF = Probe()
        nav, lg, st = run(P, buy_signal(P))
    finally:
        stlib.etf_tick = keep[2]; s10lib.TAX_ETF = keep[3]; L._Cur.w = 1.0
    # 每一次 tax 呼叫之前最近的一次呼叫鏈：往回找到最近的 tick，其 w 應等於 f；且 tax 當下的 w 也等於 f
    ok_order = True; last_tick = None; n_tax = 0
    for kind, w in calls:
        if kind == 'tick': last_tick = w
        else:
            n_tax += 1; ok_order = ok_order and (last_tick is not None) and (w == f) and (last_tick == f)
    res3[f'f{f}'] = dict(n_tick_calls=sum(1 for k, _ in calls if k == 'tick'), n_tax_uses=n_tax, every_tax_use_preceded_by_tick_with_same_f=bool(ok_order),
                         n_buys=int(st['n_buy']), e50_orders=int(st['e50_orders']))
out['order_of_evaluation'] = res3
# 手算核對（f＝0.5）：成交日 t＝4 開盤，先賣 0050 補買股的負現金
f = 0.5; P = panel()
with L.swapped(P, dict(identity=False, E50=P.E50, E50O=P.E50O, f_open=np.full(P.T, f)), scale_costs=True):
    nav, lg, st = run(P, buy_signal(P))
cash = 1e6; fee = max(20.0, cash * FEE); v50 = (cash - fee) / (1 + f * 0.0002); c1 = cash - v50      # 第 1 日掃入
eq = v50; B = 0.3 * 1e6; sv = max(eq - B, 0.0); u = sv / 10.0
o = 20.0; slp = 0.5 * 0.05 / o + 0.003; px = o * (1 + slp)
sl50 = f * 0.0002; tax = 0.001 * f
liq = max(v50 * (1 - sl50) * (1 - FEE - tax) - 20.0, 0.0)
sh = int(min(u, liq) / (px * (1 + FEE)))
fb = stlib._fee(sh, px, FEE, 20.0)
while sh > 0 and sh * px + fb > liq + 1e-6:
    sh -= 1; fb = stlib._fee(sh, px, FEE, 20.0)
cst = sh * px + fb; need = cst
x = min(v50, (need + 20.0) / ((1 - sl50) * (1 - FEE - tax))); g = x * (1 - sl50); ff = max(20.0, g * FEE); net = g - ff - g * tax
exp_cost = c1 + (x - net)
out['sell_f0.5_handcalc'] = dict(shares_engine=int(lg['shares'].iloc[0]) if len(lg) else None, shares_expected=sh, e50_cost_engine_minus_expected=float(st['e50_cost'] - exp_cost), e50_orders=int(st['e50_orders']))
out['restored'] = bool(stlib.etf_tick is L.ORIG_TICK and s10lib.TAX_ETF == L.TAX0)
print(json.dumps(out, ensure_ascii=False, indent=1))
