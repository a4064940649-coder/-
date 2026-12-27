#!/usr/bin/env python3
"""稽核部：真實封存上只跑 check_data、load_engine（建面板、核雜湊）與創新板標記，和換機前的備份、另存官方日 K 比。不呼叫 N4.load，不算報酬。
用法（研究中心根目錄）：python3 -I -B agents/mon_gov07c/n07b_innov_check.py <暫存資料夾>"""
import sys, types, glob, re, io, hashlib, os
from pathlib import Path
R = Path.cwd(); sys.path.insert(0, str(R / 'agents/n07b_bear_contra_cap')); os.environ['GIT_NO_LAZY_FETCH'] = '1'
import numpy as np, pandas as pd, n07blib as L
L.SCR = Path(sys.argv[1]); L.SCR.mkdir(parents=True, exist_ok=True)
(L.SCR / 'cache').mkdir(exist_ok=True)
for n in ('panel_cs.npz', 'e50_ohlc.csv', 'innov.npz'): (L.SCR / 'cache' / n).write_text('舊檔')
L.check_prereg(); L.check_code(); g = L.check_data(); print('check_data 過', len(g), '項')
N4, tmp, f = L.load_engine(); print('面板', f)
from n04lib import s4lib, cslib, stlib
assert s4lib.cslib is cslib and stlib.cslib is cslib
z = np.load(tmp / 'panel_cs.npz', allow_pickle=False); I = pd.DatetimeIndex(z['IDX']); k = I <= '2026-10-22'
C = z['COLS'].astype(str); P = types.SimpleNamespace(IDX=I[k], COLS=C, T=int(k.sum()), N=len(C), ci={c: j for j, c in enumerate(C)})
A, nm = s4lib.innov_panel(P); print('創新板', A.shape, int(A.sum()), len(nm), hashlib.sha256((tmp / 'innov.npz').read_bytes()).hexdigest())
b = np.load(R / 'raw/ext_vendor/scratchpad_eng_cache/innov.npz', allow_pickle=False); BI = pd.DatetimeIndex(b['IDX']); BC = b['COLS'].astype(str)
m = min(len(BI), P.T); assert (BI[:m] == P.IDX[:m]).all() and set(BC) <= set(C)
J = [P.ci[c] for c in BC]; print('備份', b['A'].shape, str(BI[-1])[:10], '比', m, '日；不同', int((b['A'][:m] != A[:m][:, J]).sum()), '；新代號有標記', int(A[:, [P.ci[c] for c in set(C) - set(BC)]].sum()), '；備份沒蓋到', P.T - m, '日')
di = {str(d)[:10]: i for i, d in enumerate(P.IDX)}; X = np.zeros_like(A); seen = set()
for p in sorted(glob.glob(str(R / 'raw/tsd_extra/daily/*/*.parquet'))):
    d = pd.read_parquet(p, columns=['date', 'code', 'name']); d['date'] = d.date.astype(str).str[:10]; d = d[d.date.isin(di)]; seen |= set(d.date)
    for r in d[d.name.astype(str).str.strip().str.contains(r'-(?:KY)?創$')].itertuples():
        if r.code in P.ci: X[di[r.date], P.ci[r.code]] = True
q = [di[x] for x in seen]; print('另存官方日 K 蓋到', len(seen), '日；不同', int((X[q] != A[q]).sum()))
print('樣式', s4lib.INNOV_PAT.pattern)
