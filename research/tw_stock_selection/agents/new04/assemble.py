#!/usr/bin/env python3
"""把 evlib_src.py 中的 #@@VERBATIM:名稱 換成 uslib_orig_copy.py 對應函式的原文（逐字），輸出 evlib.py。python3 -I -B assemble.py"""
import ast
from pathlib import Path
H = Path(__file__).resolve().parent
src = (H / 'uslib_orig_copy.py').read_text()
lines = src.splitlines(keepends=True)
tree = ast.parse(src)
seg = {}
for n in tree.body:
    if isinstance(n, ast.FunctionDef):
        seg[n.name] = ''.join(lines[n.lineno - 1:n.end_lineno])
out = []
for ln in (H / 'evlib_src.py').read_text().splitlines(keepends=True):
    if ln.startswith('#@@VERBATIM:'):
        names = ln.strip().split(':', 1)[1].split(',')
        out.append('# ---- 以下逐字複製自 uslib_orig_copy.py：' + '、'.join(names) + '\n')
        out.append('\n\n'.join(seg[k] for k in names))
        out.append('# ---- 逐字複製結束\n')
    else:
        out.append(ln)
(H / 'evlib.py').write_text(''.join(out))
print('ok', len(out))
