#!/usr/bin/env python3
"""MON-25：K2 主路徑（位移 0）成本 ×2 的兩種解讀差距：A＝研究員實作（半跳動點不加倍）、B＝半跳動點也 ×2（PREREG 文字／基底 strict_x2）。沿用 m5_k2.py。
python3 -I -B m9_k2_x2.py > m9_out.txt"""
from pathlib import Path
H = Path(__file__).resolve().parent
src = (H / 'm5_k2.py').read_text(encoding='utf-8').split('nL, ntL = acct(')[0]
src = src.replace("slp = 0.5 * tick(o) / o + XS", "slp = 0.5 * tick(o) / o * HTM[0] + XS")
assert src.count('HTM[0]') == 2
g = {'__file__': str(H / 'm5_k2.py'), '__name__': 'm5src', 'HTM': [1.0]}
exec(compile(src, 'm5_part1', 'exec'), g)
pd, np = g['pd'], g['np']
g['FEE'] *= 2; g['TAX'] *= 2; g['XS'] *= 2; g['SBL'] *= 2
IDX, TA, TE = g['IDX'], g['TA'], g['TE']
def cg(x, a, b):
    w = (x.index >= pd.Period(a, 'M').start_time) & (x.index <= pd.Period(b, 'M').end_time)
    i0 = max(np.flatnonzero(w)[0] - 1, 0); i1 = np.flatnonzero(w)[-1]; v = x.iloc[i0:i1 + 1].to_numpy()
    return (v[-1] / v[0]) ** (245 / (len(v) - 1)) - 1
for nm, ht in (('A_半跳動點×1', 1.0), ('B_半跳動點×2', 2.0)):
    g['HTM'][0] = ht
    nL, _ = g['acct'](+1, g['cL'], g['xL']); nS, _ = g['acct'](-1, g['cS'], g['xS'])
    sL = pd.Series(nL[TA:TE + 1], index=IDX[TA:TE + 1]); sS = pd.Series(nS[TA:TE + 1], index=IDX[TA:TE + 1])
    d = (1 + 0.5 * sL.pct_change().fillna(0) + 0.5 * sS.pct_change().fillna(0)).cumprod()
    print(nm, {k: (round(cg(sL, a, b) * 100, 2), round(cg(sS, a, b) * 100, 2), round(cg(d, a, b) * 100, 2)) for k, (a, b) in
               {'TR': ('2008-01', '2018-12'), 'VA': ('2019-01', '2026-10'), 'FULL': ('2008-01', '2026-10')}.items()}, '（多、空、雙向）')
