#!/usr/bin/env python3
"""MON-31：重現 run_long_s45.py --dry（A2c）。不改原檔：讀原始碼，只把 OUTDIR 換到 monitor/dry_out，再 exec。
用 sys.addaudithook 記錄所有 open() 的檔案，確認乾跑沒有讀任何真實資料（面板快取、淨值檔、原題 results.json）。python3 -I -B dry_repro.py"""
import sys, json
from pathlib import Path
HERE = Path(__file__).resolve().parent; S45 = HERE.parent
OPENED = []
def hook(ev, args):
    if ev == 'open' and args and isinstance(args[0], (str, bytes, Path)):
        OPENED.append(str(args[0]))
sys.addaudithook(hook)
src = (S45 / 'run_long_s45.py').read_text()
old = "Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/long_s45_dry')"
assert src.count(old) == 1
src = src.replace(old, repr(str(HERE / 'dry_out')).join(['Path(', ')']))
sys.argv = [str(S45 / 'run_long_s45.py'), '--dry']
g = {'__name__': '__main__', '__file__': str(S45 / 'run_long_s45.py')}
exec(compile(src, 'run_long_s45.py(dry,MON-31)', 'exec'), g)
T = g['T']
susp = sorted(set(p for p in OPENED if not p.endswith(('.py', '.pyc', '.so')) and '/lib/python' not in p and 'site-packages' not in p
                  and '/dry_out' not in p and not p.startswith(('/proc', '/dev', '/etc', '/usr'))))
r = json.loads((HERE / 'dry_out' / 'results.json').read_text())
o = dict(panel_loaded=('P' in T._STATE), state_keys=sorted(map(str, T._STATE.keys())), non_code_files_opened=susp,
         acceptance_finals={k: r['acceptance'][k]['final'] for k in ('A0_v3_strict', 'A0_v3_x2', 'A0_v2_strict')},
         acceptance_ntrades={k: r['acceptance'][k]['n_trades'] for k in ('A0_v3_strict', 'A0_v3_x2', 'A0_v2_strict')},
         n_days=r['acceptance']['A0_v3_strict']['n_days'], ok=r['acceptance']['ok'], verdict=r['verdict'], n_runs=r['n_runs'],
         cap_grade_current=r['cells']['A1000_P10']['capacity_grade'])
(HERE / 'dry_repro.json').write_text(json.dumps(o, ensure_ascii=False, indent=1))
print(json.dumps(o, ensure_ascii=False))
