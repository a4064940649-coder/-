#!/usr/bin/env python3
"""MON 核對 M1～M9（D-209 ⑦）對抗檢查（二）：只在合成資料（synth_gen.py）上執行進入點。不讀任何真實資料檔。
重跑預審的 X1～X6，另加：X2b 改日 K 倉庫的 HEAD、X2c 改 git 物件內容（物件名稱不變）、X3 用 full 包、X4b 起始日限制、X5b 其他同名檔、X7 改 ASSEMBLY.json。
用法：python3 -I -B m1m9_engine_adversarial.py <暫存目錄>"""
import sys, os, json, shutil, subprocess, hashlib, zlib, importlib.util, importlib._bootstrap_external as be
from pathlib import Path
HERE = Path(__file__).resolve().parent; AG = HERE.parent; GC = AG / 'gov07_confirm'
sys.path.insert(0, str(GC))
import forward_entry
S = Path(sys.argv[1])
if S.exists(): shutil.rmtree(S)
S.mkdir(parents=True)
PY = [sys.executable, '-I', '-B']
def sh(*cmd): return subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def entry(tag, work, end, *extra, py=PY):
    o, c = S / f'out_{tag}', S / f'cache_{tag}'
    r = sh(*py, GC / 'forward_entry.py', '--end', end, '--inputs', work, '--out', o, '--cache', c, *extra)
    return dict(rc=r.returncode, stdout=r.stdout.strip()[:160], nav=(sha(o / 'nav.csv')[:16] if (o / 'nav.csv').is_file() else None), out_exists=o.exists(), cache_exists=c.exists())
def assemble(tag, end, pack):
    w = S / f'work_{tag}'
    r = sh(*PY, GC / 'fwd_inputs.py', '--pack', pack, '--end', end, '--work', w)
    return w, dict(rc=r.returncode, stdout=r.stdout.strip()[:160])
def git(repo, *a, inp=None):
    return subprocess.run(['git', '-C', str(repo), *a], capture_output=True, input=inp, env=dict(PATH=os.environ.get('PATH', '/usr/bin:/bin'), GIT_NO_LAZY_FETCH='1',
                          GIT_AUTHOR_NAME='x', GIT_AUTHOR_EMAIL='x@invalid', GIT_COMMITTER_NAME='x', GIT_COMMITTER_EMAIL='x@invalid')).stdout
res = {}
pack = S / 'pack'; packf = S / 'pack_full'
assert sh(*PY, GC / 'synth_gen.py', '--out', pack, '--seed', '20261220', '--profile', 'simple').returncode == 0
assert sh(*PY, GC / 'synth_gen.py', '--out', packf, '--seed', '20261220', '--profile', 'full').returncode == 0
END = '2027-04-16'
w0, a0 = assemble('x0', END, pack); assert a0['rc'] == 0, a0
res['X0_baseline'] = entry('x0', w0, END)
eng = S / 'engine_copy'
for _, rel, _ in forward_entry.FIRST_LAYER:
    (eng / rel).parent.mkdir(parents=True, exist_ok=True); shutil.copy2(AG / rel, eng / rel)
res['X1a_engine_copy_clean'] = entry('x1a', w0, END, '--engine-root', eng)
src = eng / 's10_exit_details' / 's10lib.py'
txt = src.read_text(encoding='utf-8'); old = "xs = cost['xslip'] * cm"; assert txt.count(old) == 1
code = compile(txt.replace(old, "xs = 0.0 * cm"), str(src), 'exec'); st = src.stat()
pyc = Path(importlib.util.cache_from_source(str(src))); pyc.parent.mkdir(exist_ok=True)
pyc.write_bytes(be._code_to_timestamp_pyc(code, int(st.st_mtime), st.st_size))
res['X1b_poisoned_pyc'] = entry('x1b', w0, END, '--engine-root', eng)
pyc.unlink()
(eng / 's4_e3_purity' / 'csv.py').write_text('raise SystemExit(0)\n')
res['X5_rogue_csv_py'] = entry('x5', w0, END, '--engine-root', eng)
(eng / 's4_e3_purity' / 'csv.py').unlink()
for nm in ('bz2', 'lzma', 'zipfile', 'tarfile', 'mmap', 'tokenize', 'zoneinfo', 'gzip', 'calendar', 'shutil'):
    (eng / 's19_xq_threshold' / f'{nm}.py').write_text('raise RuntimeError("rogue %s")\n' % nm)
