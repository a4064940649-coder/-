#!/usr/bin/env python3
"""GOV07c 確認題　每日程式的靜態檢查（AST；白名單制——D-197 ⑦、MON_DESIGN_REVIEW 第六節必改 (a)）。不執行被檢查的程式，只讀原始碼。
用法：python3 -I -B fwd_guard.py <檔> [<檔> …]　　全部通過結束碼 0 並印各檔 sha256；有違規結束碼 1 並逐條列出。
每支每日程式都適用：
  W1 import 白名單：只准列舉的標準庫模組（工具程式）；進入點另准 numpy、pandas、s19lib（及 from s19lib import 12 個模組名與 COSTS）。
     不在名單上的一律不准（mtlib、benchlib*、scipy、statsmodels、run_official、importlib、runpy、ctypes、multiprocessing、socket、statistics…）。
  W2 禁用呼叫與名稱：exec、eval、compile、__import__、getattr、setattr、globals、locals、vars、breakpoint、input；
     __builtins__、__dict__、__globals__、__class__、__subclasses__、__getattribute__、__loader__、__spec__。
     delattr／hasattr 只准用在面板物件 P（逐字重現 run_official.py L61～63）。
  W3 判定量相關名稱不得出現（定義、呼叫、屬性、變數、關鍵字皆算；含 D-192 ③ 與引擎鏈自帶的統計函式）。
  W4 門檻常數 2.449998、2.45 不得出現。
  W5 子行程：只有組裝工具可用 subprocess.run，且第一個參數必須是以字面 'git' 開頭的 list；進入點不得 import subprocess。
進入點（import 了引擎鏈模組的檔）另加：
  E1 對引擎鏈模組屬性的賦值只能是覆寫清單（12 個快取目錄、五個開關、END、START、7 個輸入路徑、4 個毒化路徑）；不得用下標改寫其內容。
  E2 引擎鏈模組只能以「模組.屬性」出現，且屬性必須在清單內（覆寫清單、8 個函式、__file__、_REV_DL_CACHE）；不得把模組物件另存、傳遞或改名。
  E3 對引擎鏈模組的呼叫只能是 8 個函式：load、e50_fix_suspension、innov_panel、universe、rev_std、a10_rows、make_signal_s10、simulate_s10；
     simulate_s10 必須恰為 (P, Sg, U, sat_w=0.7, sizing='W10', lock=False, cost=COSTS['strict'], capital=1e6)、只出現一次；make_signal_s10 必須 shift=0。
  E4 numpy／pandas 只准用列舉的屬性（isfinite、ascontiguousarray、Timestamp、DatetimeIndex、read_csv、Period、period_range、concat、DataFrame、PeriodIndex、__version__）。
  E5 任何物件上都不得出現數值彙總或變換的方法名（mean、std、sum、cumsum、diff、pct_change、corr、rolling、log、sqrt…）與內建 sum、pow、divmod。
  E6 引擎回傳的 nav、lg、st 不得出現在算術、比較、布林運算式內（只搬運，不計算）。
  E7 simulate_s10 之後不得再呼叫引擎鏈模組；numpy 只准 ascontiguousarray（算雜湊用）、pandas 不得再呼叫（模擬之後只做寫檔與雜湊）。
限制（照實寫）：語法層檢查保證的是「這支鎖雜湊的程式沒有這些寫法」，不是「技術上算不出判定量」；仍須逐行審查與登記文件 11.2 的紀律。"""
import sys, ast, hashlib
from pathlib import Path

