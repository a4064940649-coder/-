#!/usr/bin/env python3
"""S154：重建 S75 連續面板快取（scratchpad/s75/cache_cont）。做法同 S75 v3 的 rebuild_cache.py 第 2～3 步：
原樣執行 ../s75_continuous_2008_2026/build_panel.py，只把它寫 panel_check.json 的位置改到暫存；再與倉庫內 panel_check.json 逐項比對。
不做第 1 步（eng/cache 已存在且為 2,880 列 × 2,142 欄、到 2026-10-30，與當時相同，不覆寫）。不改任何既有檔。"""
import sys, json
from pathlib import Path
import numpy as np
S75 = Path(__file__).resolve().parent.parent / 's75_continuous_2008_2026'
TMP = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75'); TMP.mkdir(parents=True, exist_ok=True)
z = np.load('/tmp/claude-0/-home-user--/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/eng/cache/panel_cs.npz')
assert z['C'].shape == (2880, 2142) and str(z['IDX'][-1])[:10] == '2026-10-30'
del z
src = (S75 / 'build_panel.py').read_text()
a = "HERE = Path(__file__).resolve().parent"; assert src.count(a) == 1
exec(compile(src.replace(a, f"HERE = Path({str(TMP)!r})"), 'build_panel.py', 'exec'), {'__name__': '__main__', '__file__': str(S75 / 'build_panel.py')})
x = json.loads((S75 / 'panel_check.json').read_text()); y = json.loads((TMP / 'panel_check.json').read_text())
for d in (x, y):
    d.pop('runtime_s'); d.pop('maxrss_mb')
dif = [k for k in x if x[k] != y.get(k)]
print('panel_check 與倉庫內相同：', not dif, dif)
sys.exit(0 if not dif else 2)
