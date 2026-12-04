#!/usr/bin/env python3
"""S125 訓練：只載入到 2021-12-31。6 格 × （主成本、滑價 0.1%、成本加倍）＋同股池等權＋0050。寫 results_train.json 與 FROZEN.json。"""
import json, resource, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s125lib as L

assert L.sha(L.HERE / 'PREREG.json') == (L.HERE / 'PREREG.sha256').read_text().split()[0]
D = L.load_prices(L.TRAIN_DATA_END)
T = L.load_tdcc(L.TRAIN_DATA_END, D['codes'])
assert D['dates'][-1] <= pd.Timestamp(L.TRAIN_DATA_END) and T['wdates'][-1] <= pd.Timestamp(L.TRAIN_DATA_END)
sched = L.schedule(D, T)
e50 = L.cut(L.e50_ret(D), L.TRAIN)
out = {'window': L.TRAIN, 'data_loaded_to': str(D['dates'][-1].date()), 'n_sched_weeks': len(sched), 'e50': L.stats(e50), 'cells': {}}
bench = {}
for g, c in L.CELLS.items():
    picks, pools, info = L.build_picks(D, T, sched, g)
    key = (c['L'], c['H'])
    if key not in bench:
        rb, _, sb = L.simulate(D, sched, pools, c['H'], cost_mult=0.0, n_slots=None)
        bench[key] = L.cut(rb, L.TRAIN)
    rb = bench[key]
    r, tr, st = L.simulate(D, sched, picks, c['H'])
    r = L.cut(r, L.TRAIN)
    r1 = L.cut(L.simulate(D, sched, picks, c['H'], slip=L.SLIP_ALT)[0], L.TRAIN)
    r2 = L.cut(L.simulate(D, sched, picks, c['H'], cost_mult=2.0)[0], L.TRAIN)
    r0 = L.cut(L.simulate(D, sched, picks, c['H'], cost_mult=0.0)[0], L.TRAIN)
    s, sb_, s0 = L.stats(r), L.stats(rb), L.stats(r0)
    npk = [len(p) for p in picks if p is not None]
    yr = {str(y): dict(strat=float((1 + x).prod() - 1), pool_ew=float((1 + rb[rb.index.year == y]).prod() - 1), e50=float((1 + e50[e50.index.year == y]).prod() - 1))
          for y, x in r.groupby(r.index.year)}
    out['cells'][g] = dict(cell=c, net=s, gross=s0, pool_ew=sb_, slip01=L.stats(r1), cost_x2=L.stats(r2),
                           excess_ann_vs_pool=s['ann'] - sb_['ann'], gross_excess_ann_vs_pool=s0['ann'] - sb_['ann'], excess_ann_vs_e50=s['ann'] - out['e50']['ann'],
                           vs_pool_month=L.month_t(r, rb), gross_vs_pool_month=L.month_t(r0, rb), vs_e50_month=L.month_t(r, e50),
                           n_trades=int(len(tr)), mean_picks=float(np.mean(npk)), min_picks=int(np.min(npk)), exec=st, by_year=yr,
                           trade_mean_net=float(tr['net'].mean()), trade_hit=float((tr['net'] > 0).mean()))
    print(g, c['text'], '| 年化 %.1f%% 毛 %.1f%% 同池 %.1f%% 0050 %.1f%% | 對同池月t %.2f（毛 %.2f）' % (
        s['ann'] * 100, s0['ann'] * 100, sb_['ann'] * 100, out['e50']['ann'] * 100, out['cells'][g]['vs_pool_month'].get('t', float('nan')),
        out['cells'][g]['gross_vs_pool_month'].get('t', float('nan'))), flush=True)
ts = {g: v['vs_pool_month'].get('t', -9) for g, v in out['cells'].items()}
best = max(ts, key=lambda g: (round(ts[g], 6), g == 'G2'))
stop = all(t < 1 for t in ts.values())
out['selection'] = dict(rule='訓練期對同股池等權月 t 最高', t_by_cell=ts, selected=best, train_stop_rule_triggered=bool(stop))
out['peak_rss_mb'] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
(L.HERE / 'results_train.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
F = dict(id='S125', frozen='2026-12-04', selected_cell=best, cell=L.CELLS[best], train_t_vs_pool=ts, train_stop_rule_triggered=bool(stop),
         J0_pass=not stop, prereg_sha256=L.sha(L.HERE / 'PREREG.json'), results_train_sha256=L.sha(L.HERE / 'results_train.json'),
         code_sha256={f: L.sha(L.HERE / f) for f in ('s125lib.py', 'train.py', 'validate.py')},
         note='驗證期 2022-01-03～2026-10-30 只對這一格判定、只跑一次；其餘格僅描述。' + ('訓練期 6 格對同股池等權月 t 全 < 1 → 依事前規則本題已判「不通過」，驗證僅留紀錄。' if stop else ''))
p = L.HERE / 'FROZEN.json'
p.write_text(json.dumps(F, ensure_ascii=False, indent=1), encoding='utf-8')
(L.HERE / 'FROZEN.sha256').write_text(f'{L.sha(p)}  FROZEN.json\n')
print('selected', best, 'stop', stop, 'rss', out['peak_rss_mb'])