ENGINE = {'s19lib', 's10lib', 's9lib', 's8lib', 's7lib', 's6lib', 's5lib', 's4lib', 's3lib', 's2lib', 'stlib', 'cslib'}
STD_OK = {'sys', 'os', 'io', 'csv', 'gzip', 'json', 'time', 'math', 'hashlib', 'argparse', 'resource', 'platform', 'gc', 'pathlib', 'shutil', 'datetime'}
TOOL_OK = STD_OK | {'subprocess'}
ENTRY_OK = STD_OK | {'numpy', 'pandas', 's19lib'}
BAD_CALLS = {'exec', 'eval', 'compile', '__import__', 'getattr', 'setattr', 'globals', 'locals', 'vars', 'breakpoint', 'input'}
BAD_DUNDER = {'__builtins__', '__dict__', '__globals__', '__class__', '__subclasses__', '__getattribute__', '__loader__', '__spec__', '__import__'}
BAD_NAMES = {'psr', 'dsr', 'hac_mean_t', 'hac_cov', 'nw_lag', 'sharpe_diff_lw', 'sharpe_diff_jk_memmel', 'compare', 'judge', '_evaluate', 'excess_frame',
             'excess_full_calendar', 'metrics', 'risk_match', 'cagr', 'maxdd', 'sharpe', 'tstat', 'pvalue', 'zscore', 'monthly_excess_t', 'window_stats',
             'window', 'yearly', 'monthly', 'drop_best3_t', 'beta_alpha', 'ann_vol', 'vs0050_trades', 'trade_stats', 'excess', 'alpha', 'beta', 'seg_dd', 'dd_dates'}
BAD_CONST = (2.449998, 2.45)
REDUCERS = {'mean', 'std', 'var', 'sum', 'cumsum', 'cumprod', 'prod', 'diff', 'pct_change', 'corr', 'cov', 'rolling', 'ewm', 'expanding', 'log', 'log1p', 'exp',
            'sqrt', 'median', 'quantile', 'describe', 'cummax', 'cummin', 'shift', 'dot', 'apply', 'agg', 'aggregate', 'resample', 'groupby', 'sem', 'skew',
            'kurt', 'nanmean', 'nanstd', 'nansum', 'average', 'power', 'divide', 'subtract', 'pow', 'divmod', 'statistics', 'einsum', 'matmul', 'transform', 'pipe', 'eval', 'query'}
ASSIGN_OK = {('s19lib', 'S19'), ('s10lib', 'S10'), ('s9lib', 'S9'), ('s8lib', 'S8'), ('s7lib', 'S7'), ('s6lib', 'S6'), ('s5lib', 'S5'), ('s4lib', 'S4'),
             ('s3lib', 'S3'), ('s2lib', 'S2'), ('stlib', 'S1'), ('cslib', 'TMP'),
             ('cslib', 'EXRIGHT_FIX'), ('cslib', 'DEADLINE_FIX'), ('cslib', 'INS15_MASK'), ('cslib', 'REDUCE_FIX'), ('cslib', 'E50_SOURCE'),
             ('cslib', 'END'), ('stlib', 'START'), ('cslib', 'RAW'), ('cslib', 'TWT49U_DIR'), ('cslib', 'REDUCE_CSV'), ('cslib', 'REV_DEADLINE_DIR'),
             ('cslib', 'E50_OFFICIAL_CSV'), ('cslib', 'TWII_CSV'), ('stlib', 'REV_CSV'),
             ('cslib', 'E50_CSV'), ('cslib', 'PEAD'), ('cslib', 'DISP_CSV'), ('s4lib', 'STOCK_LIST')}
CALL_OK = {('s19lib', 'load'), ('s19lib', 'e50_fix_suspension'), ('s4lib', 'innov_panel'), ('stlib', 'universe'), ('s19lib', 'rev_std'),
           ('s19lib', 'a10_rows'), ('s10lib', 'make_signal_s10'), ('s10lib', 'simulate_s10')}
READ_OK = ASSIGN_OK | CALL_OK | {(m, '__file__') for m in ENGINE} | {('cslib', '_REV_DL_CACHE')}
NP_OK = {'isfinite', 'ascontiguousarray', '__version__', '__file__'}
PD_OK = {'Timestamp', 'DatetimeIndex', 'read_csv', 'Period', 'period_range', 'concat', 'DataFrame', 'PeriodIndex', '__version__', '__file__'}
RESULT_NAMES = {'nav', 'lg', 'st'}
SIM_KW = "{'capital': '1000000.0', 'cost': \"COSTS['strict']\", 'lock': 'False', 'sat_w': '0.7', 'sizing': \"'W10'\"}"


def _targets(node):
    if isinstance(node, (ast.Tuple, ast.List)):
        for e in node.elts:
            yield from _targets(e)
    else:
        yield node


