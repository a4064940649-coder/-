#!/usr/bin/env python3
"""D-309 ③：重建 scratchpad/s75/cache_cont 與 scratchpad/s154/cache_ext 的衍生面板，並與現有快取逐檔、逐陣列比對。
做法：把 agents/s75_continuous_2008_2026/build_panel.py 與 agents/s154_long_horizon/build_ext.py 原文複製到 <工作資料夾>，只改輸出路徑
（s75：TMP、SRC_IS、panel_check.json；s154：HERE、SRC、OUT、ext_panel_check.json），程式其餘一字不改；官方日 K 快取用 raw/ext_vendor/scratchpad_eng_cache 還原。
用法：python3 -I -B rebuild_s75_s154.py <工作資料夾>"""
import sys, os, subprocess, hashlib, json
from pathlib import Path
import numpy as np
RS = Path(__file__).resolve().parents[2]; W = Path(sys.argv[1]); W.mkdir(parents=True, exist_ok=True)
SCR = '/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad'
E = W / 'eng_restored'; E.mkdir(exist_ok=True)
V = RS / 'raw/ext_vendor/scratchpad_eng_cache'
for f in [l.split(',')[0] for l in (V / 'MANIFEST.csv').read_text().splitlines()[1:]]:
    parts = sorted(V.glob(f + '.part.*'))
    (E / f).write_bytes(b''.join(p.read_bytes() for p in parts) if parts else (V / f).read_bytes())
def copy(src, dst, reps):
    s = (RS / src).read_text(encoding='utf-8')
    for o, n in reps:
        assert s.count(o) == 1, o; s = s.replace(o, n)
    (W / dst).write_text(s, encoding='utf-8')
copy('agents/s75_continuous_2008_2026/build_panel.py', 'build_panel_s75_copy.py', [
    ("TMP = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75')", f"TMP = Path('{W}/s75')"),
    ("SRC_IS = Path('/tmp/claude-0/-home-user--/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/eng/cache')", f"SRC_IS = Path('{E}')"),
    ("(HERE / 'panel_check.json')", "(TMP / 'panel_check.json')")])
copy('agents/s154_long_horizon/build_ext.py', 'build_ext_s154_copy.py', [
    ("HERE = Path(__file__).resolve().parent; RS = HERE.parent.parent", f"HERE = Path('{RS}/agents/s154_long_horizon'); RS = HERE.parent.parent"),
    ("SRC = TMP / 's75' / 'cache_cont'; OUT = TMP / 's154' / 'cache_ext'", f"SRC = Path('{W}/s75/cache_cont'); OUT = Path('{W}/s154/cache_ext')"),
    ("(HERE / 'ext_panel_check.json')", "(OUT / 'ext_panel_check.json')")])
for f in ('build_panel_s75_copy.py', 'build_ext_s154_copy.py'):
    subprocess.run([sys.executable, '-I', '-B', str(W / f)], check=True, stdout=subprocess.DEVNULL)
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
res = {}
for lab, new, ref, fs in (('s75', W / 's75/cache_cont', Path(SCR) / 's75/cache_cont', ('panel_cs.npz', 'innov.npz', 'e50_ohlc.csv')),
                          ('s154', W / 's154/cache_ext', Path(SCR) / 's154/cache_ext', ('panel_cs.npz', 'innov.npz', 'e50_ohlc.csv', 'tw_revenue_ext.csv'))):
    for f in fs:
        e = dict(new=sha(new / f), ref=sha(ref / f) if (ref / f).exists() else None)
        if f.endswith('.npz') and e['ref']:
            x, y = np.load(new / f), np.load(ref / f)
            e['arrays_equal'] = all(x[k].shape == y[k].shape and np.array_equal(x[k], y[k], equal_nan=(x[k].dtype.kind == 'f')) for k in y.files) and sorted(x.files) == sorted(y.files)
        res[f'{lab}/{f}'] = e
print(json.dumps(res, indent=1))
