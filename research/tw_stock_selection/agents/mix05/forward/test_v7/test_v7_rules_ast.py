#!/usr/bin/env python3
"""FWD-06：證明 v7 沒有改任何策略規則（選股、進出場、配置、環境判定）。（由 FWD-05 test_v6_rules_ast.py 改寫：比較對象為 v4、v5、v6 各自 vs v7 三組。）
(1) 規則函式 AST 比對（去掉 docstring 後 ast.dump 相同）：v4 檔（forward/）、v5 檔（forward/v5/）、v6 檔（forward/v6/）各自 vs v7 檔（forward/v7/）；另比 loader 與 lib 的規則／載入函式；
    picks_snapshot.write_snapshot 另把字串中的版本號（v4～v7）正規化後比對（差別只在 meta 鍵名與 tool_version，同 MON-57 R01w）。
(2) 共有的大寫模組常數（規則參數）逐一比對值（含 loader、lib）；不同者列出並說明（只允許紀錄檔名／版本字串／程序容差等非規則常數）。
(3) 凍結程式（longlib、cslib、swinglib、mix02_mixlib_copy、mix04lib_copy、mix05lib、forward_eval）與 PREREG、nav_hist、hist_ref_v3、e50_spliced：CODE_v7＝CODE_v6＝CODE_v5＝CODE_v4＝實際檔 sha，
    並等於任務單值（PREREG 57ded5ca…、e50_spliced 54b94cda…、hist_ref_v3 429b5bfb…、nav_hist 33370507…）。
(4) v7 程式不定義任何凍結模組中的規則函式名稱、不對凍結模組屬性賦值（不覆寫凍結規則）。
只讀檔、不 import 被測程式。python3 -I -B test_v7_rules_ast.py > test_v7_rules_ast_stdout.txt"""
import ast, csv, hashlib
from pathlib import Path

MIX5 = Path('/home/user/-/research/tw_stock_selection/agents/mix05'); FWD = MIX5 / 'forward'; T6 = FWD / 'test_v7'; V5 = FWD / 'v5'; V6 = FWD / 'v6'; V7 = FWD / 'v7'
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
P6v = lambda base: V6 / f'{base}_v6.py'
P6 = lambda base: V7 / f'{base}_v7.py'
for tag, PX in (('v4', P4), ('v5', P5), ('v6', P6v)):
    for base, names in PAIRS:
        fa = funcs(PX(base)); f6 = funcs(P6(base))
        for nm in names:
            ok = nm in fa and nm in f6 and fa[nm] == f6[nm]
            rec(f'AST:{tag}:{base}.{nm}', f'{base}_{tag}.{nm} 與 {base}_v7.{nm} AST 相同（去 docstring）', ok, f'{tag} 有 {nm in fa}、v7 有 {nm in f6}、相同 {ok}')
        same_all = sorted(n for n in set(fa) & set(f6) if fa[n] == f6[n]); diff_all = sorted(n for n in set(fa) & set(f6) if fa[n] != f6[n])
        print(f'   {tag}→v7 {base}：共有函式 {len(set(fa) & set(f6))}，相同 {same_all}；不同（非規則：程序／核對）{diff_all}；v7 新增 {sorted(set(f6) - set(fa))}')
    fla = {'v4': lambda: funcs(FWD / 'fwdv4lib.py'), 'v5': lambda: funcs(V5 / 'fwdv5lib.py'), 'v6': lambda: funcs(V6 / 'fwdv6lib.py')}[tag](); fl6 = funcs(V7 / 'fwdv7lib.py')
    for nm in LIBRULES:
        ok = nm in fla and nm in fl6 and fla[nm] == fl6[nm]
        rec(f'AST:{tag}:lib.{nm}', f'fwd{tag}lib.{nm} 與 fwdv7lib.{nm} AST 相同', ok, f'{tag} 有 {nm in fla}、v7 有 {nm in fl6}、相同 {ok}')
    print(f'   {tag}→v7 lib：不同（非規則：核對／git／載入）{sorted(n for n in set(fla) & set(fl6) if fla[n] != fl6[n])}；v7 新增 {sorted(set(fl6) - set(fla))}')
# v5→v7：v5 已驗證為規則等價的其餘共用程序函式（MON-56 R01 列出的 35 個中與規則計算相關者）也逐一比對，供 v5／v7 判斷一致性佐證
V5SAME = ['segment_compare', 'e50_rows_check', 'ohlc_check', 'e50_ref_check', '_e50_tsd', 'traded_mask', 'tsd_rows', 'tsd_files', '_months',
          'month_last_trading_day', 'cross_check', 'read_strict', 'load_calendar_file', 'load_calendar_primary']
