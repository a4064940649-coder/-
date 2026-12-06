#!/usr/bin/env python3
"""MON-55 任務 2：獨立 AST 比對（不用 FWD-03 的 test_v4_rules_ast.py）。python3 -I -B mon55_rules_ast.py
(a) v3→v4 每對檔案的每一個頂層函式／類別方法（去 docstring 後 ast.dump）：相同／不同／新增／刪除；
(b) 規則相關函式（PREREG 的環境、格、選股、評估）逐一列判定；(c) v4 全部檔案中對凍結模組屬性的指派（M.／L.／MX.／SL.／LB.／cslib.）與 np／pd 函式替換；
(d) 模組層常數（大寫名稱）v3 vs v4 差異；(e) v4 呼叫的凍結函式名稱集合 vs v3。輸出 rules_ast_results.csv。"""
import ast, csv
from pathlib import Path

FWD = Path('/home/user/-/research/tw_stock_selection/agents/mix05/forward')
OUT = Path('/home/user/-/research/tw_stock_selection/agents/data_monitor/mon55')
PAIRS = [('fwdv3lib.py', 'fwdv4lib.py'), ('loader_v3.py', 'loader_v4.py'), ('monthly_check_v3.py', 'monthly_check_v4.py'),
         ('picks_snapshot_v3.py', 'picks_snapshot_v4.py'), ('acceptance_check_v3.py', 'acceptance_check_v4.py'),
         ('forward_eval_v3.py', 'forward_eval_v4.py'), ('register_inputs_v3.py', 'register_inputs_v4.py')]
RULE = {'monthly_check': ['decide', 'execution', 'norm', 'month_rows'], 'picks_snapshot': ['compute_picks', 'check_signal'],
        'acceptance_check': ['nav_frame', 'compare'], 'register_inputs': [], 'forward_eval': None, 'fwdv': ['month_last_trading_day', 'year_last_trading_day', 'trading_lag',
                                                                                  'read_strict', 'd_digest', 'panel_digest', 'arr_sha', 'truncate_synth'],
        'loader': ['configure', 'restore', 'load', 'panel_info', 'usable_last', 'hist_digests', 'verify_hist', 'verify_loaded_set']}
FROZEN_ALIASES = {'M', 'L', 'MX', 'SL', 'LB', 'cslib', 'FE'}
RES = []


def strip(node):
    node = ast.parse(ast.unparse(node))           # 複製
    for n in ast.walk(node):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module)) and n.body and isinstance(n.body[0], ast.Expr) \
                and isinstance(getattr(n.body[0], 'value', None), ast.Constant) and isinstance(n.body[0].value.value, str):
            n.body = n.body[1:] or [ast.Pass()]
    return ast.dump(node, annotate_fields=False, include_attributes=False)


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
        if isinstance(n, ast.Assign):
            for t in n.targets:
                if isinstance(t, ast.Name) and t.id.isupper():
                    out[t.id] = ast.unparse(n.value)
    return out


def rec(i, kind, f, name, verdict, detail=''):
    RES.append(dict(id=i, kind=kind, file=f, name=name, verdict=verdict, detail=str(detail)[:600]))


k = 0
for a, b in PAIRS:
    ta, tb = ast.parse((FWD / a).read_text()), ast.parse((FWD / b).read_text())
    fa, fb = funcs(ta), funcs(tb)
    key = next(x for x in RULE if b.startswith(x))
    rules = RULE[key]
    for name in sorted(set(fa) | set(fb)):
        k += 1
        if name not in fb:
            v = '刪除'
        elif name not in fa:
            v = '新增'
        else:
            v = '相同' if strip(fa[name]) == strip(fb[name]) else '不同'
        is_rule = (rules is None and name in ('finalize', 'check_window', 'keys_for', 'evaluate', 'cells_eval')) or (rules and name in rules)
        rec(f'F{k:03d}', '規則函式' if is_rule else '程序函式', b, name, v)
    ca, cb = consts(ta), consts(tb)
    for c in sorted(set(ca) | set(cb)):
        if ca.get(c) != cb.get(c):
            k += 1
            rec(f'C{k:03d}', '常數差異', b, c, 'v3→v4 不同', f'v3={ca.get(c)}｜v4={cb.get(c)}')
    # 凍結模組屬性指派
    for n in ast.walk(tb):
        tg = []
        if isinstance(n, ast.Assign):
            tg = n.targets
        elif isinstance(n, (ast.AugAssign, ast.AnnAssign)):
            tg = [n.target]
        for t in tg:
            for x in ast.walk(t):
                if isinstance(x, ast.Attribute):
                    base = x
                    while isinstance(base, ast.Attribute):
                        base = base.value
                    if isinstance(base, ast.Name) and (base.id in FROZEN_ALIASES or base.id in ('np', 'pd')):
                        k += 1
                        rec(f'A{k:03d}', '凍結／函式庫屬性指派', b, ast.unparse(x), f'line {n.lineno}', ast.unparse(n)[:200])
    # 呼叫的凍結函式
    def calls(t):
        s = set()
        for n in ast.walk(t):
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in FROZEN_ALIASES:
                s.add(f'{n.value.id}.{n.attr}')
        return s
    sa, sb = calls(ta), calls(tb)
    k += 1
    rec(f'U{k:03d}', '使用的凍結名稱', b, '', '相同' if sa == sb else '不同', f'v4 多 {sorted(sb - sa)}；v4 少 {sorted(sa - sb)}')

with open(OUT / 'rules_ast_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=['id', 'kind', 'file', 'name', 'verdict', 'detail']); w.writeheader(); w.writerows(RES)
for r in RES:
    if r['kind'] == '規則函式' or r['verdict'] not in ('相同',) or r['kind'] != '程序函式':
        print(r['id'], r['kind'], r['file'], r['name'], r['verdict'], r['detail'][:250])
rule = [r for r in RES if r['kind'] == '規則函式']
print(f"規則函式 {len(rule)} 個：相同 {sum(r['verdict'] == '相同' for r in rule)}；不同 {[r['name'] for r in rule if r['verdict'] != '相同']}")
