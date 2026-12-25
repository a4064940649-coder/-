#!/usr/bin/env python3
"""LONG-S38 四列表與「拿掉 2008 年」檢查。只讀 agents/long_s38/nav_paths_v3.csv.gz（已提交的逐日淨值）；245 日年化；20 條路徑中位數與同路徑成對差中位數。"""
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[3]
n = pd.read_csv(ROOT / 'agents/long_s38/nav_paths_v3.csv.gz', index_col=0, parse_dates=True)
cagr = lambda x: (x.iloc[-1] / x.iloc[0]) ** (245 / (len(x) - 1)) - 1
mdd = lambda x: float((x / x.cummax() - 1).min())
d08 = n.index[n.index <= '2008-12-31'][-1]; d18 = n.index[n.index <= '2018-12-31'][-1]
keys = [c.split('|', 1)[1] for c in n.columns if c.startswith('衛星70｜0050占100|')]
def st(cell):
    cs = [f'{cell}|{k}' for k in keys]
    return {k: np.array(v) for k, v in dict(full=[cagr(n[c]) for c in cs], mdd=[mdd(n[c]) for c in cs], y19=[cagr(n[c].loc[d18:]) for c in cs],
                                           mdd08=[mdd(n[c].loc[:d08]) for c in cs], mdd09=[mdd(n[c].loc[d08:]) for c in cs]).items()}
C = st('衛星70｜0050占100')
for cell in ('衛星70｜0050占100', '衛星70｜0050占75', '衛星70｜0050占50', '衛星70｜0050占25', '衛星80｜0050占75'):
    S = st(cell)
    print(cell, 'full %.2f mdd %.2f y19 %.2f | dMDD full %+.2f 2008 %+.2f 2009+ %+.2f | mdd09 %.2f | d_y19 %+.2f' % tuple(
        x * 100 for x in (np.median(S['full']), np.median(S['mdd']), np.median(S['y19']), np.median(S['mdd'] - C['mdd']), np.median(S['mdd08'] - C['mdd08']),
                          np.median(S['mdd09'] - C['mdd09']), np.median(S['mdd09']), np.median(S['y19'] - C['y19']))))
