#!/usr/bin/env python3
"""GOV07c　SURGE 確認題　每日前推進入點程式（N1～N5 改版 2026-12-20，D-215 ⑥；A6、②(f)、D-220 ③ 併入 2026-12-21，D-218 ③；真實資料上的執行須另經總監書面准許）。
作用：以指定止日，把回測引擎鏈（s19lib → s10lib.make_signal_s10／simulate_s10 → … → stlib、cslib；五個開關全開）的 E0 標準路徑整段重播一次。
做法（設計書 1.1、1.2；DECISIONS D-193 ①、D-197）：import 引擎鏈之後、呼叫 load() 之前，以設定模組屬性覆寫
  cslib.END（止日）、stlib.START（起始日）、7 個輸入路徑、12 個模組的快取目錄；之後的呼叫順序與參數逐字照 agents/official_nav/run_official.py
  的 E0 路徑（各行註明其行號）。第一層 13 個檔一個位元組都不動；本程式不 import run_official.py。
用法：python3 -I -B forward_entry.py --end YYYY-MM-DD --inputs <fwd_inputs.py 組好的目錄> --out <輸出目錄> --cache <全新快取目錄>
        [--start base|YYYY-MM-DD] [--rev-mode snapshots|single] [--engine-root <agents 目錄>]
  --start　　　預設 base＝基期：由組裝目錄的 calendar.csv 導出「不晚於 2027-01-29 的最後一個實際交易日」（登記文件 3.2；D-218 ②(f)，不寫死日期）；
               導出的日子不在 2027-01 → 拒絕（2，base_day_not_derivable）。導出值記入 OVERRIDES.json 的 base_day_derived。給別的值只准兩種情形：組裝紀錄標為合成資料，或起始日＝原值 2015-07-01（歷史重播驗收與上線演練）。
               其他一律拒絕——真實資料換起始日的重播在程式上做不出來（MON 預審第七節）。
  --rev-mode　 snapshots（預設）＝對 inputs/rev_snap/rev_snap_<月>.csv 逐訊號月呼叫凍結的 rev_std、只取該月那一列（登記文件 13.4）；
               single＝tw_revenue.csv 一個檔呼叫一次（與 run_official.py L57 相同；只供歷史重播驗收與合成測試）。**起始日＝基期時只准 snapshots。**
               起始日＝基期時，基準營收檔最後一個月必須是 2026-12（第一個快照月因此是 2027-01）。
               空快照（A6；D-218 ②(c)、D-220 ③）：meta 記 empty_month＝true 且 n_current_month＝0 者，接受並在 OVERRIDES.json 的 rev_used 標 empty_month；
               該月放一列全為缺值的分數＝股池內有分數者不滿 50 家，凍結引擎當月不產生訊號、不換股（s10lib L51～52）。meta 標空、快照卻有該月或更晚月份的列 → 拒絕（2）。
  --engine-root　引擎所在的 agents 目錄；不論指到哪裡，13 個檔的 sha256 都必須等於本檔寫死的登記值，否則拒絕；實際路徑記入 ENV.json。
拒絕執行的情形（結束碼）：
  2　止日 ≤ 起始日、輸出或快取目錄已存在、同一行程第二次重播、起始日或營收模式不被允許、營收快照缺月／含更晚月份／與引擎算出的訊號日不符、
     營收快照的 meta 不是登記的讀法與截止時點（N2：讀法甲、截止＝訊號日 14:00Z、收件期限＝14:30Z、快照檔雜湊相符）、參數錯；
  3　13 檔 sha256 不符（啟動時、import 後、結束前各驗一次）、載入的模組不是那 12 個檔、引擎目錄另有模組被載入、覆寫前常數不是登記原值、
     五個開關預設不是關、模擬前成本常數或止日起始日不是應有的值；
  4　面板交易日與封存日曆不逐日相符或最後一天不是止日；　5　起始列不是起始日、或起始列不是「淨值＝本金、無持股、B＝30%」；
  6　前推段 0050 含息序列缺值而當日 0050 有成交；　7　載入了禁用模組；
  8　稽核掛鉤當場擋下：開了輸入、快取、輸出、13 個引擎檔以外的檔，列了別的目錄，改名／刪除／連結／另起行程等；
  10　組裝之後輸入被改：輸入目錄各檔 sha256 或日 K 倉庫清單與 ASSEMBLY.json 所記不符，或多了、少了檔；日 K 倉庫 git fsck 不過
      （N1：物件內容被改而名稱不變）；日 K 倉庫的參照不是恰好 refs/heads/main 一筆、或 HEAD 不指向它（R1，D-232：refs/replace 等一律拒絕，daily_repo_refs）；　9　其他例外（含引擎自己丟的）。
輸出（--out；全部寫完才改名成正式目錄）：nav.csv、state.csv、trades.csv、fills.csv、signals.json、counters.json、
  l1.csv（前綴檢查用的逐日中間量雜湊；N4 起 0050 含息四欄也只寫每日數值的雜湊前 16 碼，不寫原始數值）、
  OVERRIDES.json、ENV.json。終端只印「written <止日> <nav.csv 的 sha256>」或「error <碼> <名稱>」，不印任何淨值或報酬。
位元組碼（MON 預審 M1）：import 引擎前把 sys.pycache_prefix 指到快取目錄下的全新空目錄，所以引擎 13 檔一律由原始碼編譯，旁邊的 __pycache__ 不會被讀；
  守門也不放行那些 __pycache__。import 完成後立即再驗一次 13 檔雜湊。
隔離（D-197 ⑦；登記文件 11.8）：本程式不算年化、回撤、勝率、超額或任何檢定量；不 import mtlib、benchlib、scipy；模擬之後只做寫檔與雜湊；
  稽核掛鉤使本行程打不開對照序列目錄或其他任何未列舉的檔。這些措施保證的是「這支鎖雜湊的程式本身不含這類計算」，
  不是「技術上算不出來」（行程內同時有淨值與 0050 含息序列）；其餘靠逐行審查與登記文件 11.2 的紀律。fwd_guard.py 以白名單做靜態檢查（語法層）。
覆寫清單寫死在本檔：cslib.END、stlib.START、7 個輸入路徑、12 個快取屬性（同一個全新目錄）、五個開關，
  另把 E0 路徑不讀的 4 個外部路徑（cslib.E50_CSV、cslib.PEAD、cslib.DISP_CSV、s4lib.STOCK_LIST）指到不存在的路徑。其他一律不覆寫；每個屬性只賦值一次
  （快照模式逐月改 stlib.REV_CSV 例外，逐次記入 OVERRIDES.json）。
制度變動（漲跌幅、稅費率等）：期中生效者依 D-197 ⑧ 改檔並由 MON 重播驗證；本程式不處理。
git 環境（S7、R1）：檔頭清掉環境中 GIT_ 開頭的設定後設 GIT_NO_REPLACE_OBJECTS=1；本程式與引擎起的 git 子行程都沿用這個環境。
已知限制：引擎載入後到結束前之間仍可能有人「換檔再換回」（import 後與結束前各驗一次雜湊，中間不驗；fsck 在守門上膛前做一次，之後的竄改同屬此類）。
  本程式保證的是「實際輸入與 ASSEMBLY.json 一致」；輸入目錄與 ASSEMBLY.json 被一起改時本程式不會發現——ASSEMBLY.json 與封存鏈一致，
  由 MON 以封存獨立重新組裝、核對 SEALED_LOG 所記組裝檔雜湊（N5；RUNBOOK_FORWARD 第三節）。「合成資料」旗標是包自己宣告的，只擋誤用、擋不了故意標錯（N5）。"""
