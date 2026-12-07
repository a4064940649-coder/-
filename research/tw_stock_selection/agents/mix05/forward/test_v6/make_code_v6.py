#!/usr/bin/env python3
"""FWD-05：產生 forward/CODE_v6.sha256（路徑相對 agents/mix05/）。python3 -I -B forward/test_v6/make_code_v6.py [--final]
--final 時另把 FORWARD_SPEC_v6.txt 與 test_v6/*.py 的 sha 寫入註解列（註解列不參與核對）。"""
import sys, glob, hashlib, time
from pathlib import Path
MIX5 = Path('/home/user/-/research/tw_stock_selection/agents/mix05')
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
NEW = ['forward/v6/fwdv6lib.py', 'forward/v6/loader_v6.py', 'forward/v6/monthly_check_v6.py', 'forward/v6/forward_eval_v6.py',
       'forward/v6/picks_snapshot_v6.py', 'forward/v6/acceptance_check_v6.py', 'forward/v6/register_inputs_v6.py']
DATA = ['forward/hist_ref_v3.json', 'PREREG.txt', 'nav_hist.csv.gz', '../s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv']
FROZEN = ['mix05lib.py', 'mix04lib_copy.py', 'mix02_mixlib_copy.py', 'forward_eval.py', '../swing02/swinglib.py', '../o_ext_canslim_xs/cslib.py',
          '../long_base_v3/longlib.py']
L = [f'# FWD-05 v6 前推工具定版 UTC {time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}（研究席；路徑相對 agents/mix05/）。',
     '# v6 程式在 forward/v6/（不放 forward/ 頂層：v4 的 N11 掃描會拒絕 forward/ 頂層未登錄的 .py，v4 須能照常執行 2026-12-31 首判）。',
     '# v6 程式執行前核對本檔：正在執行的程式（啟動時讀到的位元組）、實際載入的每個模組（實際編譯的位元組）、DATA 依賴；',
     '# D14：登錄目錄頂層只擋「名稱會遮蔽可被 import 的模組」且不是登錄檔的 .py／.pyc／.so／套件資料夾／符號連結；正式模式另要求本檔與所有列出檔與 git HEAD 相同。',
     '# 【v6 新檔（執行鏈）】']
L += [f'{sha(MIX5 / r)}  {r}' for r in NEW]
L += ['# 事件來源（E2）raw/e50_tr_official/etf_0050_events.csv 與 raw/twt49u 由 git HEAD 讀取，不列入本檔（資料會隨除息更新）。',
     '# 【資料依賴（未改）：hist_ref_v3.json 沿用 v3；e50_spliced.csv＝N2／D13 凍結含息參考】']
L += [f'{sha(MIX5 / r)}  {r}' for r in DATA]
L += ['# 【凍結依賴（sha 與 CODE.sha256、CODE_v2～v5 相同，未改）】']
L += [f'{sha(MIX5 / r)}  {r}' for r in FROZEN]
if '--final' in sys.argv:
    L += [f'# 程序文件：{sha(MIX5 / "forward/FORWARD_SPEC_v6.txt")}  forward/FORWARD_SPEC_v6.txt']
    for p in sorted(glob.glob(str(MIX5 / 'forward/test_v6/*.py'))):
        L += [f'# 測試：{sha(p)}  forward/test_v6/{Path(p).name}']
(MIX5 / 'forward/CODE_v6.sha256').write_text('\n'.join(L) + '\n', encoding='utf-8')
print('\n'.join(L))
