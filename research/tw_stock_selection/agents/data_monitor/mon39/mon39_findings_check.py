#!/usr/bin/env python3
"""MON-39 D1：把 NEW-04 FINDINGS 的關鍵數字從 results.json 印出，人工逐項比對。python3 -I -B mon39_findings_check.py → findings_numbers.txt"""
import json
from pathlib import Path
R = json.load(open('/home/user/-/research/tw_stock_selection/agents/new04/results.json'))
OUT = Path(__file__).resolve().parent
L = []
p = lambda *a: L.append(' '.join(str(x) for x in a))
e = R['e50']
for s in ('train', 'valid', 'full'):
    p('0050', s, f"{e[s]['CAGR']:.4f} MDD {e[s]['maxDD']:.4f} Sh {e[s]['sharpe']:.3f}")
p('0050 bears', {k: (round(v['seg_ret'], 3), round(v['mdd'], 3)) for k, v in e['bears'].items()})
for k, c in R['cells'].items():
    s = c['strict']; x = c['x2']
    p(k, 'train', f"{s['train']['CAGR']:.4f} Sh {s['train']['sharpe']:.3f} MDD {s['train']['maxDD']:.4f} n {s['trades']['train'].get('n')}",
      '| valid', f"{s['valid']['CAGR']:.4f} Sh {s['valid']['sharpe']:.3f} MDD {s['valid']['maxDD']:.4f} DSR {s['valid']['dsr']:.4f} n {s['trades']['valid'].get('n')}",
      '| x2 valid', f"{x['valid']['CAGR']:.4f}", '| full', f"{s['full']['CAGR']:.4f}")
    t = s['trades']['full']
    p('   trades full', f"n {t['n']} win {t['win_rate']:.3f} mean {t['mean_ret']:.4f} med {t['median_ret']:.4f} hold {t['avg_hold_days']:.1f}",
      f"turn {s['turnover_per_year']:.3f} cost/nav {s['cost_pct_nav_per_year']:.4f} stockfrac {s['engine']['avg_stockfrac']:.4f} gross_share {s['stock_cost_share_of_gross_trade_pnl']}",
      'noslot', s['engine']['noslot'], 'limup', s['engine']['blk_limup'], 'cap', s['engine']['blk_cap'], 'defer_noopen', s['engine']['sell_defer_noopen'])
    p('   events', c['events'])
sel = R['selected']; p('selected', sel, 'verdict', R['verdict'])
cs = R['cells'][sel]['strict']
p('sel bears', {k: (round(v['seg_ret'], 3), round(v['mdd'], 3)) for k, v in cs['bears'].items()})
p('sel yearly vs 0050 pp', {k: round(v, 1) for k, v in cs['yearly_vs_0050_pp'].items()})
p('sel valid trades', {k: cs['trades']['valid'][k] for k in ('n', 'mean_ret', 'median_ret', 'win_rate', 'total_pnl')})
for k, v in R['selected_extra'].items():
    p('extra', k, f"train {v['train']['CAGR']:.4f} valid {v['valid']['CAGR']:.4f} full {v['full']['CAGR']:.4f} mdd_full {v['full']['maxDD']:.4f} sf {v['engine']['avg_stockfrac']:.4f} cap {v['engine']['blk_cap']}")
p('D4', json.dumps(R['D4'], ensure_ascii=False))
p('pool', json.dumps(R['pool_excess'], ensure_ascii=False))
for s in ('full',):
    p('subsets', s, json.dumps({k: {kk: v.get(kk) for kk in ('n', 'mean_ret', 'win_rate')} for k, v in R['subsets'][s].items()}, ensure_ascii=False))
for s in ('train', 'valid', 'full'):
    c = R['corr'][s]
    p('corr', s, sel, round(c[sel]['vs_0050'], 3), round(c[sel]['vs_surge'], 3), '0050vsSURGE', round(c['0050_vs_surge'], 3), 'excess', round(c['sel_excess_vs_surge_excess'], 3),
      'range vs surge', round(min(c[k]['vs_surge'] for k in R['cells']), 3), round(max(c[k]['vs_surge'] for k in R['cells']), 3))
p('halt_trades', R['halt_trades'])
(OUT / 'findings_numbers.txt').write_text('\n'.join(L) + '\n')
print('\n'.join(L))
