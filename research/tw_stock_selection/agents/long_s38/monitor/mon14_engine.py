#!/usr/bin/env python3
"""MON-14 引擎抽查：只 import LONG-TOOL（不 import run_long_s38.py）。自己寫混合指數與替換，新程序重跑：
  衛星80｜0050占100（主跑，原 run 中排在混合格之後 → 污染檢查）、衛星70｜0050占50（主跑）、衛星50｜0050占25（60萬|+3）、衛星60｜0050占75（x2 主跑），
  與 nav_main／nav_paths 比對；並檢查還原後 T.run(sat_w=0.7)＝基底。python3 -I -B mon14_engine.py"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
D = Path(__file__).resolve().parent.parent; AG = D.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T
P, U = T.panel()
stl = T._G['stlib']; tick0 = stl.etf_tick; tax0 = T._G['TAX_ETF']; fee = T.s10lib.FEE
e = np.array(P.E50, float); eo = np.array(P.E50O, float); raw = np.array(P.E50C_raw, float); idx = pd.DatetimeIndex(P.IDX); t0 = P.t0

def mix(w, cm=1.0):
    n = len(e); C = e.copy(); O = eo.copy()
    last_in_month = np.r_[idx.month[1:] != idx.month[:-1], True]
    eq, ca = w, 1 - w                      # 以 1 為單位的兩個部位
    lvl = e[t0]
    for t in range(t0 + 1, n):
        tot = eq + ca
        O[t] = lvl * (eq * eo[t] / e[t - 1] + ca) / tot
        eq = eq * e[t] / e[t - 1]; ca = ca * (1 + 0.01 * (idx[t] - idx[t - 1]).days / 365.0)
        lvl = lvl * (eq + ca) / tot
        if last_in_month[t]:
            W = eq + ca; tr = abs(eq - w * W)
            p = raw[t] if np.isfinite(raw[t]) and raw[t] > 0 else 100.0
            cost = cm * tr * (fee + 0.5 * tick0(p) / p + (tax0 if eq > w * W else 0.0))
            lvl *= (W - cost) / W; eq, ca = w * (W - cost), (1 - w) * (W - cost)
        C[t] = lvl
    return C, O

def run(w, cm=1.0, **kw):
    if w >= 1:
        return T.run(**kw).nav
    C, O = mix(w, cm)
    keep = {k: getattr(P, k) for k in ('E50', 'E50O', 'E50O_raw', 'E50C_raw')}
    try:
        P.E50, P.E50O = C, O; P.E50O_raw = np.full(P.T, 100.0); P.E50C_raw = np.full(P.T, 100.0)
        stl.etf_tick = lambda p: 2.0 * w * 0.0002 * p; T._G['TAX_ETF'] = w * 0.001
        return T.run(**kw).nav
    finally:
        for k, v in keep.items():
            setattr(P, k, v)
        stl.etf_tick = tick0; T._G['TAX_ETF'] = tax0

nm = pd.read_csv(D / 'nav_main.csv.gz', index_col=0, parse_dates=True)
out = {}
for name, w, kw, col in [('衛星80｜0050占100', 1.0, dict(sat_w=0.8), '衛星80｜0050占100|v3_strict'),
                         ('衛星70｜0050占50', 0.5, dict(sat_w=0.7), '衛星70｜0050占50|v3_strict'),
                         ('衛星60｜0050占75 x2', 0.75, dict(sat_w=0.6, cost='x2'), '衛星60｜0050占75|v3_x2')]:
    cm = 2.0 if kw.get('cost') == 'x2' else 1.0
    n = run(w, cm, **kw)
    out[name] = float(np.max(np.abs(n.to_numpy() - nm[col].to_numpy())))
p = pd.read_csv(D / 'nav_paths_v3.csv.gz', index_col=0, parse_dates=True, usecols=['date', '衛星50｜0050占25|60萬|+3'])
n = run(0.25, sat_w=0.5, shift=3, capital=6e5)
out['衛星50｜0050占25 60萬|+3'] = float(np.max(np.abs(n.to_numpy() - p.iloc[:, 0].to_numpy())))
C, _ = mix(0.5)
s = pd.Series(C, index=idx).loc[idx[t0]:]; s = s / s.iloc[0] * 1e6
out['混合指數50 自建 vs nav_main'] = float(np.max(np.abs(s.to_numpy() / nm['混合指數50'].to_numpy() - 1)))
b = pd.read_csv(AG / 'long_base_v3' / 'base_daily_v3.csv.gz', index_col=0, parse_dates=True)['navC']
out['還原後 T.run() − 基底 最大差（元）'] = float(np.max(np.abs(T.run().nav.to_numpy() - b.to_numpy())))
out['還原檢查'] = bool(stl.etf_tick is tick0 and T._G['TAX_ETF'] == 0.001 and stl.etf_tick(60.0) == 0.05)
(D / 'monitor' / 'mon14_engine.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
print(json.dumps(out, ensure_ascii=False, indent=1), T.rss_mb(), 'MB')
