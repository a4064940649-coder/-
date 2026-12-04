#!/usr/bin/env python3
"""S116 訓練期（進場 2016～2021）：6 格 + 已知 D0 參考版 → results_train.json、FROZEN.json。python3 -I -B train.py"""
import json, hashlib, sys
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import s116lib as L

D = L.load_all()
P = L.predicted_events(D)
R4 = pd.DataFrame([(c, int(i)) for c, s in D['run4'].items() for i in s], columns=['code', 'i'])
per = (pd.Timestamp(L.TRAIN[0]), pd.Timestamp(L.TRAIN[1]))
e5 = pd.Series(D['E5'], index=D['dates']).pct_change()
b = L.perf(e5[(e5.index >= per[0]) & (e5.index <= per[1])])
res = dict(id='S116', period=f'進場 {L.TRAIN[0]}～{L.TRAIN[1]}', benchmark_0050=b, cells={}, oracle_reference={})
for k, c in L.CELLS.items():
    T, skip = L.gen_trades(D, P, c['L'], c['thr'], L.TRAIN)
    s = L.summarize(T); s['skipped'] = skip
    s['portfolio_cash'] = L.perf(L.portfolio(D, T, per, 'cash')); s['portfolio_0050'] = L.perf(L.portfolio(D, T, per, '0050'))
    res['cells'][k] = dict(rule=c, **s)
    T.drop(columns=['path']).to_csv(H / f'train_trades_{k}.csv.gz', index=False)
    To, sko = L.gen_trades(D, P, c['L'], c['thr'], L.TRAIN, mode='oracle', R4=R4)
    so = L.summarize(To); so['skipped'] = sko
    res['oracle_reference'][k] = {kk: so[kk] for kk in ('n', 'mean_net', 'mean_excess_net', 'median_excess_net', 't_month', 't_year', 'drop_top5_mean_excess_net', 'by_year') if kk in so}
    print(k, s['n'], round(s['mean_excess_net'], 4), s['t_month'], '| oracle', so['n'], round(so['mean_excess_net'], 4), so['t_month'], flush=True)

tm = {k: (v['t_month'] if v.get('t_month') is not None else -9) for k, v in res['cells'].items()}
score = {k: float(np.mean([tm[k]] + [tm[n] for n in L.NEIGHBORS[k]])) for k in tm}
best = sorted(score, key=lambda k: (-score[k], -res['cells'][k]['n']))[0]
fz = res['cells'][best]
gate = (fz['mean_excess_net'] > 0) and (fz['t_month'] is not None and fz['t_month'] >= 1)
res['selection'] = dict(t_month=tm, plateau_score=score, frozen=best, train_gate_passed=bool(gate))
txt = json.dumps(res, ensure_ascii=False, indent=1, default=str)
(H / 'results_train.json').write_text(txt, encoding='utf-8')
F = dict(prereg_sha256=hashlib.sha256((H / 'PREREG.json').read_bytes()).hexdigest(),
         results_train_sha256=hashlib.sha256(txt.encode()).hexdigest(),
         code_sha256={f: L.sha(H / f) for f in ('s116lib.py', 'data_check.py', 'prereg_write.py', 'train.py')},
         frozen_cell=best, definition=L.CELLS[best], train_gate_passed=bool(gate), written='2026-12-04')
ft = json.dumps(F, ensure_ascii=False, indent=1)
(H / 'FROZEN.json').write_text(ft, encoding='utf-8')
(H / 'FROZEN.sha256').write_text(hashlib.sha256(ft.encode()).hexdigest() + '  FROZEN.json\n')
print(json.dumps(res['selection'], indent=1))
