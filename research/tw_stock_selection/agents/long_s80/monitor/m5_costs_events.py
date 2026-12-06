# MON-23 m5：(1) 成本敏感度解釋：主路徑原版與規則在嚴／×2 下的總交易成本（fee＋tax＋slip＋0050 成本）與換手；
# (2) 2008-06-12、2008-02-14 全出場執行日的賣出明細（開盤跌停順延、5% 成交值分批、無開盤）；(3) 2014-05-15 仍持股的原因。
# 自寫規則與全現金引擎補丁（同 m1 寫法，不 import 研究員程式）。python3 -I -B m5_costs_events.py
import sys, inspect
import numpy as np, pandas as pd
AG = '/home/user/-/research/tw_stock_selection/agents/'
sys.path.insert(0, AG + 'long_tool'); import longtool as T
s10lib = T.s10lib; P, U = T.panel(); IDX = P.IDX; TT = P.T; t0 = P.t0
RT = T.surge_rt('B2'); sg = s10lib.make_signal_s10(P, U, RT, shift=0)
nm = pd.read_csv(AG + 'long_s80/nav_main.csv.gz', parse_dates=['date']).set_index('date')
src = inspect.getsource(s10lib.simulate_s10)
for a, b in [("def simulate_s10(", "def sim_mon("), ("requal=None):", "requal=None, CMODE=None):"),
             ("            B *= P.E50O[t] / P.E50[t - 1]\n", "            if CMODE is None or CMODE[t - 1] != 2:\n                B *= P.E50O[t] / P.E50[t - 1]\n"),
             ("            B *= P.E50[t] / P.E50O[t]\n", "            if CMODE is None or CMODE[t] != 2:\n                B *= P.E50[t] / P.E50O[t]\n"),
             ("        elif cash >= sweep_min:\n            f = max(minfee, cash * fee)",
              "        elif CMODE is not None and CMODE[t] == 2:\n            if v50 > 0:\n                x = v50; g = x * (1 - sl50); f = max(minfee, g * fee); net = g - f - g * TAX_ETF * cm\n                v50 = 0.0; cash += net; st['e50_cost'] += x - net; st['e50_orders'] += 1\n        elif cash >= sweep_min:\n            f = max(minfee, cash * fee)")]:
    assert src.count(a) == 1; src = src.replace(a, b)
Gd = dict(s10lib.__dict__); exec(compile(src, '<mon23>', 'exec'), Gd); sim_mon = Gd['sim_mon']
ks = np.flatnonzero(sg['sigrows']); wk_raw = nm['weak_state'].reindex(IDX).fillna(0).astype(bool).to_numpy()
st = np.zeros(TT, bool); cur = False; kset = set(ks.tolist())
br = nm['br'].reindex(IDX).to_numpy(); raw = np.isfinite(br) & (br < 0.4)
for t in range(TT):
    if t in kset: cur = bool(raw[t])
    st[t] = cur
wkr = ks[st[ks]]; sig = sg['sig'].copy(); sig[wkr] = False; X = sg['XV']['E0'].copy(); X[wkr] = True
SR = dict(sg); SR['sig'] = sig; SR['X'] = X; cmode = np.zeros(TT + 1, np.int8); cmode[1:] = np.where(st, 2, 0)
SB = dict(sg); SB['X'] = sg['XV']['E0']
for cname, cost in (('strict', T.COSTS['strict']), ('x2', T.COSTS['strict_x2'])):
    T._set_version('v3'); out = {}
    for who, S2, cm in (('base', SB, None), ('rule', SR, cmode)):
        nav, lg, s = sim_mon(P, S2, U, cost=cost, capital=1e6, cap_pct=0.05, sat_w=0.7, sizing='W10', lock=False, CMODE=cm)
        tc = s['fee'] + s['tax'] + s['slip'] + s['e50_cost']
        out[who] = dict(final=round(float(nav.iloc[-1])), stock_cost=round(s['fee'] + s['tax'] + s['slip']), e50_cost=round(s['e50_cost']), total=round(tc),
                        buy_val=round(s['buy_val']), n_buy=s['n_buy'], cost_over_avg_nav=round(tc / float(nav.mean()), 4))
        if cname == 'strict' and who == 'rule':
            LG, NAVR = lg, nav
            print('max cents vs nav_main rule', float(np.abs(np.round(nav.values, 2) - nm['rule_v3s'].values).max()))
    print(cname, out)
# 2008 出場日明細：出場執行日（訊號日＋1）前一天收盤持有的部位、何時賣
lg = LG.copy()
for ex in ('2008-02-14', '2008-06-12', '2014-05-14', '2020-02-12', '2025-04-14'):
    t = IDX.get_loc(pd.Timestamp(ex))
    held = lg[(lg['ent_t'] < t) & (lg['exit_t'] >= t)] if 'exit_t' in lg.columns else None
    cols = [c for c in lg.columns]
    if held is None:
        print(cols); break
    rows = []
    for _, r in held.iterrows():
        j = int(r['j']); o = P.O[t, j]
        rows.append((P.COLS[j], str(IDX[int(r['exit_t'])].date()), 'open', o, 'limdn', round(float(P.LIMDN[t, j]), 2), 'amt5%', round(0.05 * float(np.nan_to_num(P.AMT[t, j]))), r['why']))
    print('EXIT', ex, len(rows), rows)
