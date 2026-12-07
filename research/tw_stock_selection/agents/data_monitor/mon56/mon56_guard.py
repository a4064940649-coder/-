#!/usr/bin/env python3
"""MON-56：D14 import 防護（只擋會遮蔽的檔）的誤擋／漏擋。不在任何他組目錄建檔：把 fwdv5lib.GUARD_DIRS 暫時換成 scratchpad 內的複製目錄，
在其中放檔後直接呼叫 import_guard()（程式邏輯與正式相同，只換掃描目錄）。另以真實 repo 統計「研究程式檔名落在遮蔽名稱集合」的基準率。
python3 -I -B -W ignore mon56_guard.py → guard_results.csv（stdout 另存 guard_stdout.txt）。"""
import sys, csv, os, shutil, importlib.util, subprocess
from pathlib import Path

sys.pycache_prefix = '/nonexistent/mon56_no_pyc'
RS = Path('/home/user/-/research/tw_stock_selection')
AG = RS / 'agents'; MIX5 = AG / 'mix05'; FWD = MIX5 / 'forward'
OUT = Path(__file__).resolve().parent
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon56/guard')
if SCR.exists():
    shutil.rmtree(SCR)
SCR.mkdir(parents=True)
_s = importlib.util.spec_from_file_location('fwdv5lib', str(FWD / 'v5' / 'fwdv5lib.py')); F = importlib.util.module_from_spec(_s)
sys.modules['fwdv5lib'] = F; _s.loader.exec_module(F)
RES = []


def rec(i, what, expect, got, defect, detail):
    RES.append(dict(id=i, attack=what, expect=expect, observed=got, defect=bool(defect), detail=str(detail).replace('\n', ' ｜ ')[:1500]))
    print(f"[{'★缺陷' if defect else '通過／防住'}] {i} {what} → {got}；{str(detail)[:400]}", flush=True)


sys.pycache_prefix = '/nonexistent/mon56_no_pyc'
# R0：真實 repo 現況
try:
    n = F.import_guard()
    rec('D14-0', '真實 repo 現況 import_guard()（登錄目錄 6 個）', 'rc0', f'通過（掃描 {n} 檔）', False, '')
except F.Refused as e:
    rec('D14-0', '真實 repo 現況 import_guard()', 'rc0', '拒', True, str(e))
sn = F.shadow_names()
# 基準率：agents/ 下所有 .py 檔名（stem）中，會被視為遮蔽名稱者
allpy = [p for p in AG.rglob('*.py') if '/test_v' not in str(p)]
hits = sorted({p.stem for p in allpy if p.stem in sn and p.stem not in F.MODULES})
hitp = [str(p.relative_to(AG)) for p in allpy if p.stem in hits][:40]
rec('D14-1', f'基準率：agents/ 下 {len(allpy)} 支 .py 中，檔名屬遮蔽名稱集合（標準庫／已安裝套件／凍結程式 import 名）者', '低（若為常見研究檔名 → 誤擋風險）',
    f'{len(hitp)} 支、{len(hits)} 種名稱', len(hitp) > 5, f'名稱 {hits}；例 {hitp[:25]}')
generic = [x for x in ('calendar', 'signal', 'profile', 'trace', 'code', 'select', 'token', 'types', 'test', 'tests', 'utils', 'config', 'report', 'plot', 'data',
                       'common', 'helpers', 'build', 'check', 'main', 'run', 'util', 'stats', 'features', 'backtest', 'scripts', 'docs', 'tools', 'io', 'platform', 'parser',
                       'cmd', 'site', 'graphlib', 'numbers', 'random', 'queue', 'copy', 'html', 'inspect', 'dis', 'this', 'string', 'secrets', 'fractions', 'statistics')
           if x in sn]
rec('D14-2', '常見研究檔名中屬遮蔽名稱者（放進 swing02／long_base_v3／o_ext_canslim_xs 即 rc5）', '資訊', f'{len(generic)} 個', False, generic)
# 以 scratchpad 目錄取代 GUARD_DIRS 做攻擊
G = SCR / 'swing02_copy'; G.mkdir()
F.GUARD_DIRS = (G,)


