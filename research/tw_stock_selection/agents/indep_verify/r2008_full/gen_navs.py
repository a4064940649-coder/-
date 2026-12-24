#!/usr/bin/env python3
"""全期版獨立重算的淨值產生器：已登記的 R2008 引擎 r2008lib.run_cell，全期 2008-01-02～2026-10-22，不截斷到開發窗。
不讀 agents/r2008_full/ 的 full.py、fulllib.py 與結果檔。
用法：python3 -I -B gen_navs.py <div U1|N0> <score B2|MASK> <paths all|judge> <out.csv.gz>
輸出長表 cell(G01…),cap(萬),shift,date,nav。"""
import sys, os, time, gc, resource
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'agents' / 'r2008_redo'))
import r2008lib as R                                                    # noqa: E402

START, END = pd.Timestamp('2008-01-02'), pd.Timestamp('2026-10-22')
ALLP = [(c, s) for c in (100, 150, 200, 300, 500) for s in (0, 1, 2, 3)]
JUDGE = [(c, s) for c in (200, 300, 500) for s in (0, 1, 2, 3)]


def main(div, score, which, out):
    os.nice(19); t0 = time.time()
    R.set_div(div)
    T = R.engine()
    P0, U0 = T.panel()
    P, U = (R.truncate(P0, U0, str(END.date())) if P0.IDX[-1] > END else (P0, U0))
    assert P.IDX[-1] == END
    Z, _F = R.scores(P0, score); del _F; gc.collect()
    paths = ALLP if which == 'all' else JUDGE
    chunks = []
    for cell in R.CELLS:
        g = R.GID[cell]
        for cap, s in paths:
            r = R.run_cell(T, P, U, Z, cell, cap * 1e4, s)
            n = r.nav.loc[START:END]
            chunks.append(pd.DataFrame({'cell': g, 'cap': cap, 'shift': s, 'date': n.index.strftime('%Y-%m-%d'), 'nav': n.to_numpy()}))
            del r; gc.collect()
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6
        print(f'{g} {time.time()-t0:.0f}s rss {rss:.2f}GB', flush=True)
        assert rss < 3.0
    pd.concat(chunks).to_csv(out, index=False, float_format='%.17g')
    print('done', time.time() - t0)


if __name__ == '__main__':
    main(*sys.argv[1:5])
