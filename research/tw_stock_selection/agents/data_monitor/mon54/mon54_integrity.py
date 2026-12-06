#!/usr/bin/env python3
"""MON-54 任務 1＋4：sha 核對（CODE_v3／CODE_v2／CODE／PREREG）、凍結與 v2 檔對 git 各 commit 是否未改（唯讀 git show）、
v3 與 v2 的規則函式 AST 比對、v3 程式對凍結模組屬性的指派清單。只讀，不寫 forward/。輸出 integrity_results.csv。
python3 -I -B mon54_integrity.py"""
import ast, csv, hashlib, os, subprocess
from pathlib import Path

RS = Path('/home/user/-/research/tw_stock_selection')
MIX5 = RS / 'agents/mix05'
FWD = MIX5 / 'forward'
OUT = RS / 'agents/data_monitor/mon54'
ROOT = Path('/home/user/-')
RES = []


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def git(*a):
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env['GIT_OPTIONAL_LOCKS'] = '0'
    return subprocess.run(['git', '--no-optional-locks', '-C', str(ROOT), *a], capture_output=True, env=env)


def rec(i, what, ok, detail):
    RES.append(dict(id=i, test=what, ok=ok, detail=str(detail)[:900]))
    print(f"[{'OK' if ok else '★NG'}] {i} {what}：{str(detail)[:300]}")


def manifest(p, base):
    out = {}
    for line in Path(p).read_text(encoding='utf-8').splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith('#'):
            # 註解列中的「xxx：<sha>  <path>」
            parts = s.split()
            for k, w in enumerate(parts):
                if len(w) >= 64 and all(c in '0123456789abcdef' for c in w[-64:]) and k + 1 < len(parts):
                    out[parts[k + 1]] = w[-64:]
            continue
        h, f = s.split()[:2]
        out[f] = h
    return {f: (h, (base / f)) for f, h in out.items()}


# ---------------------------------------------------------------- 1. sha
for name, base in (('forward/CODE_v3.sha256', MIX5), ('forward/CODE_v2.sha256', MIX5), ('CODE.sha256', MIX5)):
    m = manifest(MIX5 / name, base)
    bad = [f for f, (h, p) in m.items() if not p.exists() or sha(p) != h]
    rec(f'I1:{name}', f'{name} 每列 sha＝現檔', not bad, f'{len(m)} 列；不符 {bad}')
pr = (MIX5 / 'PREREG.sha256').read_text().split()[0]
rec('I1:PREREG', 'PREREG.txt＝PREREG.sha256', sha(MIX5 / 'PREREG.txt') == pr, pr[:16])
v3 = manifest(FWD / 'CODE_v3.sha256', MIX5)
v2 = manifest(FWD / 'CODE_v2.sha256', MIX5)
v1 = manifest(MIX5 / 'CODE.sha256', MIX5)
common = sorted((set(v3) & set(v2)) | (set(v3) & set(v1)))
diff = [f for f in common if (f in v2 and v2[f][0] != v3[f][0]) or (f in v1 and v1[f][0] != v3[f][0])]
rec('I1:common', 'CODE_v3 與 CODE_v2／CODE 共同列登記值相同', not diff, f'共同 {len(common)} 列；不同 {diff}')
for f in ('mix04lib_copy.py', 'mix02_mixlib_copy.py'):
    o = RS / 'agents/mix04' / ('mix04lib.py' if f.startswith('mix04') else 'mix02_mixlib_copy.py')
    if o.exists():
        rec(f'I1:{f}', f'{f}＝agents/mix04 原檔', sha(MIX5 / f) == sha(o), o.name)

# ---------------------------------------------------------------- 1b. 對 git 各 commit：凍結／v2 檔逐位元組未改
head = git('log', '-1', '--format=%H').stdout.decode().strip()
commits = git('log', '--format=%H', '-8').stdout.decode().split()
frozen = sorted({p for p in list(v2) + list(v1)} | {'PREREG.txt', 'PREREG.sha256', 'CODE.sha256', 'forward/CODE_v2.sha256', 'forward/FORWARD_SPEC_v2.txt',
                                                   'forward/FORWARD_SPEC.txt', 'nav_hist.csv.gz', 'forward/monthly_check_log.txt', 'forward/selftest_pre_forward.csv'})
for c in commits[:5]:
    bad, n = [], 0
    for f in frozen:
        rel = os.path.normpath(str((MIX5 / f).relative_to(ROOT)) if '..' not in f else os.path.relpath(os.path.normpath(MIX5 / f), ROOT))
        p = git('show', f'{c}:{rel}')
        if p.returncode != 0:
            continue
        n += 1
        if p.stdout != (ROOT / rel).read_bytes():
            bad.append(f)
    rec(f'I2:{c[:8]}', f'凍結／v2 檔在 {c[:8]} 與現檔相同', not bad, f'比 {n} 檔；不同 {bad}')
p = git('diff', '--name-status', 'b3f82215~1', 'b3f82215')
lines = p.stdout.decode('utf-8', 'replace').splitlines()
mod = [x for x in lines if not x.startswith('A')]
rec('I2:b3f8', 'b3f82215（FWD-02）相對其前一 commit 只新增（除 ERRATA、BACKLOG 追加）', all(('ERRATA.txt' in x or 'BACKLOG.md' in x) for x in mod), f'{len(lines)} 檔；非新增 {mod}')
for f in ('research/tw_stock_selection/agents/mix05/ERRATA.txt', 'research/tw_stock_selection/BACKLOG.md'):
    a = git('show', f'b3f82215~1:{f}').stdout; b = git('show', f'b3f82215:{f}').stdout
    rec(f'I2:{Path(f).name}', f'{Path(f).name} 在 b3f82215 只追加', b.startswith(a),
        f'前 {len(a)}B → 後 {len(b)}B；前綴 {b.startswith(a)}')
