#!/usr/bin/env python3
"""MON-57 任務 1：獨立驗證 v6 規則未改＋完整性（不用 test_v6 的任何腳本；做法沿用 MON-56 監控組自寫腳本，改為 v4→v6、v5→v6 兩組比對）。
只用唯讀 git（--no-optional-locks）。python3 -I -B mon57_integrity.py → integrity_results.csv、rules_ast_detail.csv（stdout 另存 integrity_stdout.txt）。"""
import ast, csv, hashlib, re, subprocess
from pathlib import Path

ROOT = Path('/home/user/-')
MIX5 = ROOT / 'research/tw_stock_selection/agents/mix05'
FWD = MIX5 / 'forward'
OUT = Path(__file__).resolve().parent
V6C = '207f6f65'
RES = []


def rec(i, what, ok, detail):
    RES.append(dict(id=i, check=what, ok=bool(ok), detail=str(detail)[:1800]))
    print(f"[{'OK' if ok else 'NG'}] {i} {what}：{str(detail)[:500]}", flush=True)


def git(*a, inp=None):
    return subprocess.run(['/usr/bin/git', '--no-optional-locks', '--no-replace-objects', '-C', str(ROOT), *a], capture_output=True, input=inp).stdout


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def blob_id(b):
    return hashlib.sha1(b'blob %d\0' % len(b) + b).hexdigest()


def head_blob(rel, rev='HEAD'):
    line = git('ls-tree', rev, '--', rel).decode().strip()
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
c6 = code_map(FWD / 'CODE_v6.sha256'); c5 = code_map(FWD / 'CODE_v5.sha256'); c4 = code_map(FWD / 'CODE_v4.sha256')
rel6 = 'research/tw_stock_selection/agents/mix05/forward/CODE_v6.sha256'
rec('I01', 'CODE_v6.sha256 現檔＝HEAD blob＝207f6f65 版本', hashlib.sha256(head_blob(rel6)[1]).hexdigest() == sha(FWD / 'CODE_v6.sha256')
    and git('show', f'{V6C}:{rel6}') == (FWD / 'CODE_v6.sha256').read_bytes() and HEAD.startswith(V6C), f'sha {sha(FWD / "CODE_v6.sha256")}；HEAD {HEAD[:12]}')
bad = []
for rel, h in c6.items():
    p = (MIX5 / rel).resolve()
    if not p.exists() or sha(p) != h:
        bad.append(f'{rel} 現檔不符'); continue
    _, b = head_blob(p.relative_to(ROOT).as_posix())
    if b is None or hashlib.sha256(b).hexdigest() != h:
        bad.append(f'{rel} HEAD 不符')
rec('I02', f'CODE_v6 列出 {len(c6)} 檔：現檔 sha＝登記＝HEAD blob（物件 id 以 sha1 重算）', not bad, bad or 'all ok')
bad, n = [], 0
for ln in (FWD / 'CODE_v6.sha256').read_text(encoding='utf-8').splitlines():
    if ln.startswith('# ') and '：' in ln:
        toks = ln.replace('：', ' ').split()
        h, f = toks[-2], toks[-1]
        if len(h) == 64 and all(c in '0123456789abcdef' for c in h):
            n += 1
            if sha(MIX5 / f) != h:
                bad.append(f)
rec('I03', f'CODE_v6 註解列（SPEC_v6＋test_v6 程式）{n} 檔現檔 sha 相符', not bad and n >= 15, bad or 'all ok')
log = git('log', '--all', '--format=%H', f'{V6C}..', '--', 'research/tw_stock_selection/agents/mix05').decode().split()
rec('I04', '207f6f65 之後（所有 ref）沒有 commit 觸及 mix05/', not log, log or 'none')
st = git('status', '--porcelain', '--untracked-files=all', '--', 'research/tw_stock_selection/agents/mix05').decode()
rec('I05', 'mix05/ 工作樹乾淨（含未追蹤檔）', not st.strip(), st[:300] or 'clean')
v5files = [f'v5/{x}' for x in ('fwdv5lib.py', 'loader_v5.py', 'monthly_check_v5.py', 'forward_eval_v5.py', 'picks_snapshot_v5.py', 'acceptance_check_v5.py',
                                'register_inputs_v5.py')] + ['CODE_v5.sha256', 'FORWARD_SPEC_v5.txt']
