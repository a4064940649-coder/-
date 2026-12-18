#!/usr/bin/env python3
"""S154 C2 驗收：包裝引擎（補丁全關）對 S75 v3 既有淨值逐日比較。→ results_accept.json"""
import json, time, resource
import numpy as np, pandas as pd
import sys; from pathlib import Path; sys.path.insert(0, str(Path(__file__).resolve().parent))
import s154lib as X
t0 = time.time()
P, U = X.load_v3(); SV = X.signals(P, U, 'B2', (0,))
ref = pd.read_csv(X.V3 / 'nav_2008_2026_v3.csv.gz', parse_dates=['date']).set_index('date')
nav, lg, st = X.run(P, U, SV, 0, 1e6, None, 'NONE', fix=False)
nav = nav.loc[ref.index[0]:]
d = (nav - ref['V_BRIDGE'].reindex(nav.index)).abs()
# 同一面板直接呼叫 S75 自己的引擎路徑（s47lib.sim→simulate_s10），確認今天的環境本身能重現既有淨值
F, RT = X.K.surge(P, 'B2'); n2, lg2, st2 = X.K.sim(P, X.K.signal(P, U, RT, 0), U, 1e6); n2 = n2.loc[ref.index[0]:]
d2 = (n2 - ref['V_BRIDGE'].reindex(n2.index)).abs()
D19 = P.IDX[P.IDX < pd.Timestamp('2019-01-01')][-1]
out = dict(wrapper_vs_v3=dict(max_abs_diff=float(d.max()), n_days_differ=int((d > 0.01).sum()), first_diff=str(d[d > 0.01].index[0].date()) if (d > 0.01).any() else None,
                              cagr_full=X.cagr(nav), cagr_2019=X.cagr(nav, D19), mdd=X.maxdd(nav), n_trades=int(len(lg))),
           s75_engine_today_vs_v3=dict(max_abs_diff=float(d2.max()), cagr_full=X.cagr(n2), mdd=X.maxdd(n2), n_trades=int(len(lg2))),
           ref=dict(cagr_full=X.cagr(ref['V_BRIDGE']), cagr_2019=X.cagr(ref['V_BRIDGE'], D19), mdd=X.maxdd(ref['V_BRIDGE'])),
           src_sha=X.SRC_SHA, runtime_s=round(time.time() - t0, 1), maxrss_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024))
json.dump(out, open(X.HERE / 'results_accept.json', 'w'), ensure_ascii=False, indent=1); print(json.dumps(out, ensure_ascii=False, indent=1))
