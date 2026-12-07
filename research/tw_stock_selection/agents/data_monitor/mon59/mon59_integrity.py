#!/usr/bin/env python3
"""MON-59 任務 1：獨立驗證 v7 規則未改＋完整性（不用 test_v7 的任何腳本；沿用監控組 MON-57 自寫做法，改為 v4／v5／v6→v7 三組比對，
另加「規則函式的遞移呼叫閉包」檢查：規則函式所呼叫（直接或間接）的本地函式若有改動，一併列出並分類）。
只用唯讀 git（--no-optional-locks）。python3 -I -B mon59_integrity.py → integrity_results.csv、rules_ast_detail.csv（stdout 另存 integrity_stdout.txt）。"""
import ast, csv, hashlib, re, subprocess
from pathlib import Path

ROOT = Path('/home/user/-')
MIX5 = ROOT / 'research/tw_stock_selection/agents/mix05'
FWD = MIX5 / 'forward'
OUT = Path(__file__).resolve().parent
V7C = 'd10d4aa9'
RES = []


def rec(i, what, ok, detail):
    RES.append(dict(id=i, check=what, ok=bool(ok), detail=str(detail)[:2500]))
    print(f"[{'OK' if ok else 'NG'}] {i} {what}：{str(detail)[:600]}", flush=True)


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
c7 = code_map(FWD / 'CODE_v7.sha256'); c6 = code_map(FWD / 'CODE_v6.sha256'); c5 = code_map(FWD / 'CODE_v5.sha256'); c4 = code_map(FWD / 'CODE_v4.sha256')
rel7 = 'research/tw_stock_selection/agents/mix05/forward/CODE_v7.sha256'
s7 = sha(FWD / 'CODE_v7.sha256')
rec('I01', 'CODE_v7.sha256 現檔＝HEAD blob＝d10d4aa9 版本；sha 前 16 碼＝dbec619b4443393c', hashlib.sha256(head_blob(rel7)[1]).hexdigest() == s7
    and git('show', f'{V7C}:{rel7}') == (FWD / 'CODE_v7.sha256').read_bytes() and HEAD.startswith(V7C) and s7.startswith('dbec619b4443393c'), f'sha {s7}；HEAD {HEAD[:12]}')
bad = []
for rel, h in c7.items():
    p = (MIX5 / rel).resolve()
    if not p.exists() or sha(p) != h:
        bad.append(f'{rel} 現檔不符'); continue
    _, b = head_blob(p.relative_to(ROOT).as_posix())
    if b is None or hashlib.sha256(b).hexdigest() != h:
        bad.append(f'{rel} HEAD 不符')
rec('I02', f'CODE_v7 列出 {len(c7)} 檔：現檔 sha＝登記＝HEAD blob（物件 id 以 sha1 重算）', not bad, bad or 'all ok')
bad, n = [], 0
for ln in (FWD / 'CODE_v7.sha256').read_text(encoding='utf-8').splitlines():
    if ln.startswith('# ') and '：' in ln:
        toks = ln.replace('：', ' ').split()
        h, f = toks[-2], toks[-1]
        if len(h) == 64 and all(c in '0123456789abcdef' for c in h):
            n += 1
            if sha(MIX5 / f) != h:
                bad.append(f)
rec('I03', f'CODE_v7 註解列（SPEC_v7＋test_v7 程式）{n} 檔現檔 sha 相符', not bad and n >= 17, bad or 'all ok')
log = git('log', '--all', '--format=%H', f'{V7C}..', '--', 'research/tw_stock_selection/agents/mix05').decode().split()
rec('I04', 'd10d4aa9 之後（所有 ref）沒有 commit 觸及 mix05/', not log, log or 'none')
st = git('status', '--porcelain', '--untracked-files=all', '--', 'research/tw_stock_selection/agents/mix05').decode()
rec('I05', 'mix05/ 工作樹乾淨（含未追蹤檔）', not st.strip(), st[:300] or 'clean')
v6files = [f'v6/{x}' for x in ('fwdv6lib.py', 'loader_v6.py', 'monthly_check_v6.py', 'forward_eval_v6.py', 'picks_snapshot_v6.py', 'acceptance_check_v6.py',
                                'register_inputs_v6.py')] + ['CODE_v6.sha256', 'FORWARD_SPEC_v6.txt']
