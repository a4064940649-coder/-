#!/usr/bin/env python3
"""MON-35：indep_diag 找到的 3 個續抱決策翻轉格（持有中）——用 fractions 精確有理數算 M 日均線，判定 G>MA 的數學真值，並列 rmean 與自算值。輸出 tie_check.json。"""
import sys, json
from fractions import Fraction
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; AG = HERE.parent.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T
from longtool import K
P, U = T.panel(); G = P.G
out = []
for d, code, M in (('2008-12-16', '4119', 20), ('2021-08-12', '3312', 40), ('2016-10-13', '1558', 40)):
    t = int(np.searchsorted(P.IDX.values, np.datetime64(d))); j = P.ci[code]
    w = G[t - M + 1:t + 1, j]
    ex = sum(Fraction(float(x)) for x in w) / M
    g = Fraction(float(G[t, j]))
    rm = float(K.stlib.rmean(G[t - M - 200:t + 1, [j]], M)[-1, 0])
    rmfull = float(K.stlib.rmean(G[:, [j]], M)[t, 0])
    out.append(dict(date=d, code=code, M=M, G=float(G[t, j]), exact_G_gt_MA=bool(g > ex), exact_G_eq_MA=bool(g == ex), exact_gap=float(g - ex),
                    rmean_full=rmfull, G_gt_rmean=bool(G[t, j] > rmfull), window=[float(x) for x in w]))
(HERE / 'tie_check.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
for o in out: print({k: v for k, v in o.items() if k != 'window'})
