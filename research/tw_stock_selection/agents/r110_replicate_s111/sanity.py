#!/usr/bin/env python3
"""R110 健全性檢查：E_k 主路徑（位移 0、100 萬、2015 起跑、正式引擎）在試算日隔天確實有買賣，且 k+1 有依正式名單調整。→ sanity.json"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import r110lib as L
P, U, RT = L.load()
from s19lib import s10lib, COSTS
S = s10lib.make_signal_s10(P, U, RT, shift=0)
koff = set(int(x['k']) for x in S['info'])
out = {}
for kb in (5, 10):
    TR = L.trial_rows(P, U, RT, kb, shift=0)
    dset = set(r['d'] for r in TR if r['keep20'] is not None)
    A = L.augment(P, S, TR, 'both')
    n, lg, _ = s10lib.simulate_s10(P, A, U, sat_w=0.7, sizing='W10', lock=False, cost=COSTS['strict'], capital=1e6)
    ent_trial = lg[lg['sig_t'].isin(dset)]; ent_off = lg[lg['sig_t'].isin(koff)]
    # 試算買進、但不在下一個正式名單 → 多半在 k+1 賣
    k_of_d = {r['d']: r['k'] for r in TR}
    tb = ent_trial.assign(k=ent_trial['sig_t'].map(k_of_d))
    sold_at_k1 = int((tb['exit_t'] == tb['k'] + 1).sum())
    held_days = (tb['exit_t'] - tb['ent_t'])
    out[f'k{kb}'] = dict(n_pos=int(len(lg)), n_entries_trial=int(len(ent_trial)), n_entries_official=int(len(ent_off)),
                         trial_entries_sold_at_k_plus1=sold_at_k1, trial_entries_median_hold_days=float(held_days.median()),
                         exit_on_d_plus1=int(lg['exit_t'].isin([d + 1 for d in dset]).sum()))
(HERE / 'sanity.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(out)
