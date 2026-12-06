#!/usr/bin/env python3
"""LONG-S119 對帳：用長期資料管線（ls119lib，本機期交所行情）重算原研究期間（2016-10-05～2026-10-05），
與原 S119 的 results_train.json／results.json 逐項比對。只碰原研究已公布的期間，不看 2008～2016 的任何報酬。
python3 -I -B verify_orig.py → verify_orig.json"""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import numpy as np, pandas as pd
import ls119lib as X
L = X.L
ORIG = X.AG / 's119_tx_trend_filter'

tx, tw, mk = X.build()
rt = json.loads((ORIG / 'results_train.json').read_text())
rv = json.loads((ORIG / 'results.json').read_text())
S0, E0 = '2016-10-05', '2026-10-05'
out = {'checks': {}}
ok = True


def m(sim, per):
    return L.series_metrics(sim.loc[per[0]:per[1]]['net'], yearly=False)


def find(d, keys):
    for k in keys:
        d = d[k]
    return d


bh = X.simulate_long(mk, np.ones(len(mk.dates)), 'close', start=S0, end=E0)
for e, mode in (('close', 'close'), ('open', 'open_tx')):
    for g in L.GRIDS:
        p = X.pos_array(tw, mk, g)
        sim = X.simulate_long(mk, p, mode, start=S0, end=E0)
        for per_name, per, src in (('train', L.TRAIN, rt), ('valid', L.VALID, rv)):
            mm = m(sim, per)
            if per_name == 'train':
                ref = src['grids'][g][e] if 'grids' in src else None
            else:
                ref = src['frozen_result'][e] if g == 'G1_MA20_LF' else (src.get('other_grids_reference_only', {}).get(g, {}).get(e))
            if ref is None:
                continue
            row = {}
            for k in ('CAGR', 'sharpe', 'maxDD', 'vol'):
                if k in ref and ref[k] is not None:
                    row[k] = (round(mm[k], 4), ref[k], abs(round(mm[k], 4) - ref[k]) <= 1.5e-4)
                    ok &= row[k][2]
            out['checks'][f'{per_name}|{g}|{e}'] = row
for per_name, per, src, key in (('train', L.TRAIN, rt, 'bh_tx'), ('valid', L.VALID, rv, 'bh_tx')):
    mm = m(bh, per)
    ref = src.get(key) or src.get('bh_valid') or {}
    row = {k: (round(mm[k], 4), ref.get(k), (ref.get(k) is not None and abs(round(mm[k], 4) - ref[k]) <= 1.5e-4)) for k in ('CAGR', 'sharpe', 'maxDD', 'vol')}
    out['checks'][f'{per_name}|BH'] = row
out['all_match'] = bool(ok and all(v[2] for kk, r in out['checks'].items() if kk.endswith('BH') for v in r.values() if v[1] is not None))
out['n_items'] = sum(len(r) for r in out['checks'].values())
(HERE / 'verify_orig.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
print(json.dumps(out, ensure_ascii=False)[:4000])
