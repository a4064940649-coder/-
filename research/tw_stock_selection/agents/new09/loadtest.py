#!/usr/bin/env python3
"""NEW-09 真實資料載入測試：只印件數、形狀、記憶體；不計算任何報酬、淨值、0050、SURGE。
執行：python3 -I -B loadtest.py 2>&1 | tee -a run_log.txt"""
import sys, time, resource
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pplib as PL
t0 = time.time()
IDX = PL.load_calendar(); print('日曆', len(IDX), IDX[0].date(), IDX[-1].date(), '含 2025-06-11', pd.Timestamp('2025-06-11') in IDX)
P = PL.load_px_all(); print('價格列', len(P), '代號', P.code.nunique(), '來源', P.src.value_counts().to_dict())
D = PL.build_panel(P, IDX, sorted(set(P.code))); del P
D['X'], D['FDX'] = PL.load_lists(IDX, D['ci'])
D['POOL'] = PL.pool_mask(D)
print('面板', D['C'].shape, '參考價異常格', D['n_bad_ref'], '處置格', int(D['X'].sum()), '全額交割格', int(D['FDX'].sum()))
pm = D['POOL'].sum(1); print('股池檔數 2008-01 / 2014-12 / 2019-04 / 2026-10：', [int(pm[np.searchsorted(IDX.values, np.datetime64(pd.Timestamp(d)))]) for d in ('2008-01-02', '2014-12-01', '2019-04-01', '2026-10-01')])
EV = PL.load_events(); K = PL.event_index(D, EV); print('事件', len(EV), '對到面板', len(K))
for c in PL.CELLS:
    E = PL.make_entries(K, D, c); d = D['IDX'][E.t_a.to_numpy()]
    print(c, '合格事件', len(E), '訓練', int((d < pd.Timestamp('2019-04-01')).sum()), '驗證', int((d >= pd.Timestamp('2019-04-01')).sum()))
print(f'耗時 {time.time()-t0:.0f}s 峰值記憶體 {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024:.0f} MB')
