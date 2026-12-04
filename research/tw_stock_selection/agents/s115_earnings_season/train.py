#!/usr/bin/env python3
"""S115 訓練期（截止年 2015～2020）6 格 → results_train.json、FROZEN.json（依 PREREG 選格規則）。python3 -I -B train.py"""
import json, hashlib, sys
from pathlib import Path
H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import numpy as np, pandas as pd
import s115lib as L

assert hashlib.sha256((H / 'PREREG.json').read_bytes()).hexdigest() == (H / 'PREREG.sha256').read_text().split()[0]
D = L.load_panel(); R = L.load_revenue(); ext = L.deadline_exceptions(); wins = L.windows(D['idx'])
out = dict(period='train 2015～2020', cells={})
for c in L.CELLS:
    W, T = L.run_cell(D, R, ext, wins, c, L.TRAIN)
    s = L.summarize(W, T)
    out['cells'][c] = dict(spec=L.CELLS[c]['text'], summary=s,
                           windows=[{k: (round(v, 5) if isinstance(v, float) else v) for k, v in w.items()} for w in W])
    print(c, {k: (round(v, 4) if isinstance(v, float) else v) for k, v in s.items() if k not in ('by_year', 'drop_top5_codes')})
# 原定義診斷（未扣成本）：Q5 對股池等權，選股固定於 D，持有 20 日（D+1 開盤 → D+21 開盤，gross）
diag = []
for w in wins:
    if not (L.TRAIN[0] <= w['year'] <= L.TRAIN[1]):
        continue
    d = w['d']; e = d + 1; x = e + 20
    M, y, pool = L.signal_at(D, R, ext, d)
    q5 = L.pick(D, y, d, 'Q5', False)
    A = D['adj']; O = D['open']; C = D['close_raw']
    def g(codes):
        r = []
        for k in codes:
            if np.isfinite(O[k].iloc[e]) and np.isfinite(C[k].iloc[e]):
                a0 = O[k].iloc[e] * A[k].iloc[e] / C[k].iloc[e]
                ax = A[k].iloc[:x + 1].ffill().iloc[-1] if not np.isfinite(O[k].iloc[x]) else O[k].iloc[x] * A[k].iloc[x] / C[k].iloc[x]
                r.append(ax / a0 - 1)
        return float(np.mean(r))
    diag.append(dict(window=w['label'], q5_minus_pool_gross=g(q5) - g(list(y.index))))
dg = pd.Series([x['q5_minus_pool_gross'] for x in diag])
out['diag_original_Q5_minus_pool_gross'] = dict(windows=diag, mean=float(dg.mean()), t=L.tstat(dg), hit=float((dg > 0).mean()))
print('diag', out['diag_original_Q5_minus_pool_gross']['mean'], out['diag_original_Q5_minus_pool_gross']['t'])
# 選格
sc = {c: (v['summary']['t'] if v['summary']['t'] is not None else -9, v['summary']['mean_excess_net']) for c, v in out['cells'].items()}
best = max(sc, key=lambda c: sc[c])
out['selection'] = dict(rule='逐窗淨超額 t 最高（同分取平均較高）', scores={c: dict(t=v[0], mean=v[1]) for c, v in sc.items()}, frozen=best,
                        train_fail=bool(out['cells'][best]['summary']['mean_excess_net'] <= 0))
(H / 'results_train.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
F = dict(frozen_cell=best, spec=L.CELLS[best], prereg_sha256=(H / 'PREREG.sha256').read_text().split()[0],
         train_summary={k: v for k, v in out['cells'][best]['summary'].items()}, train_fail=out['selection']['train_fail'],
         lib_sha256=hashlib.sha256((H / 's115lib.py').read_bytes()).hexdigest())
txt = json.dumps(F, ensure_ascii=False, indent=1)
(H / 'FROZEN.json').write_text(txt, encoding='utf-8')
(H / 'FROZEN.sha256').write_text(hashlib.sha256(txt.encode()).hexdigest() + '  FROZEN.json\n')
print('FROZEN', best, out['selection'])