import sys, os, json, time, hashlib, argparse, resource, platform, gc, subprocess
from pathlib import Path

for _k in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):      # 固定執行緒數（跨機器逐位元相同；記入 ENV.json）
    os.environ[_k] = '1'
for _k in [k for k in os.environ if k.startswith('GIT_')]:                                           # 引擎的 git 子行程沿用本行程環境：清掉會改讀別的倉庫的設定
    del os.environ[_k]
os.environ['GIT_NO_REPLACE_OBJECTS'] = '1'                                                            # R1（D-232）：所有 git 子行程（含引擎的）不套用 refs/replace

T_BEGIN = time.time()
HERE = Path(__file__).resolve().parent
BASE_ANCHOR = '2027-01-29'                                   # 登記文件 3.2：基期＝不晚於 2027-01-29 的最後一個實際交易日（依 calendar.csv 導出；D-218 ②(f)）
ORIGINAL_START = '2015-07-01'
REV_BASE_LAST_REGISTERED = '2026-12'                        # 起始日＝基期時，基準營收檔最後一個月（第一個快照月＝2027-01）；基期必須落在 2027-01
BASE_B = repr((1.0 - 0.7) * 1e6)                             # 引擎算式 (1 − sat_w) × capital 的浮點值＝300000.00000000006，不是 300000.0
FIRST_LAYER = (                                             # GOV07c_PREREG_DRAFT 1.3 所列 13 檔（相對 agents/）
    ('f95f40cedfd02a632ad758565a8095718e3d5dd58db692242e85d89fd83e4a67', 'official_nav/run_official.py', None),
    ('6fbcd82850e5fc7cdf9eea5a1717ac034fadfad365eb127bddf97678f9bac381', 's19_xq_threshold/s19lib.py', 's19lib'),
    ('bcefa250c1d154fcf21e530b195c6e3ffda3f9d8e58c7c8067b01b4b6d49696e', 's10_exit_details/s10lib.py', 's10lib'),
    ('bbd341fe09bd4e9c6a028ef7acfbe917bc90ea968504104e4a2d9e484c7f36d8', 's9_signal_timing/s9lib.py', 's9lib'),
    ('70b2ab38028939c979a2b286d74d7bc5f4ee8704ea264e768a6e102f4a0caa06', 's8_drawdown_cap/s8lib.py', 's8lib'),
    ('a8efbc8c47db2fec7546c047d3ff6f1b50171d9ab01150652dcdb5fe3f9242c7', 's7_locked_base/s7lib.py', 's7lib'),
    ('52f89cd1971938e7738aa7e38c693243201a732815345eb4bd00c388cbcbb4ee', 's6_satellite_sizing/s6lib.py', 's6lib'),
    ('916296ad357d5dcc84f0962558c24eeae6c926ece78262264e99d72970e20e22', 's5_core_satellite/s5lib.py', 's5lib'),
    ('792c711e6dfca82e620b328d4d3329f423d4eb8b5f158f0d3cf5300bf6e5c483', 's4_e3_purity/s4lib.py', 's4lib'),
    ('cb439f9c984c30a82002dfec7d75c5b9c887333f421caa2d100b121a5d83817f', 's3_winners_momentum/s3lib.py', 's3lib'),
    ('c1636326d0817bab9c9480513d40b7443506c5a678bd1104d0a60e0ea6fed130', 's2_surge_strict_details/s2lib.py', 's2lib'),
    ('58f71b220d4af98baca5e80ef876b53986ebf66c9445423aed2e1318ffe71d03', 's1_shortterm_leaderboard/stlib.py', 'stlib'),
    ('201e9a101bbf269f15987bea3054afddad7a231108c289391f153e1405cf0358', 'o_ext_canslim_xs/cslib.py', 'cslib'),
)
ENGINE_IMPORTS = ('sys', 'io', 'os', 'csv', 're', 'math', 'json', 'hashlib', 'subprocess', 'pathlib', 'copy', 'numpy', 'pandas')   # 引擎鏈 12 檔 import 的非引擎模組
FORBIDDEN_MODULES = ('mtlib', 'benchlib', 'benchlib_v14', 'scipy', 'statsmodels', 'run_official')
ORIGINALS = dict(END='2026-10-22 00:00:00', START='2015-07-01 00:00:00',                               # 登記時 13 檔內寫死的原值（覆寫前斷言）
                 RAW='/home/user/-/research/tw_stock_selection/raw/jb7k6295r7-bot_tw-stock-data',
                 TWT49U_DIR='/home/user/-/research/tw_stock_selection/raw/twt49u/twse-exright',
                 REDUCE_CSV='/home/user/-/research/tw_stock_selection/raw/twse_reduce/twse_reduce_events.csv',
                 REV_DEADLINE_DIR='/home/user/-/research/tw_stock_selection/raw/rev_deadline_exceptions',
                 E50_OFFICIAL_CSV='/home/user/-/research/tw_stock_selection/raw/e50_tr_official/etf_0050_tr.csv',
                 TWII_CSV='/home/user/jonatw/finlab-txd/data/raw/taiex_twii.csv',
                 REV_CSV='/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv',
                 E50_CSV='/home/user/jonatw/finlab-txd/data/raw/etf_0050.csv',
                 STOCK_LIST='/home/user/stevenhsiehsheng-ctrl/tw-stock-screener/data/stock_list.csv')