st = git('status', '--porcelain', '--', 'research/tw_stock_selection/agents/mix05').stdout.decode()
rec('I2:status', 'agents/mix05 工作樹＝HEAD（無未 commit 改動）', st.strip() == '', st[:300] or '乾淨')
head_ok = [f for f in v3 if git('show', f'HEAD:{os.path.relpath(os.path.normpath(MIX5 / f), ROOT)}').stdout != (MIX5 / f).resolve().read_bytes()]
rec('I2:v3commit', 'CODE_v3 登錄檔全部已 commit 且＝HEAD', not head_ok, f'HEAD {head[:12]}；不同 {head_ok}')

# ---------------------------------------------------------------- 4. 規則：AST 比對 v2 ↔ v3 的規則函式；v3 對凍結模組的屬性指派
def funcs(p):
    t = ast.parse(Path(p).read_text(encoding='utf-8'))
    out = {}
    for n in ast.walk(t):
        if isinstance(n, ast.FunctionDef):
            if n.body and isinstance(n.body[0], ast.Expr) and isinstance(getattr(n.body[0], 'value', None), ast.Constant) and isinstance(n.body[0].value.value, str):
                n.body = n.body[1:]          # 去掉 docstring 再比
            out[n.name] = n
    return out


pairs = [('monthly_check_v2.py', 'monthly_check_v3.py', ['execution', 'norm', 'month_rows']),
         ('picks_snapshot.py', 'picks_snapshot_v3.py', ['compute_picks']),
         ('forward_eval_v2.py', 'forward_eval_v3.py', ['finalize', 'check_window', 'keys_for'])]
for a, b, fs in pairs:
    fa, fb = funcs(FWD / a), funcs(FWD / b)
    for fn in fs:
        same = ast.dump(fa[fn]) == ast.dump(fb[fn]) if fn in fa and fn in fb else None
        rec(f'R1:{b}:{fn}', f'{fn}（{a} → {b}）AST 相同（不含 docstring）', same is True, same)
# decide：v3 與 v2 的差異只能在停牌分支
fa, fb = funcs(FWD / 'monthly_check_v2.py')['decide'], funcs(FWD / 'monthly_check_v3.py')['decide']
calls = lambda f: sorted({ast.unparse(n.func) for n in ast.walk(f) if isinstance(n, ast.Call) and ast.unparse(n.func).startswith(('M.', 'F.', 'M.L.'))})
rec('R2:decide', 'decide 呼叫的凍結規則函式（v2 vs v3）', set(calls(fa)) <= set(calls(fb)), f'v2 {calls(fa)}；v3 {calls(fb)}')
# 指派凍結模組屬性
ALIASES = {'M', 'L', 'MX', 'SL', 'FE0', 'LD.M', 'LD.L', 'LD.MX', 'LD.SL', 'MX.SL', 'M.L'}
assigns = []
for f in sorted(FWD.glob('*_v3.py')) + [FWD / 'fwdv3lib.py']:
    t = ast.parse(f.read_text(encoding='utf-8'))
    for n in ast.walk(t):
        tg = n.targets if isinstance(n, ast.Assign) else ([n.target] if isinstance(n, (ast.AugAssign, ast.AnnAssign)) else [])
        for x in tg:
            for y in (x.elts if isinstance(x, ast.Tuple) else [x]):
                if isinstance(y, ast.Attribute):
                    s = ast.unparse(y)
                    if s.rsplit('.', 1)[0] in ALIASES or s.startswith(('np.', 'pd.')):
                        assigns.append(f'{f.name}:{n.lineno}:{s}')
allowed = ('SL.CACHE', 'SL.E50_SPLICED', 'SL.END', 'MX.END', 'MX.SL.END', 'np.load', 'pd.read_parquet')
bad = [a for a in assigns if not a.split(':')[2].endswith(allowed)]
rec('R3:assign', 'v3 程式對凍結模組／numpy／pandas 的屬性指派只限載入層（CACHE、E50_SPLICED、END、np.load 截斷包裝、read_parquet 記錄器）', not bad,
    f'{len(assigns)} 處：{sorted(set(a.split(":")[2] for a in assigns))}；越界 {bad}')
# 規則常數：v3 程式內不得出現 PREREG 的規則數字（200、60 日、權重表）作為自訂邏輯
txt = {f.name: f.read_text(encoding='utf-8') for f in FWD.glob('*_v3.py')}
hits = {n: [k for k in ('rolling(200', 'rolling(60', 'CELLS =', 'CELLS=', 'def regime', 'def target', 'N_PICK = 10') if k in t] for n, t in txt.items()}
rec('R4:consts', 'v3 程式不自訂環境公式／格權重（N_PICK＝10 與 v2 picks_snapshot 相同）', all(set(v) <= {'N_PICK = 10'} for v in hits.values()), hits)

with open(OUT / 'integrity_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=['id', 'test', 'ok', 'detail']); w.writeheader(); w.writerows(RES)
print(f'{sum(r["ok"] is True for r in RES)}/{len(RES)} OK')
