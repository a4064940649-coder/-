#!/usr/bin/env python3
"""MON-25：B4 追查 K1 位移 5 在 2009-04-17 單日 +14.8%：當日持股、R、負債/淨值。python3 -I -B m11_20090417.py > m11_out.txt"""
from pathlib import Path
H = Path(__file__).resolve().parent
src = (H / 'm1_k1.py').read_text(encoding='utf-8').split('# ---------------------------------------------------------------- 主程式')[0]
g = {'__file__': str(H / 'm1_k1.py'), '__name__': 'm1src'}
exec(compile(src, 'm1_k1_part1', 'exec'), g)
np, pd, P, IDX = g['np'], g['pd'], g['P'], g['IDX']
rows = g['build_rows'](g['T'].surge_rt('B2'), 5, g['U'])
nav, tr = g['short_account'](rows, g['LU3'], g['LD3'])
t = int(np.flatnonzero(IDX == pd.Timestamp('2009-04-17'))[0])
print('淨值 前一日', nav[t - 1], '當日', nav[t], '報酬', nav[t] / nav[t - 1] - 1)
h = tr[(tr.ent_t < t) & (tr.exit_t >= t)]
for r in h.itertuples():
    j = r.j
    print(P.COLS[j], '進場', IDX[r.ent_t].date(), '回補', IDX[r.exit_t].date(), '當日 R', round(P.R[t, j], 4), '開', P.O[t, j], '收', P.CF[t, j], 'REF', P.REF[t, j], '跌停', g['LD3'][t, j], '該筆報酬', round(r.ret, 3))