COST_REGISTERED = dict(FEE=0.001425 * 0.28, TAX=0.003, MINFEE=20.0, TAX_ETF=0.001, strict=dict(cmult=1.0, xslip=0.003, oddx=0.0), ODD_DATE='2020-10-26 00:00:00')
TRADE_COLS = 'sig_t,ent_t,exit_t,cost,proceeds,why,shares,code,ret,pnl,hold_days,sig_date,ent_date,exit_date,market,score'
GUARD = dict(n_open=0, n_git=0, viol=[])                    # 只是計數與違規紀錄的鏡像；守門的設定與開關在 _make_audit 的閉包內，這裡改不到
DENY_EVENTS = ('os.system', 'os.exec', 'os.spawn', 'os.fork', 'os.forkpty', 'os.link', 'os.symlink', 'os.kill', 'os.killpg', 'os.startfile',
               'os.chown', 'os.chflags', 'os.setxattr', 'os.removexattr', 'pty.spawn', 'ctypes.dlopen', 'ctypes.dlsym', 'ctypes.cdata',
               'socket.connect', 'socket.bind', 'socket.getaddrinfo', 'urllib.Request', 'ftplib.connect', 'smtplib.connect', 'http.client.connect',
               'webbrowser.open', 'winreg.OpenKey')         # 註：marshal.loads、code.__new__ 是直譯器載入標準庫位元組碼時的正常事件，不能擋
_RAN = []
BASE_DAY_ARG = 'base'                                       # --start 的預設值：表示「依日曆導出的基期」


def _under(p, roots):
    return any(p == r or p.startswith(r + os.sep) for r in roots)


def _make_audit():
    """回傳 (稽核函式, 上膛函式)。守門設定只存在閉包內：只能上膛一次，沒有可以關掉的開關。"""
    armed = []

    def bad(what):
        GUARD['viol'].append(what)
        raise PermissionError('GOV07C_GUARD ' + what)

    def audit(event, args):
        if not armed:
            return
        c = armed[0]
        if event == 'open':
            path, mode, flags = args[0], args[1], args[2]
            if isinstance(path, int):
                return
            p = os.path.realpath(os.fsdecode(path))
            GUARD['n_open'] += 1
            if isinstance(mode, str):
                writing = any(ch in mode for ch in 'wax+')
            else:
                writing = bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)) if isinstance(flags, int) else True
            if writing:
                if not (_under(p, c['write']) or p == c['devnull']):
                    bad('write ' + p)
            elif not (p in c['files'] or _under(p, c['read']) or _under(p, c['write'])):
                bad('read ' + p)
        elif event in ('os.listdir', 'os.scandir'):
            if isinstance(args[0], int):
                return
            p = os.path.realpath(os.fsdecode(args[0] if args[0] is not None else '.'))
            if not (p in c['dirs'] or _under(p, c['read']) or _under(p, c['write'])):
                bad('listdir ' + p)
        elif event == 'os.mkdir':
            p = os.path.realpath(os.fsdecode(args[0]))
            if not _under(p, c['write']):
                bad('mkdir ' + p)
        elif event == 'os.rename':
            src, dst = os.path.realpath(os.fsdecode(args[0])), os.path.realpath(os.fsdecode(args[1]))
            if not (_under(src, c['write']) and (dst == c['out'] or _under(dst, c['write']))):
                bad('rename ' + src)
        elif event in ('os.remove', 'os.rmdir', 'os.truncate', 'os.chmod', 'os.utime'):
            p = os.path.realpath(os.fsdecode(args[0])) if not isinstance(args[0], int) else ''
            if not _under(p, c['write']):
                bad(event + ' ' + p)
        elif event == 'subprocess.Popen':
            argv = [os.fsdecode(x) for x in args[1]]
            GUARD['n_git'] += 1
            if not (len(argv) >= 4 and argv[0] == 'git' and argv[1] == '-C' and os.path.realpath(argv[2]) == c['repo'] and argv[3] in ('ls-tree', 'cat-file')):
                bad('subprocess ' + ' '.join(argv[:4]))
            c['spawn'][0] = 1                                # 放行緊接著的那一次行程建立
        elif event == 'os.posix_spawn':
            if not (c['spawn'][0] and os.path.basename(os.fsdecode(args[0])) == 'git'):
                bad('os.posix_spawn')
            c['spawn'][0] = 0
        elif event.startswith(DENY_EVENTS):
            bad(event)

    def arm(cfg):
        if armed:
            raise PermissionError('GOV07C_GUARD already armed')
        armed.append(cfg)

    return audit, arm


_audit, _arm = _make_audit()


class Refuse(Exception):
    def __init__(self, code, name, detail=''):
        self.code, self.name, self.detail = code, name, detail


def sha256_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def jdump(obj, default=None):
    return json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True, default=default) + '\n'


def _elapsed():
    return round(time.time() - T_BEGIN, 2)


def _rss_mb():
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)


def verify_first_layer(agents_root, table=FIRST_LAYER):
    """回傳 sha256 與登記值不符（或讀不到）的檔名清單；空 list＝全部相符。"""
    bad = []
    for sha, rel, _ in table:
        p = Path(agents_root) / rel
        if not p.is_file() or sha256_file(p) != sha:
            bad.append(rel)
    return bad


