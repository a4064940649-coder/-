#!/usr/bin/env python3
"""FWD-03：產生 forward/CODE_v4.sha256（一次性；路徑相對 agents/mix05/）。python3 -I -B test_v4/make_code_v4.py [--final]
--final 時另把 FORWARD_SPEC_v4.txt 與 test_v4/*.py 的 sha 寫入註解列。"""
import sys, glob, hashlib, time, os
from pathlib import Path
MIX5 = Path('/home/user/-/research/tw_stock_selection/agents/mix05'); AG = MIX5.parent
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
NEW = ['forward/fwdv4lib.py', 'forward/loader_v4.py', 'forward/monthly_check_v4.py', 'forward/forward_eval_v4.py', 'forward/picks_snapshot_v4.py',
       'forward/acceptance_check_v4.py', 'forward/register_inputs_v4.py']
DATA = ['forward/hist_ref_v3.json', 'PREREG.txt', 'nav_hist.csv.gz', '../s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv']
FROZEN = ['mix05lib.py', 'mix04lib_copy.py', 'mix02_mixlib_copy.py', 'forward_eval.py', '../swing02/swinglib.py', '../o_ext_canslim_xs/cslib.py',
          '../long_base_v3/longlib.py']
SUF = ('.py', '.pyc', '.pyo', '.pyw', '.so', '.pyd')
other = []
for d, rel in ((MIX5 / 'forward', 'forward/'), (MIX5, ''), (AG / 'swing02', '../swing02/'), (AG / 'o_ext_canslim_xs', '../o_ext_canslim_xs/'),
               (AG / 'long_base_v3', '../long_base_v3/')):
    for e in sorted(os.listdir(d)):
        r = rel + e
        if (d / e).is_file() and e.endswith(SUF) and r not in NEW + FROZEN:
            other.append(r)
L = [f'# FWD-03 v4 前推工具定版 UTC {time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}（研究席；路徑相對 agents/mix05/）。',
     '# v4 程式執行前核對本檔：正在執行的程式、實際載入的每個模組、DATA 依賴（PREREG、nav_hist、hist_ref_v3、凍結含息檔 e50_spliced）；',
     '# N11：登錄目錄（forward/、mix05/、swing02/、o_ext_canslim_xs/、long_base_v3/）頂層每個 .py／.pyc／.so 都必須列在本檔且 sha 相符；正式模式另要求本檔與所有列出檔與 git HEAD 相同。',
     '# 【v4 新檔（執行鏈）】']
L += [f'{sha(MIX5 / r)}  {r}' for r in NEW]
L += ['# 【資料依賴（未改）：hist_ref_v3.json 沿用 v3；e50_spliced.csv＝N2 凍結含息參考】']
L += [f'{sha(MIX5 / r)}  {r}' for r in DATA]
L += ['# 【凍結依賴（sha 與 CODE.sha256、CODE_v2、CODE_v3 相同，未改）】']
L += [f'{sha(MIX5 / r)}  {r}' for r in FROZEN]
L += ['# 【登錄目錄中其他既有 .py（不屬 v4 執行鏈；只為 N11 目錄掃描登錄，v1～v3 檔停用、未改）】']
L += [f'{sha(MIX5 / r)}  {r}' for r in other]
if '--final' in sys.argv:
    L += [f'# 程序文件：{sha(MIX5 / "forward/FORWARD_SPEC_v4.txt")}  forward/FORWARD_SPEC_v4.txt']
    for p in sorted(glob.glob(str(MIX5 / 'forward/test_v4/*.py'))):
        L += [f'# 測試：{sha(p)}  forward/test_v4/{Path(p).name}']
(MIX5 / 'forward/CODE_v4.sha256').write_text('\n'.join(L) + '\n', encoding='utf-8')
print('\n'.join(L))
