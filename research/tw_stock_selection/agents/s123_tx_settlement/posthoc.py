#!/usr/bin/env python3
"""S123 事後分析（驗證之後才寫，不改判定）：
1. 初篩口徑重現：G2 改用到期契約（prices.csv 近月）前一日收盤→結算日收盤，看和次近月口徑差多少。
2. G2 拿掉跨春節那一筆（2023-01-17→01-30，同時是唯一與 S117 (2,3)/(3,4) 窗口重疊的一筆）。
3. 檢定力：假設真實效應＝訓練期每筆 +0.22%。
"""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pandas as pd
import s123lib as L

near, allc = L.load_tx()
px = allc.set_index(['contract', 'date']).sort_index()
cal = pd.DatetimeIndex(near['date'])
rows = []
for s in L.settlements(near, allc):
    i, c = s['i'], s['contract']
    if i < 1:
        continue
    pe, pxx = float(px.loc[(c, cal[i - 1]), 'close']), float(px.loc[(c, cal[i]), 'close'])
    cost = (L.side_pts(pe, 2.0) + L.side_pts(pxx, 2.0)) / pe
    rows.append({'S': cal[i], 'entry': cal[i - 1], 'exit': cal[i], 'gross': pxx / pe - 1, 'net': pxx / pe - 1 - cost})
E_ = pd.DataFrame(rows)
t, _ = L.build_trades(near, allc, 'G2')
out = {'note': '事後分析，驗證之後才寫，不改判定。', 'G2_expiring_contract_basis(初篩口徑)': {}, 'G2_next_contract(正式口徑)': {}}
for name, (lo, hi) in {'train': L.TRAIN, 'valid': L.VALID}.items():
    a = L.in_period(E_, lo, hi); b = L.in_period(t, lo, hi)
    out['G2_expiring_contract_basis(初篩口徑)'][name] = {'n': len(a), 'net_mean_pct': a['net'].mean() * 100, 't': L.tstat(a['net'])}
    out['G2_next_contract(正式口徑)'][name] = {'n': len(b), 'net_mean_pct': b['net'].mean() * 100, 't': L.tstat(b['net'])}
    d = a.set_index('S')['gross'] - b.set_index('S')['gross']
    out.setdefault('expiring_minus_next_gross', {})[name] = {'mean_pct': d.mean() * 100, 'std_pct': d.std() * 100, 'max_abs_pct': d.abs().max() * 100}
v = L.in_period(t, *L.VALID)
x = v[v['S'] != pd.Timestamp('2023-01-30')]['net']
out['G2_valid_ex_2023-01(跨春節)'] = {'n': len(x), 'net_mean_pct': x.mean() * 100, 't': L.tstat(x)}
out['power_if_true_effect_equals_train_mean'] = L.power(float(v['net'].std(ddof=1) * 100), len(v), 0.2217)
(HERE / 'results_posthoc.json').write_text(json.dumps(L.rnd(out), ensure_ascii=False, indent=1), encoding='utf-8')
print(json.dumps(L.rnd(out), ensure_ascii=False, indent=1))
