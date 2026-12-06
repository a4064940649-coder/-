#!/usr/bin/env python3
"""MON-06 監控員 C2：不 import 研究員程式，只用 base_daily_v3＋proxy_tr 依 PREREG 文字自己重算 G3、C30、原版的逐日淨值與成績。
python3 -I -B m2_sim.py → m2_sim.json"""
import json, math
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent; T = H.parent; AG = T.parent
BUY, SELL = 0.000399 + 0.001, 0.000399 + 0.001 + 0.001   # 手續費＋滑價；賣另加稅 0.1%
CUT = pd.Timestamp('2017-01-18')
b = pd.read_csv(AG / 'long_base_v3/base_daily_v3.csv.gz', parse_dates=['date']).set_index('date')
b['exec_day'] = b['exec_day'].astype(str).str.lower().eq('true')
P = pd.read_csv(T / 'proxy_tr.csv.gz', parse_dates=['date']).set_index('date')
d = b.index
# 接縫序列（收盤報酬、隔夜、盤中）
bond_cc = np.where(d < CUT, P['BND_P'], P['A00679B_cc'])
gold_cc = np.where(d < pd.Timestamp('2015-04-16'), P['GLD_P'], P['A00635U_cc'])
ON = {'B': P['A00679B_on'].values, 'G': P['A00635U_on'].values}; ID = {'B': P['A00679B_id'].values, 'G': P['A00635U_id'].values}
CC = {'B': bond_cc, 'G': gold_cc}

def sim(wts, cash=False):
    """wts: {'B':0.15,'G':0.15}；cash=True 時替代資產報酬 0、無替代成本"""
    w = sum(wts.values()); n = len(d)
    navC, navO, e5C, e5O, ex = b.navC.values, b.navO.values, b.e50C.values, b.e50O.values, b.exec_day.values
    V = np.empty(n); V[0] = 1e6
    A = V[0]; B = w * V[0]; X = {k: v * V[0] for k, v in wts.items()}
    cost = 0.0
    def reb(Vnow, X):
        tgt = {k: wts[k] * Vnow for k in wts}
        c = 0.0; dsum = 0.0
        for k in wts:
            dx = tgt[k] - X[k]; dsum += dx
            if not cash: c += abs(dx) * (BUY if dx > 0 else SELL)
        c += abs(dsum) * (SELL if dsum > 0 else BUY)   # 0050 交易＝−ΣΔX
        return tgt, c
    # 起始：2008-01-02 收盤 100 萬記帳後交易，成本從資產扣（落在 01-03 報酬）
    X0 = {k: 0.0 for k in wts}; tgt, c = reb(V[0], X0)
    # 起始時 X 原本是 0、B 原本 0，A＝V；換成 A＝V−c、B＝wV、X＝tgt
    A = V[0] - c; B = w * V[0]; X = tgt; cost += c
    for t in range(1, n):
        if d[t] < CUT:
            A *= navC[t] / navC[t - 1]; B *= e5C[t] / e5C[t - 1]
            for k in X: X[k] *= 1 + (0.0 if cash else CC[k][t])
            V[t] = A - B + sum(X.values())
            if ex[t]:
                tgt, c = reb(V[t], X); A = V[t] - c; B = w * V[t]; X = tgt; cost += c
        else:
            A *= navO[t] / navC[t - 1]; B *= e5O[t] / e5C[t - 1]
            for k in X: X[k] *= 1 + (0.0 if cash else ON[k][t])
            if ex[t]:
                Vo = A - B + sum(X.values()); tgt, c = reb(Vo, X); A = Vo - c; B = w * Vo; X = tgt; cost += c
            A *= navC[t] / navO[t]; B *= e5C[t] / e5O[t]
            for k in X: X[k] *= 1 + (0.0 if cash else ID[k][t])
            V[t] = A - B + sum(X.values())
    return pd.Series(V, index=d), cost / 1e6

# --- 成績（自寫，口徑同 PREREG：245 日、MDD 含段前一天、空頭段內不含前一天）
def win(nav, a, b_):
    idx = nav.index; a0 = pd.Period(a, 'M').to_timestamp(); b1 = pd.Period(b_, 'M').to_timestamp(how='end')
    inw = idx[(idx >= a0) & (idx <= b1)]; pre = idx[idx < inw[0]]; base = pre[-1] if len(pre) else inw[0]
    s = nav.loc[base:inw[-1]]; r = s.pct_change().dropna(); n = len(r)
    cagr = float((1 + r).prod() ** (245 / n) - 1); mdd = float((s / s.cummax() - 1).min())
    sh = float(r.mean() / r.std(ddof=1) * math.sqrt(245))
    return dict(CAGR=round(cagr * 100, 3), MDD=round(mdd * 100, 3), calmar=round(cagr / abs(mdd), 4), sharpe=round(sh, 4), n=n,
                skew=float(r.skew()), kurt=float(r.kurt() + 3))
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
         '2018': ('2018-01-01', '2018-12-31'), '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-07～2025-04': ('2024-07-01', '2025-04-30')}
