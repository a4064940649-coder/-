#!/usr/bin/env python3
"""FWD-04：證明 v5 沒有改任何策略規則（選股、進出場、配置、環境判定）。（由 FWD-03 test_v4_rules_ast.py 改寫：比較對象換成 v4 vs v5。）
(1) 規則函式 AST 比對（去掉 docstring 後 ast.dump 相同）：v4 檔（forward/）vs v5 檔（forward/v5/）；另比 loader 與 lib 的規則／載入函式。
(2) 兩版共有的大寫模組常數（規則參數）逐一比對值（含 loader、lib）；不同者列出並說明（只允許紀錄檔名／版本字串／N12 比對鍵等非規則常數）。
(3) 凍結程式（longlib、cslib、swinglib、mix02_mixlib_copy、mix04lib_copy、mix05lib、forward_eval）與 PREREG、nav_hist、hist_ref_v3、e50_spliced：CODE_v5＝CODE_v4＝實際檔 sha。
(4) v5 程式不定義任何凍結模組中的規則函式名稱、不對凍結模組屬性賦值（不覆寫凍結規則）。
只讀檔、不 import 被測程式。python3 -I -B test_v5_rules_ast.py > test_v5_rules_ast_stdout.txt"""
import ast, csv, hashlib
from pathlib import Path

MIX5 = Path('/home/user/-/research/tw_stock_selection/agents/mix05'); FWD = MIX5 / 'forward'; T5 = FWD / 'test_v5'; V5 = FWD / 'v5'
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


PAIRS = [('monthly_check', ['decide', 'execution', 'norm', 'month_rows', 'write_rows', '_mis_key']),
         ('picks_snapshot', ['compute_picks', 'check_signal']),
         ('forward_eval', ['keys_for', 'chain_check', 'check_window', 'picks_audit', 'finalize', 'ledger_path', 'json_path']),
         ('acceptance_check', ['nav_frame', 'compare']),
         ('loader', ['configure', 'restore', 'load', 'panel_info', 'usable_last', 'input_files', 'hist_digests', 'verify_hist', 'verify_loaded_set'])]
LIBRULES = ['month_last_trading_day', 'year_last_trading_day', 'cross_check', 'trading_lag', 'read_strict', 'rows_not_in_calendar', 'e50_hist_check',
            'd_digest', 'panel_digest', 'arr_sha', '_canon', '_align_cols', 'compare_digest', 'truncate_synth', 'synth_calendar', 'load_calendar',
            'load_calendar_primary', '_cal_from_list', 'tsd_market_days', 'load_hist_ref', 'load_frozen', 'read_rows', 'write_json_new']
P4 = lambda base: FWD / f'{base}_v4.py'
P5 = lambda base: V5 / f'{base}_v5.py'
for base, names in PAIRS:
    f4 = funcs(P4(base)); f5 = funcs(P5(base))
    for nm in names:
        ok = nm in f4 and nm in f5 and f4[nm] == f5[nm]
        rec(f'AST:{base}.{nm}', f'{base}_v4.{nm} 與 {base}_v5.{nm} AST 相同（去 docstring）', ok, f'v4 有 {nm in f4}、v5 有 {nm in f5}、相同 {ok}')
    same_all = sorted(n for n in set(f4) & set(f5) if f4[n] == f5[n]); diff_all = sorted(n for n in set(f4) & set(f5) if f4[n] != f5[n])
    print(f'   {base}：兩版共有函式 {len(set(f4) & set(f5))}，相同 {same_all}；不同（非規則：程序／核對）{diff_all}；v5 新增 {sorted(set(f5) - set(f4))}')
fl4 = funcs(FWD / 'fwdv4lib.py'); fl5 = funcs(V5 / 'fwdv5lib.py')
for nm in LIBRULES:
    ok = nm in fl4 and nm in fl5 and fl4[nm] == fl5[nm]
    rec(f'AST:lib.{nm}', f'fwdv4lib.{nm} 與 fwdv5lib.{nm} AST 相同', ok, f'v4 有 {nm in fl4}、v5 有 {nm in fl5}、相同 {ok}')
print(f'   lib：不同（非規則：核對／git／載入）{sorted(n for n in set(fl4) & set(fl5) if fl4[n] != fl5[n])}；v5 新增 {sorted(set(fl5) - set(fl4))}')

