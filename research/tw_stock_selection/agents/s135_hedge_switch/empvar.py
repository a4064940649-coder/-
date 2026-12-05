#!/usr/bin/env python3
"""S135：估「研究中心實際試驗 Sharpe 分布」的變異數（只作 DSR 參考版用，不影響判定）。python3 -I -B empvar.py → empvar.json
做法（寫 PREREG 之前執行，與本題任何績效無關）：掃 agents/*/results*.json 裡所有鍵名為 sharpe／sr／sharpe_ann 的有限數值（−5～10），
排除 s133（正在跑）與 s135（本題）。主值＝各研究資料夾內（≥5 個值）的 Sharpe 樣本變異數，以自由度合併（pooled within-study）；
另報全部數值合在一起的變異數。注意：混了訓練期／驗證期、不同年化係數，只是粗估。"""
import json, glob, math, collections
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
AG = HERE.parent
per = collections.defaultdict(list)


def walk(o, f):
    if isinstance(o, dict):
        for k, v in o.items():
            if isinstance(k, str) and k.lower() in ('sharpe', 'sr', 'sharpe_ann') and isinstance(v, (int, float)) and math.isfinite(v):
                per[f].append(float(v))
            else:
                walk(v, f)
    elif isinstance(o, list):
        for v in o:
            walk(v, f)


files = sorted(glob.glob(str(AG / '*/results*.json')))
for f in files:
    a = Path(f).parent.name
    if a in ('s133_chip_overlay', 's135_hedge_switch'):
        continue
    try:
        walk(json.load(open(f)), a)
    except Exception:
        pass
num = den = 0.0; allv = []; by = {}
for a, v in sorted(per.items()):
    v = [x for x in v if -5 < x < 10]
    allv += v
    if len(v) >= 5:
        var = float(np.var(v, ddof=1)); num += var * (len(v) - 1); den += len(v) - 1
        by[a] = dict(n=len(v), var=var)
out = dict(pooled_within_var=num / den, pooled_df=int(den), n_studies=len(by), all_values_var=float(np.var(allv, ddof=1)),
           all_values_n=len(allv), all_values_mean=float(np.mean(allv)), by_study=by, n_files=len(files))
json.dump(out, open(HERE / 'empvar.json', 'w'), ensure_ascii=False, indent=1)
print(json.dumps({k: v for k, v in out.items() if k != 'by_study'}, indent=1))
