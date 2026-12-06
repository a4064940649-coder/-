#!/usr/bin/env python3
"""LONG-S137 引擎驗收（寫 PREREG 前做；不碰長期策略結果）。python3 -I -B check_engine.py → check_engine.json
1. 本題 simulate（全程開盤模式、init='s137'）在 S137 原基底（s135 base_daily）＋原 etf_tr 上跑 S137 訓練期 6 格＋2 對照，
   和 s137lib.simulate 逐日報酬比對（應相同）。只用 S137 已公布的訓練期（凍結前就已存在的結果）。
2. w＝0（替代比例 0）在長期 v3 基底、收盤模式＋開盤模式下，逐日報酬應等於原版 navC 報酬、成本 0。
"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent / 's137_cross_asset_sleeve')); sys.path.insert(0, str(HERE.parent / 'long_base_v3'))
import longs137lib as M  # noqa
import s137lib as S      # noqa  只讀 import
import longlib as LB     # noqa

out = {}
b0, R0 = S.load('2021-12-31')
mx = {}
for g, w in {**S.GRID, **S.CONTROLS}.items():
    a = S.simulate(b0, R0, w, *S.TRAIN)
    m = M.simulate(b0, R0, w, *S.TRAIN, cut='2000-01-01', init='s137')
    r = m['nav'].pct_change().iloc[1:]
    mx[g] = dict(max_abs_ret_diff=float((r - a['ret']).abs().max()), cost_diff=float(m['cost'] - a['cost']), n_reb=[m['n_reb'], a['n_reb']])
out['vs_s137lib_train'] = mx
b = LB.load_base('v3')
res = {}
for mode, cut in [('close_then_open', M.CUT), ('all_close', '2100-01-01')]:
    s = M.simulate(b, {}, {'CASH': 0.0}, '2008-01-02', '2026-10-22', cut=cut, init='close')
    r = s['nav'].pct_change().iloc[1:]; rb = b['navC'].pct_change().loc[r.index]
    res[mode] = dict(max_abs_ret_diff=float((r - rb).abs().max()), cost=s['cost'], n_reb=s['n_reb'])
out['w0_long_v3'] = res
json.dump(out, open(HERE / 'check_engine.json', 'w'), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