# 常數
ALLOWED = {'LEDGER', 'LEDGER_COLS', 'TOOL_VERSION', 'OLD_OK', 'PREV_OK', 'KEYS', 'COLS', 'REG', 'REG_COLS', 'ACC_LEDGER', 'FWD', 'FAIL_KINDS', 'N15_DATE', 'META_COLS',
           # LD／F＝已載入的 loader／fwdlib 模組參照（v5 模組）；lib：紀錄檔名、程式路徑、模組表（v5 路徑）、git 執行檔（D9）、tsd 欄位（D2）；皆非規則參數
           'LD', 'F', 'TOOL', 'RECORD_PATTERNS', 'MODULES', 'GUARD_DIRS', 'DATA_DEPS', 'GIT', 'IMMUTABLE_SUFFIX', 'TSD_COLS', 'CODE_V4', 'CODE_V5', '_IMPORTABLE'}
RULE_CONSTS = ['HIST_END', 'FWD_SEG_START', 'CAL_MIN_STOCKS', 'TPE_CLOSE_UTC', 'HALT_CAP', 'ANCHOR_COMMIT', 'E50_CODE', 'N_PICK', 'DEADLINE_TD', 'REAL_YEARS',
               'SYN_YEARS', 'CELLS2', 'SETTLED', 'PANEL_KEYS', 'PANEL_FILES', 'NOTE_E']
pairs_c = [(P4(b), P5(b), b) for b, _ in PAIRS] + [(FWD / 'fwdv4lib.py', V5 / 'fwdv5lib.py', 'lib')]
for a4, a5, base in pairs_c:
    c4 = consts(a4); c5 = consts(a5)
    diff = sorted(k for k in set(c4) & set(c5) if c4[k] != c5[k])
    bad = [k for k in diff if k not in ALLOWED]
    rule_same = [k for k in RULE_CONSTS if k in c4 and k in c5 and c4[k] == c5[k]]
    rule_bad = [k for k in RULE_CONSTS if k in c4 and (k not in c5 or c4[k] != c5[k])]
    rec(f'CONST:{base}', f'{base} v4／v5 共有大寫常數（規則參數相同）', not bad and not rule_bad,
        f'共有 {len(set(c4) & set(c5))}；不同 {diff}（允許：紀錄檔名／路徑／版本字串）；不允許的不同 {bad}；規則常數相同 {rule_same}；不同 {rule_bad}')

# 凍結程式 sha
def code_map(p):
    m = {}
    for ln in Path(p).read_text(encoding='utf-8').splitlines():
        if ln.strip() and not ln.startswith('#'):
            h, rel = ln.split(None, 1); m[rel.strip()] = h
    return m


c3 = code_map(FWD / 'CODE_v4.sha256'); c4 = code_map(FWD / 'CODE_v5.sha256')
FROZEN = [k for k in c4 if Path(k).name in ('longlib.py', 'cslib.py', 'swinglib.py', 'mix02_mixlib_copy.py', 'mix04lib_copy.py', 'mix05lib.py', 'forward_eval.py')] + ['PREREG.txt', 'nav_hist.csv.gz', 'forward/hist_ref_v3.json', '../s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv']
for k in FROZEN:
    act = sha(MIX5 / k)
    rec(f'FROZEN:{k}', f'{k}：CODE_v5＝CODE_v4＝實際檔', c4.get(k) == c3.get(k) == act, f'v5 {str(c4.get(k))[:12]} v4 {str(c3.get(k))[:12]} 實際 {act[:12]}')
rec('FROZEN:n', '凍結程式 7 個＋4 個資料依賴全部登錄', len(FROZEN) == 11, FROZEN)

# v4 程式不重新定義凍結模組的規則函式
frozen_names = set()
for k in FROZEN[:7]:
    frozen_names |= set(funcs(MIX5 / k))
over = {}
for p in sorted(V5.glob('*.py')):
    s = set(funcs(p)) & frozen_names
    s -= {'main', 'run', 'load', 'compare', 'sha_bytes', 'sha'}   # 程式進入點／雜湊工具等通用名稱（非規則；且不 monkeypatch 凍結模組，見下）
    if s:
        over[p.name] = sorted(s)
patch = []
for p in sorted(V5.glob('*.py')):
    t = ast.parse(p.read_text(encoding='utf-8'))
    for n in ast.walk(t):
        if isinstance(n, ast.Assign):
            for tg in n.targets:
                if isinstance(tg, ast.Attribute) and isinstance(tg.value, ast.Name) and tg.value.id in ('MX', 'SL', 'L', 'M', 'FE0', 'CS', 'LL') and tg.attr in frozen_names:
                    patch.append(f'{p.name}:{tg.value.id}.{tg.attr}')
rec('NOOVERRIDE', 'v5 程式未定義與凍結規則函式同名的函式、未對凍結模組的函式屬性賦值（monkeypatch）', not over and not patch, f'同名 {over}；賦值 {patch}')

with open(T5 / 'test_v5_rules_ast_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(RES[0].keys())); w.writeheader(); w.writerows(RES)
print(f'\n合計 {sum(r["passed"] for r in RES)}/{len(RES)} 通過')
