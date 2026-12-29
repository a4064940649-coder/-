#!/usr/bin/env python3
"""獨立重算：現行規則（V_MASK）2008～2018 拆三段，每年比 0050 多多少個百分點。
輸入：S75 v3 存檔淨值、benchlib 的 B-0050。主算法＝每日報酬差平均 × 每年交易日。用法：python3 -I -B recalc.py → recalc.json"""
import hashlib
import json
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
TW = HERE.parents[2]
sys.path.insert(0, str(TW / 'benchmark'))
import benchlib as B

NAV = TW / 'agents/s75_continuous_2008_2026/v3_2026-11-25_limit7/nav_2008_2026_v3.csv.gz'
nav = pd.read_csv(NAV, parse_dates=['date']).set_index('date')
ret = nav.pct_change().iloc[1:]
b = pd.Series(B.b_0050(B.Data(start=nav.index[0]))['ret']).reindex(ret.index)
assert b.notna().all()
year = len(ret) / ((nav.index[-1] - nav.index[0]).days / 365.25)
cagr = lambda r: ((1 + r).prod() ** (year / len(r)) - 1) * 100
out = []
for a, z in (('2008-01', '2013-01'), ('2013-02', '2016-01'), ('2016-02', '2018-12'), ('2008-01', '2018-12')):
    s, q, c = ret.loc[a:z, 'V_MASK'], b.loc[a:z], ret.loc[a:z, '0050']
    out.append(dict(seg=f'{a}～{z}', first=str(s.index[0].date()), last=str(s.index[-1].date()), days=len(s), main_pp=(s - q).mean() * year * 100,
                    cagr_diff_pp=cagr(s) - cagr(q), main_vs_navfile_0050_pp=(s - c).mean() * year * 100))
    print({k: round(v, 2) if isinstance(v, float) else v for k, v in out[-1].items()})
w = sum(x['main_pp'] * x['days'] for x in out[:3]) / sum(x['days'] for x in out[:3])
print('三段依日數加權', round(w, 2), '應等於整段', round(out[3]['main_pp'], 2))
sha = {str(p.relative_to(TW)): hashlib.sha256(p.read_bytes()).hexdigest() for p in (NAV, Path(B.__file__), Path(B.E50_FILE), Path(B.TD_FILE), Path(B.RATE_FILE))}
(HERE / 'recalc.json').write_text(json.dumps(dict(note='跑以前已知道約略數字（+0.5、−4.4、+1.4），不是盲算；主算法以外的兩欄只說明口徑', per_year=year, input_sha256=sha, rows=out), ensure_ascii=False, indent=1) + '\n')
