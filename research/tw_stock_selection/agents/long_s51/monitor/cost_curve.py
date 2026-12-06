"""MON-15 成本敏感度曲線（描述）：在本程序記憶體中加成本設定（不改任何檔），C1 S70_D8 與現行 20 條的訓練段兩個判定量。"""
import sys, json, gc
from pathlib import Path
import numpy as np, pandas as pd
MON = Path(__file__).resolve().parent; AG = MON.parent.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T  # noqa: E402
T.panel()
CAPS = (6e5, 8e5, 1e6, 1.5e6, 2e6); KEYS = [(c, s) for s in range(4) for c in CAPS]
def tr(nav):
    w = nav[(nav.index >= '2008-01-01') & (nav.index <= '2018-12-31')]
    return (w.iloc[-1] / w.iloc[0]) ** (245 / (len(w) - 1)) - 1
VARS = {'m1.10': dict(cmult=1.10, xslip=0.003, oddx=0.0), 'm1.25': dict(cmult=1.25, xslip=0.003, oddx=0.0),
        'm1.50': dict(cmult=1.5, xslip=0.003, oddx=0.0), 'stress05': T.COSTS['stress05'], 'oddlot': T.COSTS['oddlot']}
out = {}
for nm, cst in VARS.items():
    T.COSTS['mon_' + nm] = cst; T.COST_KEYS['mon_' + nm] = 'mon_' + nm
    a = {}
    for c, kw in (('cur', {}), ('C1', dict(sat_w=0.7, div=8))):
        a[c] = [tr(T.run(cost='mon_' + nm, shift=s, capital=cap, **kw).nav) for cap, s in KEYS]; gc.collect()
    d = (np.array(a['C1']) - np.array(a['cur'])) * 100
    out[nm] = dict(cost=cst, median_minus_median=float(np.median(a['C1']) - np.median(a['cur'])) * 100, T0_median=float(np.median(d)), T0_n025=int((d >= 0.25).sum()))
    print(nm, out[nm], flush=True)
(MON / 'cost_curve.json').write_text(json.dumps(out, indent=1))
