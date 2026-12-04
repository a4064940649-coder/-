#!/usr/bin/env python3
"""S127 步驟 3：訓練期 6 格（公告日 2011-01-01～2019-12-31）。輸出 results_train.json；依 PREREG 的規則凍結一格 → FROZEN.json＋sha256。"""
import json, hashlib, sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s127lib as L
assert L.sha(L.HERE / 'PREREG.json') == open(L.HERE / 'PREREG.sha256').read().split()[0]
ev = pd.read_csv(L.HERE / 'events.csv.gz', parse_dates=['ann_date', 'board_date'], dtype={'code': str, 'ann_time': str})
P = L.Px(); cand = L.candidates(P, ev)
res = dict(period=L.TRAIN, note='訓練期；其中 2016～2019 已被 idea02 初篩看過（舊主旨規則、持有 10／20／40 日）。0050 欄只有 2015 年起的進場。成本：滑價每邊 0.3%。', cells={})
for k in L.CELLS:
    T = L.run_cell(P, cand, k, L.TRAIN)
    s = L.summ(T); s['def'] = L.CELLS[k]
    ok = T[T['status'] == 'ok']
    for nm, a, b in (('sub_2011_2015_unseen', 2011, 2015), ('sub_2016_2019_seen_by_prescreen', 2016, 2019)):
        g = ok[(ok['yr'] >= a) & (ok['yr'] <= b)]
        s[nm] = dict(n=int(len(g)), net_pct=round(g['net'].mean() * 100, 3), ex_pool_pct=round(g['ex_pool'].mean() * 100, 3), t_ex_pool=L.cluster_t(g['ex_pool'], g['ym']))
    res['cells'][k] = s
elig = {k: v for k, v in res['cells'].items() if v.get('n', 0) >= 60 and v.get('t_ex_pool') is not None}
best = max(elig, key=lambda k: elig[k]['t_ex_pool'])
res['frozen_cell'] = best
json.dump(res, open(L.HERE / 'results_train.json', 'w'), ensure_ascii=False, indent=1)
fz = dict(id='S127', frozen_cell=best, definition=L.CELLS[best], reason='訓練期 n ≥ 60 的格子中「對同日同股池等權超額」月叢集 t 最高',
          train_stats={k: res['cells'][best][k] for k in ('n', 'net_mean_pct', 't_net', 'ex_pool_mean_pct', 't_ex_pool', 'ex50_mean_pct', 't_ex50')},
          prereg_sha256=open(L.HERE / 'PREREG.sha256').read().split()[0], code_sha256={k: L.sha(L.HERE / k) for k in ('s127lib.py', 'train.py')},
          results_train_sha256=L.sha(L.HERE / 'results_train.json'), valid_period=L.VALID, note='驗證只跑這一格、只跑一次。')
s = json.dumps(fz, ensure_ascii=False, indent=1)
open(L.HERE / 'FROZEN.json', 'w').write(s)
open(L.HERE / 'FROZEN.sha256', 'w').write(hashlib.sha256(s.encode()).hexdigest() + '  FROZEN.json\n')
for k, v in res['cells'].items():
    print(k, v['n'], v['status'], 'net', v['net_mean_pct'], 't', v['t_net'], 'med', v['net_median_pct'], '| ex50', v['ex50_mean_pct'], v['t_ex50'], '| pool', v['pool_mean_pct'], 'expool', v['ex_pool_mean_pct'], v['t_ex_pool'],
          'same', v['ex_pool_samecost_mean_pct'], '| drop5', v['net_drop_top5_pct'], '|', v['sub_2011_2015_unseen'], v['sub_2016_2019_seen_by_prescreen'])
print('FROZEN', best)
