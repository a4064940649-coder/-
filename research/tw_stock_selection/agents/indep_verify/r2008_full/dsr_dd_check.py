#!/usr/bin/env python3
"""全期版補核：DSR、回撤起訖、top_weaknesses（獨立複核研究員）。只讀我自己的引擎淨值與 recheck 輸出；比對另列。
DSR 公式照 MULTIPLE_TESTING_SPEC 2.1（自寫）：SR0＝√V·[(1−γ)Φ⁻¹(1−1/N)＋γΦ⁻¹(1−1/(Ne))]；DSR＝Φ((SR̂−SR0)√(T−1)/√(1−γ3SR̂＋(γ4−1)/4·SR̂²))，每期單位，γ4 非超額峰度。
FULL_RESULTS 沒有記 V，所以 V 並列四種（年化 0.25、0.04 × 年化日數 245、252），看哪一種重現；重現不了就照實寫。
用法：python3 -I -B dsr_dd_check.py <navs_U1.csv.gz> <mine_full.json> <out.json>"""
import sys, json, math, os, importlib.util
from pathlib import Path
import numpy as np, pandas as pd
from statistics import NormalDist

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('rc', os.path.join(HERE, 'recheck.py')); RC = importlib.util.module_from_spec(spec); spec.loader.exec_module(RC)
ROOT = Path(HERE).parents[2]
ND = NormalDist(); EG = 0.5772156649015329


def dsr(r, N, V):
    r = np.asarray(r, float); T = len(r)
    sr = r.mean() / r.std(ddof=1)
    z = (r - r.mean()) / r.std(ddof=0)
    g3 = float((z ** 3).mean()); g4 = float((z ** 4).mean())
    sr0 = math.sqrt(V) * ((1 - EG) * ND.inv_cdf(1 - 1 / N) + EG * ND.inv_cdf(1 - 1 / (N * math.e)))
    return ND.cdf((sr - sr0) * math.sqrt(T - 1) / math.sqrt(1 - g3 * sr + (g4 - 1) / 4 * sr * sr)), dict(sr=sr, sr0=sr0, g3=g3, g4=g4, T=T)


def dd_dates(nav):
    peak = nav.cummax(); dd = nav / peak - 1
    tr = dd.idxmin(); pk = nav.loc[:tr].idxmax()
    after = nav.loc[tr:]; rec = after[after >= nav.loc[pk]]
    return dict(mdd=float(dd.min()), peak=str(pk.date()), trough=str(tr.date()), recovered=(str(rec.index[0].date()) if len(rec) else None))


navs = pd.read_csv(sys.argv[1]); navs['date'] = pd.to_datetime(navs['date'])
M = json.load(open(sys.argv[2]))
main = {g: d[(d.cap == 200) & (d['shift'] == 0)].set_index('date')['nav'].sort_index() for g, d in navs.groupby('cell')}
ledger = pd.read_csv(ROOT / 'governance' / 'trial_registry.csv', dtype=str)
out = {'ledger_tail_seq': ledger.iloc[-1, 0], 'N_full_tail': ledger.iloc[-1]['累計N'], 'drawdown': {}, 'DSR': {}}
for g, nav in main.items():
    out['drawdown'][g] = dd_dates(nav)
top = M['frozen']
for g in (top, 'G01'):
    r = np.log(main[g] / main[g].shift(1)).dropna().to_numpy()
    res = {'sharpe_ann245': float(r.mean() / r.std(ddof=1) * math.sqrt(245)), 'n': int(len(r))}
    for vann in (0.25, 0.04):
        for ann in (245, 252):
            for lab, N in (('N_full', 6583), ('N_upper', 12911)):
                v, info = dsr(r, N, vann / ann)
                res[f'V{vann}_ann{ann}_{lab}'] = v
    out['DSR'][g] = res
DR = json.load(open(ROOT / 'agents' / 'r2008_redo' / 'DEV_RESULTS.json'))
cd = RC.DEF[top]; t = DR['table'][cd]
out['top_weaknesses'] = {'cell': cd, 'r2008_dev': {k: t[k] for k in ('Q1', 'Q2', 'Q3', 'Q4', 'Q5', 'ok', 's')},
                         'drawdown': out['drawdown'][top],
                         'vs_current': {'cagr': M['report'][top]['main']['cagr245'] - M['report']['G01']['main']['cagr245'],
                                        's': M['cells'][top]['s'] - M['cells']['G01']['s'],
                                        'mdd': M['report'][top]['main']['mdd'] - M['report']['G01']['main']['mdd']}}
json.dump(out, open(sys.argv[3], 'w'), ensure_ascii=False, indent=1)
print(json.dumps(out['DSR'], indent=0)[:1500]); print(out['top_weaknesses'])
