#!/usr/bin/env python3
"""REP-S156 步驟 4：市場結構 (c) 的「≥ +30% 比例」比值對浮點邊界的敏感度。
剛好 +30% 的股票月（浮點誤差決定算不算）有 5 筆；分別用「四捨五入到 1e-9 後 ≥ 0.30」（算術上正確的 ≥）、「> 0.30」重算比值與 Welch t。→ s4_edge.json"""
import json, sys, math
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
src = (HERE / 'r1_main.py').read_text().split('def tstat(x):')[0]; exec(compile(src, 'r1_head', 'exec'))
ms = [m for m in MONTHS if m >= pd.Period('2006-01')]; rows = []
for a, m in enumerate(ms[:-1]):
    k, k2 = sigday(m), sigday(ms[a + 1])
    if k < 61 or k2 >= T: continue
    zrow = Z_B2.loc[m].to_numpy(float).copy(); h = hidden(m, k)
    if h: zrow[h] = np.nan
    ok = U[k] & np.isfinite(zrow)
    if ok.sum() < 50: continue
    r = np.round(np.prod(1 + R[k + 1:k2 + 1], axis=0) - 1, 9)[ok]; rG = (G[k2] / G[k] - 1)[ok]
    rows.append(dict(sig=IDX[k], ge=float((r >= 0.30).mean()), gt=float((r > 0.30).mean()), float_G=float((rG >= 0.30).mean()), ge25=float((r >= 0.25).mean()), ge35=float((r >= 0.35).mean()), ge20=float((r >= 0.20).mean()), ge40=float((r >= 0.40).mean())))
d = pd.DataFrame(rows); pre = d[d.sig < '2019-01-01']; late = d[d.sig >= '2019-01-01']; prep = pre[pre.sig >= '2008-01-01']
w = lambda a, b: float((a.mean() - b.mean()) / math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)))
o = {c: dict(pre=float(pre[c].mean()), late=float(late[c].mean()), ratio=float(late[c].mean() / pre[c].mean()), welch_t=w(late[c], pre[c]), ratio_PREp=float(late[c].mean() / prep[c].mean())) for c in d.columns if c != 'sig'}
json.dump(o, open(HERE / 's4_edge.json', 'w'), indent=1); print(json.dumps(o, indent=1))
