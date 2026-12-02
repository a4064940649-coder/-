#!/usr/bin/env python3
"""S109 事後描述（不參與判定、不計入試驗）：F3 與現行實際不同的進場（20 條路徑的全期連續、驗證重新起跑），找出差異來源。用法：python3 -I -B diag_f3.py → diag_f3.json"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import s109lib as L
P, U, RT = L.load()
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
TB = lastb('2022-01-01')
ratio = None; out = {}
for s in L.SHIFTS:
    SC, SF = L.signal(P, U, RT, s), L.signal(P, U, RT, s, 'F3')
    for cap in L.CAPS:
        key = f'{int(cap/1e4)}萬|+{s}'
        for lab, (A, B) in dict(cont=(SC, SF), fresh=(L.fresh_from(SC), L.fresh_from(SF))).items():
            if lab == 'fresh':
                if ratio is None:
                    ratio = float(L.sim(P, L.signal(P, U, RT, 0), U)[0].loc[TB] / 1e6)
                c = cap / ratio
            else:
                c = cap
            la, lb = L.sim(P, A, U, cap=c)[1], L.sim(P, B, U, cap=c, cell='F3')[1]
            ka = {(int(j), int(k)): r for j, k, r in zip(la['j'], la['sig_t'], la['ret'])}
            kb = {(int(j), int(k)): r for j, k, r in zip(lb['j'], lb['sig_t'], lb['ret'])}
            f = lambda d, S: [dict(code=str(P.COLS[j]), sig=str(P.IDX[k].date()), ret=round(float(d[(j, k)]), 4), fresh=bool(S['FR'].get(k, {}).get(j, True))) for (j, k) in sorted(set(d) - set(ka if d is kb else kb))]
            out.setdefault(lab, {})[key] = dict(only_F3=f(kb, B), only_current=f(ka, A))
(HERE / 'diag_f3.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
for lab in out:
    for k, v in out[lab].items():
        print(lab, k, v)
