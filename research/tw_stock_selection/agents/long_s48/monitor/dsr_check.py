#!/usr/bin/env python3
"""MON-35：DSR 對試驗數 N 的敏感度（主路徑，訓練／驗證）。自寫 DSR 公式（Bailey & López de Prado；年化 Sharpe 變異數 0.25 換算日頻，同 longlib 定義），
先用 N＝4,486 對 results.json 的 dsr 驗證公式一致，再算 N＝4,482（LONG-S10 重複 4 格只計一次）、4,498（排在 SWING-01 之後）、4,494。輸出 dsr_check.json。"""
import sys, json, math
from pathlib import Path
import numpy as np, pandas as pd
from statistics import NormalDist
HERE = Path(__file__).resolve().parent; S48 = HERE.parent; AG = S48.parent
sys.path.insert(0, str(AG / 'long_base_v3'))
import longlib as LB
R = json.loads((S48 / 'results.json').read_text())
fam = pd.read_csv(S48 / 'navs_family.csv.gz', index_col=0, parse_dates=True)
N01 = NormalDist()
def my_dsr(nav, a, b, n):
    d0, w0, w1 = LB._bounds(nav.index, a, b); r = nav.loc[d0:w1].pct_change().iloc[1:]
    T = len(r); sr = r.mean() / r.std(ddof=1); sk = float(r.skew()); ku = float(r.kurt() + 3)
    v = 0.25 / 245; g = 0.5772156649
    sr0 = math.sqrt(v) * ((1 - g) * N01.inv_cdf(1 - 1 / n) + g * N01.inv_cdf(1 - 1 / (n * math.e)))
    z = (sr - sr0) * math.sqrt(T - 1) / math.sqrt(1 - sk * sr + (ku - 1) / 4 * sr ** 2)
    return float(N01.cdf(z))
out = {}
TV = {'訓練_2008-01～2018-12': ('2008-01', '2018-12'), '驗證_2019-01～2026-10': ('2019-01', '2026-10')}
for k in ('N20_M60', 'Nnone_M20', 'N20_M120', 'N15_M60', 'N20_Mnone'):
    nav = fam[f'{k}|100萬|+0']; o = {}
    for tv, (a, b) in TV.items():
        ref = R['cells'][k]['main']['train_valid'][tv]['dsr'] if 'main' in R['cells'][k] and 'train_valid' in R['cells'][k]['main'] else None
        o[tv] = dict(results_N4486=ref, lb_N4486=LB.window(nav, a, b, 4486)['dsr'], **{f'mine_N{n}': my_dsr(nav, a, b, n) for n in (4486, 4482, 4498, 4494)})
    out[k] = o
(HERE / 'dsr_check.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
for k, o in out.items():
    print(k, {tv[:2]: {kk: (round(v, 5) if isinstance(v, float) else v) for kk, v in x.items()} for tv, x in o.items()})
