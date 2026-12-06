#!/usr/bin/env python3
"""MON-46：凍結格交易逐筆比對（自算 vs agents/mix02/trades_main.csv.gz）。python3 -I -B mon46_trades_check.py > trades_check_stdout.txt"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import mon46_lib as L  # noqa: E402
D = L.load_all(); F = L.factors(D); IDX = D['IDX']
sp = L.cells()['P_TMVG_L200_M52_N10Q']; r = L.run(D, F, L.score_of(F, sp), 10, 'Q'); t = r['trades']
m = pd.DataFrame({'code': D['COLS'][t.j.to_numpy()], 'ent_date': IDX[t.t_in.to_numpy()].strftime('%Y-%m-%d'), 'exit_date': IDX[t.t_out.to_numpy()].strftime('%Y-%m-%d'),
                  'cost': t.cost.round(2), 'proceeds': t.proceeds.round(2), 'closed': t.closed})
o = pd.read_csv(L.AG / 'mix02/trades_main.csv.gz', dtype={'code': str})
m.to_csv(HERE / 'recompute_trades_frozen.csv', index=False)
k = ['code', 'ent_date', 'exit_date', 'closed']
a = m.sort_values(k).reset_index(drop=True); b = o.sort_values(k).reset_index(drop=True)
print('筆數', len(a), len(b), '；鍵相同', a[k].equals(b[k]), '；cost 最大差', float((a.cost - b.cost).abs().max()), '；proceeds 最大差', float((a.proceeds - b.proceeds).abs().max()))
