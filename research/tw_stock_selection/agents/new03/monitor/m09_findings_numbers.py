#!/usr/bin/env python3
"""MON-38 m09：列出 FINDINGS 引用數字在 results.json 的對應值（D1）＋ nav_main 的 0050／SURGE 欄對原始檔（C1 代替檢查）。python3 -I -B"""
import json
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent; NEW = H.parent; AG = NEW.parent
r = json.loads((NEW / 'results.json').read_text())
p = lambda x: round(x * 100, 2)
print('6 格表：格 訓練年化 訓練Sh 驗證年化 驗證MDD 驗證Sh 驗證DSR 全期年化 全期MDD ×2驗證 前10占比 訓練筆數 周轉 成本/淨值')
for k, c in r['cells'].items():
    print(k, p(c['train']['CAGR']), round(c['train']['sharpe'], 3), p(c['valid']['CAGR']), p(c['valid']['maxDD']), round(c['valid']['sharpe'], 3), round(c['valid']['dsr'], 4),
          p(c['full']['CAGR']), p(c['full']['maxDD']), p(r['cells_x2'][k]['valid']['CAGR']), p(c['trades']['valid']['top10_share']), c['trades']['train']['n'],
          round(c['turnover_per_year'], 2), p(c['cost_pct_nav_per_year']))
c = r['cells']['NDX_K5']; x2 = r['cells_x2']['NDX_K5']; z = r['chosen_zero_cost']; e = r['e0050']
for lab, d in (('選中', c), ('×2', x2), ('零成本', z), ('0050', e)):
    print(lab, [p(d[w]['CAGR']) for w in ('train', 'valid', 'full')], [p(d[w]['maxDD']) for w in ('train', 'valid', 'full')], [round(d[w]['sharpe'], 3) for w in ('train', 'valid', 'full')],
          '全期波動', p(d['full']['vol']), 'dd', d['train']['dd_peak'], d['train']['dd_trough'], d['valid']['dd_peak'], d['valid']['dd_trough'], 'DSR', [round(d[w]['dsr'], 4) for w in ('train', 'valid', 'full')])
print('trades full', {k: (round(v, 4) if isinstance(v, float) else v) for k, v in c['trades']['full'].items() if k not in ('why',)})
print('七段', {k: (p(v['seg_ret']), p(v['mdd'])) for k, v in c['bears'].items()}); print('七段×2', {k: (p(v['seg_ret']), p(v['mdd'])) for k, v in x2['bears'].items()}); print('七段0050', {k: (p(v['seg_ret']), p(v['mdd'])) for k, v in e['bears'].items()})
print('逐年', {y: (p(v), p(e['yearly'][y]), round(c['yearly_vs_0050_pp'][y], 2)) for y, v in c['yearly'].items()})
print('逐年贏 0050 年數（2008～2025）', sum(1 for y, v in c['yearly_vs_0050_pp'].items() if int(y) <= 2025 and v > 0), '／含 2026', sum(1 for v in c['yearly_vs_0050_pp'].values() if v > 0))
for k in ('D1_all', 'D2_beta0'):
    d = r[k]; d2 = r[k + '_x2']
    print(k, [p(d[w]['CAGR']) for w in ('train', 'valid', 'full')], 'Sh', round(d['train']['sharpe'], 3), 'MDDv', p(d['valid']['maxDD']), '×2', [p(d2[w]['CAGR']) for w in ('train', 'valid', 'full')], '周轉', round(d['turnover_per_year'], 2))
print('容量', {k: (p(v['valid']['CAGR']), p(v['full']['CAGR']), v['engine']['blk_cap'], round(v['engine']['avg_stockfrac'], 3)) for k, v in r['capacity'].items()})
print('×2 訓練 6 格', [p(v['train']['CAGR']) for v in r['cells_x2'].values()])
print('SURGE 相關全期 6 格', [round(r['surge_corr'][k]['full'], 3) for k in r['cells']], 'D1', round(r['surge_corr']['D1_all']['full'], 3), 'D2', round(r['surge_corr']['D2_beta0']['full'], 3))
print('0050 相關全期 6 格', [round(r['e50_corr'][k]['full'], 3) for k in r['cells']])
print('combo', {w: (p(r['surge_combo'][w]['CAGR']), p(r['surge_combo'][w]['maxDD']), round(r['surge_combo'][w]['sharpe'], 2)) for w in ('train', 'valid', 'full')})
print('surge', {w: (p(r['surge_alone'][w]['CAGR']), p(r['surge_alone'][w]['maxDD']), round(r['surge_alone'][w]['sharpe'], 2)) for w in ('train', 'valid', 'full')})
print('desc_info', r['desc_info'])
# C1 代替：nav_main 0050 欄對 e50_spliced、SURGE 欄對 base_daily_v3
nv = pd.read_csv(NEW / 'nav_main.csv.gz', index_col=0, parse_dates=True)
s = pd.read_csv(AG / 's75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv', parse_dates=['date']).set_index('date')['adj']
s = s.reindex(nv.index.union(s.index)).ffill().reindex(nv.index); s = s / s.iloc[0] * 1e7
b = pd.read_csv(AG / 'long_base_v3/base_daily_v3.csv.gz', parse_dates=['date']).set_index('date')['navC'].reindex(nv.index)
print('C1 代替：0050 欄最大差（元）', float((nv['0050'] - s).abs().max()), '；SURGE 欄最大相對差', float((nv['SURGE_v3'] / b - 1).abs().max()))
