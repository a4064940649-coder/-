#!/usr/bin/env python3
"""MON-56 任務 1：獨立驗證 v5 規則未改＋完整性（不用 test_v5 的任何腳本）。只用唯讀 git（--no-optional-locks）。
python3 -I -B mon56_integrity_rules.py → integrity_rules_results.csv、integrity_rules_stdout.txt（stdout 以 tee 另存）。"""
import ast, csv, hashlib, subprocess, sys, zlib
from pathlib import Path

ROOT = Path('/home/user/-')
MIX5 = ROOT / 'research/tw_stock_selection/agents/mix05'
FWD = MIX5 / 'forward'
OUT = Path(__file__).resolve().parent
RES = []


def rec(i, what, ok, detail):
    RES.append(dict(id=i, check=what, ok=bool(ok), detail=str(detail)[:1500]))
    print(f"[{'OK' if ok else 'NG'}] {i} {what}：{str(detail)[:400]}", flush=True)


def git(*a, inp=None):
    p = subprocess.run(['/usr/bin/git', '--no-optional-locks', '--no-replace-objects', '-C', str(ROOT), *a], capture_output=True, input=inp)
    return p.stdout


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def blob_id(b):
    return hashlib.sha1(b'blob %d\0' % len(b) + b).hexdigest()


def head_blob(rel):
    """HEAD 中 rel 的 (物件 id, 內容)，內容以 sha1 重算核對物件 id。"""
    line = git('ls-tree', 'HEAD', '--', rel).decode().strip()
    if not line:
        return None, None
    oid = line.split()[2]
    b = git('cat-file', 'blob', oid)
    assert blob_id(b) == oid, f'{rel} 物件 id 重算不符'
    return oid, b


def code_map(p):
    out = {}
    for ln in Path(p).read_text(encoding='utf-8').splitlines():
        if ln.strip() and not ln.startswith('#'):
            h, f = ln.split()[:2]
            out[f] = h
    return out


HEAD = git('rev-parse', 'HEAD').decode().strip()
print(f'HEAD {HEAD}')
# ---------------------------------------------------------------- I：完整性
c5 = code_map(FWD / 'CODE_v5.sha256'); c4 = code_map(FWD / 'CODE_v4.sha256')
rec('I01', 'CODE_v5.sha256 本身＝HEAD blob 且＝c41de9e8 版本', sha(FWD / 'CODE_v5.sha256') == hashlib.sha256(head_blob('research/tw_stock_selection/agents/mix05/forward/CODE_v5.sha256')[1]).hexdigest()
    and git('show', 'c41de9e8:research/tw_stock_selection/agents/mix05/forward/CODE_v5.sha256') == (FWD / 'CODE_v5.sha256').read_bytes(), f'sha {sha(FWD / "CODE_v5.sha256")}')
bad = []
for rel, h in c5.items():
    p = (MIX5 / rel).resolve()
    if not p.exists() or sha(p) != h:
        bad.append(f'{rel} 現檔不符')
        continue
    r = p.relative_to(ROOT).as_posix()
    _, b = head_blob(r)
    if b is None or hashlib.sha256(b).hexdigest() != h:
        bad.append(f'{rel} HEAD 不符')
rec('I02', f'CODE_v5 列出 {len(c5)} 檔：現檔 sha＝登記＝HEAD blob（物件 id 重算）', not bad, bad or 'all ok')
# 註解列中的 SPEC／測試
bad = []
for ln in (FWD / 'CODE_v5.sha256').read_text(encoding='utf-8').splitlines():
    if ln.startswith('# ') and ('：' in ln) and len(ln.split()) >= 3:
        toks = ln.split()
        h, f = toks[-2], toks[-1]
        if len(h) == 64 and all(c in '0123456789abcdef' for c in h):
            if sha(MIX5 / f) != h:
                bad.append(f)
rec('I03', 'CODE_v5 註解列（SPEC_v5、test_v5 程式 14 支）現檔 sha 相符', not bad, bad or 'all ok')
# v5 定版後無任何 commit 觸及 v5／CODE_v5／SPEC_v5／test_v5
log = git('log', '--all', '--format=%H', 'c41de9e8..', '--', 'research/tw_stock_selection/agents/mix05/forward').decode().split()
rec('I04', 'c41de9e8 之後（所有 ref）沒有 commit 觸及 forward/', not log, log or 'none')
st = git('status', '--porcelain', '--untracked-files=all', '--', 'research/tw_stock_selection/agents/mix05').decode()
rec('I05', 'mix05/ 工作樹乾淨（含未追蹤檔）', not st.strip(), st[:300] or 'clean')
# v4 檔自 662a5565 起未變
v4files = ['fwdv4lib.py', 'loader_v4.py', 'monthly_check_v4.py', 'forward_eval_v4.py', 'picks_snapshot_v4.py', 'acceptance_check_v4.py',
           'register_inputs_v4.py', 'CODE_v4.sha256', 'FORWARD_SPEC_v4.txt']