d = git('diff', '--name-only', '207f6f65', 'HEAD', '--', *[f'research/tw_stock_selection/agents/mix05/forward/{f}' for f in v6files]).decode().split()
bad = [f'{nm}:{f}' for nm, cm in (('v6', c6), ('v5', c5), ('v4', c4)) for f, h in cm.items() if (MIX5 / f).exists() and sha(MIX5 / f) != h]
rec('I06', 'v6 七支＋CODE_v6＋SPEC_v6 自 207f6f65 起未變；CODE_v6／v5／v4 列出檔現檔全符（v7 定版沒動 v4～v6）', not d and not bad, (d, bad))
# d10d4aa9 之前的「進行中快照」已含 v7 檔：列出每個觸及 v7 檔的 commit 與其版本是否＝定版
hist = git('log', '--format=%H %s', '--', 'research/tw_stock_selection/agents/mix05/forward/v7').decode().splitlines()
vers = []
for ln in hist:
    c = ln.split()[0]
    same = all(git('show', f'{c}:research/tw_stock_selection/agents/mix05/{f}') == (MIX5 / f).read_bytes() for f in c7 if f.startswith('forward/v7/'))
    vers.append(f'{c[:8]} {"＝定版" if same else "≠定版"} {ln[41:60]}')
rec('I07', f'觸及 forward/v7/ 的 commit {len(hist)} 個（他組「進行中快照」先 commit 了工作中版本）；最新＝定版', vers and '＝定版' in vers[0], vers)
# ---------------------------------------------------------------- F
want = {'PREREG.txt': '57ded5cacd560ca64f2fdbd6712470f5fdf1c894c43a1625407a6fa5b615a5e4',
        '../s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv': '54b94cda4e9aaf96b209b2e1568c20c0e56f57eb809222391b128f39f4c5e4e7',
        'forward/hist_ref_v3.json': '429b5bfb8f28164ab935fc6867967fe4c7fee993c526270313166f1bc524b1bb',
        'nav_hist.csv.gz': '33370507efaebca1fac4ebcf09e02857683f1fe345cbcadc6a3623362a5dc7e3',
        'forward/CODE_v6.sha256': 'da1fda0565c6bdcac6d658db085299c1f35d1340240402fc51ce952799176518'}
frozen = ['mix05lib.py', 'mix04lib_copy.py', 'mix02_mixlib_copy.py', 'forward_eval.py', '../swing02/swinglib.py', '../o_ext_canslim_xs/cslib.py', '../long_base_v3/longlib.py']
c1 = code_map(MIX5 / 'CODE.sha256'); c2 = code_map(FWD / 'CODE_v2.sha256'); c3 = code_map(FWD / 'CODE_v3.sha256')
bad = []
for f, h in want.items():
    tabs = (('v7', c7), ('v6', c6), ('v5', c5), ('v4', c4)) if f != 'forward/CODE_v6.sha256' else (('v7', c7),)
    for nm, cm in tabs:
        if cm.get(f) != h:
            bad.append(f'{nm}:{f}')
    if sha(MIX5 / f) != h:
        bad.append(f'現檔:{f}')
    _, b = head_blob((MIX5 / f).resolve().relative_to(ROOT).as_posix())
    if hashlib.sha256(b).hexdigest() != h:
        bad.append(f'HEAD:{f}')
prereg_reg = (MIX5 / 'PREREG.sha256').read_text().split()[0]
rec('F01', 'PREREG／e50_spliced／hist_ref_v3／nav_hist：現檔＝HEAD＝CODE_v7＝v6＝v5＝v4＝任務單值；CODE_v6.sha256＝da1fda05…；PREREG.sha256 相符',
    not bad and prereg_reg == want['PREREG.txt'], bad or 'ok')
bad = []
for f in frozen:
    vals = {nm: cm.get(f) for nm, cm in (('CODE', c1), ('v2', c2), ('v3', c3), ('v4', c4), ('v5', c5), ('v6', c6), ('v7', c7))}
    if len({v for v in vals.values() if v is not None}) != 1 or sha(MIX5 / f) != c7.get(f):
        bad.append((f, vals, sha(MIX5 / f)[:12]))
rec('F02', '凍結模組 7 檔：現檔 sha＝CODE＝CODE_v2＝v3＝v4＝v5＝v6＝v7', not bad, bad or 'ok')
FREEZE = '0f594630'
bad, n = [], 0
for f in frozen + [k for k in want if k != 'forward/CODE_v6.sha256']:
    rel = (MIX5 / f).resolve().relative_to(ROOT).as_posix()
    cur = (MIX5 / f).read_bytes()
    for c in git('log', '--all', '--full-history', '--format=%H', f'{FREEZE}^..', '--', rel).decode().split():
        n += 1
        if git('show', f'{c}:{rel}') != cur:
            bad.append(f'{f}@{c[:8]}')
rec('F03', f'凍結檔＋資料依賴：{FREEZE} 起所有觸及它們的 commit（--full-history；{n} 檔×commit）內容＝現檔', not bad, bad or 'ok')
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


def norm_strs(node):
    node = strip_doc(node)
    for n in ast.walk(node):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            n.value = re.sub(r'v[4567]', 'vX', n.value)
    return ast.dump(node)


