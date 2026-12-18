#!/usr/bin/env python3
"""REP-S154B A 節：三段成績、V_MASK 出處。只讀 S75 v3 的逐日淨值檔。python3 -I -B a_segments.py → out_a.json"""
import json
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
V3 = HERE.parent / 's75_continuous_2008_2026/v3_2026-11-25_limit7'
nav = pd.read_csv(V3 / 'nav_2008_2026_v3.csv.gz', index_col=0, parse_dates=True)
def cagr(s): return float((s.iloc[-1] / s.iloc[0]) ** (365.25 / (s.index[-1] - s.index[0]).days) - 1)
def mdd(s): return float((s / s.cummax() - 1).min())
def lastday(y): return nav.index[nav.index.year == y][-1]
segs = {'2008-2012': (nav.index[0], lastday(2012)), '2013-2018': (lastday(2012), lastday(2018)), '2019-2026': (lastday(2018), nav.index[-1]),
        '2008-2018': (nav.index[0], lastday(2018)), 'full': (nav.index[0], nav.index[-1])}
out = {}
for k, (a, b) in segs.items():
    out[k] = dict(start=str(a.date()), end=str(b.date()))
    for c in nav.columns:
        s = nav.loc[a:b, c]; out[k][c] = dict(cagr=cagr(s), mdd=mdd(s))
# 最長水下
def underwater(s):
    pk = s.cummax(); newhigh = s.index[s >= pk]; gaps = np.diff(newhigh.append(pd.DatetimeIndex([s.index[-1]])).values).astype('timedelta64[D]').astype(int)
    i = int(np.argmax(gaps)); return dict(years=float(gaps[i] / 365.25), start=str(newhigh[i].date()))
out['underwater'] = {c: underwater(nav[c]) for c in nav.columns}
# 滾動 3 年／5 年
roll = {}
for w in (756, 1260):
    v = nav.to_numpy(); d = (nav.index[w:] - nav.index[:-w]).days.to_numpy()
    cg = (v[w:] / v[:-w]) ** (365.25 / d[:, None]) - 1; ci = {c: i for i, c in enumerate(nav.columns)}
    s, e = cg[:, ci['V_BRIDGE']], cg[:, ci['0050']]; i = int(np.argmin(s))
    roll[w] = dict(min=float(s.min()), win=(str(nav.index[i].date()), str(nav.index[i + w].date())), median=float(np.median(s)), share_lose=float((s < e).mean()), share_neg=float((s < 0).mean()),
                   last_losing_window_end=str(nav.index[w:][s < e][-1].date()))
out['rolling'] = roll
(HERE / 'out_a.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
for k in segs:
    print(k, out[k]['start'], out[k]['end'], ' '.join(f"{c} {out[k][c]['cagr']*100:.2f}%/{out[k][c]['mdd']*100:.2f}%" for c in nav.columns))
print(out['underwater']); print(roll)
