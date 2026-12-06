#!/usr/bin/env python3
"""MON-09：用監控員自己算的弱訊號日（mon09_check.json 的邏輯，0050 來自 long_base_v3＋e50_spliced，不用研究員的 weak()／make_hooks），
經已稽核的 longtool 引擎重跑 MA120_CASH、MA120_E50、MA60_CASH（100 萬、位移 0、v3 嚴成本 B2）與 MA120_CASH 200萬|+3，
比對研究員存的 nav_main／nav_paths 是否逐分相同。不 import run_long_s54.py。面板只載入一次。
用法：python3 -I -B mon09_engine.py → monitor/mon09_engine.json
"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
D = HERE.parent; AG = D.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T  # noqa: E402  已由 MON-07/07b 稽核的共用引擎

bd = pd.read_csv(AG / 'long_base_v3' / 'base_daily_v3.csv.gz', parse_dates=['date'], usecols=['date', 'e50C']).set_index('date')['e50C']
sp = pd.read_csv(AG / 's75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv', parse_dates=['date']).set_index('date')['adj']
E = pd.concat([sp.loc['2007-01-01':'2007-12-31'], bd])

P, U = T.panel()
assert pd.DatetimeIndex(P.IDX).equals(pd.DatetimeIndex(E.index)), '自建 0050 日期與面板不同'
Ev = E.to_numpy()


def weak(ind, k):
    if ind == 'R60':
        return bool(Ev[k] / Ev[k - 60] - 1 <= 0)
    n = int(ind[2:])
    return bool(not (Ev[k] > Ev[k - n + 1:k + 1].mean()))


def hooks(ind, act):
    wk = {}                                                    # 執行日 → 弱

    def sel(c):
        w = weak(ind, c.k); wk[c.k + 1] = w
        return [] if w else None

    def acc(c):
        return ({'idle': 'cash'} if wk[c.t] else {'idle': 'e50'}) if c.t in wk else None
    return dict(selector=sel, account=acc if act == 'CASH' else None)


NM = pd.read_csv(D / 'nav_main.csv.gz', parse_dates=['date'], usecols=['date', 'MA120_CASH|v3_strict_B2', 'MA120_E50|v3_strict_B2', 'MA60_CASH|v3_strict_B2', 'R60_CASH|v3_strict_B2']).set_index('date')
NP = pd.read_csv(D / 'nav_paths_v3.csv.gz', parse_dates=['date'], usecols=['date', 'MA120_CASH|200萬|+3']).set_index('date')
out = {}
for cfg in ('MA120_CASH', 'MA120_E50', 'MA60_CASH', 'R60_CASH'):
    ind, act = cfg.split('_')
    r = T.run(**hooks(ind, act))
    d = (r.nav.round(2) - NM[f'{cfg}|v3_strict_B2']).abs().max()
    out[cfg] = dict(max_abs_diff=float(d), final=float(r.nav.iloc[-1]), n_trades=int(len(r.trades)), hook_warnings=dict(r.hook_warning_counts))
    del r
r = T.run(shift=3, capital=2e6, **hooks('MA120', 'CASH'))
out['MA120_CASH|200萬|+3'] = dict(max_abs_diff=float((r.nav.round(2) - NP['MA120_CASH|200萬|+3']).abs().max()))
out['rss_mb'] = T.rss_mb()
(HERE / 'mon09_engine.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps(out, ensure_ascii=False))
