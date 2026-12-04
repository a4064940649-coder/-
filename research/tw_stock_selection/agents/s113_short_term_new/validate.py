#!/usr/bin/env python3
"""驗證期（進場日 2022-01-01～2026-10-31）只跑一次凍結格 → results.json。python3 -I -B validate.py"""
import json, hashlib, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s113lib as L

H = Path(__file__).resolve().parent
assert not (H / 'results.json').exists(), '驗證只跑一次：results.json 已存在'
fz = (H / 'FROZEN.json').read_bytes()
assert hashlib.sha256(fz).hexdigest() == (H / 'FROZEN.sha256').read_text().split()[0]
FZ = json.loads(fz)
assert FZ['s113lib_sha256'] == hashlib.sha256((H / 's113lib.py').read_bytes()).hexdigest(), 's113lib.py 在凍結後被改過'
cell = FZ['cell']; x, h = L.parse_cell(cell)
P = L.load()
S = L.signal_table(P)
S = S[S['ratio'] >= x]
res = dict(frozen_sha256=hashlib.sha256(fz).hexdigest(), cell=cell)
out = {}
for nm, cm in (('strict', 1.0), ('x2', 2.0)):
    tr = L.per(L.trades(P, S, h, cmult=cm), *L.VALID)
    nav, info = L.portfolio(P, tr, *L.VALID, cmult=cm)
    st = L.stats(tr)
    ps = L.port_summary(P, nav, info)
    z = tr[tr['status'].isin(['ok', 'closed_lastclose'])]
    out[nm] = dict(event=st, zero_cost=L.stats(tr, 'gross'), blocked=L.blocked(tr), portfolio=ps,
                   yearly={int(k): dict(n=int(len(g)), mean=float(g['net'].mean()), median=float(g['net'].median()), win=float((g['net'] > 0).mean()))
                           for k, g in z.groupby(z['ent_date'].dt.year)},
                   portfolio_yearly={int(y): dict(strat=float(g.iloc[-1] / g.iloc[0] - 1), e50=float(L.e50_series(P, g.index).iloc[-1] / L.e50_series(P, g.index).iloc[0] - 1))
                                     for y, g in nav.groupby(nav.index.year)},
                   checks=dict(V1=bool(st['mean'] > 0 and st['t_month'] >= 2), V2=bool(ps['beats_0050']), V3=bool(st['mean_ex_top5'] > 0)))
    if nm == 'strict':
        z.drop(columns=['t', 'j']).to_csv(H / 'trades_valid.csv.gz', index=False)
        nav.to_frame('nav').assign(e50=L.e50_series(P, nav.index)).to_csv(H / 'nav_valid.csv.gz')
res.update(out)
c = out['strict']['checks']
res['T0_pass'] = FZ['T0_pass']
res['verdict'] = '可用' if (FZ['T0_pass'] and all(c.values())) else '不可用'
json.dump(res, open(H / 'results.json', 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps({k: res[k] for k in ('cell', 'T0_pass', 'verdict')}, ensure_ascii=False))
for nm in ('strict', 'x2'):
    e, p = out[nm]['event'], out[nm]['portfolio']
    print(nm, out[nm]['checks'], 'n', e['n'], 'mean', round(e['mean'], 5), 't_month', round(e['t_month'], 2), 'ex5', round(e['mean_ex_top5'], 5),
          'gross', round(e['gross_mean'], 5), 'cost', round(e['cost_mean'], 5), 'cagr', round(p['cagr'], 4), 'e50', round(p['e50_cagr'], 4), 'mdd', round(p['maxdd'], 3))
