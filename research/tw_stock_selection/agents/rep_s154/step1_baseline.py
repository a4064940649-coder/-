#!/usr/bin/env python3
"""REP-S154 第一步：自寫引擎把起點設在 2008-01-02（面板 2007-01-02 起、營收只用策略用檔、第一個營收月 2008-01），對 S75 v3 既有淨值（只讀輸出檔）。
python3 -I -B step1_baseline.py → out_baseline.json"""
import sys, json, time, resource
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
import replib as L
HERE = Path(__file__).resolve().parent
V3 = L.RS / 'agents/s75_continuous_2008_2026/v3_2026-11-25_limit7'
t0 = time.time()
raw = L.assemble('2007-01-02'); print(raw['info'], flush=True)
P = L.derive(raw, '2008-01-02'); del raw
out = dict(panel=dict(T=P.T, N=P.N, fix=P.fix_info, e50_missing=P.e50_missing))
ref = pd.read_csv(V3 / 'nav_2008_2026_v3.csv.gz', index_col=0, parse_dates=True)
rtr = pd.read_csv(V3 / 'trades_v3.csv.gz', dtype={'code': str})
bench = pd.Series(P.E50, index=P.IDX).iloc[P.t0:]; bench = bench / bench.iloc[0] * 1e6
out['0050'] = dict(cagr=L.cagr(bench), dd=L.drawdown(bench), final=float(bench.iloc[-1]), max_abs_diff_vs_s75=float((bench.round(2) - ref['0050']).abs().max()))
for ver, rule in (('V_BRIDGE', 'B2'), ('V_MASK', 'MASK')):
    Z, M = L.surge(P, rule, '2008-01', with_early=False)
    SG = L.signals(P, Z)
    nav, tr, st = L.simulate(P, SG)
    r = ref[ver]; same_idx = nav.index.equals(r.index)
    d = (nav.round(2) - r).abs() if same_idx else None
    x = rtr[rtr['version'] == ver]
    mine = set(zip(tr['code'], tr['ent_t'], tr['exit_t'], tr['shares'])); theirs = set(zip(x['code'], x['ent_t'], x['exit_t'], x['shares']))
    out[ver] = dict(cagr=L.cagr(nav), dd=L.drawdown(nav), final=float(nav.iloc[-1]), n_trades=int(len(tr)), n_closed=int((tr['why'] != 'open_end').sum()),
                    s75_cagr=L.cagr(r), s75_dd=L.drawdown(r), s75_final=float(r.iloc[-1]), s75_n_trades=int(len(x)),
                    same_index=bool(same_idx), nav_max_abs_diff=float(d.max()) if same_idx else None, nav_max_rel_diff=float((nav / r - 1).abs().max()) if same_idx else None,
                    first_diff_gt_1=str(d[d > 1].index[0].date()) if same_idx and (d > 1).any() else None,
                    trades_only_mine=len(mine - theirs), trades_only_s75=len(theirs - mine), n_signal_months=len(SG), counts=st['cnt'])
    print(ver, {k: v for k, v in out[ver].items()}, flush=True)
out['runtime_s'] = round(time.time() - t0, 1); out['maxrss_mb'] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
(HERE / 'out_baseline.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(out['0050'], out['runtime_s'], out['maxrss_mb'])
