#!/usr/bin/env python3
"""LONG-S8 補算（run 之後發現的計算錯）：S60 的判定第 1、2 項與效率。
run_long_s8.py 用 T.report(bench='base')，而工具的 'base' 會對齊 sat_w（README 第九節規則 6），所以 S60 的 vs_bench 是「衛星 60% 原版自己」，差恆為 0。
PREREG 第六節的對照是現行 W10_70。本檔只讀 results.json 裡已存的 reports（S60 與 W10_70 同口徑），直接相減重算；不重跑、不改 results.json。
其餘 4 格（size 掛勾，bench＝同參數無掛勾＝W10_70）不受影響；第 3 項（20 條路徑）原本就是對 W10_70 逐條配對，也不受影響。
用法：python3 -I -B fix_s60.py → results_fix_s60.json"""
import json
from pathlib import Path
HERE = Path(__file__).resolve().parent
r = json.loads((HERE / 'results.json').read_text())
TR, VA = '訓練_2008-01～2018-12', '驗證_2019-01～2026-10'
out = dict(note=__doc__.strip().splitlines()[1], results_sha_ref=r['code_sha256'])
for v in ('v3_strict', 'v3_x2', 'v2_strict'):
    a, b = r['reports'][f'S60|{v}'], r['reports'][f'W10_70|{v}']
    d = {}
    for nm, ka, kb in (('train', a['train_valid'][TR], b['train_valid'][TR]), ('valid', a['train_valid'][VA], b['train_valid'][VA]),
                       ('full', a['seg']['全期'], b['seg']['全期'])):
        d[nm] = dict(CAGR_pp=(ka['CAGR'] - kb['CAGR']) * 100, maxDD_pp=(ka['maxDD'] - kb['maxDD']) * 100,
                     calmar=ka['calmar'] - kb['calmar'], sharpe=ka['sharpe'] - kb['sharpe'])
        dd = d[nm]['maxDD_pp']; d[nm]['cost_per_pp_dd'] = (-d[nm]['CAGR_pp'] / dd) if dd > 1e-9 else None
    d['bears_pp'] = {k: (a['bears'][k]['mdd'] - b['bears'][k]['mdd']) * 100 for k in a['bears']}
    j = dict(train_maxDD_pp=d['train']['maxDD_pp'], valid_maxDD_pp=d['valid']['maxDD_pp'], train_CAGR_pp=d['train']['CAGR_pp'], valid_CAGR_pp=d['valid']['CAGR_pp'])
    j['item1'] = bool(j['train_maxDD_pp'] >= 1.0 and j['valid_maxDD_pp'] >= 1.0)
    j['item2'] = bool(j['train_CAGR_pp'] >= -3.0 and j['valid_CAGR_pp'] >= -3.0)
    if v == 'v3_strict':
        js = r['judge']['S60']
        j.update({k: js[k] for k in ('paths_full_maxdd_n_shallower', 'paths_full_maxdd_diff_median_pp', 'paths_full_cagr_n_higher', 'paths_full_cagr_diff_median_pp', 'item3')})
        j['pass_all'] = bool(j['item1'] and j['item2'] and j['item3'])
    out[v] = dict(diff_vs_W10_70=d, judge=j)
(HERE / 'results_fix_s60.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps(out, ensure_ascii=False, indent=1))
