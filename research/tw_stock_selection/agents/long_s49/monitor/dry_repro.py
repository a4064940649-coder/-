#!/usr/bin/env python3
"""MON-36：重現乾跑（A2c）。python3 -I -B dry_repro.py → dry_repro.json（log 追加 dry_repro.log）
讀 run_long_s49.py 原始碼（不改原檔），只把 H（輸出根目錄）換成 monitor/dry_repro、AG 換成 agents 絕對路徑，加 --dry 後 exec；
audit hook 記錄所有 open() 的檔案，確認乾跑沒有讀任何真實資料（面板快取、淨值檔、base_daily、0050、原題 results.json）。
跑完逐檔比對 monitor/dry_repro/dry/ 與研究員保留的 long_s49/dry/（results.json 去掉 meta 時間後比對；run_log 去掉秒數／記憶體後比對）。"""
import sys, json, re, time, gzip, hashlib
from pathlib import Path
HERE = Path(__file__).resolve().parent; S49 = HERE.parent; AG = S49.parent
OUTR = HERE / 'dry_repro'; OUTR.mkdir(exist_ok=True)
LOG = open(HERE / 'dry_repro.log', 'a', encoding='utf-8')
opened = []
def hook(ev, args):
    if ev == 'open' and args and isinstance(args[0], (str, bytes, Path)):
        opened.append(str(args[0]))
src = (S49 / 'run_long_s49.py').read_text(encoding='utf-8')
a1 = "H = Path(__file__).resolve().parent"; a2 = "AG = H.parent"
assert src.count(a1) == 1 and src.count(a2) == 1
src2 = src.replace(a1, f"H = Path({str(OUTR)!r})").replace(a2, f"AG = Path({str(AG)!r})")
(OUTR / 'run_long_s49.py').write_text(src, encoding='utf-8')   # 原檔逐位複製（程式內 code_sha256 要讀）
sys.argv = ['run_long_s49.py', '--dry']
t0 = time.time()
sys.addaudithook(hook)
g = {'__name__': '__main__', '__file__': str(OUTR / 'run_long_s49.py')}
exec(compile(src2, 'run_long_s49.py(dry,MON-36)', 'exec'), g)
rt = time.time() - t0
try:
    g['LOGF'].close()
except Exception:
    pass
mods = sorted(m for m in sys.modules if m in ('longtool', 's75lib', 's10lib', 'cslib', 'stlib'))
data_ext = ('.csv', '.gz', '.npz', '.json', '.parquet', '.pkl', '.feather')
real = [p for p in opened if p.endswith(data_ext) and not p.startswith(str(OUTR)) and '/site-packages/' not in p and '/lib/python' not in p]
D0 = S49 / 'dry'; D1 = OUTR / 'dry'
def strip_meta(p):
    r = json.loads(p.read_text()); r.pop('meta', None); return r
res_same = strip_meta(D0 / 'results.json') == strip_meta(D1 / 'results.json')
norm = lambda s: re.sub(r'\d+s \d+ MB', 'XXs XX MB', re.sub(r'\d{4}-\d\d-\d\dT[\d:]+Z', 'TS', s))
log0 = [norm(x) for x in (D0 / 'run_log.txt').read_text().splitlines()]
log1 = [norm(x) for x in (D1 / 'run_log.txt').read_text().splitlines()]
log_diff = [(i, a, b) for i, (a, b) in enumerate(zip(log0, log1)) if a != b and not a.startswith('done ')]
csv_same = {f: gzip.decompress((D0 / f).read_bytes()) == gzip.decompress((D1 / f).read_bytes()) for f in ('nav_main.csv.gz', 'navs_family.csv.gz')}
o = dict(runtime_s=round(rt, 1), heavy_modules_loaded=mods, n_open=len(opened), real_data_files_opened=real,
         results_json_equal_except_meta=res_same, run_log_lines=[len(log0), len(log1)], run_log_diff_lines=log_diff[:10], csv_decompressed_equal=csv_same,
         dry_results_PREREG_sha=json.loads((D0 / 'results.json').read_text())['PREREG_sha256'], dry_flag=json.loads((D0 / 'results.json').read_text())['dry'],
         researcher_dry_sha256={f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(D0.iterdir())},
         finished=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
(HERE / 'dry_repro.json').write_text(json.dumps(o, ensure_ascii=False, indent=1))
LOG.write(json.dumps(o, ensure_ascii=False) + '\n'); LOG.close()
print(json.dumps({k: v for k, v in o.items() if k != 'researcher_dry_sha256'}, ensure_ascii=False))
