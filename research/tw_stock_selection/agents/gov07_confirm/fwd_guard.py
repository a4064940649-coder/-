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
  E4 numpy／pandas 只准用列舉的屬性（isfinite、ascontiguousarray、maximum（只用其 accumulate 算「到當日為止出現過的代號」）、Timestamp、DatetimeIndex、read_csv、Period、period_range、concat、DataFrame、PeriodIndex、
     __version__）。工具程式另准 re、html（fwd_archive 解析官方開休市公告；A1）、types（對照序列程式；A4）。
  E5 任何物件上都不得出現數值彙總或變換的方法名（mean、std、sum、cumsum、diff、pct_change、corr、rolling、log、sqrt…）與內建 sum、pow、divmod。
  E6 引擎回傳的 nav、lg、st 不得出現在算術、比較、布林運算式內（只搬運，不計算）。
  E7 simulate_s10 之後不得再呼叫引擎鏈模組；numpy 只准 ascontiguousarray（算雜湊用）、pandas 不得再呼叫（模擬之後只做寫檔與雜湊）。
  E8 （MON 預審 M5，白名單再收緊）
     a. sys.modules 只准當迴圈或生成式的走訪對象（不得下標、不得取出模組物件）。
     b. COSTS 只准以 COSTS['strict'] 出現兩次（模擬前的登記值斷言、simulate_s10 那一行）；不得再下標、取屬性、賦值或另存。
     c. 面板與結果物件 P、U、S、Sg、avA、nav、lg、st：不得對其屬性或下標賦值、刪除；直接取用的屬性與下標鍵只准列舉的那些；
        名稱本身（不帶屬性或下標）只准當 8 個引擎函式、dig、len、hasattr、delattr 的引數，或 make_signal_s10 那一行的 dict(S=S, av=avA)、
        pd.concat 疊快照列、L1 清單裡的 ('U', U)；所以不能另存成別名、不能傳給別的函式。模擬之後 P 只准取 IDX、COLS、T、N、t0 與幾個資訊欄。
     d. 覆寫清單每個屬性恰賦值一次（stlib.REV_CSV 兩次：預設路徑與快照迴圈）。
     e. 8 個引擎函式只准直接呼叫，不得當值另存；simulate_s10 的回傳值只准直接解開成 nav, lg, st。
     f. GUARD 只准在 _make_audit 內被寫。
     g. os 只准列舉的屬性（environ、path.realpath／basename、sep、devnull、fsdecode、O_* 旗標）。
     h. subprocess 只准三個字面指令、各恰一次：['git', '-C', str(REPO), 'ls-tree', 'HEAD', 'data/universe/daily/']（核對日 K 倉庫清單）與
        ['git', '-c', 'gc.auto=0', '-C', str(REPO), 'fsck', '--full', '--strict', '--no-dangling', '--no-progress']（N1：核對物件內容與名稱相符）、
        ['git', '-c', 'gc.auto=0', '-C', str(REPO), 'for-each-ref', '--format=%(refname)']（R1，D-232：只准 refs/heads/main 一筆參照）。
     i. 模擬之後不得有任何二元運算、複合賦值、一元運算（字串相加也不行；輸出一律用 join 與 f 字串）。
  E9 （MON_REVIEW_FWD_M1M9 N3：13 個新變體漏掉的 6 個；2026-12-20 補）
     a. 屬性名稱是雙底線者只准 __file__、__version__、__name__（擋 __closure__、__truediv__、__setitem__ 等以方法名代替運算子或改寫內容的寫法）；
        另 W2 全部程式都不准 __closure__、cell_contents、__code__、__defaults__、__kwdefaults__、f_locals、f_globals、f_back、gi_frame、tb_frame。
     b. 任何呼叫都不得帶 out= 關鍵字（np.maximum(…, out=P.AMT) 之類的就地改寫）；dict(…) 建構式除外。
     c. np.ascontiguousarray 的回傳值只准直接接 .tobytes()（算雜湊）；不得另存、不得呼叫其他方法。
     d. 0050 含息四個序列（P.E50、P.E50O、P.E50O_raw、P.E50C_raw；可帶下標）只准出現在 dig(…)、np.isfinite(…)、np.ascontiguousarray(…) 的引數，
        或與常數比較的比較式；不得另存、轉型、走訪或傳給其他函式（擋模擬前把 0050 含息序列存成別名）。
     e. 進入點不得 import math（擋 math.fsum 等不用運算子的彙總）；fsum、fmean、sumprod、hypot、dist 列入 E5 的彙總名稱。
