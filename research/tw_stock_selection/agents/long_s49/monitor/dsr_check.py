#!/usr/bin/env python3
"""MON-36：DSR 自寫公式重算（Bailey & López de Prado 2014；年化 Sharpe 變異數 0.25、245 日），主路徑各格訓練／驗證段，N＝4,480（研究員）與 4,503（總監排序）。
python3 -I -B dsr_check.py → dsr_check.json（log 追加 dsr_check.log）。淨值讀 nav_main.csv.gz（不 import longlib）。"""
import json, math, time
from statistics import NormalDist
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; S49 = HERE.parent
R = json.loads((S49 / 'results.json').read_text())
nm = pd.read_csv(S49 / 'nav_main.csv.gz', index_col=0, parse_dates=True)
nd = NormalDist(); EG = 0.5772156649015329
def seg(nav, a, b):
    idx = nav.index; pa, pb = pd.Period(a, 'M'), pd.Period(b, 'M')
    w = idx[(idx >= pa.to_timestamp()) & (idx <= pb.to_timestamp(how='end'))]
    pre = idx[idx < w[0]]; d0 = pre[-1] if len(pre) else w[0]
    return nav.loc[d0:w[-1]]
def dsr(r, N, V=0.25, A=245):
    r = r.dropna(); n = len(r)
    sr = r.mean() / r.std(ddof=1)
    sk = r.skew(); ku = r.kurt() + 3
    e = math.sqrt(V / A) * ((1 - EG) * nd.inv_cdf(1 - 1 / N) + EG * nd.inv_cdf(1 - 1 / (N * math.e)))
    return nd.cdf((sr - e) * math.sqrt(n - 1) / math.sqrt(1 - sk * sr + (ku - 1) / 4 * sr * sr)), sr * math.sqrt(A)
o = {}
TV = {'訓練_2008-01～2018-12': ('2008-01', '2018-12'), '驗證_2019-01～2026-10': ('2019-01', '2026-10')}
for k in ('MA20', 'MA40', 'MA60', 'MA120', 'MA240', 'NONE'):
    nav = nm[f'{k}_v3_main']; o[k] = {}
    for g, (a, b) in TV.items():
        r = seg(nav, a, b).pct_change().iloc[1:]
        d1, sh = dsr(r, 4480); d2, _ = dsr(r, 4503)
        o[k][g] = dict(sharpe=sh, dsr_4480=d1, dsr_4503=d2, results_dsr=R['cells'][k]['main']['train_valid'][g]['dsr'],
                       diff_vs_results=abs(d1 - R['cells'][k]['main']['train_valid'][g]['dsr']), change_4480_to_4503=d2 - d1)
o['max_diff_vs_results'] = max(v[g]['diff_vs_results'] for k, v in o.items() if isinstance(v, dict) for g in v)
o['finished'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
(HERE / 'dsr_check.json').write_text(json.dumps(o, ensure_ascii=False, indent=1))
with open(HERE / 'dsr_check.log', 'a', encoding='utf-8') as f:
    f.write(json.dumps(o, ensure_ascii=False) + '\n')
for k in ('MA20', 'MA40', 'MA60', 'MA120', 'MA240', 'NONE'):
    v = o[k]['驗證_2019-01～2026-10']; t = o[k]['訓練_2008-01～2018-12']
    print(k, 'valid', round(v['dsr_4480'], 4), round(v['dsr_4503'], 4), 'train', f"{t['dsr_4480']:.2e}", f"{t['dsr_4503']:.2e}")
print('max diff vs results', o['max_diff_vs_results'])
