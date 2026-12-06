#!/usr/bin/env python3
"""MON-25：K2 成本 ×2 的 20 條（起跑位移 0～19）中位數：A＝研究員實作（應重現 results K2.cost_x2）、B＝半跳動點也 ×2。沿用 m5_k2.py。
python3 -I -B m12_k2_x2_20.py > m12_out.txt"""
import json
from pathlib import Path
H = Path(__file__).resolve().parent
src = (H / 'm5_k2.py').read_text(encoding='utf-8').split('nL, ntL = acct(')[0]
for a, b in (("slp = 0.5 * tick(o) / o + XS", "slp = 0.5 * tick(o) / o * HTM[0] + XS"), ("def acct(side, cand, ex, borrow=0.02):", "def acct(side, cand, ex, borrow=0.02, t0=None):\n    t0 = TA if t0 is None else t0"),
             ("nav[TA] = 1.0", "nav[t0] = 1.0"), ("for t in range(TA + 1, TE + 1):", "for t in range(t0 + 1, TE + 1):")):
    assert a in src; src = src.replace(a, b)
g = {'__file__': str(H / 'm5_k2.py'), '__name__': 'm5src', 'HTM': [1.0]}
exec(compile(src, 'm5_part1', 'exec'), g)
pd, np = g['pd'], g['np']; IDX, TA, TE = g['IDX'], g['TA'], g['TE']
g['FEE'] *= 2; g['TAX'] *= 2; g['XS'] *= 2; g['SBL'] *= 2
def cg(x, a, b):
    w = (x.index >= pd.Period(a, 'M').start_time) & (x.index <= pd.Period(b, 'M').end_time)
    i0 = max(np.flatnonzero(w)[0] - 1, 0); i1 = np.flatnonzero(w)[-1]; v = x.iloc[i0:i1 + 1].to_numpy()
    return (v[-1] / v[0]) ** (245 / (len(v) - 1)) - 1
r = json.loads((H.parent / 'results.json').read_text())['K2']['cost_x2']
WS = {'TR': ('2008-01', '2018-12'), 'VA': ('2019-01', '2026-10'), 'FULL': ('2008-01', '2026-10')}
for nm, ht in (('A', 1.0), ('B', 2.0)):
    g['HTM'][0] = ht; acc = {k: {'long': [], 'short': [], 'dual': []} for k in WS}
    for off in range(20):
        t0 = TA + off
        nL, _ = g['acct'](+1, g['cL'], g['xL'], t0=t0); nS, _ = g['acct'](-1, g['cS'], g['xS'], t0=t0)
        nL[:t0] = 1.0; nS[:t0] = 1.0
        sL = pd.Series(nL[TA:TE + 1], index=IDX[TA:TE + 1]); sS = pd.Series(nS[TA:TE + 1], index=IDX[TA:TE + 1])
        d = (1 + 0.5 * sL.pct_change().fillna(0) + 0.5 * sS.pct_change().fillna(0)).cumprod()
        for k, (a, b) in WS.items():
            acc[k]['long'].append(cg(sL, a, b)); acc[k]['short'].append(cg(sS, a, b)); acc[k]['dual'].append(cg(d, a, b))
    print(nm, {k: {l: round(float(np.median(v)) * 100, 2) for l, v in x.items()} for k, x in acc.items()})
print('results', {k: {l: round(r[l][k]['CAGR']['median'] * 100, 2) for l in ('long', 'short', 'dual')} for k in WS})