def bears(nav): return {k: round(float((nav.loc[a:c] / nav.loc[a:c].cummax() - 1).min()) * 100, 3) for k, (a, c) in BEARS.items()}
def dsr(sh_ann, n, N, sk, ku, var=0.25):
    from statistics import NormalDist
    nd = NormalDist(); sr = sh_ann / math.sqrt(245); v = var / 245; g = 0.5772156649
    em = math.sqrt(v) * ((1 - g) * nd.inv_cdf(1 - 1 / N) + g * nd.inv_cdf(1 - 1 / (N * math.e)))
    return nd.cdf((sr - em) * math.sqrt(n - 1) / math.sqrt(1 - sk * sr + (ku - 1) / 4 * sr * sr))
SEG = {'訓練': ('2008-01', '2018-12'), '驗證': ('2019-01', '2026-10'), '全期': ('2008-01', '2026-10'), '2008-01～2015-06': ('2008-01', '2015-06')}
navs = {'SURGE': b.navC.astype(float)}
navs['G3'], cG3 = sim({'B': 0.15, 'G': 0.15})
navs['C30'], cC30 = sim({'B': 0.30}, cash=True)
navs['G1'], _ = sim({'B': 0.30})
O = {'cost_cum': {'G3': cG3, 'C30': cC30}}
for k, s in navs.items():
    O[k] = {sg: win(s, a, c) for sg, (a, c) in SEG.items()}; O[k]['bears'] = bears(s)
    v = O[k]['驗證']; O[k]['驗證']['DSR_4249'] = dsr(v['sharpe'], v['n'], 4249, v['skew'], v['kurt']); O[k]['驗證']['DSR_4255'] = dsr(v['sharpe'], v['n'], 4255, v['skew'], v['kurt'])
    O[k]['yearly'] = {y: round(float(s.loc[:f'{y}-12-31'].iloc[-1] / (s.loc[:f'{y-1}-12-31'].iloc[-1] if y > 2008 else s.iloc[0]) - 1) * 100, 2) for y in [2008, 2009, 2011, 2022]}
# 和研究員逐日淨值比
R = pd.read_csv(T / 'nav_long_s137.csv.gz', parse_dates=['date']).set_index('date')
O['researcher_nav_cols'] = list(R.columns)
for mine, col in [('G3', 'G3_BG30'), ('C30', 'C30_cash'), ('G1', 'G1_B30')]:
    if col in R:
        rr = R[col] / R[col].iloc[0]; mm = navs[mine] / navs[mine].iloc[0]
        O[f'nav_rel_diff_{mine}'] = dict(max_abs=float((mm / rr - 1).abs().max()), end=float(mm.iloc[-1] / rr.iloc[-1] - 1))
# 判定
s, g = O['SURGE'], O['G3']
O['verdict'] = dict(T1=s['訓練']['MDD'] - g['訓練']['MDD'] <= -5 or (g['訓練']['MDD'] - s['訓練']['MDD']) >= 5,
                    T2=g['訓練']['CAGR'] - s['訓練']['CAGR'] >= -3, T3=g['訓練']['calmar'] > s['訓練']['calmar'],
                    J1=(g['驗證']['MDD'] - s['驗證']['MDD']) >= 5, J2=g['驗證']['CAGR'] - s['驗證']['CAGR'] >= -3,
                    J3=g['驗證']['calmar'] > s['驗證']['calmar'], J4=g['驗證']['DSR_4249'] > 0.95)
O['verdict']['n_pass'] = int(sum(O['verdict'].values())); O['verdict']['result'] = '通過' if O['verdict']['n_pass'] == 7 else '未通過'
json.dump(O, open(H / 'm2_sim.json', 'w'), ensure_ascii=False, indent=1)
for k in ['SURGE', 'G3', 'C30', 'G1']:
    print(k, {sg: (O[k][sg]['CAGR'], O[k][sg]['MDD'], O[k][sg]['calmar']) for sg in SEG}, O[k]['bears'], O[k]['yearly'])
print('DSR G3', O['G3']['驗證']['DSR_4249'], O['G3']['驗證']['DSR_4255'], 'SURGE', O['SURGE']['驗證']['DSR_4249'])
print({k: v for k, v in O.items() if k.startswith('nav_rel') or k in ('verdict', 'cost_cum', 'researcher_nav_cols')})
# --- 敏感度 E5（美債代理用前一天匯率）自己重算
CC['B'] = np.where(d < CUT, P['B2030_FXL'], P['A00679B_cc'])
e5, _ = sim({'B': 0.15, 'G': 0.15})
CC['B'] = bond_cc
O['E5_G3'] = {sg: win(e5, a, c) for sg, (a, c) in SEG.items()}; O['E5_G3']['bears'] = bears(e5)
# --- 事後：美債代理只用 20 年期（researcher posthoc 對照）
CC['B'] = np.where(d < CUT, P['B20'], P['A00679B_cc'])
b20, _ = sim({'B': 0.15, 'G': 0.15}); CC['B'] = bond_cc
O['B20only_G3'] = {sg: win(b20, a, c) for sg, (a, c) in SEG.items()}; O['B20only_G3']['bears'] = bears(b20)
json.dump(O, open(H / 'm2_sim.json', 'w'), ensure_ascii=False, indent=1)
for k in ['E5_G3', 'B20only_G3']:
    print(k, {sg: (O[k][sg]['CAGR'], O[k][sg]['MDD']) for sg in SEG}, O[k]['bears']['2008'])
