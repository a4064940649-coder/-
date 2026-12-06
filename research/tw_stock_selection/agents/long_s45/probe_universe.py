#!/usr/bin/env python3
"""LONG-S45 結構探查（寫 PREREG 前；不跑任何帳戶模擬、不算任何報酬）。python3 -I -B probe_universe.py
只檢查：(1) 長期面板是否保有股池公式要用的欄位（V60、C、has、not91、MK、AMT、O）；(2) 重算現行股池（1,000 萬、10 元）是否與 longtool.panel() 的 U 逐位相同；
(3) 15 格股池每日平均檔數（分 2008-01～2015-06／2015-07～2018-12／2019 起）。這些都是股池結構，不是報酬。"""
import sys, time
from pathlib import Path
import numpy as np, pandas as pd
AG = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                            # noqa: E402
from longtool import K                                          # noqa: E402
from s75lib import s4lib                                        # noqa: E402

t0 = time.time()
P, U = T.panel()
print('panel', P.T, P.N, str(P.IDX[0].date()), str(P.IDX[P.t0].date()), str(P.IDX[-1].date()), f'{time.time()-t0:.0f}s', T.rss_mb(), 'MB')
for a in ('V60', 'C', 'has', 'not91', 'MK', 'AMT', 'O', 'F_MA60', 'liq'):
    x = getattr(P, a, None)
    print('attr', a, None if x is None else (getattr(x, 'shape', None), str(getattr(x, 'dtype', type(x)))))
INNOV, _ = s4lib.innov_panel(P)
print('INNOV', INNOV.shape, int(INNOV.sum()))
f = lambda adv, px: (P.V60 >= adv) & (P.C >= px) & P.has & P.not91[None, :] & (P.MK == 1) & ~INNOV
Ucur = f(1e7, 10.0)
print('A1 現行股池重算 == longtool U 逐位相同：', bool(np.array_equal(Ucur, U)), ' 不同格數', int((Ucur != U).sum()))
iv = P.IDX
per = {'2008-01～2015-06': (iv >= '2008-01-01') & (iv < '2015-07-01'), '2015-07～2018-12': (iv >= '2015-07-01') & (iv < '2019-01-01'),
       '2019 起': iv >= '2019-01-01'}
for adv in (3e6, 5e6, 1e7, 2e7, 3e7):
    for px in (5.0, 10.0, 20.0):
        u = f(adv, px)
        n = u.sum(1)
        print(f'A{int(adv/1e4)}_P{int(px)}', ' '.join(f'{k} {n[m].mean():.1f}' for k, m in per.items()), ' 與現行相同的股票日比例(2008 起)', f'{(u[P.t0:] == Ucur[P.t0:]).mean():.4f}')
print('done', f'{time.time()-t0:.0f}s', T.rss_mb(), 'MB')