對照序列程式（原始碼含 benchlib_locked 字樣者）改用另一組規則 B1～B4：
  B1 import 只准標準庫清單、numpy、pandas、types（A4：不再用 importlib，改為 compile＋exec 已驗雜湊的原始碼）；B2 benchlib 只准取列舉的屬性（Data、load_calendar_and_e50、
  load_rate_monthly、rf_daily、month_end_pos、b_0050、b_vol、三個預設檔名、__file__）；B3 compile／exec／setattr／vars／getattr 只准出現在逐字列舉的四行
  （編譯、在新模組內執行、把其餘函式換成拒絕函式那兩行）；B4 判定量相關名稱與門檻常數同 W3、W4。
限制（照實寫）：語法層檢查保證的是「這支鎖雜湊的程式沒有這些寫法」，不是「技術上算不出判定量」；仍須逐行審查與登記文件 11.2 的紀律。
  白名單已擋下 MON 預審 24 個與 MON 核對 13 個變體（2026-12-20 實測），但**不表示沒有漏網寫法**（D-197 ⑦）：未列舉的繞過寫法仍可能存在，
  前一版就曾在「24 個全抓到」之後被找出 6 個漏網。防線是雜湊鎖加逐行審查。"""
import sys, ast, hashlib
from pathlib import Path

ENGINE = {'s19lib', 's10lib', 's9lib', 's8lib', 's7lib', 's6lib', 's5lib', 's4lib', 's3lib', 's2lib', 'stlib', 'cslib'}
STD_OK = {'sys', 'os', 'io', 'csv', 'gzip', 'json', 'time', 'math', 'hashlib', 'argparse', 'resource', 'platform', 'gc', 'pathlib', 'shutil', 'datetime'}
TOOL_OK = STD_OK | {'subprocess', 'statistics', 're', 'html', 'types', 'fwd_events', 'fwd_revenue', 'fwd_inputs'}      # 工具程式之間互相 import 只限這幾支
ENTRY_OK = (STD_OK - {'math'}) | {'numpy', 'pandas', 's19lib', 'subprocess'}     # E9e：進入點不准 math
BAD_CALLS = {'exec', 'eval', 'compile', '__import__', 'getattr', 'setattr', 'globals', 'locals', 'vars', 'breakpoint', 'input'}
BAD_DUNDER = {'__builtins__', '__dict__', '__globals__', '__class__', '__subclasses__', '__getattribute__', '__loader__', '__spec__', '__import__',
              '__closure__', 'cell_contents', '__code__', '__defaults__', '__kwdefaults__', 'f_locals', 'f_globals', 'f_back', 'gi_frame', 'tb_frame'}   # 後 10 個：N3
BAD_NAMES = {'psr', 'dsr', 'hac_mean_t', 'hac_cov', 'nw_lag', 'sharpe_diff_lw', 'sharpe_diff_jk_memmel', 'compare', 'judge', '_evaluate', 'excess_frame',
             'excess_full_calendar', 'metrics', 'risk_match', 'cagr', 'maxdd', 'sharpe', 'tstat', 'pvalue', 'zscore', 'monthly_excess_t', 'window_stats',
             'window', 'yearly', 'monthly', 'drop_best3_t', 'beta_alpha', 'ann_vol', 'vs0050_trades', 'trade_stats', 'excess', 'alpha', 'beta', 'seg_dd', 'dd_dates'}
BAD_CONST = (2.449998, 2.45)
REDUCERS = {'mean', 'std', 'var', 'sum', 'cumsum', 'cumprod', 'prod', 'diff', 'pct_change', 'corr', 'cov', 'rolling', 'ewm', 'expanding', 'log', 'log1p', 'exp',
            'sqrt', 'median', 'quantile', 'describe', 'cummax', 'cummin', 'shift', 'dot', 'apply', 'agg', 'aggregate', 'resample', 'groupby', 'sem', 'skew',
            'kurt', 'nanmean', 'nanstd', 'nansum', 'average', 'power', 'divide', 'subtract', 'pow', 'divmod', 'statistics', 'einsum', 'matmul', 'transform', 'pipe', 'eval', 'query',
            'fsum', 'fmean', 'sumprod', 'hypot', 'dist'}
ASSIGN_OK = {('s19lib', 'S19'), ('s10lib', 'S10'), ('s9lib', 'S9'), ('s8lib', 'S8'), ('s7lib', 'S7'), ('s6lib', 'S6'), ('s5lib', 'S5'), ('s4lib', 'S4'),
             ('s3lib', 'S3'), ('s2lib', 'S2'), ('stlib', 'S1'), ('cslib', 'TMP'),
             ('cslib', 'EXRIGHT_FIX'), ('cslib', 'DEADLINE_FIX'), ('cslib', 'INS15_MASK'), ('cslib', 'REDUCE_FIX'), ('cslib', 'E50_SOURCE'),
             ('cslib', 'END'), ('stlib', 'START'), ('cslib', 'RAW'), ('cslib', 'TWT49U_DIR'), ('cslib', 'REDUCE_CSV'), ('cslib', 'REV_DEADLINE_DIR'),
             ('cslib', 'E50_OFFICIAL_CSV'), ('cslib', 'TWII_CSV'), ('stlib', 'REV_CSV'),
             ('cslib', 'E50_CSV'), ('cslib', 'PEAD'), ('cslib', 'DISP_CSV'), ('s4lib', 'STOCK_LIST')}
CALL_OK = {('s19lib', 'load'), ('s19lib', 'e50_fix_suspension'), ('s4lib', 'innov_panel'), ('stlib', 'universe'), ('s19lib', 'rev_std'),
           ('s19lib', 'a10_rows'), ('s10lib', 'make_signal_s10'), ('s10lib', 'simulate_s10')}
READ_OK = ASSIGN_OK | CALL_OK | {(m, '__file__') for m in ENGINE} | {('cslib', '_REV_DL_CACHE'), ('cslib', 'ODD_DATE')} | \
    {(m, k) for m in ('s10lib', 'stlib') for k in ('FEE', 'TAX', 'MINFEE', 'TAX_ETF')}
NP_OK = {'isfinite', 'ascontiguousarray', 'maximum', '__version__', '__file__'}
PD_OK = {'Timestamp', 'DatetimeIndex', 'read_csv', 'Period', 'period_range', 'concat', 'DataFrame', 'PeriodIndex', '__version__', '__file__'}
RESULT_NAMES = {'nav', 'lg', 'st'}
PROT = {'P', 'U', 'S', 'Sg', 'avA', 'nav', 'lg', 'st'}
PROT_ATTR = {'P': {'IDX', 'COLS', 'T', 'N', 't0', 'exright_fix', 'reduce_fix', 'e50_source', 'E50C_raw', 'E50', 'E50O', 'E50O_raw', 'O', 'C', 'CF', 'R', 'REF', 'AMT',
                   'MK', 'LIMUP', 'LIMDN', 'G', 'F_MA60', 'RET20', 'exright_info', 'reduce_info', 'e50_missing', 'twii_missing'},
             'S': {'index', 'columns'}, 'nav': {'index', 'to_numpy'}, 'lg': {'drop'}, 'st': {'items'}}
PROT_KEY = {'st': {'stockfrac', 'B', 'fills'}, 'Sg': {'X', 'info', 'sig', 'rank', 'A2_mismatch'}}
P_AFTER_SIM = {'IDX', 'COLS', 'T', 'N', 't0', 'exright_info', 'reduce_info', 'e50_missing', 'twii_missing'}
BARE_OK_FUNCS = {'dig', 'len', 'hasattr', 'delattr'}
OS_OK = {'environ', 'path', 'sep', 'devnull', 'fsdecode', 'O_WRONLY', 'O_RDWR', 'O_CREAT', 'O_TRUNC', 'O_APPEND'}
OSPATH_OK = {'realpath', 'basename'}
MUTATORS = {'fill', 'put', 'itemset', 'setflags', 'sort', 'partition', 'resize', 'update', 'pop', 'popitem', 'clear', 'append', 'extend', 'insert', 'remove',
            'setdefault', 'add', 'discard', '__setitem__', '__delitem__', '__setattr__'}
GIT_OK = ("['git', '-C', str(REPO), 'ls-tree', 'HEAD', 'data/universe/daily/']",
          "['git', '-c', 'gc.auto=0', '-C', str(REPO), 'fsck', '--full', '--strict', '--no-dangling', '--no-progress']",
          "['git', '-c', 'gc.auto=0', '-C', str(REPO), 'for-each-ref', '--format=%(refname)']")
DUNDER_OK = {'__file__', '__version__', '__name__'}
E50_ATTR = {'E50', 'E50O', 'E50O_raw', 'E50C_raw'}
SIM_KW = "{'capital': '1000000.0', 'cost': \"COSTS['strict']\", 'lock': 'False', 'sat_w': '0.7', 'sizing': \"'W10'\"}"


def _targets(node):
    if isinstance(node, (ast.Tuple, ast.List)):
        for e in node.elts:
            yield from _targets(e)
    else:
        yield node


def _root(node):
    while isinstance(node, (ast.Attribute, ast.Subscript, ast.Call)):
        node = node.func if isinstance(node, ast.Call) else node.value
    return node.id if isinstance(node, ast.Name) else None


def _func_of(node, parent):
    """最外層的函式名稱（模組層回傳 None）。"""
    out = None
    while node is not None:
        if isinstance(node, (ast.FunctionDef, ast.Lambda)) and isinstance(node, ast.FunctionDef):
            out = node.name
        node = parent.get(node)
    return out


BENCH_ATTR = {'Data', 'load_calendar_and_e50', 'load_rate_monthly', 'rf_daily', 'month_end_pos', 'b_0050', 'b_vol', 'E50_FILE', 'TD_FILE', 'RATE_FILE', '__file__'}
BENCH_LINES = ("replaced = sorted((k for k, v in vars(benchlib).items() if callable(v) and getattr(v, '__module__', None) == 'benchlib_locked' and (k not in KEEP)))",
               'setattr(benchlib, k, _refuser(k))', 'exec(code, vars(benchlib))',
               "code = compile(src, str(BENCHLIB), 'exec', dont_inherit=True)")


def check_bench(src, name='<src>'):
    """對照序列程式的規則 B1～B4。"""
    tree = ast.parse(src, filename=name); v = []
    parent = {c: n for n in ast.walk(tree) for c in ast.iter_child_nodes(n)}
    for n in ast.walk(tree):
        ln = getattr(n, 'lineno', '?')
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.name not in STD_OK | {'numpy', 'pandas', 'types'}:
                    v.append(f'B1 L{ln} import {a.name}')
        elif isinstance(n, ast.ImportFrom) and not (n.module == 'pathlib' and [a.name for a in n.names] == ['Path']):
            v.append(f'B1 L{ln} from {n.module} import …')
        nm = n.id if isinstance(n, ast.Name) else n.attr if isinstance(n, ast.Attribute) else n.name if isinstance(n, (ast.FunctionDef, ast.ClassDef)) else \
            n.arg if isinstance(n, (ast.arg, ast.keyword)) else None
        if nm in BAD_NAMES or nm in BAD_DUNDER - {'__new__'}:
            v.append(f'B4 L{ln} 名稱 {nm}')
        if isinstance(n, ast.Constant) and isinstance(n.value, float) and any(abs(n.value - c) < 1e-9 for c in BAD_CONST):
            v.append(f'B4 L{ln} 常數 {n.value}')
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == 'benchlib' and n.attr not in BENCH_ATTR:
            v.append(f'B2 L{ln} benchlib.{n.attr} 不在清單內')
        if isinstance(n, ast.Name) and n.id == 'benchlib' and isinstance(n.ctx, ast.Load) and not isinstance(parent.get(n), ast.Attribute):
            st = n
            while not isinstance(st, ast.stmt):
                st = parent[st]
            if ast.unparse(st) not in BENCH_LINES:
                v.append(f'B3 L{ln} benchlib 模組物件被另用')
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in BAD_CALLS:
            st = n
            while not isinstance(st, ast.stmt):
                st = parent[st]
            if ast.unparse(st) not in BENCH_LINES:
                v.append(f'B3 L{ln} 呼叫 {n.func.id}')
    return sorted(set(v))


JUDGE_TOP = {'sys', 'os', 'csv', 'json', 'math', 'types', 'hashlib', 'argparse', 'datetime'}
JUDGE_OS = {'fsync', 'open', 'close', 'O_RDONLY'}                # K1（D-240）：只准在 log_row 內落盤
JUDGE_INNER = {'numpy', 'pandas'}
JUDGE_LINES = ("exec(compile(src, str(path), 'exec', dont_inherit=True), vars(m))",)
JUDGE_LOCKED = {'bl': {'hac_mean_t', 'nw_lag', 'rf_daily', 'load_rate_monthly', 'metrics'}, 'mt': {'moments'}}
JUDGE_PASS = {'stats_one', 'window_result', 'section6'}
JUDGE_WRITE = {'write_text', 'write_bytes', 'mkdir', 'rename', 'replace', 'unlink', 'rmdir', 'touch', 'chmod', 'symlink_to', 'hardlink_to'}


def _jroot(node):
    """路徑運算式的根名稱（TMP / 'x' → TMP）。"""
    while isinstance(node, (ast.BinOp, ast.Attribute, ast.Subscript, ast.Call)):
        node = node.left if isinstance(node, ast.BinOp) else node.func if isinstance(node, ast.Call) else node.value
    return node.id if isinstance(node, ast.Name) else None


def check_judge(src, name='<src>'):
    """判定程式（原始碼含 GOV07C-JUDGE-1 字樣者）的規則 J1～J6（D-235 ⑤；MON_REVIEW_JUDGE P3）。
    J1 import：模組層只准 JUDGE_TOP 與 from pathlib import Path；函式內只准 numpy、pandas、from scipy import stats（不准 subprocess、網路、importlib、pickle、shutil）。
    J2 exec／compile／vars／getattr 等只准出現在逐字列舉的一行（load_locked 執行已驗雜湊的 benchlib、mtlib）；BAD_DUNDER 名稱一律不准。
    J3 鎖定模組 bl、mt 只准取列舉屬性（bl：hac_mean_t、nw_lag、rf_daily、load_rate_monthly、metrics；mt：moments），模組物件只准傳給本檔的 stats_one、window_result、section6。
    J4 K_REGISTERED＝7、ALPHA＝0.05 在模組層各指定恰好一次，其他地方不得指定；z_k 只准以 K_REGISTERED 或 a.k_center 呼叫；不得出現門檻常數 2.449998、2.45。
    J5 寫檔：open 只准讀（不給模式）或在 log_row 內以 'a' 追加；os 只准在 log_row 內取 fsync／open／close／O_RDONLY（落盤）；
       Path 的寫入、改名、刪除類方法只准作用在 TMP（輸出暫存目錄）。
    J6 判定量只准在本檔算：不准匯入其他研究模組（由 J1 涵蓋）。"""
    tree = ast.parse(src, filename=name); v = []
    parent = {c: n for n in ast.walk(tree) for c in ast.iter_child_nodes(n)}

    def stmt(n):
        while not isinstance(n, ast.stmt):
            n = parent[n]
        return n
    for n in ast.walk(tree):
        ln = getattr(n, 'lineno', '?')
        top = parent.get(n) is tree
        if isinstance(n, ast.Import):
            for a in n.names:
                ok = JUDGE_TOP if top else JUDGE_INNER
                if a.name not in ok:
                    v.append(f'J1 L{ln} import {a.name}')
        elif isinstance(n, ast.ImportFrom):
            nm = [a.name for a in n.names]
            if not ((top and n.module == 'pathlib' and nm == ['Path']) or (not top and n.module == 'scipy' and nm == ['stats'])):
                v.append(f'J1 L{ln} from {n.module} import …')
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in BAD_CALLS and ast.unparse(stmt(n)) not in JUDGE_LINES:
            v.append(f'J2 L{ln} 呼叫 {n.func.id}')
        if (isinstance(n, ast.Name) and n.id in BAD_DUNDER) or (isinstance(n, ast.Attribute) and n.attr in BAD_DUNDER):
            v.append(f'J2 L{ln} 名稱 {getattr(n, "id", getattr(n, "attr", ""))}')
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in JUDGE_LOCKED and n.attr not in JUDGE_LOCKED[n.value.id]:
            v.append(f'J3 L{ln} {n.value.id}.{n.attr} 不在清單內')
        if isinstance(n, ast.Name) and n.id in JUDGE_LOCKED and isinstance(n.ctx, ast.Load):
            p = parent.get(n)
            if not (isinstance(p, ast.Attribute) or (isinstance(p, ast.Call) and n in p.args and isinstance(p.func, ast.Name) and p.func.id in JUDGE_PASS)):
                v.append(f'J3 L{ln} 模組物件 {n.id} 被另用')
        if isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            for t in (n.targets if isinstance(n, ast.Assign) else [n.target]):
                for x in ast.walk(t):
                    if isinstance(x, ast.Name) and x.id in ('K_REGISTERED', 'ALPHA') and isinstance(x.ctx, ast.Store):
                        want = dict(K_REGISTERED=7, ALPHA=0.05)[x.id]
                        if not (parent.get(n) is tree and isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant) and n.value.value == want and type(n.value.value) is type(want)):
                            v.append(f'J4 L{ln} {x.id} 指定不合')
        if isinstance(n, (ast.Global, ast.Nonlocal)) and set(n.names) & {'K_REGISTERED', 'ALPHA'}:
            v.append(f'J4 L{ln} global {n.names}')
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'z_k' and [ast.unparse(x) for x in n.args] not in (['K_REGISTERED'], ['a.k_center']):
            v.append(f'J4 L{ln} z_k({", ".join(ast.unparse(x) for x in n.args)})')
        if isinstance(n, ast.Constant) and isinstance(n.value, float) and any(abs(n.value - c) < 1e-9 for c in BAD_CONST):
            v.append(f'J4 L{ln} 常數 {n.value}')
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == 'os' and (n.attr not in JUDGE_OS or _func_of(n, parent) != 'log_row'):
            v.append(f'J5 L{ln} os.{n.attr} 於 {_func_of(n, parent)}')
        if isinstance(n, ast.Name) and n.id == 'os' and isinstance(n.ctx, ast.Load) and not isinstance(parent.get(n), ast.Attribute):
            v.append(f'J5 L{ln} os 模組物件被另用')
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'open':
            mode = [ast.unparse(x) for x in n.args[1:2]] + [ast.unparse(k.value) for k in n.keywords if k.arg == 'mode']
            fn = _func_of(n, parent)
            if not (mode == [] and fn in ('read_rows', 'read_dicts')) and not (mode == ["'a'"] and fn == 'log_row'):
                v.append(f'J5 L{ln} open 模式 {mode} 於 {fn}')
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in JUDGE_WRITE and _jroot(n.func.value) != 'TMP' \
                and not (n.func.attr == 'replace' and not (len(n.args) == 1 and not n.keywords)):       # str.replace（兩個引數）、datetime.replace（關鍵字）不是寫檔
            if ast.unparse(n) != 'TMP.rename(OUT)':
                v.append(f'J5 L{ln} {ast.unparse(n.func)} 不是寫在輸出暫存目錄')
    return sorted(set(v))


def check_source(src, name='<src>'):
    """回傳違規清單（空＝通過）。"""
    if 'GOV07C-JUDGE-1' in src:
        return check_judge(src, name)
    if 'benchlib_locked' in src and 'import s19lib' not in src:
        return check_bench(src, name)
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
    n_costs, n_assign, n_sub = [], {}, []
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
        # ---- E8
        par = parent.get(n)
        if isinstance(n, ast.Attribute) and n.attr == 'modules' and not (isinstance(par, (ast.comprehension, ast.For)) and par.iter is n):
            v.append(f'E8a L{ln} sys.modules 只准走訪')
        if isinstance(n, ast.Name) and n.id == 'COSTS':
            gp = parent.get(par)
            okc = (isinstance(n.ctx, ast.Load) and isinstance(par, ast.Subscript) and par.value is n and isinstance(par.ctx, ast.Load)
                   and isinstance(par.slice, ast.Constant) and par.slice.value == 'strict' and not (isinstance(gp, (ast.Subscript, ast.Attribute)) and gp.value is par)
                   and not (isinstance(gp, ast.Assign) and gp.value is par))
            n_costs.append(ln)
            if not okc:
                v.append(f'E8b L{ln} COSTS 只准以 COSTS[\'strict\'] 讀取')
        for t in tg:                                         # 對 P、U、S、Sg… 的屬性或下標賦值、刪除
            if isinstance(t, (ast.Attribute, ast.Subscript)) and _root(t) in PROT:
                v.append(f'E8c L{t.lineno} 改寫 {_root(t)} 的內容')
            if isinstance(t, (ast.Attribute, ast.Subscript)) and _root(t) == 'GUARD' and _func_of(t, parent) != '_make_audit':
                v.append(f'E8f L{t.lineno} GUARD 只准在 _make_audit 內被寫')
            if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and (t.value.id, t.attr) in ASSIGN_OK:
                n_assign[(t.value.id, t.attr)] = n_assign.get((t.value.id, t.attr), 0) + 1
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in MUTATORS:
            r = _root(n.func.value)
            if r in PROT or r == 'COSTS':
                v.append(f'E8c L{ln} 以方法改寫 {r}')
            if r == 'GUARD' and _func_of(n, parent) != '_make_audit':
                v.append(f'E8f L{ln} GUARD 只准在 _make_audit 內被寫')
        if isinstance(n, ast.Name) and n.id in PROT and isinstance(n.ctx, ast.Load) and _func_of(n, parent) == 'run':
            if isinstance(par, ast.Attribute) and par.value is n:
                if par.attr not in PROT_ATTR.get(n.id, set()):
                    v.append(f'E8c L{ln} {n.id}.{par.attr} 不在清單內')
                elif n.id == 'P' and ln > sim_line and par.attr not in P_AFTER_SIM:
                    v.append(f'E8c L{ln} 模擬之後取用 P.{par.attr}')
            elif isinstance(par, ast.Subscript) and par.value is n:
                if not (isinstance(par.slice, ast.Constant) and par.slice.value in PROT_KEY.get(n.id, set())):
                    v.append(f'E8c L{ln} {n.id}[…] 的鍵不在清單內')
            else:                                            # 名稱本身：只准當列舉函式的引數
                call = par
                while call is not None and not isinstance(call, (ast.Call, ast.stmt)):
                    call = parent.get(call)
                okb = False
                if isinstance(call, ast.Call):
                    f = call.func
                    if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and (f.value.id, f.attr) in CALL_OK and (par is call or isinstance(par, ast.keyword) and False):
                        okb = n in call.args
                    elif isinstance(f, ast.Name) and f.id in BARE_OK_FUNCS:
                        okb = n in call.args
                    elif isinstance(f, ast.Name) and f.id == 'dict' and isinstance(par, ast.keyword):
                        up = parent.get(call)
                        okb = (ast.unparse(call) == 'dict(S=S, av=avA)' and isinstance(up, ast.Call) and isinstance(up.func, ast.Attribute)
                               and up.func.attr == 'make_signal_s10')
                    elif isinstance(f, ast.Attribute) and ast.unparse(f) == 'pd.concat' and n.id == 'S' and isinstance(par, ast.List):
                        okb = True
                if isinstance(par, ast.Tuple) and n.id == 'U' and len(par.elts) == 2 and isinstance(par.elts[0], ast.Constant) and par.elts[0].value == 'U':
                    okb = True
                if not okb:
                    v.append(f'E8c L{ln} {n.id} 被另存或傳給未列舉的函式')
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in ENGINE and (n.value.id, n.attr) in CALL_OK:
            if not (isinstance(par, ast.Call) and par.func is n):
                v.append(f'E8e L{ln} 引擎函式 {n.value.id}.{n.attr} 被當成值')
            elif n.attr == 'simulate_s10':
                up = parent.get(par)
                if not (isinstance(up, ast.Assign) and ast.unparse(up.targets[0]) in ('nav, lg, st', '(nav, lg, st)')):
                    v.append(f'E8e L{ln} simulate_s10 的回傳值須直接解開成 nav, lg, st')
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == 'os':
            if n.attr not in OS_OK:
                v.append(f'E8g L{ln} os.{n.attr} 不在清單內')
            elif n.attr == 'path' and not (isinstance(par, ast.Attribute) and par.attr in OSPATH_OK):
                v.append(f'E8g L{ln} os.path 只准 realpath、basename')
        if isinstance(n, ast.Name) and n.id == 'os' and isinstance(n.ctx, ast.Load) and not isinstance(par, ast.Attribute):
            v.append(f'E8g L{ln} os 被另存或傳遞')
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == 'subprocess':
            if not (isinstance(par, ast.Call) and par.args and ast.unparse(par.args[0]) in GIT_OK):
                v.append(f'E8h L{ln} subprocess 只准核對日 K 倉庫清單、fsck、參照清單三個指令')
            else:
                n_sub.append(ast.unparse(par.args[0]))
        # ---- E9（N3）
        if isinstance(n, ast.Attribute) and n.attr.startswith('__') and n.attr.endswith('__') and n.attr not in DUNDER_OK:
            v.append(f'E9a L{ln} 雙底線屬性 {n.attr}')
        if isinstance(n, ast.Call) and any(k.arg == 'out' for k in n.keywords) and not (isinstance(n.func, ast.Name) and n.func.id == 'dict'):
            v.append(f'E9b L{ln} out= 就地寫入')
        if isinstance(n, ast.Attribute) and n.attr == 'ascontiguousarray' and isinstance(par, ast.Call) and par.func is n:
            gp = parent.get(par); ggp = parent.get(gp)
            if not (isinstance(gp, ast.Attribute) and gp.value is par and gp.attr == 'tobytes' and isinstance(ggp, ast.Call) and ggp.func is gp and not ggp.args):
                v.append(f'E9c L{ln} ascontiguousarray 的回傳值只准接 .tobytes()')
        if isinstance(n, ast.Attribute) and n.attr in E50_ATTR and isinstance(n.value, ast.Name) and n.value.id == 'P' and isinstance(n.ctx, ast.Load):
            top = n
            while isinstance(parent.get(top), ast.Subscript) and parent[top].value is top:
                top = parent[top]
            up = parent.get(top); okd = False
            if isinstance(up, ast.Call) and top in up.args:
                f_ = up.func
                okd = (isinstance(f_, ast.Name) and f_.id == 'dig') or (isinstance(f_, ast.Attribute) and isinstance(f_.value, ast.Name) and f_.value.id == 'np'
                                                                      and f_.attr in ('isfinite', 'ascontiguousarray'))
            elif isinstance(up, ast.Compare) and up.left is top and all(isinstance(x, ast.Constant) for x in up.comparators):
                okd = True
            if not okd:
                v.append(f'E9d L{ln} P.{n.attr} 只准當雜湊、isfinite 的引數或與常數比較')
        if ln != '?' and ln > sim_line and isinstance(n, (ast.BinOp, ast.AugAssign, ast.UnaryOp)):
            v.append(f'E8i L{ln} 模擬之後不得有運算')
    if is_entry:
        if len(n_costs) != 2:
            v.append(f'E8b COSTS 出現 {len(n_costs)} 次（須恰兩次）')
        for k in sorted(ASSIGN_OK):
            want = 2 if k == ('stlib', 'REV_CSV') else 1
            if n_assign.get(k, 0) != want:
                v.append(f'E8d {k[0]}.{k[1]} 賦值 {n_assign.get(k, 0)} 次（須恰 {want} 次）')
        if sorted(n_sub) != sorted(GIT_OK):
            v.append(f'E8h subprocess 三個字面指令須各恰一次（實際 {len(n_sub)} 次）')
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