fl6 = funcs(V7 / 'fwdv7lib.py')
for tg_, fl5 in (('v5', funcs(V5 / 'fwdv5lib.py')), ('v6', funcs(V6 / 'fwdv6lib.py'))):
    for nm in V5SAME:
        ok = nm in fl5 and nm in fl6 and fl5[nm] == fl6[nm]
        rec(f'AST:{tg_}:lib+.{nm}', f'fwd{tg_}lib.{nm} 與 fwdv7lib.{nm} AST 相同（判斷用到的資料核對函式，v7 未改）', ok, f'{tg_} 有 {nm in fl5}、v7 有 {nm in fl6}、相同 {ok}')
# write_snapshot：版本字串正規化後相同（MON-57 R01w）
import re as _re
def _wsnorm(path):
    return _re.sub(r'v[4-7]', 'vN', funcs(path).get('write_snapshot', ''))
for tag, PX in (('v4', P4), ('v5', P5), ('v6', P6v)):
    a_, b_ = _wsnorm(PX('picks_snapshot')), _wsnorm(P6('picks_snapshot'))
    rec(f'AST:{tag}:picks_snapshot.write_snapshot~', f'picks_snapshot_{tag}.write_snapshot 與 v7 版本字串正規化後 AST 相同', bool(a_) and a_ == b_, f'相同 {a_ == b_}')

# 常數
ALLOWED = {'LEDGER', 'LEDGER_COLS', 'TOOL_VERSION', 'OLD_OK', 'PREV_OK', 'KEYS', 'COLS', 'REG', 'REG_COLS', 'ACC_LEDGER', 'FWD', 'FAIL_KINDS', 'N15_DATE', 'META_COLS',
           # v7：RATIO_TOL＝D1 程序容差（E3：絕對 1e-9 → 相對 1e-6；v4 無此常數）、REV_COLS＝修正紀錄欄（加 current_commit）、SNAP_PREFIX＝快照檔名、_GIT_READ＝唯讀 git 子指令（加 fsck）
           'RATIO_TOL', 'REV_COLS', 'SNAP_PREFIX', '_GIT_READ', 'V7DIR', 'CODE_V7',
           # v7（FWD-06）：F2 放行／F5 時間常數（v6 無）；ERRATA 註解改寫；PREV_OK 加 monthly_check_v6（程序：接受 v6 寫的列）
           'REL_SECTION', 'REL_RE', 'ACK_MIN', 'TIME_SKEW', 'LATE_KIND', 'CODE_V6_PRED', 'ERRATA',
           # LD／F＝已載入的 loader／fwdlib 模組參照（v5 模組）；lib：紀錄檔名、程式路徑、模組表（v5 路徑）、git 執行檔（D9）、tsd 欄位（D2）；皆非規則參數
           'LD', 'F', 'TOOL', 'RECORD_PATTERNS', 'MODULES', 'GUARD_DIRS', 'DATA_DEPS', 'GIT', 'IMMUTABLE_SUFFIX', 'TSD_COLS', 'CODE_V4', 'CODE_V5', 'CODE_V6', '_IMPORTABLE',
           'GIT_CFG_DENY_SECTIONS', 'GIT_CFG_DENY_KEYS', 'GIT_CFG_DENY_SUFFIX', 'GIT_SAFE_CFG'}
RULE_CONSTS = ['HIST_END', 'FWD_SEG_START', 'CAL_MIN_STOCKS', 'TPE_CLOSE_UTC', 'HALT_CAP', 'ANCHOR_COMMIT', 'E50_CODE', 'N_PICK', 'DEADLINE_TD', 'REAL_YEARS',
               'SYN_YEARS', 'CELLS2', 'SETTLED', 'PANEL_KEYS', 'PANEL_FILES', 'NOTE_E', 'FWD0', 'RN', 'KEYS', 'EXKEYS', 'COLS', 'COLS_V1', 'N15_DATE', 'SETTLE_MD']
pairs_c = ([(P4(b), P6(b), b, 'v4') for b, _ in PAIRS] + [(FWD / 'fwdv4lib.py', V7 / 'fwdv7lib.py', 'lib', 'v4')] +
           [(P5(b), P6(b), b, 'v5') for b, _ in PAIRS] + [(V5 / 'fwdv5lib.py', V7 / 'fwdv7lib.py', 'lib', 'v5')] +
           [(P6v(b), P6(b), b, 'v6') for b, _ in PAIRS] + [(V6 / 'fwdv6lib.py', V7 / 'fwdv7lib.py', 'lib', 'v6')])
