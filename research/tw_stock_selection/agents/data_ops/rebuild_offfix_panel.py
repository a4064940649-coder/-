#!/usr/bin/env python3
"""D-345 ③：重建網站正式管線（agents/official_nav/run_official.py）的面板快取 scratchpad/offfix/cache/panel_cs.npz 與 e50_ohlc.csv，
並與現有快取逐檔、逐陣列比對。只讀封存 clone raw/jb7k6295r7-bot_tw-stock-data（GIT_NO_LAZY_FETCH），不改任何既有檔。
做法：正式管線把 stlib.S1 指到 offfix/cache，面板由 s1_shortterm_leaderboard/stlib.build_panel()（原樣不改）建；
本程式只把 stlib.S1 指到輸出資料夾，並把 cslib._git_blobs 包一層，只放行檔名 ≤ <截止日>.csv 的日檔（封存 clone 的 HEAD 已晚於快取建立日）。
用法：python3 -I -B rebuild_offfix_panel.py <輸出資料夾> <要比對的快取資料夾> [截止日，預設 2026-11-24]"""
import sys, os, json, hashlib
from pathlib import Path
import numpy as np
RS = Path(__file__).resolve().parents[2]
os.environ['GIT_NO_LAZY_FETCH'] = '1'
sys.path.insert(0, str(RS / 'agents' / 'o_ext_canslim_xs')); sys.path.insert(0, str(RS / 'agents' / 's1_shortterm_leaderboard'))
import cslib, stlib
OUT, REF = Path(sys.argv[1]), Path(sys.argv[2]); CUT = sys.argv[3] if len(sys.argv) > 3 else '2026-11-24'
OUT.mkdir(parents=True, exist_ok=True)
for f in ('panel_cs.npz', 'e50_ohlc.csv'):
    assert not (OUT / f).exists(), f'輸出資料夾已有 {f}'
stlib.S1 = OUT
orig = cslib._git_blobs
n = {'kept': 0, 'skipped': 0}
def filt(sub):
    for path, fh in orig(sub):
        if os.path.basename(path) <= CUT + '.csv':
            n['kept'] += 1; yield path, fh
        else:
            n['skipped'] += 1
cslib._git_blobs = filt
stlib.build_panel()
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
res = dict(cut=CUT, files_kept=n['kept'], files_skipped=n['skipped'], files={})
for f in ('panel_cs.npz', 'e50_ohlc.csv'):
    res['files'][f] = dict(new_sha256=sha(OUT / f), ref_sha256=sha(REF / f), same=sha(OUT / f) == sha(REF / f))
a, b = np.load(OUT / 'panel_cs.npz', allow_pickle=False), np.load(REF / 'panel_cs.npz', allow_pickle=False)
res['arrays'] = {k: bool(k in a.files and k in b.files and a[k].shape == b[k].shape and np.array_equal(a[k], b[k], equal_nan=a[k].dtype.kind == 'f'))
                 for k in sorted(set(a.files) | set(b.files))}
res['IDX'] = [str(a['IDX'][0])[:10], str(a['IDX'][-1])[:10], int(a['IDX'].shape[0])]; res['COLS'] = int(a['COLS'].shape[0])
print(json.dumps(res, ensure_ascii=False, indent=1))