def check_source(src, name='<src>'):
    """回傳違規清單（空＝通過）。"""
    tree = ast.parse(src, filename=name)
    v = []
    mods, alias = set(), {}                                  # 匯入的頂層模組；別名 → 模組
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                mods.add(a.name.split('.')[0]); alias[a.asname or a.name.split('.')[0]] = a.name
        elif isinstance(n, ast.ImportFrom):
            mods.add((n.module or '').split('.')[0])
    is_entry = bool(mods & ENGINE)
    ok_mods = ENTRY_OK if is_entry else TOOL_OK
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.name not in ok_mods:
                    v.append(f'W1 L{n.lineno} import {a.name}')
                if a.name in ENGINE | {'numpy', 'pandas'} and (a.asname or a.name) != {'numpy': 'np', 'pandas': 'pd'}.get(a.name, a.name):
                    v.append(f'W1 L{n.lineno} import {a.name} 不得改名為 {a.asname}')
        elif isinstance(n, ast.ImportFrom):
            mod = n.module or ''
            if n.level or mod not in ok_mods:
                v.append(f'W1 L{n.lineno} from {mod} import …')
            for a in n.names:
                if mod == 's19lib' and (a.name not in (ENGINE | {'COSTS'}) or a.asname):
                    v.append(f'W1 L{n.lineno} from s19lib import {a.name}')
                if mod in ('numpy', 'pandas') or a.name == '*':
                    v.append(f'W1 L{n.lineno} from {mod} import {a.name}')
                if mod == 'pathlib' and a.name != 'Path':
                    v.append(f'W1 L{n.lineno} from pathlib import {a.name}')
    parent = {}
    for n in ast.walk(tree):
        for c in ast.iter_child_nodes(n):
            parent[c] = n
    sim_lines = [n.lineno for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'simulate_s10']
    if is_entry and len(sim_lines) != 1:
        v.append(f'E3 simulate_s10 出現 {len(sim_lines)} 次（須恰一次）')
    sim_line = sim_lines[0] if len(sim_lines) == 1 else 10 ** 9
    for n in ast.walk(tree):
        ln = getattr(n, 'lineno', '?')
        nm = n.id if isinstance(n, ast.Name) else n.attr if isinstance(n, ast.Attribute) else n.name if isinstance(n, (ast.FunctionDef, ast.ClassDef)) else \
            n.arg if isinstance(n, (ast.arg, ast.keyword)) else None
        if nm in BAD_NAMES:
            v.append(f'W3 L{ln} 名稱 {nm}')
        if nm in BAD_DUNDER:
            v.append(f'W2 L{ln} 名稱 {nm}')
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            if n.func.id in BAD_CALLS:
                v.append(f'W2 L{ln} 呼叫 {n.func.id}')
            if n.func.id in ('delattr', 'hasattr') and not (n.args and isinstance(n.args[0], ast.Name) and n.args[0].id == 'P'):
                v.append(f'W2 L{ln} {n.func.id} 只准用在 P')
        if isinstance(n, ast.Constant) and isinstance(n.value, float) and any(abs(n.value - c) < 1e-9 for c in BAD_CONST):
            v.append(f'W4 L{ln} 常數 {n.value}')
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == 'subprocess':
            call = parent.get(n)
            good = (n.attr == 'run' and isinstance(call, ast.Call) and call.func is n and call.args and isinstance(call.args[0], ast.List) and call.args[0].elts
                    and isinstance(call.args[0].elts[0], ast.Constant) and call.args[0].elts[0].value == 'git')
            if not good:
                v.append(f'W5 L{ln} subprocess.{n.attr} 不是字面 git 指令')
        if isinstance(n, ast.Name) and n.id == 'subprocess' and not isinstance(parent.get(n), ast.Attribute):
            v.append(f'W5 L{ln} subprocess 模組物件被另存或傳遞')
        if not is_entry:
            continue
        # ---- 進入點
        tg = []
        if isinstance(n, ast.Assign):
            tg = [t for x in n.targets for t in _targets(x)]
        elif isinstance(n, (ast.AugAssign, ast.AnnAssign)):
            tg = [n.target]
        elif isinstance(n, ast.Delete):
            tg = list(n.targets)
        elif isinstance(n, (ast.For, ast.comprehension)):
            tg = list(_targets(n.target))
        elif isinstance(n, ast.NamedExpr):
            tg = [n.target]
        for t in tg:
            if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id in ENGINE and (t.value.id, t.attr) not in ASSIGN_OK:
                v.append(f'E1 L{t.lineno} 賦值 {t.value.id}.{t.attr}')
            if isinstance(t, ast.Subscript):
                b = t.value
                while isinstance(b, (ast.Subscript, ast.Attribute)) and not (isinstance(b, ast.Attribute) and isinstance(b.value, ast.Name)):
                    b = b.value
                if isinstance(b, ast.Attribute) and isinstance(b.value, ast.Name) and b.value.id in ENGINE:
                    v.append(f'E1 L{t.lineno} 改寫 {b.value.id}.{b.attr}[…]')
                if isinstance(t.value, ast.Name) and t.value.id == 'COSTS':
                    v.append(f'E1 L{t.lineno} 改寫 COSTS[…]')
            if isinstance(t, ast.Name) and t.id in ENGINE | {'COSTS', 'np', 'pd'}:
                v.append(f'E2 L{t.lineno} 名稱 {t.id} 被重新賦值')
        if isinstance(n, ast.Name) and n.id in ENGINE and isinstance(n.ctx, ast.Load):
            p = parent.get(n)
            if not (isinstance(p, ast.Attribute) and p.value is n):
                v.append(f'E2 L{ln} 模組 {n.id} 被另存或傳遞')
            elif (n.id, p.attr) not in READ_OK:
                v.append(f'E2 L{ln} 屬性 {n.id}.{p.attr} 不在清單內')
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.value.id in ENGINE:
            key = (n.func.value.id, n.func.attr)
            if key not in CALL_OK:
                v.append(f'E3 L{ln} 呼叫 {key[0]}.{key[1]}')
            kw = {k.arg: ast.unparse(k.value) for k in n.keywords}
            if key == ('s10lib', 'simulate_s10') and (str(dict(sorted(kw.items()))) != SIM_KW or [ast.unparse(x) for x in n.args] != ['P', 'Sg', 'U']):
                v.append(f'E3 L{ln} simulate_s10 參數不是標準路徑')
            if key == ('s10lib', 'make_signal_s10') and (kw != {'shift': '0'} or len(n.args) != 3):
                v.append(f'E3 L{ln} make_signal_s10 參數不是位移 0')
            if ln > sim_line:
                v.append(f'E7 L{ln} 模擬之後呼叫引擎 {key[0]}.{key[1]}')
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in ('np', 'pd', 'numpy', 'pandas'):
            if n.attr not in (NP_OK if n.value.id in ('np', 'numpy') else PD_OK):
                v.append(f'E4 L{ln} {n.value.id}.{n.attr} 不在清單內')
            elif ln > sim_line and isinstance(parent.get(n), ast.Call) and parent[n].func is n and n.attr != 'ascontiguousarray':
                v.append(f'E7 L{ln} 模擬之後呼叫 {n.value.id}.{n.attr}')
        if isinstance(n, ast.Name) and n.id in ('np', 'pd', 'numpy', 'pandas') and isinstance(n.ctx, ast.Load) and not isinstance(parent.get(n), ast.Attribute):
            v.append(f'E4 L{ln} {n.id} 被另存或傳遞')
        if (isinstance(n, ast.Attribute) and n.attr in REDUCERS) or (isinstance(n, ast.Name) and n.id in REDUCERS):
            v.append(f'E5 L{ln} 彙總或變換 {nm}')
        if isinstance(n, (ast.BinOp, ast.Compare, ast.AugAssign, ast.UnaryOp, ast.BoolOp)):
            for s in ast.walk(n):
                if isinstance(s, ast.Name) and s.id in RESULT_NAMES:
                    v.append(f'E6 L{ln} {s.id} 出現在運算式內'); break
    return sorted(set(v))


def main():
    bad = 0
    for f in sys.argv[1:]:
        b = Path(f).read_bytes()
        v = check_source(b.decode('utf-8'), f)
        print(('FAIL' if v else 'PASS'), hashlib.sha256(b).hexdigest(), f)
        for x in v:
            print('   ', x)
        bad += bool(v)
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