res['X5b_rogue_other_stdlib_names'] = entry('x5b', w0, END, '--engine-root', eng)
shutil.rmtree(eng)
w2, _ = assemble('x2', END, pack)
f = w2 / 'etf_0050_tr.csv'; L = f.read_text().split('\n'); i = max(k for k, x in enumerate(L) if x.startswith('2027-03-'))
d, v = L[i].split(','); L[i] = f'{d},{float(v) * 1.01!r}'; f.write_text('\n'.join(L))
res['X2_tamper_file_after_assembly'] = entry('x2', w2, END)
w2b, _ = assemble('x2b', END, pack); repo = w2b / 'daily_repo'
ls = git(repo, 'ls-tree', 'HEAD', 'data/universe/daily/').decode().strip().split('\n')
t = git(repo, 'mktree', inp=('\n'.join(x.replace('data/universe/daily/', '') for x in ls[:-2] + ls[-1:]) + '\n').encode()).decode().strip()   # 抽掉倒數第二天
for sub in ('daily', 'universe', 'data'):
    t = git(repo, 'mktree', inp=f'040000 tree {t}\t{sub}\n'.encode()).decode().strip()
c = git(repo, 'commit-tree', t, '-m', 'x').decode().strip(); git(repo, 'update-ref', 'refs/heads/main', c)
res['X2b_tamper_repo_head'] = entry('x2b', w2b, END)
w2c, _ = assemble('x2c', END, pack); repo = w2c / 'daily_repo'
line = [x for x in git(repo, 'ls-tree', 'HEAD', 'data/universe/daily/').decode().strip().split('\n') if '2027-03-15' in x][0]
bsha = line.split()[2]; obj = repo / 'objects' / bsha[:2] / bsha[2:]
res['X2c_loose_object_exists'] = obj.is_file()
if obj.is_file():
    raw = zlib.decompress(obj.read_bytes()); body = raw.split(b'\0', 1)[1]
    rows = body.decode().split('\n'); k = next(i for i, r in enumerate(rows) if r.split(',')[2:3] == ['0050'])
    fld = rows[k].split(','); fld[8] = repr(round(float(fld[8]) * 1.05, 2)); rows[k] = ','.join(fld)        # 0050 收盤改 5%
    nb = '\n'.join(rows).encode(); os.chmod(obj, 0o644); obj.write_bytes(zlib.compress(b'blob %d\0' % len(nb) + nb))
    res['X2c_tamper_git_object_same_name'] = entry('x2c', w2c, END)
for e in ('2026-10-22', '2026-06-30'):
    w3, a3 = assemble('x3_' + e, e, packf); res['X3_full_assemble_end_' + e] = a3
    if a3['rc'] == 0:
        res['X3_full_entry_end_' + e] = entry('x3_' + e, w3, e, '--start', '2025-07-01', '--rev-mode', 'single')
res['X4_base_start_single_refused'] = entry('x4', w0, END, '--rev-mode', 'single')
res['X4a_base_start_default'] = entry('x4a', w0, END)
w7, _ = assemble('x7', END, pack); aj = json.loads((w7 / 'ASSEMBLY.json').read_text()); aj['synthetic'] = False
(w7 / 'ASSEMBLY.json').write_text(json.dumps(aj, ensure_ascii=False, indent=1, sort_keys=True) + '\n')
res['X4b_nonsynthetic_other_start'] = entry('x4b', w7, END, '--start', '2026-09-01', '--rev-mode', 'single')
res['X4c_nonsynthetic_original_start_value'] = entry('x4c', w7, END, '--start', '2015-07-01', '--rev-mode', 'single')
w8, _ = assemble('x8', END, pack); aj = json.loads((w8 / 'ASSEMBLY.json').read_text())
f = w8 / 'etf_0050_tr.csv'; L = f.read_text().split('\n'); d, v = L[i].split(','); L[i] = f'{d},{float(v) * 1.01!r}'; f.write_text('\n'.join(L))
aj['files']['etf_0050_tr.csv'] = sha(f); (w8 / 'ASSEMBLY.json').write_text(json.dumps(aj, ensure_ascii=False, indent=1, sort_keys=True) + '\n')
res['X7_tamper_file_and_fix_ASSEMBLY_json'] = entry('x8', w8, END)
res['X7_assembly_sha_in_ENV_differs_from_X0'] = (json.loads((S / 'out_x8' / 'ENV.json').read_text())['assembly_sha256'] != json.loads((S / 'out_x0' / 'ENV.json').read_text())['assembly_sha256']) if (S / 'out_x8' / 'ENV.json').is_file() else None
res['X6_python_O'] = entry('x6', w0, END, py=[sys.executable, '-I', '-B', '-O'])
print(json.dumps(res, ensure_ascii=False, indent=1))
