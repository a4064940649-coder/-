#!/usr/bin/env python3
"""S126 事後分析（驗證之後才寫；不改判定）。只讀 results.json 裡凍結格的逐筆交易，不重跑任何格子。python3 -I -B posthoc.py"""
import json, math
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
d = json.loads((HERE / 'results.json').read_text(encoding='utf-8'))
t = d['frozen']['trades']
v = np.array([x['net_pct'] for x in t]); yr = np.array([x['entry'][:4] for x in t])


def s(mask):
    w = v[mask]
    return {'n': int(len(w)), 'net_mean_pct': round(float(w.mean()), 3), 't_plain': round(float(w.mean() / (w.std(ddof=1) / math.sqrt(len(w)))), 2), 'win_rate': round(float((w > 0).mean()), 3)}


worst = int(np.argmin(v))
out = {'id': 'S126', 'label': '事後分析，驗證之後才做，不改判定（判定仍是不通過）', 'source': 'results.json 的 frozen.trades（G1，驗證期 64 筆）',
       'all': s(np.ones(len(v), bool)),
       'worst_trade': t[worst],
       'excluding_worst_trade(2025-04 關稅崩跌)': s(np.arange(len(v)) != worst),
       'excluding_2022': s(yr != '2022'),
       'only_2022': s(yr == '2022'),
       'excluding_2022_and_worst': s((yr != '2022') & (np.arange(len(v)) != worst)),
       'reading': '拿掉最差一筆後平均 +0.15%、拿掉 2022 年後 +0.24%，都仍低於同期任意日抱 3 日的 +0.28%。各自拿掉一項，訊號都沒有比隨便買好。兩項同時拿掉才變成 +0.61%（t 1.79），但那是事後挑掉 20 筆最差的時段，不能當證據；而且這個策略的賣點本來就是「恐慌時買」，最該賺的 2022 年與 2025-04 反而是它賠最多的地方。'}
(HERE / 'results_posthoc.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
print(json.dumps(out, ensure_ascii=False, indent=1))
