#!/usr/bin/env python3
"""MON-38 m01：uslib.py 宣稱「原樣保留」的函式與 swing02 原檔逐字比對（AST 原始碼字串），並檢查兩檔模組層級是否有讀檔動作。python3 -I -B"""
import ast, sys
from pathlib import Path
H = Path(__file__).resolve().parent.parent
def funcs(p):
    src = Path(p).read_text(encoding='utf-8'); t = ast.parse(src)
    out = {}; top = []
    for n in t.body:
        if isinstance(n, ast.FunctionDef):
            out[n.name] = ast.get_source_segment(src, n)
        elif not isinstance(n, (ast.Import, ast.ImportFrom)):
            top.append(ast.get_source_segment(src, n)[:90].replace('\n', ' '))
    return out, top
a, ta = funcs(H / 'uslib.py'); b, tb = funcs(H / 'swinglib_orig_copy.py')
keep = ['tick', 'etf_tick', 'limits', 'roll_sum', 'roll_mean', 'roll_max', 'shift', 'load_prices', 'finish_prices', 'load_e50', '_read_parquets', 'to_panel',
        'load_lists', 'load_surge', 'synth_surge', 'universe', 'simulate', '_bounds', 'win', 'bears', 'yearly', 'trade_stats', 'cell_report']
for k in keep:
    print(f'{k:16s}', '原檔有' if k in b else '原檔無', '逐字相同' if (k in b and a.get(k) == b.get(k)) else '不同')
print('uslib 新增函式：', sorted(set(a) - set(b)))
print('uslib 模組層級非 def 敘述：'); [print('   ', x) for x in ta]
