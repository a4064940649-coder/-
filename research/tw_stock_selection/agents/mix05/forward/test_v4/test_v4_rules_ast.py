#!/usr/bin/env python3
"""FWD-03：證明 v4 沒有改任何策略規則（選股、進出場、配置、環境判定）。
(1) 規則函式 AST 比對（去掉 docstring 後 ast.dump 相同）：v3 檔 vs v4 檔。
(2) 兩版共有的大寫模組常數（規則參數）逐一比對值；不同者列出並說明（只允許紀錄檔名／版本字串／N12 比對鍵等非規則常數）。
(3) 凍結程式（longlib、cslib、swinglib、mix02_mixlib_copy、mix04lib_copy、mix05lib、forward_eval）與 PREREG：CODE_v4 登記 sha＝CODE_v3 登記 sha＝實際檔 sha。
(4) v4 程式不定義任何凍結模組中的規則函式名稱（不覆寫凍結規則）。
只讀檔、不 import 被測程式。python3 -I -B test_v4_rules_ast.py > test_v4_rules_ast_stdout.txt"""
import ast, csv, hashlib
from pathlib import Path

MIX5 = Path('/home/user/-/research/tw_stock_selection/agents/mix05'); FWD = MIX5 / 'forward'; T4 = FWD / 'test_v4'
RES = []
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()


def rec(tid, what, ok, detail):
    RES.append(dict(id=tid, test=what, passed=bool(ok), detail=str(detail)[:600]))
    print(f"[{'PASS' if ok else '★FAIL'}] {tid} {what} → {str(detail)[:300]}", flush=True)


def funcs(path):
    t = ast.parse(Path(path).read_text(encoding='utf-8'))
    out = {}
    for n in t.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            b = list(n.body)
            if b and isinstance(b[0], ast.Expr) and isinstance(getattr(b[0], 'value', None), ast.Constant) and isinstance(b[0].value.value, str):
                b = b[1:]
            n2 = ast.FunctionDef(name=n.name, args=n.args, body=b, decorator_list=n.decorator_list, returns=n.returns, type_params=[])
            out[n.name] = ast.dump(n2, annotate_fields=True, include_attributes=False)
    return out


def consts(path):
    t = ast.parse(Path(path).read_text(encoding='utf-8'))
    out = {}
    for n in t.body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) and n.targets[0].id.isupper():
            out[n.targets[0].id] = ast.dump(n.value, include_attributes=False)
    return out


PAIRS = [('monthly_check', ['decide', 'execution', 'norm', 'month_rows', 'write_rows']),
         ('picks_snapshot', ['compute_picks', 'check_signal']),
         ('forward_eval', ['keys_for', 'chain_check', 'check_window', 'picks_audit', 'finalize']),
         ('acceptance_check', ['nav_frame', 'compare'])]
for base, names in PAIRS:
    f3 = funcs(FWD / f'{base}_v3.py'); f4 = funcs(FWD / f'{base}_v4.py')
    for nm in names:
        ok = nm in f3 and nm in f4 and f3[nm] == f4[nm]
        rec(f'AST:{base}.{nm}', f'{base}_v3.{nm} 與 {base}_v4.{nm} AST 相同（去 docstring）', ok, f'v3 有 {nm in f3}、v4 有 {nm in f4}、相同 {ok}')
    same_all = sorted(n for n in set(f3) & set(f4) if f3[n] == f4[n]); diff_all = sorted(n for n in set(f3) & set(f4) if f3[n] != f4[n])
    print(f'   {base}：兩版共有函式 {len(set(f3) & set(f4))}，相同 {same_all}；不同（非規則：程序／核對）{diff_all}；v4 新增 {sorted(set(f4) - set(f3))}')

# 常數
ALLOWED = {'LEDGER', 'LEDGER_COLS', 'TOOL_VERSION', 'OLD_OK', 'KEYS', 'COLS', 'REG', 'REG_COLS', 'ACC_LEDGER', 'FWD', 'FAIL_KINDS', 'N15_DATE', 'META_COLS'}
for base, _ in PAIRS:
    c3 = consts(FWD / f'{base}_v3.py'); c4 = consts(FWD / f'{base}_v4.py')
    diff = sorted(k for k in set(c3) & set(c4) if c3[k] != c4[k])
    bad = [k for k in diff if k not in ALLOWED]
    rec(f'CONST:{base}', f'{base} v3／v4 共有大寫常數', not bad,
        f'共有 {sorted(set(c3) & set(c4))}；不同 {diff}（允許：紀錄檔名／欄位／版本字串／N12 比對鍵）；不允許的不同 {bad}')

# 凍結程式 sha
def code_map(p):
    m = {}
    for ln in Path(p).read_text(encoding='utf-8').splitlines():
        if ln.strip() and not ln.startswith('#'):
            h, rel = ln.split(None, 1); m[rel.strip()] = h
    return m


c3 = code_map(FWD / 'CODE_v3.sha256'); c4 = code_map(FWD / 'CODE_v4.sha256')
FROZEN = [k for k in c4 if Path(k).name in ('longlib.py', 'cslib.py', 'swinglib.py', 'mix02_mixlib_copy.py', 'mix04lib_copy.py', 'mix05lib.py', 'forward_eval.py')] + ['PREREG.txt']
for k in FROZEN:
    act = sha(MIX5 / k)
    rec(f'FROZEN:{k}', f'{k}：CODE_v4＝CODE_v3＝實際檔', c4.get(k) == c3.get(k) == act, f'v4 {str(c4.get(k))[:12]} v3 {str(c3.get(k))[:12]} 實際 {act[:12]}')
rec('FROZEN:n', '凍結程式 7 個＋PREREG 全部登錄', len(FROZEN) == 8, FROZEN)

# v4 程式不重新定義凍結模組的規則函式
frozen_names = set()
for k in FROZEN[:-1]:
    frozen_names |= set(funcs(MIX5 / k))
over = {}
for p in sorted(FWD.glob('*_v4.py')) + [FWD / 'fwdv4lib.py', FWD / 'loader_v4.py']:
    s = set(funcs(p)) & frozen_names
    s -= {'main', 'run', 'load', 'compare', 'sha_bytes', 'sha'}   # 程式進入點／雜湊工具等通用名稱（非規則；且不 monkeypatch 凍結模組，見下）
    if s:
        over[p.name] = sorted(s)
patch = []
for p in sorted(FWD.glob('*_v4.py')) + [FWD / 'fwdv4lib.py', FWD / 'loader_v4.py']:
    t = ast.parse(p.read_text(encoding='utf-8'))
    for n in ast.walk(t):
        if isinstance(n, ast.Assign):
            for tg in n.targets:
                if isinstance(tg, ast.Attribute) and isinstance(tg.value, ast.Name) and tg.value.id in ('MX', 'SL', 'L', 'M', 'FE0', 'CS', 'LL') and tg.attr in frozen_names:
                    patch.append(f'{p.name}:{tg.value.id}.{tg.attr}')
rec('NOOVERRIDE', 'v4 程式未定義與凍結規則函式同名的函式、未對凍結模組的函式屬性賦值（monkeypatch）', not over and not patch, f'同名 {over}；賦值 {patch}')

with open(T4 / 'test_v4_rules_ast_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(RES[0].keys())); w.writeheader(); w.writerows(RES)
print(f'\n合計 {sum(r["passed"] for r in RES)}/{len(RES)} 通過')
