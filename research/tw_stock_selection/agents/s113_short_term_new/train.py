#!/usr/bin/env python3
"""訓練期（進場日 2016～2021）6 格 → 依 PREREG 選格 → 寫 results_train.json、FROZEN.json、FROZEN.sha256。
只計算進場日 ≤ 2021-12-31 的交易（驗證期交易在此不算）。python3 -I -B train.py"""
import json, hashlib, datetime, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s113lib as L

H = Path(__file__).resolve().parent
pre = (H / 'PREREG.json').read_bytes()
assert hashlib.sha256(pre).hexdigest() == (H / 'PREREG.sha256').read_text().split()[0]
assert not (H / 'FROZEN.json').exists(), 'FROZEN 已存在'
P = L.load()
S = L.signal_table(P)
S = S[(S['sig_date'] + pd.Timedelta(days=0)) <= pd.Timestamp(L.TRAIN[1])]          # 訊號日 ≤ 2021-12-31（進場日再篩）
res = dict(prereg_sha256=hashlib.sha256(pre).hexdigest(), cells={})
for cell in L.CELLS:
    x, h = L.parse_cell(cell)
    s = S[S['ratio'] >= x]
    tr = L.per(L.trades(P, s, h), *L.TRAIN)
    tr2 = L.per(L.trades(P, s, h, cmult=2.0), *L.TRAIN)
    nav, info = L.portfolio(P, tr, *L.TRAIN)
    nav2, info2 = L.portfolio(P, tr2, *L.TRAIN, cmult=2.0)
    z = tr[tr['status'].isin(['ok', 'closed_lastclose'])]
    res['cells'][cell] = dict(strict=L.stats(tr), x2=L.stats(tr2), blocked=L.blocked(tr), zero_cost=L.stats(tr, 'gross'),
                              portfolio=L.port_summary(P, nav, info), portfolio_x2=L.port_summary(P, nav2, info2),
                              yearly={int(k): dict(n=int(len(g)), mean=float(g['net'].mean())) for k, g in z.groupby(z['ent_date'].dt.year)})
    c = res['cells'][cell]['strict']
    print(cell, c.get('n'), round(c.get('mean', np.nan), 5), round(c.get('t_month', np.nan), 2), round(res['cells'][cell]['portfolio']['cagr'], 4),
          round(res['cells'][cell]['portfolio']['e50_cagr'], 4), flush=True)
elig = {k: v for k, v in res['cells'].items() if v['strict'].get('n', 0) >= 60}
best = max(elig, key=lambda k: (elig[k]['strict']['t_month'], elig[k]['strict']['mean'])) if elig else None
res['selected'] = best
res['T0'] = dict(rule='凍結格訓練期每筆淨平均 > 0', value=elig[best]['strict']['mean'] if best else None,
                 pass_=bool(best and elig[best]['strict']['mean'] > 0))
json.dump(res, open(H / 'results_train.json', 'w'), ensure_ascii=False, indent=1, default=str)
FZ = dict(frozen_at=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'), cell=best, T0_pass=res['T0']['pass_'],
          prereg_sha256=res['prereg_sha256'], s113lib_sha256=hashlib.sha256((H / 's113lib.py').read_bytes()).hexdigest(),
          train_sha256=hashlib.sha256((H / 'train.py').read_bytes()).hexdigest(),
          results_train_sha256=hashlib.sha256((H / 'results_train.json').read_bytes()).hexdigest())
b = json.dumps(FZ, ensure_ascii=False, indent=1).encode()
(H / 'FROZEN.json').write_bytes(b)
(H / 'FROZEN.sha256').write_text(hashlib.sha256(b).hexdigest() + '  FROZEN.json\n')
print('selected', best, res['T0'])
