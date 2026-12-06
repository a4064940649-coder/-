#!/usr/bin/env python3
"""MON-35 B4：b_spot 抽到的 8201（2017-04-12 進、2017-05-12 出，原始開盤 20.7→12.4）檢查是否為除權息／減資等事件、引擎報酬是否用還原序列（沒有假報酬）。
並列 2017-04-12～05-12 每日原始收盤、P.R、P.G。輸出 b4_event.json。"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; AG = HERE.parent.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T
P, U = T.panel()
j = P.ci['8201']; a = int(np.searchsorted(P.IDX.values, np.datetime64('2017-04-12'))); b = int(np.searchsorted(P.IDX.values, np.datetime64('2017-05-12')))
rows = [dict(date=str(P.IDX[t].date()), O=float(P.O[t, j]), C=float(P.C[t, j]), R=float(P.R[t, j]), G=float(P.G[t, j]), REF=float(P.REF[t, j])) for t in range(a, b + 1)]
raw_ret = float(P.O[b, j] / P.O[a, j] - 1); g_ret = float(np.prod(1 + P.R[a + 1:b + 1, j]) * P.C[a, j] / P.O[a, j] * P.O[b, j] / P.C[b, j] / (1 + 0) - 1)
big = [r for r in rows if abs(r['R']) > 0.095 or (r['REF'] and abs(r['C'] / r['REF'] - 1) > 0.11)]
out = dict(rows=rows, raw_open_to_open=raw_ret, big_days=big, G_close_ratio=float(P.G[b, j] / P.G[a, j] - 1), raw_close_ratio=float(P.C[b, j] / P.C[a, j] - 1))
(HERE / 'b4_event.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps({k: v for k, v in out.items() if k != 'rows'}, ensure_ascii=False))
for r in rows: print(r)