for a4, a5, base, tag in pairs_c:
    c4 = consts(a4); c5 = consts(a5)
    diff = sorted(k for k in set(c4) & set(c5) if c4[k] != c5[k])
    bad = [k for k in diff if k not in ALLOWED]
    rule_same = [k for k in RULE_CONSTS if k in c4 and k in c5 and c4[k] == c5[k]]
    rule_bad = [k for k in RULE_CONSTS if k in c4 and (k not in c5 or c4[k] != c5[k])]
    rec(f'CONST:{tag}:{base}', f'{base} {tag}／v7 共有大寫常數（規則參數相同）', not bad and not rule_bad,
        f'共有 {len(set(c4) & set(c5))}；不同 {diff}（允許：紀錄檔名／路徑／版本字串／程序容差）；不允許的不同 {bad}；規則常數相同 {rule_same}；不同 {rule_bad}')

# 凍結程式 sha
def code_map(p):
    m = {}
    for ln in Path(p).read_text(encoding='utf-8').splitlines():
        if ln.strip() and not ln.startswith('#'):
            h, rel = ln.split(None, 1); m[rel.strip()] = h
    return m


c3 = code_map(FWD / 'CODE_v4.sha256'); c4 = code_map(FWD / 'CODE_v5.sha256'); c5v6 = code_map(FWD / 'CODE_v6.sha256'); c6 = code_map(FWD / 'CODE_v7.sha256')
FROZEN = [k for k in c6 if Path(k).name in ('longlib.py', 'cslib.py', 'swinglib.py', 'mix02_mixlib_copy.py', 'mix04lib_copy.py', 'mix05lib.py', 'forward_eval.py')] + ['PREREG.txt', 'nav_hist.csv.gz', 'forward/hist_ref_v3.json', '../s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv']
TASK = {'PREREG.txt': '57ded5ca', 'nav_hist.csv.gz': '33370507', 'forward/hist_ref_v3.json': '429b5bfb', '../s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv': '54b94cda'}
for k in FROZEN:
    act = sha(MIX5 / k)
    ok = c6.get(k) == c5v6.get(k) == c4.get(k) == c3.get(k) == act and act.startswith(TASK.get(k, act[:8]))
    rec(f'FROZEN:{k}', f'{k}：CODE_v7＝CODE_v6＝CODE_v5＝CODE_v4＝實際檔' + ('＝任務單值' if k in TASK else ''), ok,
        f'v7 {str(c6.get(k))[:12]} v6 {str(c5v6.get(k))[:12]} v5 {str(c4.get(k))[:12]} v4 {str(c3.get(k))[:12]} 實際 {act[:12]}')
rec('FROZEN:n', '凍結程式 7 個＋4 個資料依賴全部登錄', len(FROZEN) == 11, FROZEN)

# v7 程式不重新定義凍結模組的規則函式
frozen_names = set()
for k in FROZEN[:7]:
    frozen_names |= set(funcs(MIX5 / k))
over = {}
for p in sorted(V7.glob('*.py')):
    s = set(funcs(p)) & frozen_names
    s -= {'main', 'run', 'load', 'compare', 'sha_bytes', 'sha'}   # 程式進入點／雜湊工具等通用名稱（非規則；且不 monkeypatch 凍結模組，見下）
    if s:
        over[p.name] = sorted(s)
patch = []
for p in sorted(V7.glob('*.py')):
    t = ast.parse(p.read_text(encoding='utf-8'))
    for n in ast.walk(t):
        if isinstance(n, ast.Assign):
            for tg in n.targets:
                if isinstance(tg, ast.Attribute) and isinstance(tg.value, ast.Name) and tg.value.id in ('MX', 'SL', 'L', 'M', 'FE0', 'CS', 'LL') and tg.attr in frozen_names:
                    patch.append(f'{p.name}:{tg.value.id}.{tg.attr}')
rec('NOOVERRIDE', 'v7 程式未定義與凍結規則函式同名的函式、未對凍結模組的函式屬性賦值（monkeypatch）', not over and not patch, f'同名 {over}；賦值 {patch}')

with open(T6 / 'test_v7_rules_ast_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(RES[0].keys())); w.writeheader(); w.writerows(RES)
print(f'\n合計 {sum(r["passed"] for r in RES)}/{len(RES)} 通過')