d = git('diff', '--name-only', 'c41de9e8', 'HEAD', '--', *[f'research/tw_stock_selection/agents/mix05/forward/{f}' for f in v5files]).decode().split()
bad = [f for f, h in c5.items() if (MIX5 / f).exists() and sha(MIX5 / f) != h]
d4 = git('diff', '--name-only', '662a5565', 'HEAD', '--', 'research/tw_stock_selection/agents/mix05/forward/CODE_v4.sha256').decode().split()
bad4 = [f for f, h in c4.items() if (MIX5 / f).exists() and sha(MIX5 / f) != h]
rec('I06', 'v5 七支＋CODE_v5＋SPEC_v5 自 c41de9e8 起未變；CODE_v5、CODE_v4 列出檔現檔全符（v6 定版沒動 v4／v5）', not d and not bad and not d4 and not bad4, (d, bad, d4, bad4))
# ---------------------------------------------------------------- F
want = {'PREREG.txt': '57ded5cacd560ca64f2fdbd6712470f5fdf1c894c43a1625407a6fa5b615a5e4',
        '../s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv': '54b94cda4e9aaf96b209b2e1568c20c0e56f57eb809222391b128f39f4c5e4e7',
        'forward/hist_ref_v3.json': '429b5bfb8f28164ab935fc6867967fe4c7fee993c526270313166f1bc524b1bb',
        'nav_hist.csv.gz': '33370507efaebca1fac4ebcf09e02857683f1fe345cbcadc6a3623362a5dc7e3'}
frozen = ['mix05lib.py', 'mix04lib_copy.py', 'mix02_mixlib_copy.py', 'forward_eval.py', '../swing02/swinglib.py', '../o_ext_canslim_xs/cslib.py', '../long_base_v3/longlib.py']
c1 = code_map(MIX5 / 'CODE.sha256'); c2 = code_map(FWD / 'CODE_v2.sha256'); c3 = code_map(FWD / 'CODE_v3.sha256')
bad = []
for f, h in want.items():
    for nm, cm in (('v6', c6), ('v5', c5), ('v4', c4)):
        if cm.get(f) != h:
            bad.append(f'{nm}:{f}')
    if sha(MIX5 / f) != h:
        bad.append(f'現檔:{f}')
    _, b = head_blob((MIX5 / f).resolve().relative_to(ROOT).as_posix())
    if hashlib.sha256(b).hexdigest() != h:
        bad.append(f'HEAD:{f}')
prereg_reg = (MIX5 / 'PREREG.sha256').read_text().split()[0]
rec('F01', 'PREREG 57ded5ca／e50_spliced 54b94cda／hist_ref_v3 429b5bfb／nav_hist 33370507：現檔＝HEAD＝CODE_v6＝CODE_v5＝CODE_v4＝任務單值；PREREG.sha256 相符',
    not bad and prereg_reg == want['PREREG.txt'], bad or 'ok')
bad = []
for f in frozen:
    vals = {nm: cm.get(f) for nm, cm in (('CODE', c1), ('v2', c2), ('v3', c3), ('v4', c4), ('v5', c5), ('v6', c6))}
    if len({v for v in vals.values() if v is not None}) != 1 or sha(MIX5 / f) != c6.get(f):
        bad.append((f, vals, sha(MIX5 / f)[:12]))
rec('F02', '凍結模組 7 檔：現檔 sha＝CODE＝CODE_v2＝v3＝v4＝v5＝v6', not bad, bad or 'ok')
FREEZE = '0f594630'
bad, n = [], 0
for f in frozen + list(want):
    rel = (MIX5 / f).resolve().relative_to(ROOT).as_posix()
    cur = (MIX5 / f).read_bytes()
    for c in git('log', '--all', '--format=%H', f'{FREEZE}^..', '--', rel).decode().split():
        n += 1
        if git('show', f'{c}:{rel}') != cur:
            bad.append(f'{f}@{c[:8]}')
