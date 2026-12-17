#!/usr/bin/env python3
"""S141 第 0 步（PREREG 之前）：引擎驗收（正式 E0 2019 起 48.86%）、事件數與時點、各格觸發數。不算任何事件策略的報酬。
輸出 data_check.json。python3 -I -B data_check.py"""
import sys, json, time, resource
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s141lib as L
from s141lib import B, s10lib, stlib

H = Path(__file__).resolve().parent
t0 = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
P, UA, UT, RT = B.load()
S0 = s10lib.make_signal_s10(P, UT, RT, shift=0)
nav, lg, _ = L.sim(P, S0, UT)
D0, DE = P.IDX[P.t0], P.IDX[-1]; D19 = P.IDX[P.IDX < pd.Timestamp('2019-01-01')][-1]
acc = dict(since2019=stlib.cagr(nav, D19, DE), full=stlib.cagr(nav, D0, DE), maxdd=stlib.maxdd(nav, D0, DE), n_closed=int((lg['why'] != 'open_end').sum()), n_all=int(len(lg)))
acc['ok'] = bool(abs(acc['since2019'] - L.TARGET['since2019']) < 1e-9 and acc['n_closed'] == L.TARGET['n_closed'] and acc['n_all'] == L.TARGET['n_all'])
assert acc['ok'], acc
del nav, lg
EV = L.Events(P)
df = EV.df.copy()
yr = pd.DatetimeIndex(P.IDX)[df['a'].to_numpy()].year
df['year'] = yr
df['inpool'] = UA[df['a'].to_numpy() - 1, df['j'].to_numpy()]
df['twse'] = P.MK[df['a'].to_numpy() - 1, df['j'].to_numpy()] == 1
out = dict(acceptance=acc, n_off_calendar=EV.n_off_calendar, events={})
for nm, x in (('IR', EV.select('IR', 'all')), ('IRSELF', EV.select('IR', 'self')), ('CLR', EV.select('CLR', 'all')), ('CLRDN', EV.select('CLR', 'drop'))):
    z = df.loc[x.index]
    out['events'][nm] = dict(total=int(len(z)), in_pool=int(z['inpool'].sum()), by_year_in_pool={int(k): int(v) for k, v in z[z['inpool']].groupby('year').size().items()},
                             twse_frac_in_pool=float(z.loc[z['inpool'], 'twse'].mean()), n_stocks_in_pool=int(z.loc[z['inpool'], 'j'].nunique()),
                             per_day_in_pool_median=float(z[z['inpool']].groupby('a').size().median()), per_day_in_pool_p90=float(z[z['inpool']].groupby('a').size().quantile(0.9)))
out['clr_r5_quantiles_in_pool'] = {q: float(df[(df['ev'] == 'CLR') & df['inpool']]['r5'].quantile(q)) for q in (0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95)}
av = {}
for c in L.AVOID:
    S2 = L.avoid_signal(P, UT, RT, EV, c, 0, S0=S0)
    if L.AVOID[c][1] == 'skip':
        rr = S2['rec']
        tr = [r for r in rr if r['month'] <= '2021-11']; va = [r for r in rr if r['month'] >= '2021-12']
        av[c] = dict(train_removed=sum(len(r['removed']) for r in tr), train_orig=sum(r['n'] for r in tr), valid_removed=sum(len(r['removed']) for r in va),
                     valid_orig=sum(r['n'] for r in va), months_changed_train=sum(1 for r in tr if r['removed']))
    else:
        held = set()
        x = EV.select('CLR', 'all')
        av[c] = dict(n_flag_cells=int((S2['X'] & ~S0['X']).sum()))
    del S2
out['avoid_effect'] = av
out['examples'] = {nm: EV.select(*k).sample(8, random_state=1)[['stock_id', 'date', 'time', 'subject']].astype(str).values.tolist()
                   for nm, k in (('IR', ('IR', 'all')), ('IRSELF', ('IR', 'self')), ('CLR', ('CLR', 'all')))}
out['meta'] = dict(runtime_s=round(time.time() - t0, 1), maxrss_mb=rss())
(H / 'data_check.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print(json.dumps({k: v for k, v in out.items() if k != 'examples'}, ensure_ascii=False, indent=1, default=str))