d = git('diff', '--name-only', '662a5565', 'HEAD', '--', *[f'research/tw_stock_selection/agents/mix05/forward/{f}' for f in v4files]).decode().split()
bad = [f for f, h in c4.items() if (MIX5 / f).exists() and sha(MIX5 / f) != h]
rec('I06', 'v4 七支程式＋CODE_v4＋SPEC_v4 自 662a5565 起未變；CODE_v4 列出檔現檔全符', not d and not bad, (d, bad) if (d or bad) else 'ok')
# ---------------------------------------------------------------- F：凍結檔與資料依賴
want = {'PREREG.txt': '57ded5cacd560ca64f2fdbd6712470f5fdf1c894c43a1625407a6fa5b615a5e4',
        '../s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv': '54b94cda4e9aaf96b209b2e1568c20c0e56f57eb809222391b128f39f4c5e4e7',
        'forward/hist_ref_v3.json': '429b5bfb8f28164ab935fc6867967fe4c7fee993c526270313166f1bc524b1bb',
        'nav_hist.csv.gz': '33370507efaebca1fac4ebcf09e02857683f1fe345cbcadc6a3623362a5dc7e3'}
frozen = ['mix05lib.py', 'mix04lib_copy.py', 'mix02_mixlib_copy.py', 'forward_eval.py', '../swing02/swinglib.py', '../o_ext_canslim_xs/cslib.py', '../long_base_v3/longlib.py']
c1 = code_map(MIX5 / 'CODE.sha256')
c3 = code_map(FWD / 'CODE_v3.sha256'); c2 = code_map(FWD / 'CODE_v2.sha256')
bad = []
for f, h in want.items():
    for nm, cm in (('v5', c5), ('v4', c4)):
        if cm.get(f) != h:
            bad.append(f'{nm}:{f}')
    if sha(MIX5 / f) != h:
        bad.append(f'現檔:{f}')
prereg_reg = (MIX5 / 'PREREG.sha256').read_text().split()[0]
rec('F01', 'PREREG 57ded5ca／e50_spliced 54b94cda／hist_ref_v3 429b5bfb／nav_hist 33370507：現檔＝CODE_v5＝CODE_v4＝任務單值；PREREG.sha256 相符',
    not bad and prereg_reg == want['PREREG.txt'], bad or 'ok')
bad = []
for f in frozen:
    vals = {nm: cm.get(f) for nm, cm in (('CODE', c1), ('v2', c2), ('v3', c3), ('v4', c4), ('v5', c5))}
    if len({v for v in vals.values() if v is not None}) != 1 or sha(MIX5 / f) != c5.get(f):   # CODE.sha256（原始凍結）不列他組三檔
        bad.append((f, vals, sha(MIX5 / f)[:12]))
rec('F02', '凍結模組 7 檔：現檔 sha＝CODE＝CODE_v2＝v3＝v4＝v5', not bad, bad or 'ok')
# 凍結檔＋資料依賴：可見歷史中每一個觸及它的 commit，內容都＝現檔（凍結 commit 之後）
FREEZE = '0f594630'
bad, n = [], 0
for f in frozen + list(want):
    rel = (MIX5 / f).resolve().relative_to(ROOT).as_posix()
    cs = git('log', '--all', '--format=%H', f'{FREEZE}^..', '--', rel).decode().split()
    cur = (MIX5 / f).read_bytes()
    for c in cs:
        b = git('show', f'{c}:{rel}')
        n += 1
        if b != cur:
            bad.append(f'{f}@{c[:8]}')
rec('F03', f'凍結檔＋資料依賴：凍結 commit {FREEZE} 起所有觸及它們的 commit（{n} 個檔×commit）內容＝現檔', not bad, bad or 'ok')
# ---------------------------------------------------------------- R：AST
PAIRS = [('fwdv4lib.py', 'v5/fwdv5lib.py'), ('loader_v4.py', 'v5/loader_v5.py'), ('monthly_check_v4.py', 'v5/monthly_check_v5.py'),
         ('picks_snapshot_v4.py', 'v5/picks_snapshot_v5.py'), ('forward_eval_v4.py', 'v5/forward_eval_v5.py'),
         ('acceptance_check_v4.py', 'v5/acceptance_check_v5.py'), ('register_inputs_v4.py', 'v5/register_inputs_v5.py')]
