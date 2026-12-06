#!/usr/bin/env python3
"""MON-53 任務 1：凍結檔 sha 核對＋forward/ 快照（自寫；只讀）。python3 -I -B mon53_integrity.py <標籤 before|after>
- CODE.sha256、PREREG.sha256、CODE_v2.sha256 每一列 vs 現檔；mix04 原檔 vs 複製檔；
- agents/mix05/forward/ 全部檔（遞迴）sha256＋mtime_ns → forward_snapshot_<標籤>.csv；
- v2 程式靜態檢查：是否定義任何規則函式／常數（regime、權重、成本、E/K 門檻），或改寫凍結模組屬性（除 loader 三常數與合成測試用 END）。"""
import sys, re, hashlib, ast
from pathlib import Path
import pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
MIX5 = RS / 'agents/mix05'
FWD = MIX5 / 'forward'
OUT = RS / 'agents/data_monitor/mon53'
tag = sys.argv[1] if len(sys.argv) > 1 else 'x'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()


def check_list(fn, base):
    res = []
    for ln in Path(fn).read_text(encoding='utf-8').splitlines():
        s = ln.strip()
        if not s or s.startswith('#'):
            # 註解列中的 sha 也核對（CODE.sha256 註解記 swinglib 等）
            for h, f in re.findall(r'([0-9a-f]{64})\s+(\S+)', s):
                p = (base / f)
                res.append((Path(fn).name, f, h[:16], sha(p)[:16] if p.exists() else 'MISSING', p.exists() and sha(p) == h, 'comment'))
            continue
        h, f = s.split()[:2]
        p = base / f
        res.append((Path(fn).name, f, h[:16], sha(p)[:16] if p.exists() else 'MISSING', p.exists() and sha(p) == h, 'entry'))
    return res


rows = []
rows += check_list(MIX5 / 'CODE.sha256', MIX5)
rows += check_list(FWD / 'CODE_v2.sha256', MIX5)
pr = (MIX5 / 'PREREG.sha256').read_text().split()[0]
rows.append(('PREREG.sha256', 'PREREG.txt', pr[:16], sha(MIX5 / 'PREREG.txt')[:16], pr == sha(MIX5 / 'PREREG.txt'), 'entry'))
for a, b in (('agents/mix04/mix04lib.py', 'agents/mix05/mix04lib_copy.py'), ('agents/mix04/mix02_mixlib_copy.py', 'agents/mix05/mix02_mixlib_copy.py')):
    rows.append(('cmp', f'{a} vs {b}', sha(RS / a)[:16], sha(RS / b)[:16], sha(RS / a) == sha(RS / b), 'copy'))
# CODE.sha256 與 CODE_v2.sha256 共同列是否一致
c1 = {l.split()[1]: l.split()[0] for l in (MIX5 / 'CODE.sha256').read_text().splitlines() if l.strip() and not l.startswith('#')}
c2 = {l.split()[1]: l.split()[0] for l in (FWD / 'CODE_v2.sha256').read_text().splitlines() if l.strip() and not l.startswith('#')}
for k in sorted(set(c1) & set(c2)):
    rows.append(('CODE∩CODE_v2', k, c1[k][:16], c2[k][:16], c1[k] == c2[k], 'cross'))
df = pd.DataFrame(rows, columns=['list', 'file', 'registered', 'current', 'ok', 'kind'])
if tag == 'before':
    df.to_csv(OUT / 'integrity_sha.csv', index=False)
print(df.to_string(index=False))
print(f'全部相符：{bool(df.ok.all())}（{len(df)} 列）')

snap = []
for p in sorted(FWD.rglob('*')):
    if p.is_file():
        st = p.stat()
        snap.append(dict(path=str(p.relative_to(MIX5)), sha256=sha(p), size=st.st_size, mtime_ns=st.st_mtime_ns))
sd = pd.DataFrame(snap)
sd.to_csv(OUT / f'forward_snapshot_{tag}.csv', index=False)
top = sd[~sd.path.str.contains('/test_v2/')]
print(f'forward/ 檔數 {len(sd)}（頂層 {len(top)}）：')
print(top[['path', 'sha256', 'mtime_ns']].assign(sha256=top.sha256.str[:16]).to_string(index=False))

# 靜態檢查 v2 程式
print('\n靜態檢查（v2 程式對凍結模組的屬性指派、規則常數）：')
for fn in ('fwdv2lib.py', 'loader_v2.py', 'monthly_check_v2.py', 'forward_eval_v2.py', 'picks_snapshot.py', 'acceptance_check.py'):
    tree = ast.parse((FWD / fn).read_text(encoding='utf-8'))
    assigns = []
    for node in ast.walk(tree):
        tg = node.targets if isinstance(node, ast.Assign) else ([node.target] if isinstance(node, (ast.AugAssign, ast.AnnAssign)) else [])
        for t in tg:
            for x in (t.elts if isinstance(t, ast.Tuple) else [t]):
                if isinstance(x, ast.Attribute):
                    assigns.append(ast.unparse(x))
    nums = sorted(set(re.findall(r'(?<![\w.])(0\.10|0\.05|-0\.15|0\.15|400|200|60|261|245)(?![\w.])', (FWD / fn).read_text())))
    print(f'  {fn}：屬性指派 {sorted(set(assigns))}；規則相關數字字面 {nums}')
