#!/usr/bin/env python3
"""REP-S156 步驟 0：用既有引擎載入函式（照 S154 run_ext.py 的 load()，不讀 S156 的程式）把延伸面板載入，
把複核要用的陣列倒到暫存 npz。本檔只做資料載入，不算任何統計。python3 -I -B r0_dump_panel.py
前置：先照 S154 build_cache.py／build_ext.py 把面板重建到暫存（ext_panel_check 與倉庫內相同）。"""
import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent; AG = HERE.parent
sys.path.insert(0, str(AG / 's154_long_horizon'))
import numpy as np, pandas as pd
import s154lib as X
from s154lib import K, cslib, stlib
TMP = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad')
EXT = TMP / 's154' / 'cache_ext'; OUT = TMP / 'rep156'; OUT.mkdir(exist_ok=True)
cslib.E50_SOURCE = X.V2 / 'e50_spliced.csv'; cslib.REDUCE_FIX = True
K.R.point_cache(EXT); stlib.START = pd.Timestamp('2006-01-02')
assert cslib.EXRIGHT_FIX and cslib.DEADLINE_FIX and cslib.INS15_MASK
P = K.s20lib.load(); INNOV, _ = K.s4lib.innov_panel(P); U = stlib.universe(P, 'twse') & ~INNOV
K.s17lib.e50_fix_suspension(P)
print(sorted(a for a in vars(P) if not a.startswith('_')))
print(P.T, P.N, P.IDX[0], P.IDX[-1], P.t0)
keep = {}
for a in ('R', 'G', 'C', 'O', 'MK', 'V60', 'AMT', 'has', 'F_MA60', 'RET20', 'E50', 'CF', 'REF', 'liq'):
    if hasattr(P, a): keep[a] = np.asarray(getattr(P, a)); print(a, keep[a].shape, keep[a].dtype)
    else: print('MISSING', a)
np.savez(OUT / 'dump.npz', IDX=P.IDX.values.astype('datetime64[ns]'), COLS=np.asarray(P.COLS).astype(str), U=U, INNOV=np.asarray(INNOV), not91=np.asarray(P.not91), **keep)
