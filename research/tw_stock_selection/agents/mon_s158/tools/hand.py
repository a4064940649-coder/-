import sys; sys.path.insert(0, '/home/user/-/research/tw_stock_selection/agents/s158_monitor')
import numpy as np, pandas as pd
import s158_monitor as M
P, U = M.load_panel(M.BASE, M.HIST_PANEL_END)
F = M.surge(P, M.BASE / 'tw_revenue_ext.csv')
K, cslib, stlib = M._libs()
INNOV, _ = K.s4lib.innov_panel(P)
L = pd.read_csv(M.LOG, dtype=str).set_index('rev_month')
# own universe
amt = np.where(P.MK > 0, np.nan_to_num(P.AMT), np.nan)
v60 = pd.DataFrame(amt).rolling(60, min_periods=60).mean().to_numpy()
not91 = np.array([not c.startswith('91') for c in P.COLS])
print('has attr sample', type(P.has))
for m in ['2008-12', '2011-01', '2014-06', '2016-06', '2020-04', '2025-08', '2026-08']:
    mp = pd.Period(m, 'M'); row = L.loc[m]
    k = int(np.where(P.IDX == pd.Timestamp(row.sig_date))[0][0]); k2 = int(np.where(P.IDX == pd.Timestamp(row.hold_end))[0][0])
    u = (P.MK[k] == 1) & ~INNOV[k] & (v60[k] >= 1e7) & (P.C[k] >= 10) & np.isfinite(P.C[k]) & (P.C[k] > 0) & not91
    s = cslib.ins15_mask_row(P, mp, k, F['S']['STD'].loc[mp].to_numpy())
    fin = u & np.isfinite(s)
    df = pd.DataFrame({'s': s[fin], 'r': (P.G[k2] / P.G[k] - 1)[fin]})
    n = len(df)
    lo, hi = df.s.quantile(0.2), df.s.quantile(0.8)
    f1 = df.r[df.s >= hi].mean() - df.r[df.s <= lo].mean()
    q = int(round(n * 0.2)); srt = df.sort_values('s')
    f1cnt = srt.r.iloc[-q:].mean() - srt.r.iloc[:q].mean()
    f2 = df.s.rank().corr(df.r.rank())          # pandas 平均名次
    f2first = df.s.rank(method='first').corr(df.r.rank(method='first'))
    print(m, 'n', n, row.n, '| F1', f1, row.F1, 'diff', f1 - float(row.F1), '| F1(按檔數20%)', round(f1cnt, 6), '| F2', f2, row.F2, 'diff', f2 - float(row.F2), '| F2(first)', round(f2first, 6), 'U-same', bool((u == U[k]).all()))
