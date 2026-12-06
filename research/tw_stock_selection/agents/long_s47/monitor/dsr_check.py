#!/usr/bin/env python3
"""MON-32：DSR 重算（主路徑，訓練／驗證段，年化 Sharpe 變異數 0.25，245 日），自寫 Bailey & López de Prado 式（不用 longlib）。
N＝4,463（研究員／ledger）與 4,460（MON-32 意見：16 格扣現行與 5 個逐日等於 LONG-S38／S8／S51 已計格（S50_D10、S60_D10、S80_D10、S70_D8、S100_D12）＝+10，見 trial_overlap.json）各算一次，對照 results.json。
淨值取 navs_family.csv.gz（到分）。輸出 dsr_check.json"""
import json, math
from pathlib import Path
from statistics import NormalDist
import numpy as np, pandas as pd
M = Path(__file__).resolve().parent; D = M.parent
R = json.loads((D / 'results.json').read_text())
nf = pd.read_csv(D / 'navs_family.csv.gz', index_col=0, parse_dates=True)
nd = NormalDist(); g = 0.5772156649
def dsr(r, N, srv=0.25):
    n = len(r); sd = r.std(ddof=1); sr = r.mean() / sd                       # 日 Sharpe
    sk = float(r.skew()); ku = float(r.kurt()) + 3
    v = srv / 245
    em = math.sqrt(v) * ((1 - g) * nd.inv_cdf(1 - 1 / N) + g * nd.inv_cdf(1 - 1 / (N * math.e)))
    den = math.sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4 * sr * sr))
    return float(nd.cdf((sr - em) * math.sqrt(n - 1) / den)), float(sr * math.sqrt(245))
SEG = {'訓練_2008-01～2018-12': ('2008-01', '2018-12'), '驗證_2019-01～2026-10': ('2019-01', '2026-10')}
def sl(nav, a, b):
    idx = nav.index; w = idx[(idx >= pd.Period(a, 'M').to_timestamp()) & (idx <= pd.Period(b, 'M').to_timestamp(how='end'))]
    pre = idx[idx < w[0]]; d0 = pre[-1] if len(pre) else w[0]
    return nav.loc[d0:w[-1]].pct_change().iloc[1:]
out = {}
for k in ('S70_D10', 'S70_D8', 'S80_D10', 'S100_D12', 'S100_D8', 'S70_D10_CASH'):
    nav = nf[f'{k}|100萬|+0']; o = {}
    for s, (a, b) in SEG.items():
        r = sl(nav, a, b)
        d63, sh = dsr(r, 4463); d59, _ = dsr(r, 4460)
        rr = R['cells'][k]['main']['train_valid'][s]
        o[s] = dict(sharpe_mine=sh, sharpe_results=rr['sharpe'], dsr_N4463_mine=d63, dsr_results=rr['dsr'], diff=d63 - rr['dsr'], dsr_N4460=d59)
    out[k] = o
(M / 'dsr_check.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
for k, o in out.items():
    print(k, {s: {a: round(b, 5) for a, b in v.items()} for s, v in o.items()})
