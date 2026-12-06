# MON-07 小探針：T1 中延後超過 1 天賣出的 4 筆，原因是什麼；以及 2015 前 E50O≠E50 的日子在哪
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np, pandas as pd, longtool as T
P, U = T.panel()
TRIG = {}
def ex5(c):
    if (not c.is_sig) and c.t - c.p['e'] == 5:
        TRIG[(c.j, c.p['e'])] = c.t; return True
    return False
r = T.run(exit=ex5); tj = r.trades_j; hk = tj[tj['why'] == 'hook'].copy()
hk['trig'] = [TRIG[(int(a), int(b))] for a, b in zip(hk['j'], hk['ent_t'])]
print('stats sell_partial_cap', r.stats['sell_partial_cap'], 'defer_limdn', r.stats['sell_defer_limdn'], 'defer_noopen', r.stats['sell_defer_noopen'])
for x in hk[hk['exit_t'] - hk['trig'] > 1].itertuples():
    j = int(x.j)
    for tt in range(int(x.trig) + 1, int(x.exit_t) + 1):
        print(x.code, P.IDX[tt].date(), 'O', P.O[tt, j], 'LIMDN', P.LIMDN[tt, j], 'AMT', P.AMT[tt, j], 'sh', x.shares, 'val≈', x.shares * P.O[tt, j], '5%AMT', 0.05 * P.AMT[tt, j])
cut = int(np.searchsorted(P.IDX.values, np.datetime64('2015-06-01')))
d = np.flatnonzero(np.abs(P.E50O[P.t0:cut] - P.E50[P.t0:cut]) > 1e-12) + P.t0
print('pre2015 E50O!=E50 days', len(d), P.IDX[d[0]].date(), P.IDX[d[-1]].date())
print('E50O_raw pre first finite', P.IDX[np.flatnonzero(np.isfinite(P.E50O_raw))[0]].date() if hasattr(P,'E50O_raw') else None)