rows_ast = []
for va in (4, 5, 6):
    diff_rule, tot, same_n = [], 0, 0
    for nm in NAMES:
        a, b = path(va, nm), path(7, nm)
        fa, fb = funcs(ast.parse((FWD / a).read_bytes())), funcs(ast.parse((FWD / b).read_bytes()))
        for name in sorted(set(fa) | set(fb)):
            base = name.split('.')[-1]
            if name in fa and name in fb:
                st = 'same' if ast.dump(strip_doc(fa[name])) == ast.dump(strip_doc(fb[name])) else 'diff'
            else:
                st = 'only_old' if name in fa else 'only_v7'
            isrule = base in RULE
            rows_ast.append(dict(cmp=f'v{va}->v7', old=a, v7=b, func=name, status=st, rule_related=isrule))
            if isrule and st != 'only_v7':
                tot += 1
                same_n += st == 'same'
                if st != 'same':
                    diff_rule.append(f'{b}:{name}:{st}')
    rec(f'R01_v{va}', f'v{va}→v7 規則相關函式（舊版有者）逐 AST（去 docstring）相同 {same_n}/{tot}（write_snapshot 只容許版本字串差，見 R01w）',
        set(diff_rule) <= {'v7/picks_snapshot_v7.py:write_snapshot:diff'}, diff_rule or 'all same')
ws = {}
for va in (4, 5, 6):
    fa = funcs(ast.parse((FWD / path(va, NAMES[3])).read_bytes()))['write_snapshot']
    fb = funcs(ast.parse((FWD / path(7, NAMES[3])).read_bytes()))['write_snapshot']
    ws[va] = norm_strs(fa) == norm_strs(fb)
rec('R01w', 'picks_snapshot write_snapshot：字串中 v4～v7 正規化後 v4＝v5＝v6＝v7', all(ws.values()), ws)
with open(OUT / 'rules_ast_detail.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(rows_ast[0])); w.writeheader(); w.writerows(rows_ast)
for va in (4, 5, 6):
    rr = [r for r in rows_ast if r['cmp'] == f'v{va}->v7']
    rec(f'R01s_v{va}', f'v{va}→v7 全部函式狀態統計', True, {s: sum(1 for r in rr if r['status'] == s) for s in ('same', 'diff', 'only_old', 'only_v7')}
        | {'diff_names': sorted({r['func'] for r in rr if r['status'] == 'diff'})})
rule_consts = {'FWD0', 'RN', 'N_PICK', 'CELLS', 'CELLS2', 'HALT_CAP', 'TPE_CLOSE_UTC', 'HIST_END', 'FWD_SEG_START', 'CAL_MIN_STOCKS', 'KEYS', 'EXKEYS', 'DEADLINE_TD',
               'PANEL_KEYS', 'N15_DATE', 'WINDOWS', 'K_RULES', 'COLS', 'COLS_V1', 'ANCHOR_COMMIT', 'E50_CODE', 'SEG_FIELDS', 'TSD_COLS'}   # SETTLE_MD（v6 新增）、RATIO_TOL（v5→v6 的 E3 容差，已於 MON-57 審過）另見 R05b
for va in (4, 5, 6):
    cd, cdr = [], []
    for nm in NAMES:
        a, b = path(va, nm), path(7, nm)
        ca, cb = consts(ast.parse((FWD / a).read_bytes())), consts(ast.parse((FWD / b).read_bytes()))
        for k in sorted(set(ca) | set(cb)):
            if ca.get(k) != cb.get(k):
                tag = f'{b}:{k}:{"舊無" if k not in ca else ("v7無" if k not in cb else "值不同")}'
                cd.append(tag)
                if k in rule_consts and k in ca:
                    cdr.append(tag)
    rec(f'R02_v{va}', f'v{va}→v7 規則類常數（舊版有者）差異 0；全部模組常數差異列在 detail', not cdr, f'規則類：{cdr}；全部 {len(cd)}：{cd}')
for va in (4, 5, 6):
    new_w, rd = {}, {}
    for nm in NAMES:
        a, b = path(va, nm), path(7, nm)
        ta, tb = ast.parse((FWD / a).read_bytes()), ast.parse((FWD / b).read_bytes())
        x = frozen_attr_writes(tb) - frozen_attr_writes(ta)
        if x:
            new_w[b] = sorted(x)
        ra, rb = frozen_reads(ta), frozen_reads(tb)
        if ra != rb:
            rd[b] = dict(old_only=sorted(ra - rb), v7_only=sorted(rb - ra))
    allow = set() if va >= 5 else {'pd.read_csv'}
    rec(f'R03_v{va}', f'v7 對凍結模組／np／pd 的屬性寫入不超出 v{va}', set(sum(new_w.values(), [])) <= allow, new_w or 'none')
    rec(f'R04_v{va}', f'使用到的凍結名稱集合 v{va}＝v7（7 對）', not rd, rd or 'equal')
m = {v: consts(ast.parse((FWD / path(v, NAMES[2])).read_bytes())) for v in (4, 5, 6, 7)}
ks = ('COLS_V1', 'COLS', 'KEYS', 'EXKEYS', 'FWD0', 'RN', 'N15_DATE')
rec('R06', 'monthly_check：COLS_V1／COLS／KEYS／EXKEYS／FWD0／RN／N15_DATE v4＝v5＝v6＝v7', all(len({m[v].get(k) for v in (4, 5, 6, 7)}) == 1 for k in ks),
    {k: len({m[v].get(k) for v in (4, 5, 6, 7)}) == 1 for k in ks})
lib = {v: consts(ast.parse((FWD / path(v, NAMES[0])).read_bytes())) for v in (4, 5, 6, 7)}
ks = ('HIST_END', 'FWD_SEG_START', 'HALT_CAP', 'CAL_MIN_STOCKS', 'TPE_CLOSE_UTC', 'ANCHOR_COMMIT', 'E50_CODE', 'TSD_COLS', 'SEG_FIELDS', 'PANEL_KEYS')
rec('R05', 'lib 規則／程序常數 v4＝v5＝v6＝v7（' + '／'.join(ks) + '）', all(len({lib[v].get(k) for v in (4, 5, 6, 7) if k in lib[v]}) == 1 for k in ks),
    {k: len({lib[v].get(k) for v in (4, 5, 6, 7) if k in lib[v]}) == 1 for k in ks})
lib6, lib7 = consts(ast.parse((FWD / path(6, NAMES[0])).read_bytes())), consts(ast.parse((FWD / path(7, NAMES[0])).read_bytes()))
rec('R05b', 'v6→v7 SETTLE_MD、RATIO_TOL 相同（E1 定案、E3 容差）', lib6.get('SETTLE_MD') == lib7.get('SETTLE_MD') and lib6.get('RATIO_TOL') == lib7.get('RATIO_TOL'),
    (lib7.get('SETTLE_MD'), lib7.get('RATIO_TOL')))
# ---------------------------------------------------------------- R07：規則函式的遞移呼叫閉包（v6→v7）
allf6, allf7 = {}, {}
for nm in NAMES:
    for k, v in funcs(ast.parse((FWD / path(6, nm)).read_bytes())).items():
        allf6[(nm, k)] = v
    for k, v in funcs(ast.parse((FWD / path(7, nm)).read_bytes())).items():
        allf7[(nm, k)] = v
byname7 = {}
for (nm, k), v in allf7.items():
    byname7.setdefault(k.split('.')[-1], []).append((nm, k))


def callees(node):
    out = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Call):
            f = n.func
            if isinstance(f, ast.Name):
                out.add(f.id)
            elif isinstance(f, ast.Attribute):
                out.add(f.attr)
    return out


