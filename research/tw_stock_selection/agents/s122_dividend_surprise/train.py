#!/usr/bin/env python3
"""S122 訓練期（2013-01～2019-12）：6 格 → 依事前規則凍結一格。python3 -I -B train.py"""
import json, sys, resource
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import numpy as np, pandas as pd
import s122lib as L

assert L.sha(HERE / 'PREREG.json') == (HERE / 'PREREG.sha256').read_text().split()[0]
assert not (HERE / 'FROZEN.json').exists(), '已凍結，不得重選'
M = L.load_market(); idx = M['idx']
Y, _ = L.load_yield(idx, M['codes'])
EV = L.build_events(M, Y); del Y
e50 = L.load_e50(idx)
S = L.Sim(M, e50)
res = {'prereg_sha256': L.sha(HERE / 'PREREG.json'), 'period': L.TRAIN, 'cells': {}}
best = None
for c in L.CELLS:
    T, st = L.run_cell(S, EV, c, L.TRAIN)
    o = L.summarize(T); o['status_counts'] = st; o['def'] = L.CELLS[c]
    r, hold, info = L.portfolio(S, T, L.TRAIN, idle='cash')
    r2, _, _ = L.portfolio(S, T, L.TRAIN, idle='e50')
    o['portfolio_cash'] = L.perf(r); o['portfolio_idle_e50'] = L.perf(r2); o['portfolio_info'] = info
    res['cells'][c] = o
    key = (o.get('t_month_excess') or -99, -L.CELLS[c]['H'])
    if best is None or key > best[0]:
        best = (key, c)
a = int(np.searchsorted(idx.values, np.datetime64(pd.Timestamp(L.TRAIN[0])))); b = int(np.searchsorted(idx.values, np.datetime64(pd.Timestamp(L.TRAIN[1])), side='right'))
res['e50_perf'] = L.perf(e50.iloc[a - 1:b].pct_change().dropna())
# 描述用（不可選）
desc = {}
for H in (20, 40, 60):
    for lab, f in (('S_le_-20', EV['S'] <= -0.2), ('abs_S_lt_20', EV['S'].abs() < 0.2)):
        ev = EV[f & (EV['T'] >= L.TRAIN[0]) & (EV['T'] <= L.TRAIN[1])]
        rows = []
        for r in ev.itertuples():
            k = S.trade(r.code, int(r.t), H)
            if k['status'] == 'ok':
                k.update(entry=idx[k['e']]); rows.append(k)
        T = pd.DataFrame(rows); T['excess'] = T['net'] - T['e50']; T['month'] = T['entry'].dt.strftime('%Y-%m')
        desc[f'{lab}_H{H}'] = dict(n=int(len(T)), mean_net=float(T['net'].mean()), mean_excess=float(T['excess'].mean()), t_month_excess=L.cluster_t(T['excess'], T['month']))
res['descriptive_not_selectable'] = desc
res['selected'] = best[1]
res['peak_rss_mb'] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
(HERE / 'results_train.json').write_text(json.dumps(L.rnd(res), ensure_ascii=False, indent=1), encoding='utf-8')
c = best[1]; o = res['cells'][c]
FZ = {'id': 'S122', 'frozen': c, 'def': L.CELLS[c], 'text': f"S ≥ +{int(L.CELLS[c]['S']*100)}%、持有 {L.CELLS[c]['H']} 日",
      'rule': '訓練期逐筆淨超額的按月叢集 t 最高', 'train_t_month_excess': o.get('t_month_excess'), 'train_mean_excess': o.get('mean_excess'),
      'train_threshold_note': '訓練期淨超額 ≤ 0 或 t < 1 時仍凍結並驗證一次，但在報告標明訓練期就不成立',
      'prereg_sha256': L.sha(HERE / 'PREREG.json'), 'results_train_sha256': L.sha(HERE / 'results_train.json'),
      'code_sha256': {f: L.sha(HERE / f) for f in ('s122lib.py', 'train.py')}, 'validation_runs_allowed': 1}
p = HERE / 'FROZEN.json'
p.write_text(json.dumps(L.rnd(FZ), ensure_ascii=False, indent=1), encoding='utf-8')
(HERE / 'FROZEN.sha256').write_text(L.sha(p) + '  FROZEN.json\n')
print('cell   n   net   med   t_net  excess  t_exc  drop5  gross  slip02 | pf_cash cagr/sharpe | pf_e50 cagr/sharpe')
for c, o in res['cells'].items():
    print(c, o['n'], *(f"{o[k]*100:+.2f}" if 'mean' in k or 'median' in k else f"{o[k]:.2f}" for k in ('mean_net', 'median_net', 't_month_net', 'mean_excess', 't_month_excess', 'drop_top5_mean_net', 'mean_gross', 'mean_net_slip02')),
          '|', round(o['portfolio_cash']['cagr'], 3), round(o['portfolio_cash']['sharpe'], 2), '|', round(o['portfolio_idle_e50']['cagr'], 3), round(o['portfolio_idle_e50']['sharpe'], 2), o['status_counts'])
print('0050', res['e50_perf']); print(json.dumps(L.rnd(desc, 4), ensure_ascii=False)); print('selected', best[1], 'rss', res['peak_rss_mb'])
for c, o in res['cells'].items():
    print(c, {y: (v['n'], round(v['mean_excess'] * 100, 2)) for y, v in o['by_year'].items()})
