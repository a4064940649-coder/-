#!/usr/bin/env python3
"""MON-GOV07-PRE 對抗檢查（二）：只在合成資料（synth_gen.py 產生）上執行進入點，測受審程式對下列情境的反應。不讀任何真實資料檔。
  X0 基準：simple 包、止日 2027-04-16、快照模式。
  X1 位元組碼投毒：引擎複本 13 檔原樣（sha 相符），另在 __pycache__ 放一個由改過的 s10lib 編出、檔頭時間與大小對得上原始檔的 .pyc。
  X2 組裝後竄改輸入：ASSEMBLY.json 寫完之後改 etf_0050_tr.csv 一個值。
  X3 止日早於基準包止日（歷史重播 H1／H3 的型態）：fwd_inputs 能否組裝。
  X4 基期起算而不給 --rev-mode：是否靜默用單一檔模式。
  X5 引擎目錄內多一個與標準庫同名的檔（csv.py）：是否被擋。
  X6 以 -O 執行（assert 被拿掉）：結果是否仍相同（只確認不影響正常路徑）。
用法：python3 -I -B pre_engine_adversarial.py <暫存目錄>"""
import sys, os, json, shutil, subprocess, hashlib, importlib.util, importlib._bootstrap_external as be
from pathlib import Path
HERE = Path(__file__).resolve().parent; AG = HERE.parent; GC = AG / 'gov07_confirm'
sys.path.insert(0, str(GC))
import forward_entry
S = Path(sys.argv[1])
if S.exists(): shutil.rmtree(S)
S.mkdir(parents=True)
PY = [sys.executable, '-I', '-B']
def sh(*cmd):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def entry(tag, work, end, *extra, py=PY):
    o, c = S / f'out_{tag}', S / f'cache_{tag}'
    r = sh(*py, GC / 'forward_entry.py', '--end', end, '--inputs', work, '--out', o, '--cache', c, *extra)
    return dict(rc=r.returncode, stdout=r.stdout.strip()[:200], nav=(sha(o / 'nav.csv')[:16] if (o / 'nav.csv').is_file() else None), out_exists=o.exists())
def assemble(tag, end, pack):
    w = S / f'work_{tag}'
    r = sh(*PY, GC / 'fwd_inputs.py', '--pack', pack, '--end', end, '--work', w)
    return w, dict(rc=r.returncode, stdout=r.stdout.strip()[:200])
res = {}
pack = S / 'pack'
r = sh(*PY, GC / 'synth_gen.py', '--out', pack, '--seed', '20261220', '--profile', 'simple'); assert r.returncode == 0, r.stderr[-300:]
END = '2027-04-16'
w0, a0 = assemble('x0', END, pack); assert a0['rc'] == 0, a0
res['X0_baseline'] = entry('x0', w0, END, '--rev-mode', 'snapshots')
# X1
eng = S / 'engine_copy'
for _, rel, _ in forward_entry.FIRST_LAYER:
    (eng / rel).parent.mkdir(parents=True, exist_ok=True); shutil.copy2(AG / rel, eng / rel)
res['X1a_engine_copy_clean'] = entry('x1a', w0, END, '--rev-mode', 'snapshots', '--engine-root', eng)
src = eng / 's10_exit_details' / 's10lib.py'
txt = src.read_text(encoding='utf-8'); old = "xs = cost['xslip'] * cm"; assert txt.count(old) == 1
code = compile(txt.replace(old, "xs = 0.0 * cm"), str(src), 'exec')                 # 滑價改成 0（規則改動）
st = src.stat()
pyc = Path(importlib.util.cache_from_source(str(src))); pyc.parent.mkdir(exist_ok=True)
pyc.write_bytes(be._code_to_timestamp_pyc(code, int(st.st_mtime), st.st_size))
res['X1b_poisoned_pyc'] = entry('x1b', w0, END, '--rev-mode', 'snapshots', '--engine-root', eng)
res['X1b_first_layer_sha_still_ok'] = forward_entry.verify_first_layer(eng) == []
pyc.unlink()
# X5
(eng / 's4_e3_purity' / 'csv.py').write_text('raise SystemExit(0)\n')
res['X5_rogue_stdlib_name_in_engine_dir'] = entry('x5', w0, END, '--rev-mode', 'snapshots', '--engine-root', eng)
shutil.rmtree(eng)
# X2
w2, _ = assemble('x2', END, pack)
f = w2 / 'etf_0050_tr.csv'; L = f.read_text().split('\n'); i = max(k for k, x in enumerate(L) if x.startswith('2027-03-'))
d, v = L[i].split(','); L[i] = f'{d},{float(v) * 1.01!r}'; f.write_text('\n'.join(L))
res['X2_tamper_after_assembly'] = entry('x2', w2, END, '--rev-mode', 'snapshots')
# X3
for e in ('2026-12-30', '2026-10-22', '2026-06-30'):
    w3, a3 = assemble('x3_' + e, e, pack); res['X3_assemble_end_' + e] = a3
    if a3['rc'] == 0:
        res['X3_entry_end_' + e] = entry('x3_' + e, w3, e, '--start', '2025-07-01')
# X4
res['X4_base_start_default_rev_mode'] = entry('x4', w0, END)
ov = S / 'out_x4' / 'OVERRIDES.json'
if ov.is_file(): res['X4_rev_mode_recorded'] = json.loads(ov.read_text())['rev_mode']
# X6
res['X6_python_O'] = entry('x6', w0, END, '--rev-mode', 'snapshots', py=[sys.executable, '-I', '-B', '-O'])
print(json.dumps(res, ensure_ascii=False, indent=1))
