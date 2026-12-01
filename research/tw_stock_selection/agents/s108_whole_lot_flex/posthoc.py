#!/usr/bin/env python3
"""S108 事後補充（描述）：Z0（可買零股）100 萬、2019 起與 2015-07 起，位移 0～3 合併，把每筆交易依「一張的價錢 ÷ 進場時一份目標（淨值×7%）」分組，
看高價股（一張超過一份）與低價股的平均報酬——用來解釋整張規則把權重往高價股或低價股推時，報酬為什麼變。用法：python3 -I -B posthoc.py → results_posthoc.json"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import s108lib as L
from s108lib import stlib
P, U, RT = L.load()
D19 = P.IDX[P.IDX < pd.Timestamp('2019-01-01')][-1]
T19 = int(np.searchsorted(P.IDX.values, np.datetime64(D19)))
out = {}
BK = [(0, 0.5, '一張 < 半份（整張也能買到接近等權）'), (0.5, 1.0, '半份～1 份（W1 買 1 張、權重偏低；W2 買 1～2 張）'), (1.0, 1.5, '1～1.5 份（W1 買不起放棄；W2 買 1 張、權重偏高）'), (1.5, 1e9, '一張 > 1.5 份（W1 放棄；W2 買 1 張、權重大幅偏高）')]
for win, st_t in (('2019', T19), ('full', None)):
    rows = []
    for s in L.SHIFTS:
        S = L.signal(P, U, RT, s)
        nav, lg, st = L.sim(P, S, U, 1e6, 'Z0', st_t)
        nv = nav.to_numpy(); t0 = int(np.searchsorted(P.IDX.values, np.datetime64(nav.index[0])))
        for _, r in lg.iterrows():
            o = P.O[int(r['ent_t']), int(r['j'])]
            u = 0.07 * nv[int(r['ent_t']) - 1 - t0]
            rows.append(dict(q=1000 * o / u, ret=float(r['ret'])))
        del S
    df = pd.DataFrame(rows)
    out[win] = {lab: dict(n=int(((df.q >= a) & (df.q < b)).sum()), ret_mean=float(df.ret[(df.q >= a) & (df.q < b)].mean()),
                          ret_median=float(df.ret[(df.q >= a) & (df.q < b)].median())) for a, b, lab in BK}
    out[win]['全部'] = dict(n=len(df), ret_mean=float(df.ret.mean()), ret_median=float(df.ret.median()))
(HERE / 'results_posthoc.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps(out, ensure_ascii=False, indent=1))
