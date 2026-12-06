#!/usr/bin/env python3
"""MON-52 監控診斷（描述，不計試驗）：GAPUP 日平均版驗證段 |邊際|<0.5 的執行日逐一翻轉，看 K1～K4、K6。用法：python3 -I -B mon52_flip.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
import mon52_lib as L

OUT = Path(__file__).resolve().parent
D = L.load(); idx = D['idx']; t0 = D['t0']
e50 = pd.Series(1e7 * D['P'][t0:] / D['P'][t0], index=idx[t0:])
E = L.stats(e50, *L.WIN['valid'])
k123 = lambda s: (s['Sharpe'] > E['Sharpe'], s['MDD'] >= E['MDD'] + 0.10, s['CAGR'] >= E['CAGR'] - 0.05)
M = D['EF15']; base = L.target_map(D, 'gapup', 0.0, M)
rows = []
for t in D['ex']:
    d = idx[t]
    if d < pd.Timestamp('2019-04-01'):
        continue
    mg = L.margin_gapup(M, pd.Period(d, 'M')); mv = L.margin_gapup(D['VINT'], pd.Period(d, 'M'))
    if abs(mg) >= 0.5:
        continue
    tg = dict(base); tg[t] = 1.0 - tg[t]
    nav, w, _ = L.run(D, tg, 1.0); s1 = L.stats(nav, *L.WIN['valid'], Ns=(4766,)); s2 = L.stats(L.run(D, tg, 2.0)[0], *L.WIN['valid'])
    eps = L.episodes_valid(w, *L.WIN['valid']); cb = L.contrib(nav, e50, eps)
    k6 = L.stats(L.neutral(nav, e50, [eps[int(np.argmax(cb))]]), *L.WIN['valid'])['Sharpe'] > E['Sharpe']
    rows.append(dict(exec_date=str(d.date()), margin_ef15=round(mg, 4), margin_init=round(mv, 4), base_target=base[t], CAGR=s1['CAGR'], MDD=s1['MDD'], Sharpe=s1['Sharpe'],
                     K123=''.join('1' if x else '0' for x in k123(s1)), K4=all(k123(s2)), K6=k6, DSR=s1['DSR4766']))
df = pd.DataFrame(rows); df.to_csv(OUT / 'flip_one_at_a_time_ef15.csv', index=False)
txt = df.round(4).to_string(index=False)
print(txt)
fail = df[(df['K123'] != '111') | (~df['K4']) | (~df['K6'])]
s = f'\n驗證段 |邊際|<0.5 的執行日 {len(df)} 個；單月翻轉後 K1～K4、K6 任一不成立 {len(fail)} 個：{list(fail["exec_date"])}'
print(s)
(OUT / 'flip_stdout.txt').write_text(txt + s + '\n', encoding='utf-8')
