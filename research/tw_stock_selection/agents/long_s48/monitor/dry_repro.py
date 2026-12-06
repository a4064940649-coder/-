#!/usr/bin/env python3
"""MON-35：重現 LONG-S48 乾跑（A2c）。讀 run_long_s48.py 原始碼（不改原檔），只把乾跑輸出夾 H / 'dry' 換成 monitor/dry_out，
以 __file__＝原檔路徑 exec；sys.argv＝['run_long_s48.py','--dry']。sys.addaudithook 記錄所有 open()；檢查 longtool._STATE（面板是否載入）。
再與研究員保留的 dry/results.json、dry/run_log.txt 比對（亂數種子固定應逐位相同，時間欄除外）。輸出 dry_repro.json；dry_out/ 跑完刪除（本監控員自己的檔）。"""
import sys, json, io, shutil, contextlib, hashlib, re
from pathlib import Path
M = Path(__file__).resolve().parent
SRC = M.parent / 'run_long_s48.py'
OUTD = M / 'dry_out'
opens = []
def hook(ev, args):
    if ev == 'open':
        p = args[0]
        if isinstance(p, (str, bytes, Path)):
            opens.append(str(p))
sys.addaudithook(hook)
src = SRC.read_text()
old = "OUTDIR = H / 'dry'"
assert src.count(old) == 1
src2 = src.replace(old, f"OUTDIR = __import__('pathlib').Path({str(OUTD)!r})")
sys.argv = ['run_long_s48.py', '--dry']
buf = io.StringIO()
g = {'__name__': '__main__', '__file__': str(SRC)}
with contextlib.redirect_stdout(buf):
    exec(compile(src2, str(SRC), 'exec'), g)
out = buf.getvalue()
T = g['T']
mine = json.loads((OUTD / 'results.json').read_text())
theirs = json.loads((M.parent / 'dry' / 'results.json').read_text())
def strip(d):
    d = dict(d); d.pop('meta', None); return d
diff_keys = [k for k in set(mine) | set(theirs) if k != 'meta' and json.dumps(mine.get(k), sort_keys=True, default=str) != json.dumps(theirs.get(k), sort_keys=True, default=str)]
log_mine = re.sub(r'\d+s \d+ MB', '', (OUTD / 'run_log.txt').read_text()); log_theirs = re.sub(r'\d+s \d+ MB', '', (M.parent / 'dry' / 'run_log.txt').read_text())
log_mine = re.sub(r'\d{4}-\d\d-\d\dT[\d:]+Z', 'TS', log_mine); log_theirs = re.sub(r'\d{4}-\d\d-\d\dT[\d:]+Z', 'TS', log_theirs)
log_mine = re.sub(r'"runtime_s": [\d.]+|"maxrss_mb": \d+', '', log_mine); log_theirs = re.sub(r'"runtime_s": [\d.]+|"maxrss_mb": \d+', '', log_theirs)
sus = sorted(set(p for p in opens if not p.endswith(('.py', '.pyc', '.so')) and str(OUTD) not in p and '/proc/' not in p and 'site-packages' not in p
                 and 'dist-packages' not in p and '/usr/lib' not in p and '/usr/local/lib' not in p and '/usr/share' not in p))
o = dict(src_sha256=hashlib.sha256(SRC.read_bytes()).hexdigest(), stdout=out, longtool_STATE_keys=list(T._STATE.keys()), suspicious_opens=sus, n_opens=len(opens),
         results_keys_differing_vs_researcher_dry=sorted(diff_keys), run_log_equal_except_time=bool(log_mine == log_theirs),
         dry_acceptance_finals={k: v.get('final') for k, v in mine['acceptance'].items() if isinstance(v, dict) and 'final' in v},
         dry_verdict=mine['verdict'])
(M / 'dry_repro.json').write_text(json.dumps(o, ensure_ascii=False, indent=1))
shutil.rmtree(OUTD)
print(json.dumps({k: v for k, v in o.items() if k != 'stdout'}, ensure_ascii=False, indent=1))
