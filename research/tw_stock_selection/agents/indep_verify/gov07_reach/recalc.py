#!/usr/bin/env python3
"""獨立重算 governance/GOV07_REACHABILITY_TABLE.txt 第一節 d_0050、d_BVOL 兩列（年化算術超額、追蹤誤差、資訊比率），
並依稽核部要求加算同一淨值檔的 V_MASK（同樣三段、同樣兩個基準）。沒有看 GOV07_reachability.py。
輸入：S75 v3 存檔淨值、benchlib 的 B-0050 與 B-VOL。不算 t 值、不重抽、不算機率。用法：python3 -I -B recalc.py → recalc.json"""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
TW = HERE.parents[2]
sys.path.insert(0, str(TW / 'benchmark'))
import benchlib as B

NAV = pd.read_csv(TW / 'agents/s75_continuous_2008_2026/v3_2026-11-25_limit7/nav_2008_2026_v3.csv.gz', parse_dates=['date']).set_index('date')
RET = NAV[['V_BRIDGE', 'V_MASK']].pct_change().iloc[1:]
SEG = {'2008～2018': ('2008-01-01', '2018-12-31'), '2019～2026': ('2019-01-01', '2026-12-31'), '全期': ('2008-01-01', '2026-12-31')}
TABLE = {('2008～2018', 'd_0050'): (2722, 2.21, 7.96, .278), ('2008～2018', 'd_BVOL'): (2722, 2.43, 8.57, .284),
         ('2019～2026', 'd_0050'): (1895, 16.10, 17.04, .945), ('2019～2026', 'd_BVOL'): (1895, 18.58, 17.03, 1.091),
         ('全期', 'd_0050'): (4617, 7.91, 12.52, .632), ('全期', 'd_BVOL'): (4617, 9.06, 12.75, .710)}

per_year = len(RET) / ((NAV.index[-1] - NAV.index[0]).days / 365.25)
sigma = {k: math.sqrt(252) * float(np.log1p(RET[k]).std(ddof=1)) for k in RET}      # 各自全期波動，只供對照
D = B.Data(start=NAV.index[0])
# A＝可達性表表頭 0.2476 的完整值：SURGE 2008～2012 年的波動（governance/GOV07_CONFIRMATORY_PROPOSAL.md 第 127 行，稽核部查得）
# REG＝確認題登記值：V_MASK 全期波動（登記草稿 4.2）
A, REG = 0.24755902870902813, 0.2261807932679025
GROUPS = [('V_BRIDGE', A), ('V_MASK', A), ('V_MASK', REG)]
b0 = pd.Series(B.b_0050(D)['ret'])
bv = {v: pd.Series(B.b_vol(D, v)['ret']) for v in (A, REG)}
out = dict(first=str(RET.index[0].date()), last=str(RET.index[-1].date()), days=len(RET), per_year=per_year, own_vol=sigma, sigma_star_source={'0.24755902870902813': 'SURGE 2008～2012 年波動，GOV07_CONFIRMATORY_PROPOSAL.md 第 127 行', '0.2261807932679025': 'V_MASK 全期波動，GOV07c 登記草稿 4.2'}, rows=[])
print(f"各自全期波動 { {k: round(v, 4) for k, v in sigma.items()} }；每年交易日 {per_year:.2f}（表 245.54）；{out['first']}～{out['last']}，{len(RET)} 日")
same = True
for line, star in GROUPS:
    bench = {'d_0050': b0, 'd_BVOL': bv[star]}
    for (seg, name), want in TABLE.items():
        b = bench[name].reindex(RET.index)
        if b.isna().any():
            raise SystemExit(f'{name}：基準缺 {int(b.isna().sum())} 日')
        x = (RET[line] - b).loc[slice(*SEG[seg])]
        mean, te = x.mean() * per_year * 100, x.std(ddof=1) * math.sqrt(per_year) * 100
        got = (len(x), round(float(mean), 2), round(float(te), 2), round(float(mean / te), 3))
        note = ''
        if line == 'V_BRIDGE':
            same &= got == want
            note = '相符' if got == want else f'不同，表 {want}'
        out['rows'].append(dict(line=line, sigma_star=star, seg=seg, series=name, days=len(x), excess_pp=mean, te_pp=te, ir=mean / te))
        print(line, f'σ*{star:.4f}', seg, name, got, note)
out['bridge_matches_table'] = same
print('V_BRIDGE 六列：', '全部相符' if same else '有不同')
Z = 2.450
out['needed_ir'] = {n: Z * math.sqrt(per_year / n) for n in (1447, 1450)}            # 登記草稿 3.4 的兩個模擬用日數
for n, v in out['needed_ir'].items():
    print(f'所需年化資訊比率＝{Z} × √({per_year:.2f} ÷ {n}) ＝ {v:.3f}（{n / per_year:.2f} 年）')
(HERE / 'recalc.json').write_text(json.dumps(out, ensure_ascii=False, indent=1) + '\n')
