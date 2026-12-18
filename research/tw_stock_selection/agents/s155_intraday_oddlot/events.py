#!/usr/bin/env python3
"""S155 事件表：SURGE（100 萬 FIX、歷史零股制度 H、嚴成本、零衝擊、零股額外成本 0＝已發表口徑）位移 0～3 的逐筆買賣。
只跑 S153 的 simulate_o（odd_buy＝odd_sell＝0），不改任何既有檔。輸出 events.csv（2020-10-26 起逐筆：日期、買賣、引擎股數、FIX 倍數、FIX 股數、零股比例、FIX 成交金額、位移、代號、整股開盤／收盤／均價、前 60 日均成交值）
與 dates_needed.csv（需要盤中零股行情的日期清單）。用法：python3 -I -B events.py"""
import sys, json, gc
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; AG = HERE.parent
sys.path.insert(0, str(AG / 's153_oddlot_cost'))
import s153lib as S
K, L = S.K, S.L
from s37lib import s17lib, s10lib, s4lib, stlib, cslib, COSTS
CAL = json.loads((AG / 'o_cap2_impact_calib' / 'calib.json').read_text(encoding='utf-8')); kH = float(CAL['kappa_H'])
O5 = json.loads((AG / 'o_exec_capacity_tiers' / 'data' / 'model_spec.json').read_text(encoding='utf-8'))
P = L.load(); assert P.exright_fix
INNOV, _ = s4lib.innov_panel(P); U = stlib.universe(P, 'twse') & ~INNOV; del INNOV
F = s17lib.rev_family(P, defs=['STD']); RT = dict(S=F['S']['STD'], av=F['av']); del F
s17lib.e50_fix_suspension(P); L.add_avg(P); gc.collect()
CELL = dict(sat_w=0.7, sizing='W10', lock=False)
IM = K.Impact(P, O5, kH)
rows = []
for s in range(4):
    S2, kw = s10lib.variant_S(s10lib.make_signal_s10(P, U, RT, shift=s), 'E0')
    IM.mode = 'ZERO'; IM.mult = 1.0; IM.log = []; IM.n_missing = 0; ol = []
    nav, lg, st = S.simulate_o(P, S2, U, cost=COSTS['strict'], capital=1e6, cap_pct=0.05, fill='open', imp_fn=IM, fix_cap=1e6, odd_buy=0, odd_sell=0, odd_fix=True, olog=ol, **CELL, **kw)
    if s == 0: print('c19', stlib.cagr(nav, P.IDX[P.IDX < pd.Timestamp('2019-01-01')][-1], P.IDX[-1]))
    for (t, j, sd, sh, sf, phi, amt, oc) in ol:
        rows.append(dict(date=str(P.IDX[int(t)].date()), t=int(t), j=int(j), side='B' if sd > 0 else 'S', sh=float(sh), sf=float(sf), n_fix=int(max(round(sh * sf), 1)), phi=float(phi), amt_fix=float(amt * sf), shift=s))
E = pd.DataFrame(rows)
E['code'] = [str(P.COLS[j]) for j in E.j]
for nm, A in (('open', P.O), ('close', P.C), ('avg', P.AVGV), ('v60', P.V60)):
    E['whole_' + nm] = [float(A[t, j]) for t, j in zip(E.t, E.j)]
E = E[E.date >= '2020-10-26'].drop(columns=['t', 'j']).sort_values(['date', 'shift', 'side', 'code'])
E.to_csv(HERE / 'events.csv', index=False)
d = E.groupby('date').agg(n_events=('code', 'size'), in_shift0=('shift', lambda x: int((x == 0).any())), codes=('code', lambda x: ' '.join(sorted(set(x))))).reset_index()
d.to_csv(HERE / 'dates_needed.csv', index=False)
print(len(E), len(d), int(d.in_shift0.sum()), E.groupby(['shift', 'side']).size().to_dict()); print(E.head(3).to_string()); print((E[E['shift']==0].phi>0).mean())
