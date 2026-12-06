#!/usr/bin/env python3
"""SWING-01 結構探查第三輪：真實輸入的載入器能否解析、涵蓋範圍（只印形狀、起訖、非空比例；不算價格報酬、不算訊號）。
價格面板只讀 IDX／COLS；財報事件的公告反應（ear）改用全 1 的假指數（不碰真實價格）。python3 -I -B probe_loaders.py"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import swinglib as S
z = np.load(S.CACHE / 'panel_cs.npz', allow_pickle=False)
idx = pd.DatetimeIndex(z['IDX']); keep = idx <= S.END
IDX = idx[keep]; COLS = np.array(z['COLS']).astype(str); ci = {c: j for j, c in enumerate(COLS)}
a = int(np.searchsorted(IDX.values, np.datetime64('2014-05-02')))
FO, TR, av, f0 = S.load_inst(IDX, ci); print('inst first', f0, 'nonzero share after 2014-05 (foreign)', float((FO[a:] != 0).mean()), 'trust', float((TR[a:] != 0).mean()))
PER, PBR, YLD, p0 = S.load_per(IDX, ci); print('per first', p0, 'non-null share after 2014-05', float(np.isfinite(PBR[a:]).mean()))
SH = S.load_shares(IDX, ci); print('shares non-null share after 2014-05', float(np.isfinite(SH[a:]).mean()))
ev = S.load_events(IDX, ci, np.ones((len(IDX), len(COLS))))
print('events', len(ev), 'first s', IDX[ev['s'].min()].date(), 'by year', ev.assign(y2=IDX[ev['s'].to_numpy()].year).groupby('y2').size().to_dict())
print('s-u0 lag (trading days) distribution', ev.eval('s-u0').value_counts().sort_index().head(5).to_dict())
X, FDX, fd0 = S.load_lists(IDX, ci); print('disposal cells after 2014-05', int(X[a:].sum()), 'fulldelivery first', fd0, 'cells', int(FDX[a:].sum()))
print('mem MB', __import__('resource').getrusage(__import__('resource').RUSAGE_SELF).ru_maxrss // 1024)
