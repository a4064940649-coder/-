#!/usr/bin/env python3
"""D-307 ③：重建 scratchpad/eng/cache 的 e50_ohlc.csv（stlib.build_panel 原樣）與 innov.npz（s4lib.innov_panel 原樣），與備份比對。
只在本程式內改 stlib.S1、s4lib.S4 指到輸出資料夾，並把 cslib._git_blobs 限制在 ≤ 截止日的日檔（同 rebuild_eng_panel.py）。
用法：python3 -I -B rebuild_eng_aux.py <輸出資料夾> <備份資料夾（含 e50_ohlc.csv、innov.npz）> [截止日]"""
import sys, os, hashlib, json, types
from pathlib import Path
import numpy as np, pandas as pd
RS = Path(__file__).resolve().parents[2]
for d in ('o_ext_canslim_xs', 's1_shortterm_leaderboard', 's4_e3_purity'):
    sys.path.insert(0, str(RS / 'agents' / d))
import cslib, stlib, s4lib
OUT, REF = Path(sys.argv[1]), Path(sys.argv[2]); CUT = sys.argv[3] if len(sys.argv) > 3 else '2026-10-30'
OUT.mkdir(parents=True, exist_ok=True)
orig = cslib._git_blobs
cslib._git_blobs = lambda sub: ((p, f) for p, f in orig(sub) if os.path.basename(p) <= CUT + '.csv')
stlib.cslib._git_blobs = cslib._git_blobs; s4lib.cslib._git_blobs = cslib._git_blobs
stlib.S1 = OUT; s4lib.S4 = OUT
stlib.build_panel()
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
res = {'e50_ohlc.csv': dict(new=sha(OUT / 'e50_ohlc.csv'), ref=sha(REF / 'e50_ohlc.csv'))}
ri = np.load(REF / 'innov.npz', allow_pickle=False)
z = np.load(OUT / 'panel_cs.npz', allow_pickle=False)
P = types.SimpleNamespace(IDX=pd.DatetimeIndex(ri['IDX']).values, COLS=ri['COLS'].astype(str), T=ri['IDX'].shape[0], N=ri['COLS'].shape[0])
P.ci = {c: j for j, c in enumerate(P.COLS)}
res['innov_ref_shape'] = [int(P.T), int(P.N)]; res['panel_cols_equal_innov_cols'] = bool(np.array_equal(z['COLS'].astype(str), P.COLS))
s4lib.innov_panel(P)
ni = np.load(OUT / 'innov.npz', allow_pickle=False)
res['innov.npz'] = dict(new=sha(OUT / 'innov.npz'), ref=sha(REF / 'innov.npz'), arrays={k: bool(np.array_equal(ni[k], ri[k])) for k in ri.files})
print(json.dumps(res, ensure_ascii=False, indent=1))