def guard_try(files=(), dirs=()):
    for d in G.iterdir():
        shutil.rmtree(d) if d.is_dir() and not d.is_symlink() else d.unlink()
    for name, body in files:
        p = G / name
        if body == '@symlink':
            os.symlink('/etc/hostname', p)
        else:
            p.write_text(body)
    for d, init in dirs:
        (G / d).mkdir()
        if init:
            (G / d / '__init__.py').write_text('')
    try:
        F.import_guard(); return 'pass', ''
    except F.Refused as e:
        return 'rc5', str(e)


cases = [('D14-3', '他組新增無關研究檔 run2.py／s200_backtest.py', [('run2.py', ''), ('s200_backtest.py', '')], [], 'pass'),
         ('D14-4', '新增 calendar.py（常見研究檔名，與標準庫同名）', [('calendar.py', '')], [], 'rc5'),
         ('D14-5', '新增 numpy.py（遮蔽已安裝套件）', [('numpy.py', '')], [], 'rc5'),
         ('D14-6', '新增 numpy.cpython-313-x86_64-linux-gnu.so', [('numpy.cpython-313-x86_64-linux-gnu.so', '')], [], 'rc5'),
         ('D14-7', '新增 套件資料夾 pandas/（含 __init__.py）', [], [('pandas', True)], 'rc5'),
         ('D14-8', '新增 命名空間資料夾 pandas/（無 __init__）', [], [('pandas', False)], 'pass(安全：已安裝的一般套件優先)'),
         ('D14-9', '新增 符號連結 swinglib2.py → 外部', [('swinglib2.py', '@symlink')], [], 'pass(名稱不遮蔽)')]
import pkgutil
opt = [m for m in ('bottleneck', 'numexpr', 'pyarrow', 'fastparquet', 'zstandard', 'scipy', 'numba', 'tables', 'xlrd', 'openpyxl', 'matplotlib', 'pytz', 'dateutil',
                   'tzdata', 'fsspec', 'sqlalchemy', 'lxml', 'html5lib', 'bs4', 'jinja2', 'psycopg2', 'pymysql', 'odf', 'pyxlsb', 'python_calamine', 's3fs', 'gcsfs')
       if m not in sn]
cases.append(('D14-10', f'新增 pandas 選用依賴名稱（未安裝、不在遮蔽集合）{opt[:3]} 的 .py', [(f'{opt[0]}.py', '')] if opt else [], [], '理想 rc5／實際取決於載入時是否 import'))
for cid, what, fs, ds, exp in cases:
    got, msg = guard_try(fs, ds)
    defect = (exp == 'pass' and got != 'pass') or (exp == 'rc5' and got != 'rc5')
    rec(cid, what, exp, got, defect, msg[:300])
# D14-11：未安裝的選用依賴在 frozen 載入窗口中是否會被 import（若會，D14-10 為漏擋）
probe = SCR / 'probe.py'
probe.write_text(f'''import sys
sys.pycache_prefix = "/nonexistent/mon56_no_pyc"
import importlib.util
s = importlib.util.spec_from_file_location("fwdv5lib", "{FWD / 'v5' / 'fwdv5lib.py'}"); F = importlib.util.module_from_spec(s); sys.modules["fwdv5lib"] = F; s.loader.exec_module(F)
seen = []
class Finder:
    def find_spec(self, name, path=None, target=None):
        seen.append((name, list(sys.path)[:4])); return None
sys.meta_path.insert(0, Finder())
F.load_frozen("forward_eval")
top = sorted({{n.split('.')[0] for n, p in seen if '.' not in n}})
print("IMPORTS_DURING_FROZEN_LOAD", top)
print("NOT_IN_SN", sorted(set(top) - F.shadow_names()))
''')
p = subprocess.run(['python3', '-I', '-B', '-W', 'ignore', str(probe)], capture_output=True, text=True, cwd=str(SCR))
lines = [l for l in p.stdout.splitlines() if l.startswith(('IMPORTS', 'NOT_IN'))]
nis = next((l for l in lines if l.startswith('NOT_IN')), 'NOT_IN_SN ?')
rec('D14-11', '凍結模組載入窗口（sys.path 暫含 swing02／long_base_v3 等）中被搜尋、卻不在遮蔽集合的頂層名稱', '應為空（否則可在登錄目錄放同名 .py 遮蔽）',
    nis[:200], nis.strip() not in ('NOT_IN_SN []',), ' ｜ '.join(lines)[:1200] + p.stderr[-300:])
with open(OUT / 'guard_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(RES[0])); w.writeheader(); w.writerows(RES)
print(f'完成：缺陷 {sum(r["defect"] for r in RES)}／{len(RES)}')