rec('F03', f'凍結檔＋資料依賴：{FREEZE} 起所有觸及它們的 commit（{n} 檔×commit）內容＝現檔', not bad, bad or 'ok')
# ---------------------------------------------------------------- R：AST
NAMES = ['fwdv{}lib.py', 'loader_v{}.py', 'monthly_check_v{}.py', 'picks_snapshot_v{}.py', 'forward_eval_v{}.py', 'acceptance_check_v{}.py', 'register_inputs_v{}.py']


def path(v, nm):
    return nm.format(v) if v == 4 else f'v{v}/' + nm.format(v)


RULE = {'decide', 'execution', 'norm', 'month_rows', 'compute_picks', 'check_signal', 'nav_frame', 'compare', 'finalize', 'check_window', 'keys_for',
        'month_last_trading_day', 'year_last_trading_day', 'trading_lag', 'panel_digest', 'arr_sha', 'truncate_synth', 'configure', 'restore', 'load',
        'panel_info', 'usable_last', 'hist_digests', 'verify_hist', 'd_digest', 'read_strict', 'verify_loaded_set', 'write_rows', 'evaluate_cells',
        '_canon', '_align_cols', 'compare_digest', 'cross_check', 'synth_calendar', '_cal_from_list', 'rows_not_in_calendar', 'write_snapshot'}
FROZEN_ALIASES = {'M', 'L', 'MX', 'SL', 'FE', 'LB', 'cslib', 'CS'}


def strip_doc(node):
    node = ast.parse(ast.unparse(node)).body[0]
    for n in ast.walk(node):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body and isinstance(n.body[0], ast.Expr) \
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
    return w


def frozen_reads(tree):
    return {f'{n.value.id}.{n.attr}' for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in FROZEN_ALIASES}


rows_ast = []
for va in (4, 5):
    diff_rule, tot, same_n = [], 0, 0
    for nm in NAMES:
        a, b = path(va, nm), path(6, nm)
        fa, fb = funcs(ast.parse((FWD / a).read_bytes())), funcs(ast.parse((FWD / b).read_bytes()))
        for name in sorted(set(fa) | set(fb)):
            base = name.split('.')[-1]
            if name in fa and name in fb:
                st = 'same' if ast.dump(strip_doc(fa[name])) == ast.dump(strip_doc(fb[name])) else 'diff'
            else:
                st = 'only_old' if name in fa else 'only_v6'
            isrule = base in RULE
            rows_ast.append(dict(old=a, v6=b, func=name, status=st, rule_related=isrule))
            if isrule and st != 'only_v6':
                tot += 1
                same_n += st == 'same'
                if st != 'same':
                    diff_rule.append(f'{b}:{name}:{st}')
    rec(f'R01_v{va}', f'v{va}→v6 規則相關函式（舊版有者）逐 AST（去 docstring）相同 {same_n}/{tot}（write_snapshot 只容許 meta 鍵名／tool_version 字串差，見 R01w）',
        set(diff_rule) <= {'v6/picks_snapshot_v6.py:write_snapshot:diff'}, diff_rule or 'all same')
    st_cnt = {s: sum(1 for r in rows_ast if r['old'].startswith(f'v{va}/' if va == 5 else 'f') or True) for s in ()}
# write_snapshot：把字串常數正規化後再比
def norm_strs(node):
    node = strip_doc(node)
    for n in ast.walk(node):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            n.value = re.sub(r'v[456]', 'vX', n.value)
    return ast.dump(node)


ws = {}
for va in (4, 5):
    fa = funcs(ast.parse((FWD / path(va, NAMES[3])).read_bytes()))['write_snapshot']
    fb = funcs(ast.parse((FWD / path(6, NAMES[3])).read_bytes()))['write_snapshot']
    ws[va] = norm_strs(fa) == norm_strs(fb)
