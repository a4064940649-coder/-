"""MON-08 監控 C1：nav 檔的原版欄＝long_base_v3 基底 navC。python3 -I -B m_c1.py"""
import json
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent; AG = HERE.parents[1]
nav = pd.read_csv(HERE.parent / 'nav_long_s138.csv.gz', parse_dates=['date']).set_index('date')
o = {}
for ver, fn in [('v3_strict', 'base_daily_v3.csv.gz'), ('v3_x2', 'base_daily_v3_x2.csv.gz'), ('v2_strict', 'base_daily_v2.csv.gz'), ('v2_x2', 'base_daily_v2_x2.csv.gz')]:
    b = pd.read_csv(AG / 'long_base_v3' / fn, parse_dates=['date']).set_index('date')
    full = b.navC / b.navC.iloc[0] * 1e6
    sub = b.navC.loc['2015-01-13':] / b.navC.loc['2015-01-13'] * 1e6
    o[ver] = dict(orig_full_最大相對差=float((nav[f'{ver}_orig_full'] / full - 1).abs().max()),
                  orig_最大相對差=float((nav[f'{ver}_orig'].dropna() / sub - 1).abs().max()), 天數=int(nav[f'{ver}_orig'].notna().sum()))
json.dump(o, open(HERE / 'm_c1.json', 'w'), ensure_ascii=False, indent=1); print(o)