def shadowing(agents_root):
    """12 個引擎模組所在目錄（都會進 sys.path）內，檔名主幹等於引擎鏈會 import 的名稱、卻不是登記的那 12 個檔者。空 list＝沒有。"""
    ok = {str((Path(agents_root) / rel).resolve()) for _, rel, name in FIRST_LAYER if name}
    names = set(ENGINE_IMPORTS) | {name for _, _, name in FIRST_LAYER if name}
    out = []
    for d in sorted({(Path(agents_root) / rel).resolve().parent for _, rel, name in FIRST_LAYER if name}):
        for x in sorted(d.iterdir()):
            if x.name.split('.')[0] in names and str(x) not in ok and (x.is_dir() or x.suffix in ('.py', '.pyc', '.so', '.pyd')):
                out.append(str(x))
    return out


def verify_inputs(INP, asm):
    """MON 預審 M2：輸入目錄各檔與 ASSEMBLY.json 所記逐檔核對（多檔、少檔、內容不同都算）。回傳不符清單。"""
    bad = []
    actual = sorted(str(x.relative_to(INP)) for x in INP.rglob('*') if x.is_file() and 'daily_repo' not in x.relative_to(INP).parts and x.name != 'ASSEMBLY.json')
    if actual != sorted(asm['files']):
        bad.append('file_set')
    for rel, sha in sorted(asm['files'].items()):
        if not (INP / rel).is_file() or sha256_file(INP / rel) != sha:
            bad.append(rel)
    return bad


def guard_on(INP, CACHE, TMPOUT, AG, OUT=None):
    """上膛守門：可讀＝組好的輸入目錄、13 個引擎檔、本檔、直譯器與套件目錄；可寫＝快取與輸出暫存目錄；可列目錄另加 12 個引擎模組所在目錄。"""
    import numpy as np, pandas as pd
    rp = lambda x: os.path.realpath(str(x))
    system = {rp(x) for x in (sys.prefix, sys.base_prefix, sys.exec_prefix, Path(np.__file__).parents[1], Path(pd.__file__).parents[1],
                              '/usr', '/etc', '/proc', '/sys', '/dev', '/lib', '/lib64', '/bin')}
    _arm(dict(read=tuple(sorted(system | {rp(INP)})), files=frozenset({rp(AG / rel) for _, rel, _ in FIRST_LAYER} | {rp(__file__)}),
              dirs=frozenset(rp((AG / rel).parent) for _, rel, _ in FIRST_LAYER), write=(rp(CACHE), rp(TMPOUT)), repo=rp(INP / 'daily_repo'),
              out=rp(OUT) if OUT else None, devnull=rp(os.devnull), spawn=[0]))


