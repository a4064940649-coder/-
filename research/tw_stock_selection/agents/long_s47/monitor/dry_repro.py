#!/usr/bin/env python3
"""MON-32：重現 LONG-S47 乾跑（A2c）。讀 run_long_s47.py 原始碼（不改原檔），只把乾跑輸出夾字串換成 monitor/dry_out，
以 __file__＝原檔路徑 exec（所以 code sha 等照原樣）；sys.argv＝['run_long_s47.py','--dry']。
用 sys.addaudithook 記錄所有 open() 的路徑，跑完列出非 .py／非 dry_out 的開檔；檢查 longtool._STATE 是否為空（面板沒載入）。
輸出 dry_repro.json（印出內容、開檔清單、關鍵合成數字），dry_out/ 跑完刪除（本監控員自己的檔）。用法：python3 -I -B dry_repro.py"""
import sys, json, io, shutil, contextlib, hashlib
from pathlib import Path
M = Path(__file__).resolve().parent
SRC = M.parent / 'run_long_s47.py'
OUTD = M / 'dry_out'
opens = []
def hook(ev, args):
    if ev == 'open':
        p = args[0]
        if isinstance(p, (str, bytes, Path)):
            opens.append(str(p))
sys.addaudithook(hook)
src = SRC.read_text()
old = "Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/long_s47_dry')"
assert src.count(old) == 1
src2 = src.replace(old, f"Path({str(OUTD)!r})")
sys.argv = ['run_long_s47.py', '--dry']
buf = io.StringIO()
g = {'__name__': '__main__', '__file__': str(SRC)}
with contextlib.redirect_stdout(buf):
    exec(compile(src2, str(SRC), 'exec'), g)
out = buf.getvalue()
T = g['T']
res = json.loads((OUTD / 'results.json').read_text())
sus = sorted(set(p for p in opens if not p.endswith(('.py', '.pyc', '.so')) and str(OUTD) not in p and '/proc/' not in p and 'site-packages' not in p
                 and 'dist-packages' not in p and '/usr/lib' not in p and '/usr/local/lib' not in p and '/usr/share' not in p))
o = dict(src_sha256=hashlib.sha256(SRC.read_bytes()).hexdigest(), stdout=out, longtool_STATE_keys=list(T._STATE.keys()),
         suspicious_opens=sus, n_opens=len(opens),
         train_family={k: v for k, v in res['families']['train'].items() if k in ('current_rank_return', 'P3_pp', 'best')},
         s70d8_stock={k: res['cells']['S70_D8']['main']['stock'][k] for k in ('avg_npos', 'stockfrac_mean', 'sat_idle_frac_mean', 'win_rate')},
         cash_label=res['cells']['S70_D10_CASH']['vs_current']['label'], costx2_verdict=res['sensitivity']['costx2_20paths']['verdict'],
         spearman_train=res['orig_s47']['spearman_return_orig_vs_long_train'], n_runs=res['n_runs'])
(M / 'dry_repro.json').write_text(json.dumps(o, ensure_ascii=False, indent=1))
shutil.rmtree(OUTD)
print(out)
print(json.dumps({k: v for k, v in o.items() if k != 'stdout'}, ensure_ascii=False, indent=1))
