#!/usr/bin/env python3
"""O-CAP-2 事後補充（看過 results.json 之後才加，不進判定）：HIGH 係數乘上 m<1 的三格，對應
  m＝0.68：開盤量模型改用 pick＝1（K4：SURGE 買進日實測開盤量÷pick=0 模型＝中位數 4.07 倍、÷pick=1 模型＝1.89 倍；1÷√2.15）
  m＝0.45：K3 的 f 由 0.05 改 0.25（κ 0.30）
  m＝0.22：f＝1（κ 0.151；淨失衡＝整個開盤量）
主級距 × 4 條路徑。輸出 results_posthoc.json。用法：python3 -I -B posthoc.py"""
import json
from pathlib import Path
HERE = Path(__file__).resolve().parent
exec((HERE / 'run.py').read_text(encoding='utf-8').split('RES = dict(SPEC_sha256')[0])          # 沿用 run.py 的載入與函式（到驗收之前）
OUT = {}
for tn, cap in {'100萬': 1e6, '300萬': 3e6, '500萬': 5e6, '1000萬': 1e7}.items():
    z = {s: sim(s, cap, 'ZERO')[0] for s in range(4)}
    zs = {s: summ(z[s], *sim(s, cap, 'ZERO')[2:5]) for s in range(4)}
    OUT[tn] = {}
    for m in (0.68, 0.45, 0.22):
        c = {}
        for s in range(4):
            nav, lg, st, log, nm = sim(s, cap, 'HIGH', mult=m)
            d = summ(nav, st, log, nm, zero_nav=z[s]); d['retention'] = (d['c19'] - E50_19) / (zs[s]['c19'] - E50_19); d['dt19_vs_zero'] = d['t19'] - zs[s]['t19']; c[s] = d
        a = c[0]['retention'] >= 0.80; b = c[0]['dt19_vs_zero'] >= -0.30; cc = all(c[s]['c19'] > E50_19 for s in c)
        OUT[tn][f'HIGHx{m}'] = dict(paths=c, passed=bool(a and b and cc), c19=c[0]['c19'], t19=c[0]['t19'], cfull=c[0]['cfull'], tfull=c[0]['tfull'], retention=c[0]['retention'], dt=c[0]['dt19_vs_zero'],
                                    c19_median4=float(np.median([c[s]['c19'] for s in c])), t19_median4=float(np.median([c[s]['t19'] for s in c])), buy_imp=c[0]['buy_imp'])
        print(tn, m, {k: (round(v, 4) if isinstance(v, float) else v) for k, v in OUT[tn][f'HIGHx{m}'].items() if k != 'paths'}, flush=True)
(HERE / 'results_posthoc.json').write_text(json.dumps(OUT, ensure_ascii=False, indent=1, default=float), encoding='utf-8')