RULE = {'decide', 'execution', 'norm', 'month_rows', 'compute_picks', 'check_signal', 'nav_frame', 'compare', 'finalize', 'check_window', 'keys_for',
        'month_last_trading_day', 'year_last_trading_day', 'trading_lag', 'panel_digest', 'arr_sha', 'truncate_synth', 'configure', 'restore', 'load',
        'panel_info', 'usable_last', 'hist_digests', 'verify_hist', 'd_digest', 'read_strict', 'verify_loaded_set', 'write_rows', 'evaluate_cells',
        '_canon', '_align_cols', 'compare_digest', 'cross_check', 'synth_calendar', '_cal_from_list', 'rows_not_in_calendar', 'write_snapshot'}
FROZEN_ALIASES = {'M', 'L', 'MX', 'SL', 'FE', 'LB', 'cslib', 'CS'}


def strip_doc(node):
    node = ast.parse(ast.unparse(node)).body[0] if not isinstance(node, ast.Module) else node
    for n in ast.walk(node):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module)) and n.body and isinstance(n.body[0], ast.Expr) \
                and isinstance(getattr(n.body[0], 'value', None), ast.Constant) and isinstance(n.body[0].value.value, str):
            n.body = n.body[1:] or [ast.Pass()]
    return node


def funcs(tree):
    out = {}
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out[n.name] = n
        elif isinstance(n, ast.ClassDef):
            for m in n.body:
                if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    out[f'{n.name}.{m.name}'] = m
    return out


def consts(tree):
    out = {}
    for n in tree.body:
        if isinstance(n, ast.Assign) and all(isinstance(t, ast.Name) for t in n.targets):
            for t in n.targets:
                out[t.id] = ast.dump(n.value)
    return out


def frozen_attr_writes(tree):
    w = set()
    for n in ast.walk(tree):
        tg = n.targets if isinstance(n, ast.Assign) else ([n.target] if isinstance(n, (ast.AugAssign, ast.AnnAssign)) else [])
        for t in tg:
            for x in ast.walk(t):
                if isinstance(x, ast.Attribute) and isinstance(x.value, ast.Name) and x.value.id in FROZEN_ALIASES | {'np', 'pd'}:
                    w.add(f'{x.value.id}.{x.attr}')
                if isinstance(x, ast.Attribute) and isinstance(x.value, ast.Attribute) and isinstance(x.value.value, ast.Name) and x.value.value.id in FROZEN_ALIASES:
                    w.add(f'{x.value.value.id}.{x.value.attr}.{x.attr}')
    return w


def frozen_reads(tree):
    r = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in FROZEN_ALIASES:
            r.add(f'{n.value.id}.{n.attr}')
    return r


rows_ast = []
tot_rule = same_rule = 0
diff_rule = []
for a, b in PAIRS:
    ta = ast.parse((FWD / a).read_bytes()); tb = ast.parse((FWD / b).read_bytes())
    fa, fb = funcs(ta), funcs(tb)
    for name in sorted(set(fa) | set(fb)):
        base = name.split('.')[-1]
        if name in fa and name in fb:
            same = ast.dump(strip_doc(fa[name])) == ast.dump(strip_doc(fb[name]))
            st = 'same' if same else 'diff'
        else:
            st = 'only_v4' if name in fa else 'only_v5'
        isrule = base in RULE
        rows_ast.append(dict(v4=a, v5=b, func=name, status=st, rule_related=isrule))
        if isrule and st != 'only_v5':
            tot_rule += 1
            if st == 'same':
                same_rule += 1
            else:
                diff_rule.append(f'{b}:{name}:{st}')
