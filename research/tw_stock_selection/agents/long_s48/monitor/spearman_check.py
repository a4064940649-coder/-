#!/usr/bin/env python3
"""MON-35：原 S48 名次（原 results.json cells.*.path.median）對長期驗證段日曆天／訓練段 20 條中位數的 Spearman 自算（pandas rank，平均名次）。輸出 spearman_check.json。"""
import json
from pathlib import Path
import pandas as pd
M = Path(__file__).resolve().parent; D = M.parent
R = json.loads((D / 'results.json').read_text()); O = json.loads((D.parent / 's48_exit_rule_family' / 'results.json').read_text())
ks = list(R['cells'])
om = pd.Series({k: O['cells'][k]['path']['median'] for k in ks})
lv = pd.Series({k: R['cells'][k]['path_median_cal']['valid'] for k in ks}); lt = pd.Series({k: R['cells'][k]['path_median']['train'] for k in ks})
o = dict(valid_cal=float(om.rank().corr(lv.rank())), train=float(om.rank().corr(lt.rank())), results=R['orig_s48'].get('spearman_orig_vs_long_valid_cal'), results_train=R['orig_s48'].get('spearman_orig_vs_long_train'),
         orig_current=O['cells']['N20_M60']['path']['median'])
(M / 'spearman_check.json').write_text(json.dumps(o, indent=1)); print(o)
