#!/usr/bin/env python3
"""S118 訓練期：6 格 → results_train.json；依 PREREG 規則凍結一格 → FROZEN.json。"""
import json, hashlib, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s118lib as L

H = L.HERE
pre = (H / 'PREREG.json').read_text(encoding='utf-8')
assert hashlib.sha256(pre.encode('utf-8')).hexdigest() == (H / 'PREREG.sha256').read_text().split()[0]
C = pd.read_csv(H / 'events_classified.csv.gz', dtype={'code': str}, parse_dates=['date', 'ann_date', 'fsc_eff'])
EV = C[C['cls'] == 'RIGHTS'].reset_index(drop=True)
P = L.Prices(set(EV['code']))
e50 = L.e50_series()
out = dict(prereg_sha256=hashlib.sha256(pre.encode('utf-8')).hexdigest(), period=list(L.TRAIN), cells={})
for cell in L.CELLS:
    T, st = L.run_cell(P, EV, cell, L.TRAIN)
    s = L.summarize(T, e50)
    s['status_counts'] = st
    s['text'] = L.CELLS[cell]['text']
    out['cells'][cell] = s
    print(cell, s['n'], round(s.get('mean_net', np.nan) * 100, 3), s.get('t_month_cluster'), s.get('drop_top5_mean_net'), st)
elig = {k: v for k, v in out['cells'].items() if v['n'] >= 40 and v.get('t_month_cluster') is not None}
best = sorted(elig, key=lambda k: (-elig[k]['t_month_cluster'], L.CELLS[k]['k']))[0]
out['selected'] = best
json.dump(out, open(H / 'results_train.json', 'w'), ensure_ascii=False, indent=1, default=str)
F = dict(frozen_cell=best, spec=L.CELLS[best], train_summary={k: out['cells'][best][k] for k in ('n', 'mean_net', 't_month_cluster', 'drop_top5_mean_net', 'hit')},
         prereg_sha256=out['prereg_sha256'], results_train_sha256=hashlib.sha256((H / 'results_train.json').read_bytes()).hexdigest(),
         code_sha256={f: hashlib.sha256((H / f).read_bytes()).hexdigest() for f in ('s118lib.py', 'train.py')},
         note='凍結後只跑一次 validate.py；validate.py 會檢查本檔 sha256。')
txt = json.dumps(F, ensure_ascii=False, indent=1, default=str)
(H / 'FROZEN.json').write_text(txt, encoding='utf-8')
(H / 'FROZEN.sha256').write_text(hashlib.sha256(txt.encode('utf-8')).hexdigest() + '  FROZEN.json\n')
print('selected', best)