with open(OUT / 'rules_ast_detail.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(rows_ast[0])); w.writeheader(); w.writerows(rows_ast)
rec('R01', f'v4→v5 規則相關函式（v4 有者）逐 AST（去 docstring）相同：{same_rule}/{tot_rule}（write_snapshot 只差 code_v4→v5 鍵名與 tool_version 字串，已人工比對 diff）', set(diff_rule) <= {'v5/picks_snapshot_v5.py:write_snapshot:diff'}, diff_rule or 'all same')
rec('R01b', 'v4→v5 全部函式狀態統計（詳見 rules_ast_detail.csv）', True,
    {s: sum(1 for r in rows_ast if r['status'] == s) for s in ('same', 'diff', 'only_v4', 'only_v5')})
# 常數
cd = []
for a, b in PAIRS:
    ca, cb = consts(ast.parse((FWD / a).read_bytes())), consts(ast.parse((FWD / b).read_bytes()))
    for k in sorted(set(ca) | set(cb)):
        if ca.get(k) != cb.get(k):
            cd.append(f'{b}:{k}:{"v4無" if k not in ca else ("v5無" if k not in cb else "值不同")}')
rule_consts = {'FWD0', 'RN', 'N_PICK', 'CELLS', 'CELLS2', 'HALT_CAP', 'TPE_CLOSE_UTC', 'HIST_END', 'FWD_SEG_START', 'CAL_MIN_STOCKS', 'KEYS', 'EXKEYS', 'DEADLINE_TD',
               'PANEL_KEYS', 'N15_DATE', 'WINDOWS', 'K_RULES'}
cdr = [x for x in cd if x.split(':')[1] in rule_consts]
rec('R02', '模組層常數差異（全部列在 detail；規則類常數挑出）', True, f'規則類常數差異：{cdr}；全部差異 {len(cd)}：{cd}')
# 凍結模組屬性寫入
ws = {}
for a, b in PAIRS:
    wa, wb = frozen_attr_writes(ast.parse((FWD / a).read_bytes())), frozen_attr_writes(ast.parse((FWD / b).read_bytes()))
    ws[b] = (sorted(wa), sorted(wb))
new_w = {b: sorted(set(v[1]) - set(v[0])) for b, v in ws.items() if set(v[1]) - set(v[0])}
rec('R03', 'v5 對凍結模組／np／pd 的屬性寫入是否超出 v4（只允許載入層同 v4；v5 新增 pd.read_csv＝InputRecorder 的 D16 暫時包裝，另見 R08）', set(sum(new_w.values(), [])) <= {'pd.read_csv'}, new_w or {b: v[1] for b, v in ws.items() if v[1]})
rd = {}
for a, b in PAIRS:
    ra, rb = frozen_reads(ast.parse((FWD / a).read_bytes())), frozen_reads(ast.parse((FWD / b).read_bytes()))
    if ra != rb:
        rd[b] = dict(v4_only=sorted(ra - rb), v5_only=sorted(rb - ra))
rec('R04', '使用到的凍結名稱集合 v4＝v5（7 對）', not rd, rd or 'equal')
# 規則常數直接值核對（v5 fwdv5lib 與 v4 fwdv4lib）
src5 = (FWD / 'v5/fwdv5lib.py').read_text(encoding='utf-8'); src4 = (FWD / 'fwdv4lib.py').read_text(encoding='utf-8')
chk = {k: (k + ' = ' in src4 and k + ' = ' in src5) for k in ('HIST_END', 'FWD_SEG_START', 'HALT_CAP', 'CAL_MIN_STOCKS', 'TPE_CLOSE_UTC', 'ANCHOR_COMMIT')}
c4c, c5c = consts(ast.parse(src4)), consts(ast.parse(src5))
eqc = {k: c4c.get(k) == c5c.get(k) for k in chk}
rec('R05', '程序常數 HIST_END／FWD_SEG_START／HALT_CAP／CAL_MIN_STOCKS／TPE_CLOSE_UTC／ANCHOR_COMMIT v4＝v5', all(eqc.values()), eqc)
# monthly：COLS、KEYS、FWD0、RN 與 v4 相同
m4, m5 = consts(ast.parse((FWD / 'monthly_check_v4.py').read_bytes())), consts(ast.parse((FWD / 'v5/monthly_check_v5.py').read_bytes()))
rec('R06', 'monthly_check：COLS_V1／COLS／KEYS／EXKEYS／FWD0／RN／N15_DATE v4＝v5', all(m4.get(k) == m5.get(k) for k in ('COLS_V1', 'COLS', 'KEYS', 'EXKEYS', 'FWD0', 'RN', 'N15_DATE')),
    {k: m4.get(k) == m5.get(k) for k in ('COLS_V1', 'COLS', 'KEYS', 'EXKEYS', 'FWD0', 'RN', 'N15_DATE')})
# 凍結模組：MIX-05 規則常數（PREREG 第六～十節）直接讀凍結檔
mx = (MIX5 / 'mix05lib.py').read_text(encoding='utf-8')
import re
snips = [l.strip() for l in mx.splitlines() if re.match(r'\s*(FWD_START|CELLS|MA_N|RET_N|def regime_on_rows|def target)', l)]
rec('R07', 'mix05lib（凍結）中的前推起點／格／環境函式（sha 已於 F02 核對；此列只列出供人工確認）', True, snips[:12])
with open(OUT / 'integrity_rules_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=['id', 'check', 'ok', 'detail']); w.writeheader(); w.writerows(RES)
print(f'完成：{sum(r["ok"] for r in RES)}/{len(RES)} OK')
