#!/usr/bin/env python3
"""D-307 ①：用倉庫內程式（o_ext_canslim_xs/cslib.build_panel，原樣不改）與倉庫內資料（raw/jb7k6295r7-bot_tw-stock-data 唯讀封存，不 lazy fetch）
重建 scratchpad/eng/cache/panel_cs.npz，並與備份逐陣列比對。
做法：只在本程式內把 cslib.TMP 指到輸出資料夾，並把 cslib._git_blobs 包一層，只放行檔名 ≤ <截止日>.csv 的日檔
（快取建於 2026-11-27、資料到 2026-10-30；封存 clone 現在的 HEAD 已到 2026-12-03，上游是淺複製、沒有當時的 commit）。
用法：python3 -I -B rebuild_eng_panel.py <輸出資料夾> <要比對的 panel_cs.npz> [截止日，預設 2026-10-30]"""
import sys, hashlib, os
from pathlib import Path
import numpy as np
RS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RS / 'agents' / 'o_ext_canslim_xs'))
import cslib
OUT, REF = Path(sys.argv[1]), Path(sys.argv[2]); CUT = sys.argv[3] if len(sys.argv) > 3 else '2026-10-30'
OUT.mkdir(parents=True, exist_ok=True)
cslib.TMP = OUT
orig = cslib._git_blobs
n = {'kept': 0, 'skipped': 0}
def filt(sub):
    for path, fh in orig(sub):
        if os.path.basename(path) <= CUT + '.csv':
            n['kept'] += 1; yield path, fh
        else:
            n['skipped'] += 1
cslib._git_blobs = filt
f = cslib.build_panel(force=True)
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
a, b = np.load(f, allow_pickle=False), np.load(REF, allow_pickle=False)
res = {'files_kept': n['kept'], 'files_skipped': n['skipped'], 'new_sha256': sha(f), 'ref_sha256': sha(REF), 'same_file': sha(f) == sha(REF), 'arrays': {}}
for k in sorted(set(a.files) | set(b.files)):
    if k not in a.files or k not in b.files:
        res['arrays'][k] = 'missing'; continue
    x, y = a[k], b[k]
    eq = x.shape == y.shape and x.dtype == y.dtype and (np.array_equal(x, y, equal_nan=True) if x.dtype.kind == 'f' else np.array_equal(x, y))
    res['arrays'][k] = dict(equal=bool(eq), shape=list(x.shape), ref_shape=list(y.shape), dtype=str(x.dtype), ref_dtype=str(y.dtype))
    if not eq and x.shape == y.shape and x.dtype.kind == 'f':
        d = ~((x == y) | (np.isnan(x) & np.isnan(y))); res['arrays'][k]['n_diff_cells'] = int(d.sum())
res['all_arrays_equal'] = all(isinstance(v, dict) and v['equal'] for v in res['arrays'].values())
import json; print(json.dumps(res, ensure_ascii=False, indent=1))
