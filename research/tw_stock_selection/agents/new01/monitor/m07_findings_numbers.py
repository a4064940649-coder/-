#!/usr/bin/env python3
"""MON-37：FINDINGS 數字對 results.json／trades_main（D1）。python3 -I -B m07_findings_numbers.py"""
import json, pandas as pd
N = '/home/user/-/research/tw_stock_selection/agents/new01/'
R = json.load(open(N + 'results.json')); c = R['cells']['P101_TP120']['strict']
for w in ('train', 'valid', 'full'):
    t = c['trades'][w]; print(w, {k: (round(v, 4) if isinstance(v, float) else v) for k, v in t.items()})
for k in ('turnover_per_year', 'cost_pct_nav_per_year', 'cost_share_of_gross_trade_pnl', 'interest_total', 'avg_invested', 'engine'):
    print(k, c[k])
print('settle', R['cells']['P101_TP120']['settle_strict'])
print('bears', {k: (round(v['seg_ret'] * 100, 2), round(v['mdd'] * 100, 2)) for k, v in c['bears'].items()})
print('bench bears', {k: (round(v['seg_ret'] * 100, 2), round(v['mdd'] * 100, 2)) for k, v in R['bench']['mix30_70']['bears'].items()})
print('yearly', {k: round(v * 100, 2) for k, v in c['yearly'].items()})
print('yearly vs bench', {k: round(v, 2) for k, v in c['yearly_vs_bench_pp'].items()})
print('vol full', c['full']['vol'], 'dd', c['train']['dd_peak'], c['train']['dd_trough'], c['valid']['dd_peak'], c['valid']['dd_trough'])
print('cap30m invested', R['capacity_30m']['avg_invested'], R['capacity_30m']['engine']['n_buy_partial'])
for n in R['cells']: print(n, 'corr surge', {k: round(v, 3) for k, v in R['cells'][n]['corr']['surge'].items()}, 'vol', round(R['cells'][n]['strict']['full']['vol'] * 100, 2))
print('desc corr', {k: R['descriptive'][k]['corr_surge'] for k in R['descriptive']})
t = pd.read_csv(N + 'trades_main.csv.gz')
print('全部', len(t), '勝率', round((t.ret > 0).mean() * 100, 1), '平均持有', round(t.hold_days.mean(), 0), '平均報酬', round(t.ret.mean() * 100, 2))
for w, g in t.groupby('why'): print(' ', w, len(g), '平均', round(g.ret.mean() * 100, 1), '中位', round(g.ret.median() * 100, 2), '合計萬', round(g.pnl.sum() / 1e4, 0))
i = t[t.ent_date == '2007-12-31']; print('初始20 停損', i[i.why == 'stop'][['code', 'exit_date', 'ret']].to_string(index=False))
tr = t[t.ent_date <= '2019-04-30'].pnl.sort_values(ascending=False); print('訓練含12-31 前10占', round(tr.iloc[:10].sum() / tr.sum() * 100, 1), '筆數', len(tr))
b = t.sort_values('pnl', ascending=False).iloc[0]; print('最大一筆', b.to_dict())