rec('R01w', 'picks_snapshot write_snapshot：字串中 v4／v5／v6 正規化後 v4＝v6、v5＝v6（只差鍵名 code_vX 與 tool_version）', all(ws.values()), ws)
with open(OUT / 'rules_ast_detail.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(rows_ast[0])); w.writeheader(); w.writerows(rows_ast)
for va in (4, 5):
    rr = [r for r in rows_ast if (r['old'].startswith('v5/') if va == 5 else not r['old'].startswith('v5/'))]
    rec(f'R01s_v{va}', f'v{va}→v6 全部函式狀態統計', True, {s: sum(1 for r in rr if r['status'] == s) for s in ('same', 'diff', 'only_old', 'only_v6')}
        | {'diff_names': sorted({r['func'] for r in rr if r['status'] == 'diff'})})
rule_consts = {'FWD0', 'RN', 'N_PICK', 'CELLS', 'CELLS2', 'HALT_CAP', 'TPE_CLOSE_UTC', 'HIST_END', 'FWD_SEG_START', 'CAL_MIN_STOCKS', 'KEYS', 'EXKEYS', 'DEADLINE_TD',
               'PANEL_KEYS', 'N15_DATE', 'WINDOWS', 'K_RULES', 'COLS', 'COLS_V1', 'ANCHOR_COMMIT', 'E50_CODE', 'SEG_FIELDS', 'TSD_COLS'}
for va in (4, 5):
    cd, cdr = [], []
    for nm in NAMES:
        a, b = path(va, nm), path(6, nm)
        ca, cb = consts(ast.parse((FWD / a).read_bytes())), consts(ast.parse((FWD / b).read_bytes()))
        for k in sorted(set(ca) | set(cb)):
            if ca.get(k) != cb.get(k):
                tag = f'{b}:{k}:{"舊無" if k not in ca else ("v6無" if k not in cb else "值不同")}'
                cd.append(tag)
                if k in rule_consts and k in ca:
                    cdr.append(tag)
    rec(f'R02_v{va}', f'v{va}→v6 規則類常數（舊版有者）差異 0；全部模組常數差異列在 detail', not cdr, f'規則類：{cdr}；全部 {len(cd)}：{cd}')
for va in (4, 5):
    new_w, rd = {}, {}
    for nm in NAMES:
        a, b = path(va, nm), path(6, nm)
        ta, tb = ast.parse((FWD / a).read_bytes()), ast.parse((FWD / b).read_bytes())
        x = frozen_attr_writes(tb) - frozen_attr_writes(ta)
        if x:
            new_w[b] = sorted(x)
        ra, rb = frozen_reads(ta), frozen_reads(tb)
        if ra != rb:
            rd[b] = dict(old_only=sorted(ra - rb), v6_only=sorted(rb - ra))
    allow = set() if va == 5 else {'pd.read_csv'}
    rec(f'R03_v{va}', f'v6 對凍結模組／np／pd 的屬性寫入不超出 v{va}（v4 比較時容許 v5 起新增的 pd.read_csv 暫時包裝 D16）', set(sum(new_w.values(), [])) <= allow, new_w or 'none')
    rec(f'R04_v{va}', f'使用到的凍結名稱集合 v{va}＝v6（7 對）', not rd, rd or 'equal')
m = {v: consts(ast.parse((FWD / path(v, NAMES[2])).read_bytes())) for v in (4, 5, 6)}
ks = ('COLS_V1', 'COLS', 'KEYS', 'EXKEYS', 'FWD0', 'RN', 'N15_DATE')
rec('R06', 'monthly_check：COLS_V1／COLS／KEYS／EXKEYS／FWD0／RN／N15_DATE v4＝v5＝v6', all(m[4].get(k) == m[5].get(k) == m[6].get(k) for k in ks),
    {k: m[4].get(k) == m[5].get(k) == m[6].get(k) for k in ks})
lib = {v: consts(ast.parse((FWD / path(v, NAMES[0])).read_bytes())) for v in (4, 5, 6)}
ks = ('HIST_END', 'FWD_SEG_START', 'HALT_CAP', 'CAL_MIN_STOCKS', 'TPE_CLOSE_UTC', 'ANCHOR_COMMIT', 'E50_CODE', 'TSD_COLS', 'SEG_FIELDS', 'PANEL_KEYS')
rec('R05', 'lib 規則／程序常數 v4＝v5＝v6（' + '／'.join(ks) + '）', all(lib[4].get(k) == lib[5].get(k) == lib[6].get(k) for k in ks if k in lib[4]),
    {k: (lib[4].get(k) == lib[6].get(k), lib[5].get(k) == lib[6].get(k)) for k in ks})
with open(OUT / 'integrity_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=['id', 'check', 'ok', 'detail']); w.writeheader(); w.writerows(RES)
print(f'完成：{sum(r["ok"] for r in RES)}/{len(RES)} OK')