def run(a):
    import numpy as np, pandas as pd
    if _RAN:
        raise Refuse(2, 'second_replay_in_process', '一個行程只做一次重播（引擎模組內有行程內快取）')
    _RAN.append(a.end)
    INP, OUT, CACHE = Path(a.inputs).resolve(), Path(a.out).resolve(), Path(a.cache).resolve()
    AG = Path(a.engine_root).resolve() if a.engine_root else HERE.parent
    if OUT.exists() or CACHE.exists():
        raise Refuse(2, 'dir_exists', '輸出目錄與快取目錄都必須不存在')
    if not (INP / 'ASSEMBLY.json').is_file():
        raise Refuse(2, 'inputs_not_assembled')
    asm = json.loads((INP / 'ASSEMBLY.json').read_text(encoding='utf-8'))
    cal_days = [x for x in (INP / 'calendar.csv').read_text(encoding='utf-8').split('\n')[1:] if x] if (INP / 'calendar.csv').is_file() else []
    base_day = max([d for d in cal_days if d <= BASE_ANCHOR], default='')                 # 3.2：依實際開市日曆導出，不寫死
    if a.start == BASE_DAY_ARG:
        a.start = base_day
    if a.start == base_day and base_day[:7] != '2027-01':
        raise Refuse(2, 'base_day_not_derivable', f'日曆上不晚於 {BASE_ANCHOR} 的最後一個實際交易日不在 2027-01')
    try:
        END, START = pd.Timestamp(a.end), pd.Timestamp(a.start)
    except Exception:
        raise Refuse(2, 'bad_date')
    if END <= START:
        raise Refuse(2, 'end_not_after_start', '止日必須晚於起始日（基期日當天不能跑引擎：simulate_s10 結尾會除以零）')
    if a.start == base_day:                                  # MON 預審 M3：基期起算只准快照模式
        if a.rev_mode != 'snapshots':
            raise Refuse(2, 'base_start_requires_snapshots')
    elif not (asm.get('synthetic') is True or a.start == ORIGINAL_START):
        raise Refuse(2, 'start_not_allowed', '非基期的起始日只准合成資料，或原值 2015-07-01')
    if asm.get('end') != a.end and not (asm.get('synthetic') is True or a.start == ORIGINAL_START):
        raise Refuse(2, 'end_differs_from_assembly', '基期起算的正式重播，止日必須等於組裝的止日')
    bad = verify_first_layer(AG)
    if bad:
        raise Refuse(3, 'first_layer_sha_mismatch', ','.join(bad))
    bad = shadowing(AG)                                      # 引擎目錄內不得有會蓋掉引擎所用模組名稱的其他檔（例如 csv.py）
    if bad:
        raise Refuse(3, 'engine_dir_shadows_module', ','.join(bad[:6]))
    bad = verify_inputs(INP, asm)
    if bad:
        raise Refuse(10, 'inputs_changed_after_assembly', ','.join(bad[:6]))
    TMPOUT = OUT.with_name(OUT.name + '.tmp')
    if TMPOUT.exists():
        raise Refuse(2, 'dir_exists', str(TMPOUT))
    CACHE.mkdir(parents=True)
    plat = platform.platform()                               # 會起子行程，須在守門上膛前取
    REPO = INP / 'daily_repo'
    fk = subprocess.run(['git', '-c', 'gc.auto=0', '-C', str(REPO), 'fsck', '--full', '--strict', '--no-dangling', '--no-progress'],
                        capture_output=True, env=dict(os.environ, GIT_NO_LAZY_FETCH='1'))   # N1：物件內容須與名稱（sha1）相符；守門上膛前做
    if fk.returncode != 0:
        raise Refuse(10, 'inputs_changed_after_assembly', 'daily_repo_fsck')
    rf = subprocess.run(['git', '-c', 'gc.auto=0', '-C', str(REPO), 'for-each-ref', '--format=%(refname)'], capture_output=True)   # R1（D-232）：只准 refs/heads/main 一筆參照
    if rf.returncode != 0 or rf.stdout != b'refs/heads/main\n' or (REPO / 'HEAD').read_bytes() != b'ref: refs/heads/main\n':
        raise Refuse(10, 'inputs_changed_after_assembly', 'daily_repo_refs')
    guard_on(INP, CACHE, TMPOUT, AG, OUT)
    # MON 預審 M2：日 K 倉庫 HEAD 的檔名與 blob 清單須等於組裝時所記
    ls = subprocess.run(['git', '-C', str(REPO), 'ls-tree', 'HEAD', 'data/universe/daily/'], capture_output=True)
    if ls.returncode != 0 or hashlib.sha256(ls.stdout).hexdigest() != asm.get('daily_ls_sha256'):
        raise Refuse(10, 'inputs_changed_after_assembly', 'daily_repo')
    overrides = []

    def rec(name, old, new):
        overrides.append(dict(name=name, old=str(old), new=str(new)))

    pyc_prefix_old = sys.pycache_prefix                      # MON 預審 M1：引擎一律由原始碼編譯，不讀任何既有位元組碼
    sys.dont_write_bytecode = True
    sys.pycache_prefix = str(CACHE / '_no_bytecode')
    sys.path.insert(0, str(AG / 's19_xq_threshold'))                                   # run_official.py L36
    import s19lib                                                                      # L37
    from s19lib import s10lib, s9lib, s8lib, s7lib, s6lib, s5lib, s4lib, s3lib, s2lib, stlib, cslib, COSTS   # L38
    sys.pycache_prefix = pyc_prefix_old
    bad = verify_first_layer(AG)                             # import 後立即再驗一次
    if bad or (CACHE / '_no_bytecode').exists():
        raise Refuse(3, 'first_layer_sha_mismatch_after_import', ','.join(bad))
    files = dict(s19lib=s19lib.__file__, s10lib=s10lib.__file__, s9lib=s9lib.__file__, s8lib=s8lib.__file__, s7lib=s7lib.__file__, s6lib=s6lib.__file__,
                 s5lib=s5lib.__file__, s4lib=s4lib.__file__, s3lib=s3lib.__file__, s2lib=s2lib.__file__, stlib=stlib.__file__, cslib=cslib.__file__)
    for sha, rel, name in FIRST_LAYER:                       # 實際載入的就是那 12 個檔
        if name and Path(files[name]).resolve() != (AG / rel).resolve():
            raise Refuse(3, 'module_not_from_engine_root', name)
    engine_files = sorted(str(Path(f).resolve()) for f in files.values())
    # ---- 覆寫前：常數等於登記時的原值、12 個快取屬性同一目錄、期限表快取為空
    orig = dict(END=cslib.END, START=stlib.START, RAW=cslib.RAW, TWT49U_DIR=cslib.TWT49U_DIR, REDUCE_CSV=cslib.REDUCE_CSV,
                REV_DEADLINE_DIR=cslib.REV_DEADLINE_DIR, E50_OFFICIAL_CSV=cslib.E50_OFFICIAL_CSV, TWII_CSV=cslib.TWII_CSV, REV_CSV=stlib.REV_CSV,
                E50_CSV=cslib.E50_CSV, STOCK_LIST=s4lib.STOCK_LIST)
    wrong = sorted(k for k, v in orig.items() if str(v) != ORIGINALS[k])
    caches = {str(x) for x in (s19lib.S19, s10lib.S10, s9lib.S9, s8lib.S8, s7lib.S7, s6lib.S6, s5lib.S5, s4lib.S4, s3lib.S3, s2lib.S2, stlib.S1, cslib.TMP)}
    if wrong or len(caches) != 1 or cslib._REV_DL_CACHE or Path(cslib.PEAD).parent.parent != AG or Path(cslib.DISP_CSV).parent.parent.parent != AG:
        raise Refuse(3, 'module_constants_not_original', ','.join(wrong))
    # ---- 快取目錄（L39～41；12 個屬性指向同一個全新空目錄）
    for nm, old in (('s19lib.S19', s19lib.S19), ('s10lib.S10', s10lib.S10), ('s9lib.S9', s9lib.S9), ('s8lib.S8', s8lib.S8), ('s7lib.S7', s7lib.S7),
                    ('s6lib.S6', s6lib.S6), ('s5lib.S5', s5lib.S5), ('s4lib.S4', s4lib.S4), ('s3lib.S3', s3lib.S3), ('s2lib.S2', s2lib.S2),
                    ('stlib.S1', stlib.S1), ('cslib.TMP', cslib.TMP)):
        rec(nm, old, CACHE)
    s19lib.S19 = CACHE; s10lib.S10 = CACHE; s9lib.S9 = CACHE; s8lib.S8 = CACHE; s7lib.S7 = CACHE; s6lib.S6 = CACHE; s5lib.S5 = CACHE
    s4lib.S4 = CACHE; s3lib.S3 = CACHE; s2lib.S2 = CACHE; stlib.S1 = CACHE; cslib.TMP = CACHE
    if not (cslib.EXRIGHT_FIX is False and cslib.DEADLINE_FIX is False and cslib.INS15_MASK is False                                    # L42
            and cslib.REDUCE_FIX is False and cslib.E50_SOURCE is None):                                                                # L43
        raise Refuse(3, 'engine_switch_defaults_not_off', '共用引擎預設必須是關閉')
    # ---- 覆寫：止日、起始日、7 個輸入路徑（型別與原值相同：Path 或 str）
    rec('cslib.END', cslib.END, END); rec('stlib.START', stlib.START, START)
    rec('cslib.RAW', cslib.RAW, REPO); rec('cslib.TWT49U_DIR', cslib.TWT49U_DIR, INP / 'twt49u' / 'twse-exright')
    rec('cslib.REDUCE_CSV', cslib.REDUCE_CSV, INP / 'twse_reduce_events.csv'); rec('cslib.REV_DEADLINE_DIR', cslib.REV_DEADLINE_DIR, INP / 'rev_deadline')
    rec('cslib.E50_OFFICIAL_CSV', cslib.E50_OFFICIAL_CSV, INP / 'etf_0050_tr.csv'); rec('cslib.TWII_CSV', cslib.TWII_CSV, INP / 'taiex_twii.csv')
    rec('stlib.REV_CSV', stlib.REV_CSV, INP / 'tw_revenue.csv')
    cslib.END = END
    stlib.START = START
    cslib.RAW = REPO
    cslib.TWT49U_DIR = INP / 'twt49u' / 'twse-exright'
    cslib.REDUCE_CSV = INP / 'twse_reduce_events.csv'
    cslib.REV_DEADLINE_DIR = INP / 'rev_deadline'
    cslib.E50_OFFICIAL_CSV = INP / 'etf_0050_tr.csv'
    cslib.TWII_CSV = str(INP / 'taiex_twii.csv')
    stlib.REV_CSV = str(INP / 'tw_revenue.csv')
    # ---- E0 路徑不讀的 4 個外部路徑：指到不存在的路徑（被讀到就報錯＝實證只用封存輸入）
    NOPE = INP / '_not_read_by_E0'
    rec('cslib.E50_CSV', cslib.E50_CSV, NOPE / 'etf_0050.csv'); rec('cslib.PEAD', cslib.PEAD, NOPE / 'pead')
    rec('cslib.DISP_CSV', cslib.DISP_CSV, NOPE / 'universe_announce.csv'); rec('s4lib.STOCK_LIST', s4lib.STOCK_LIST, NOPE / 'stock_list.csv')
    cslib.E50_CSV = str(NOPE / 'etf_0050.csv')
    cslib.PEAD = NOPE / 'pead'
    cslib.DISP_CSV = NOPE / 'universe_announce.csv'
    s4lib.STOCK_LIST = str(NOPE / 'stock_list.csv')
    # ---- 五個開關（L44～48）；E50_SOURCE 必須在路徑覆寫之後設
    cslib.EXRIGHT_FIX = True
    cslib.DEADLINE_FIX = True
    cslib.INS15_MASK = True
    cslib.REDUCE_FIX = True
    cslib.E50_SOURCE = cslib.E50_OFFICIAL_CSV

    P = s19lib.load()                                                                  # L50
    if not (P.exright_fix and P.reduce_fix and P.e50_source == str(cslib.E50_OFFICIAL_CSV)):   # L51
        raise Refuse(3, 'panel_switches_not_on')
    # ---- 止日、日曆、起始列（設計書 1.4、1.5）
    cal = pd.DatetimeIndex(pd.read_csv(INP / 'calendar.csv')['date'])
    want = cal[(cal >= P.IDX[0]) & (cal <= END)]
    if P.IDX[-1] != END or len(want) != P.T or not (want == P.IDX).all():
        raise Refuse(4, 'calendar_mismatch', f'面板 {P.T} 日、日曆 {len(want)} 日')
    if not (P.t0 < P.T - 1 and P.IDX[P.t0] == START):
        raise Refuse(5, 't0_not_start')
    # ---- 0050 含息序列：起始日起每個交易日都要有值，除非當日 0050 無成交（設計書 2.5）
    e50_dates = pd.DatetimeIndex(pd.read_csv(cslib.E50_OFFICIAL_CSV)['date'])
    lack = [str(d.date()) for t, d in enumerate(P.IDX) if t >= P.t0 and d not in e50_dates and np.isfinite(P.E50C_raw[t]) and P.E50C_raw[t] > 0]
    if lack or not np.isfinite(P.E50[P.t0:]).all():
        raise Refuse(6, 'e50_series_missing', ','.join(lack[:5]))
    e50_noopen = [str(d.date()) for t, d in enumerate(P.IDX) if t >= P.t0 and not (np.isfinite(P.E50O_raw[t]) and P.E50O_raw[t] > 0)]

    s19lib.e50_fix_suspension(P)                                                       # L52
    INNOV, _ = s4lib.innov_panel(P)                                                    # L53
    U = stlib.universe(P, 'twse') & ~INNOV                                             # L54
    del INNOV
    S, _ = s19lib.rev_std(P)                                                           # L57
    rev_used = [dict(month='*', file='tw_revenue.csv')]
    if a.rev_mode == 'snapshots':                                                      # 登記文件 13.4：逐訊號月快照，只取該月那一列
        if not len(S.index):
            raise Refuse(2, 'rev_base_empty')
        if a.start == base_day and str(S.index.max()) != REV_BASE_LAST_REGISTERED:
            raise Refuse(2, 'rev_base_last_not_registered', str(S.index.max()))
        m0 = S.index.max() + 1                                                         # 第一個快照月＝基準檔最後一個月的次月
        cand = list(pd.period_range(m0, pd.Period(END, 'M'), freq='M'))
        av_c = s19lib.a10_rows(P, cand)                                                # 訊號日一律由凍結的引擎函式算
        due = [m for m in cand if av_c[m] < P.T]                                       # 訊號日已到（≤ 止日）的月份：每個都必須有快照
        packed = {pd.Period(x['month'], 'M'): x['pack_day'] for x in asm['rev_snapshots']}
        if sorted(packed) != due or [packed[m] for m in due] != [str(P.IDX[av_c[m]].date()) for m in due]:
            raise Refuse(2, 'rev_snapshots_not_match_engine_signal_days', f'引擎 {[str(m) for m in due]}、封存 {sorted(str(m) for m in packed)}')
        empty = {}
        for m in due:                                                                  # N2：快照 meta 須是讀法甲、截止＝訊號日 14:00Z、收件期限 14:30Z
            mf = INP / 'rev_snap' / f'rev_snap_{m}.meta.json'
            mt = json.loads(mf.read_text(encoding='utf-8')) if mf.is_file() else {}
            empty[m] = mt.get('empty_month') is True and mt.get('n_current_month') == 0     # A6：一家都沒到的空快照
            want = dict(format='GOV07C-REVSNAP-1', month=str(m), read='A', signal_day=packed[m], cutoff_utc=f'{packed[m]}T14:00:00Z',
                        receipt_deadline_utc=f'{packed[m]}T14:30:00Z', snapshot_sha256=sha256_file(INP / 'rev_snap' / f'rev_snap_{m}.csv'))
            if [k for k in sorted(want) if mt.get(k) != want[k]]:
                raise Refuse(2, 'rev_snapshot_meta_not_registered', f'{m}:' + ','.join(k for k in sorted(want) if mt.get(k) != want[k]))
        rows = []
        for m in due:
            f = INP / 'rev_snap' / f'rev_snap_{m}.csv'
            rec('stlib.REV_CSV', stlib.REV_CSV, f)
            stlib.REV_CSV = str(f)
            Sm, _ = s19lib.rev_std(P)
            if empty[m]:                                                               # A6（D-218 ②(c)、D-220 ③）：空快照 → 該月分數全為缺值＝股池內有分數不滿 50 家，
                if m in Sm.index or Sm.index.max() > m:                                #   引擎當月不產生訊號、不換股（s10lib L51～52）；meta 說空、快照卻有該月或更晚月份的列 → 拒絕
                    raise Refuse(2, 'rev_snapshot_month_rows', f'{m}:empty_month_but_rows')
                rows.append(Sm.iloc[-1] * float('nan')); rev_used.append(dict(month=str(m), file=f'rev_snap/{f.name}', empty_month=True))
            elif m not in Sm.index or Sm.index.max() != m:                             # 快照沒有該月任何一列、或含更晚月份：報錯，不靜默略過
                raise Refuse(2, 'rev_snapshot_month_rows', str(m))
            else:
                rows.append(Sm.loc[m]); rev_used.append(dict(month=str(m), file=f'rev_snap/{f.name}'))
            del Sm
        if rows:
            S = pd.concat([S, pd.DataFrame(rows, index=pd.PeriodIndex(due, freq='M'), columns=S.columns)])
    avA = s19lib.a10_rows(P, list(S.index))                                            # L59
    for attr in ('H', 'L', 'VOL', 'CHG', 'HF', 'VOLF', 'adjH', 'HI240', 'MA60', 'nbar', 'F_HI', 'IDXC', 'listed', 'NEARHI', 'V60', 'liq', 'has'):   # L61～63
        if hasattr(P, attr):
            delattr(P, attr)
    gc.collect()
    # ---- 模擬前的執行期斷言（MON 預審 M5）：成本常數等於登記值、止日與起始日就是本次給的值（不靠語法檢查）
    if ((s10lib.FEE, s10lib.TAX, s10lib.MINFEE, s10lib.TAX_ETF) != (COST_REGISTERED['FEE'], COST_REGISTERED['TAX'], COST_REGISTERED['MINFEE'], COST_REGISTERED['TAX_ETF'])
            or (stlib.FEE, stlib.TAX, stlib.MINFEE, stlib.TAX_ETF) != (COST_REGISTERED['FEE'], COST_REGISTERED['TAX'], COST_REGISTERED['MINFEE'], COST_REGISTERED['TAX_ETF'])
            or COSTS['strict'] != COST_REGISTERED['strict'] or str(cslib.ODD_DATE) != COST_REGISTERED['ODD_DATE']
            or cslib.END != END or stlib.START != START or P.IDX[-1] != END or P.IDX[P.t0] != START):
        raise Refuse(3, 'constants_changed_before_simulation')
    Sg = s10lib.make_signal_s10(P, U, dict(S=S, av=avA), shift=0)                      # L76（位移 0）
    # ---- 模擬前先算好要輸出的雜湊與名單（模擬之後只寫檔）
    dig = lambda x: hashlib.sha256(np.ascontiguousarray(x).tobytes()).hexdigest()
    sig_info = [dict(x, keep=[str(c) for c in P.COLS[~Sg['X'][x['k']]]]) for x in Sg['info']]
    sig_doc = dict(info=sig_info, sig_sha256=dig(Sg['sig']), rank_sha256=dig(Sg['rank']), X_sha256=dig(Sg['X']), A2_mismatch=int(Sg['A2_mismatch']))
    panel = dict(O=dig(P.O), C=dig(P.C), CF=dig(P.CF), R=dig(P.R), REF=dig(P.REF), AMT=dig(P.AMT), MK=dig(P.MK), LIMUP=dig(P.LIMUP), LIMDN=dig(P.LIMDN), G=dig(P.G),
                 E50=dig(P.E50), E50O=dig(P.E50O), E50O_raw=dig(P.E50O_raw), U=dig(U), IDX=dig(P.IDX.values),
                 COLS=hashlib.sha256(','.join(P.COLS).encode()).hexdigest())
    # 前綴檢查用的中間量摘要（L1；登記文件 3.8(b)）：模擬實際讀的每個量，逐日一列雜湊。第 t 列只取「到 t 日為止曾在日 K 出現過的代號」，
    # 所以之後才上市的代號不影響舊日期的雜湊。
    seen_by = np.maximum.accumulate(P.MK > 0, axis=0)
    l1_arrays = (('O', P.O), ('C', P.C), ('CF', P.CF), ('R', P.R), ('REF', P.REF), ('AMT', P.AMT), ('MK', P.MK), ('LIMUP', P.LIMUP), ('LIMDN', P.LIMDN),
                 ('G', P.G), ('U', U), ('F_MA60', P.F_MA60), ('RET20', P.RET20), ('sig', Sg['sig']), ('rank', Sg['rank']), ('X', Sg['X']))
    l1_rows = [','.join(['date', 'n_codes', *[k for k, _ in l1_arrays], 'E50', 'E50O', 'E50O_raw', 'E50C_raw']), '\n']
    for t in range(P.T):                                     # N4：0050 含息四欄只寫當日數值（float64 位元組）的雜湊前 16 碼，不寫原始數值
        m = seen_by[t]
        hs = [hashlib.sha256(np.ascontiguousarray(arr[t][m]).tobytes()).hexdigest()[:16] for _, arr in l1_arrays]
        l1_rows.append(','.join([str(P.IDX[t].date()), str(len(P.MK[t][m])), *hs, dig(P.E50[t])[:16], dig(P.E50O[t])[:16], dig(P.E50O_raw[t])[:16],
                                 dig(P.E50C_raw[t])[:16]]))
        l1_rows.append('\n')
    del seen_by, l1_arrays
    w = lambda name, text: (TMPOUT / name).write_text(text, encoding='utf-8')
    trades_path, panel_first, asm_sha = TMPOUT / 'trades.csv', str(P.IDX[0].date()), sha256_file(INP / 'ASSEMBLY.json')
    nav, lg, st = s10lib.simulate_s10(P, Sg, U, sat_w=0.7, sizing='W10', lock=False, cost=COSTS['strict'], capital=1e6)   # L82（本金 100 萬）

    # ---- 輸出（只搬運引擎回傳的東西；不做任何運算）
    TMPOUT.mkdir(parents=True)
    dates = [str(d.date()) for d in nav.index]
    nav_rows = [f'{d},{float(v)!r}\n' for d, v in zip(dates, nav.to_numpy())]
    state_rows = [f'{d},{float(x)!r},{float(b)!r}\n' for d, x, b in zip(dates, st['stockfrac'].to_numpy(), st['B'].to_numpy())]
    fill_rows = [f'{P.IDX[t].date()},{P.COLS[j]},{sd},{px!r}\n' for t, j, sd, px in st['fills']]
    nav_text = ''.join(['date,nav\n', *nav_rows])
    w('nav.csv', nav_text)
    w('state.csv', ''.join(['date,stockfrac,B\n', *state_rows]))
    if len(lg):
        lg.drop(columns=['j'], errors='ignore').to_csv(trades_path, index=False)                      # 同 run_official.py L139
    else:                                                                              # 沒有任何交易時引擎回傳的表沒有 code 等欄：寫固定欄名的空表
        w('trades.csv', f'{TRADE_COLS}\n')
    if nav_rows[0] != f'{a.start},1000000.0\n' or state_rows[0] != f'{a.start},nan,{BASE_B}\n':                 # 起始列：淨值＝本金、無持股、B＝30%
        raise Refuse(5, 'base_row_not_all_cash')
    w('fills.csv', ''.join(['date,code,side,px\n', *fill_rows]))
    w('l1.csv', ''.join(l1_rows))
    w('signals.json', jdump(sig_doc))
    cnt = {k: v for k, v in st.items() if k not in ('stockfrac', 'B', 'fills')}
    w('counters.json', jdump(cnt, float))
    w('OVERRIDES.json', jdump(dict(overrides=overrides, flags=dict(EXRIGHT_FIX=True, DEADLINE_FIX=True, INS15_MASK=True, REDUCE_FIX=True, E50_SOURCE='E50_OFFICIAL_CSV'),
                                   end=a.end, start=a.start, start_is_base_day=(a.start == base_day), base_day_derived=base_day, base_anchor=BASE_ANCHOR,
                                   rev_mode=a.rev_mode, rev_used=rev_used)))
    loaded_bad = sorted(m for m in sys.modules if m.split('.')[0] in FORBIDDEN_MODULES)
    if loaded_bad:
        raise Refuse(7, 'forbidden_module_loaded', ','.join(loaded_bad))
    bad = verify_first_layer(AG)                                                       # 結束前再驗一次
    if bad:
        raise Refuse(3, 'first_layer_sha_mismatch_at_end', ','.join(bad))
    env = dict(python=platform.python_version(), numpy=np.__version__, pandas=pd.__version__, platform=plat,
               T=int(P.T), N=int(P.N), t0=int(P.t0), panel_first=panel_first, panel_last=a.end,
               exright_info=P.exright_info, reduce_info=P.reduce_info, e50_missing_days=int(P.e50_missing), twii_missing_days=int(P.twii_missing),
               e50_noopen_days_from_start=e50_noopen, panel_sha256=panel, entry_sha256=sha256_file(__file__),
               first_layer={rel: sha for sha, rel, _ in FIRST_LAYER}, assembly_sha256=asm_sha, assembly_synthetic=asm.get('synthetic'),
               engine_root=str(AG), engine_files=engine_files, inputs_dir=str(INP), argv=list(sys.argv), executable=sys.executable,
               flags=dict(isolated=sys.flags.isolated, optimize=sys.flags.optimize, dont_write_bytecode=sys.flags.dont_write_bytecode),
               engine_modules_loaded=sorted(m for m in sys.modules if m in files), n_files_opened=GUARD['n_open'], n_git_calls=GUARD['n_git'],
               threads={k: os.environ.get(k) for k in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS')},
               secs=_elapsed(), peak_rss_mb=_rss_mb())
    w('ENV.json', jdump(env))
    if GUARD['viol']:
        raise Refuse(8, 'file_access_outside_inputs', ' | '.join(sorted(set(GUARD['viol']))[:8]))
    TMPOUT.rename(OUT)
    return hashlib.sha256(nav_text.encode('utf-8')).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--end', required=True); ap.add_argument('--inputs', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--cache', required=True); ap.add_argument('--start', default=BASE_DAY_ARG)
    ap.add_argument('--rev-mode', choices=('snapshots', 'single'), default='snapshots'); ap.add_argument('--engine-root')
    a = ap.parse_args()
    sys.addaudithook(_audit)
    try:
        h = run(a)
    except Refuse as e:
        print('error', e.code, e.name, e.detail); sys.exit(e.code)
    except Exception as e:                                   # 引擎或其他例外：只印類別，不印內容（內容可能含數字）
        if GUARD['viol']:
            print('error', 8, 'file_access_outside_inputs', ' | '.join(sorted(set(GUARD['viol']))[:8])); sys.exit(8)
        print('error', 9, 'exception', type(e).__name__); sys.stderr.write(f'{e!r:.500}\n'); sys.exit(9)
    print('written', a.end, h)


if __name__ == '__main__':
    main()