changed = {}
for key, v in allf7.items():
    if key not in allf6:
        changed[key] = 'new'
    elif ast.dump(strip_doc(allf6[key])) != ast.dump(strip_doc(v)):
        changed[key] = 'diff'
clos_rows = []
for key, v in allf7.items():
    if key[1].split('.')[-1] not in RULE:
        continue
    seen, todo = set(), [key]
    while todo:
        k = todo.pop()
        if k in seen:
            continue
        seen.add(k)
        for c in callees(allf7[k]):
            for kk in byname7.get(c, []):
                if kk[0] == key[0] or kk[0] == NAMES[0]:
                    todo.append(kk)
    ch = sorted(f'{a}:{b}:{changed[(a, b)]}' for a, b in seen if (a, b) in changed and (a, b) != key)
    clos_rows.append(dict(rule=f'{key[0]}:{key[1]}', closure=len(seen), changed_callees=';'.join(ch)))
with open(OUT / 'rules_closure_detail.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=['rule', 'closure', 'changed_callees']); w.writeheader(); w.writerows(clos_rows)
hit = {r['rule']: r['changed_callees'] for r in clos_rows if r['changed_callees']}
strdiff_only = []
for r in clos_rows:
    for x in filter(None, r['changed_callees'].split(';')):
        a, b, st = x.split(':')
        strdiff_only.append((x, st == 'diff' and norm_strs(allf6[(a, b)]) == norm_strs(allf7[(a, b)])))
rec('R07', 'v6→v7：規則函式的遞移呼叫閉包中有改動的本地函式（依名稱解析，保守：同名方法全算），且其改動只在字串中的版本號（v6→v7）',
    all(ok for _, ok in strdiff_only), dict(hit=hit, string_only=strdiff_only) if hit else 'none')
with open(OUT / 'integrity_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=['id', 'check', 'ok', 'detail']); w.writeheader(); w.writerows(RES)
print(f'完成：{sum(r["ok"] for r in RES)}/{len(RES)} OK')
