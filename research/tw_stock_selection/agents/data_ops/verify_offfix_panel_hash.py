#!/usr/bin/env python3
"""資料組（機器更換後，MON_PANEL_RESET_PLAN.txt 第一節 1、2）：用截止日 2026-11-24 重建正式管線面板，只比登記雜湊。
不改 rebuild_offfix_panel.py；不寫正式快取（scratchpad/offfix/cache）、不覆蓋任何既有檔；輸出只寫到命令列給的新資料夾（必須不存在）。
做法同 rebuild_offfix_panel.py：原樣呼叫 agents/s1_shortterm_leaderboard/stlib.build_panel()，只把 stlib.S1 指到輸出資料夾，
並把 cslib._git_blobs 包一層，只放行檔名 ≤ <截止日>.csv 的日檔。讀封存 clone raw/jb7k6295r7-bot_tw-stock-data（GIT_NO_LAZY_FETCH）。
登記值（DATAVER-PX-OFF-N0，帳本序 410）：panel_cs.npz 650079605913721901365396a1f1f33e51e55fdfb17d1e64adab72810bc97d57、
  e50_ohlc.csv 2947eaebd94b458d15b571ac82554aec3086c749c6e39a4140ae36edd41bbe0d（2026-11-24 建，2,897 個交易日、2,143 個代號）。
用法：python3 -I -B verify_offfix_panel_hash.py <新的輸出資料夾> [截止日，預設 2026-11-24]
結束碼：0 兩檔都相符；4 有不符（只報告，不做任何覆蓋）；1 執行錯誤。"""
import sys, os, json, hashlib, subprocess
from pathlib import Path
RS = Path(__file__).resolve().parents[2]
os.environ['GIT_NO_LAZY_FETCH'] = '1'
REG = {'panel_cs.npz': '650079605913721901365396a1f1f33e51e55fdfb17d1e64adab72810bc97d57',
       'e50_ohlc.csv': '2947eaebd94b458d15b571ac82554aec3086c749c6e39a4140ae36edd41bbe0d'}
OUT = Path(sys.argv[1]); CUT = sys.argv[2] if len(sys.argv) > 2 else '2026-11-24'
if OUT.exists():
    print(f'輸出資料夾已存在，拒跑（不覆蓋）：{OUT}'); sys.exit(1)
OUT.mkdir(parents=True)
sys.path.insert(0, str(RS / 'agents' / 'o_ext_canslim_xs')); sys.path.insert(0, str(RS / 'agents' / 's1_shortterm_leaderboard'))
import cslib, stlib
stlib.S1 = OUT
orig = cslib._git_blobs
n = {'kept': 0, 'skipped': 0, 'kept_last': None}
def filt(sub):
    for path, fh in orig(sub):
        b = os.path.basename(path)
        if b <= CUT + '.csv':
            n['kept'] += 1; n['kept_last'] = max(n['kept_last'] or '', b); yield path, fh
        else:
            n['skipped'] += 1
cslib._git_blobs = filt
stlib.build_panel()
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
head = subprocess.run(['git', '--no-optional-locks', '-C', str(cslib.RAW), 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
import numpy as np
z = np.load(OUT / 'panel_cs.npz', allow_pickle=False)
res = dict(cut=CUT, raw_clone=str(cslib.RAW), raw_head=head, files_kept=n['kept'], files_skipped=n['skipped'], last_kept=n['kept_last'],
           IDX=[str(z['IDX'][0])[:10], str(z['IDX'][-1])[:10], int(z['IDX'].shape[0])], COLS=int(z['COLS'].shape[0]),
           files={f: dict(new_sha256=sha(OUT / f), registered=h, same=sha(OUT / f) == h) for f, h in REG.items()})
print(json.dumps(res, ensure_ascii=False, indent=1))
sys.exit(0 if all(v['same'] for v in res['files'].values()) else 4)
