#!/usr/bin/env python3
"""MON-11：用 N=4,270（trial_ledger LONG-S57 列）重算 DSR，自己寫公式（Bailey & López de Prado 2014，SR 變異數 0.25/年、245 日）。"""
import json, math
from pathlib import Path
from statistics import NormalDist
D = Path(__file__).resolve().parent.parent
R = json.loads((D / 'results.json').read_text()); nd = NormalDist()
def dsr(sr_ann, n, N, sk, ku, v=0.25, A=245):
    sr = sr_ann / math.sqrt(A); vv = v / A; g = 0.5772156649
    em = math.sqrt(vv) * ((1 - g) * nd.inv_cdf(1 - 1 / N) + g * nd.inv_cdf(1 - 1 / (N * math.e)))
    return nd.cdf((sr - em) * math.sqrt(n - 1) / math.sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4 * sr * sr)))
out = {}
for c in ('CUR', 'D_MA2', 'W_MA2'):
    rep = R['cells']['v3_strict'][c]['main']['report']
    for k in ('訓練_2008-01～2018-12', '驗證_2019-01～2026-10'):
        w = rep['train_valid'][k]
        out[f'{c}|{k}'] = dict(reported_4276=round(w['dsr'], 4), mine_4276=round(dsr(w['sharpe'], w['n_days'], 4276, w['skew'], w['kurt']), 4),
                               mine_4270=round(dsr(w['sharpe'], w['n_days'], 4270, w['skew'], w['kurt']), 4))
(Path(__file__).resolve().parent / 'mon_dsr.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps(out, ensure_ascii=False, indent=1))
