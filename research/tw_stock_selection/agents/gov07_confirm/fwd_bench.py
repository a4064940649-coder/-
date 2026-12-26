#!/usr/bin/env python3
"""GOV07c 確認題　對照序列程式（B-0050 與 B-VOL；基準程式，提案列第一層——登記文件 1.3、4.1、D-197 ①）。
（A4、A7 與 D-220 ④ 改版，2026-12-21，D-218 ③、D-220 ③④。）
**與進入點分開的程式、分開的行程、分開的輸出目錄。**本程式不 import 引擎鏈、不讀判定序列的任何輸出；進入點也不讀本程式的輸出。
做法：載入登記鎖定的 benchlib（benchmark/benchlib_v14.py；sha256 寫死在本檔 BENCHLIB_SHA256），只用其資料載入與兩個對照組函式：
  load_calendar_and_e50、load_rate_monthly、rf_daily、month_end_pos、b_0050、b_vol（及它們內部呼叫的 realized_vol、vol_target_weights、simulate、etf_trade_cost）。
  載入方式（A4(1)，比照進入點 M1）：讀原始檔位元組、核對 sha256、compile 後在新的模組物件內執行——**不經 import 機制、不讀任何位元組碼快取**。
  載入之後、做任何事之前，把 benchlib 內**其餘所有函式**換成「丟出例外並記一列 refused_judgement_call」的函式（只改本行程內的模組屬性，不改 benchlib 檔）。
  本程式不算任何超額、檢定量或績效指標；輸出只有兩條對照序列的每日淨值、曝險、波動估計與 0050 當日是否成交。
寫死的雜湊（A4(2)）：BENCHLIB_SHA256（benchlib 原始檔）、DEFAULT_DATA_SHA256（benchlib 預設的 0050 含息檔、交易日檔、利率檔）、
  SIGMA_STAR_SHA256（σ* 凍結檔 governance/GOV07c_PARAMS.json 的 sha256；D-237 寫入）。命令列不再給 benchlib 的路徑或雜湊。
輸入兩種（擇一）：
  --inputs <fwd_inputs.py 組好的目錄>　正式（A7）：由組裝目錄的 etf_0050_tr.csv（官方含息序列）與 calendar.csv（實際開市日）產生 benchlib 的延伸清單：
      0050 延伸檔＝benchlib 預設 0050 檔的最後一列（逐字，作重疊段）＋其後每個官方含息序列日期 d ≤ 止日一列，值＝原檔最後值 ×（官方含息[d] ÷ 官方含息[原檔最後日]），
      以 '%.10f' 寫出（與原檔同格式）；交易日延伸檔＝benchlib 預設交易日檔最後一列（逐字）＋其後 calendar.csv 的每一日 ≤ 止日。兩檔與清單 JSON 寫在輸出目錄 ext/，
      經 benchlib.load_extension 的規則（sha 相符、重疊段逐字相同、只在尾端加列）載入。兩個輸入檔的 sha256 須與 ASSEMBLY.json 所記相同。
      利率（D-238 ①②、K3 D-240）：正式模式必給 --forward <封存目錄>，現金腿用封存鏈上的逐月利率包 inputs/_rate_<YYYY-MM>/（≤ 止日所屬月；
      fwd_archive rate 封存，包內有利率檔與 MON 收件檔），各月份取鏈上首次出現的值，與判定程式同一段程式（sealed_rates）、同一組包（BENCH_ENV.rate_sources）；
      鏈斷、鏈外、利率包跳月 → 3；窗內任一日 rf 所需月份缺 → 4，不沿用最後值。合成組裝不給 --forward 時沿用預設利率檔。
  --e50-file／--td-file／--rate-file　測試與替代方案：直接指定三個檔。合成資料測試走這條；BENCH_ENV 記 mode＝files（不是正式輸出）。
  兩種都把 benchlib.Data 的欄位照其 __init__ 的七行自己組起來（因為 Data.__init__ 的檔名是寫死的預設參數，無法由外部指定）；組法逐行相同，
  只多一步（D-220 ④）：**benchlib 的日曆止於 0050 含息序列最後一日；止日之前若 0050 停牌（含息序列沒有列），把（含息序列最後一日, 止日] 的市場交易日補進日曆，
  含息值沿用前一日、標為未成交（TRADED＝False）**——與 benchlib 對中段停牌的既有處理相同（排定的調整順延到下一個成交日）。不在延伸檔補前值列
  （那樣 benchlib 會當成有成交）。所以平日 0050 停牌時本程式照常輸出，評估日若為 0050 停牌日也照常輸出「甲」的序列。
評估日遇 0050 停牌（D-220 ④；登記文件 3.4 (d)）：本程式輸出甲（窗不變、尾端停牌日照中段停牌處理）的序列，並在 BENCH_ENV 記 e50_last_traded（乙＝評估止日改為 0050
  最後成交日）與 tail_untraded_days；乙由判定程式截窗，不另跑對照序列。每列另有 e50_traded 欄（1／0）。
基期（D-218 ②(f)）：不晚於 2027-01-29 的最後一個實際交易日，由日曆導出；正式模式不得另給 --start（合成資料除外）。
σ*：--sigma-star-file 的 json {"sigma_star": 數值}；本程式只讀不算；正式模式（--inputs 且組裝非合成）sha256 須等於 SIGMA_STAR_SHA256；合成資料與檔案模式不核，BENCH_ENV.sigma_star_registered 記是否為登記檔。
稽核掛鉤（與進入點同一套）：只能讀輸入檔、benchlib 檔、直譯器與套件目錄；只能寫、建目錄、改名在輸出暫存目錄；不得另起行程、連網、連結、刪改目錄外的檔；
  --deny 指定的目錄（判定序列輸出目錄）下任何檔一律打不開。
被拒絕或出錯時刪掉本次建立的暫存目錄（<out>.tmp），不留半成品。
輸出（--out；必須不存在）：b0050_nav.csv（date,nav,x,e50_traded）、bvol_nav.csv（date,nav,x,vol_est,e50_traded）、BENCH_ENV.json、ext/（正式模式）。
  終端只印「written <止日> <雜湊>」或「error <碼> <名稱>」。
結束碼：2 參數或目錄錯；3 benchlib、預設資料檔、σ* 或利率收件檔的 sha256 與寫死值或收件紀錄不符，或輸入與組裝紀錄不符；4 窗內利率缺月（D-238 ①）；5 基期不是交易日或止日不在日曆內；
  7 載入了禁用模組或有被拒絕的呼叫；8 讀寫了不允許的檔或做了不允許的動作；9 其他例外。
隔離的說法（登記文件 11.8）：鎖雜湊的程式＋逐行審＋11.2 的紀律；不是技術上算不出來。
用法：python3 -I -B fwd_bench.py --end D --out <目錄> --sigma-star-file <json> (--inputs <組好的目錄> [--forward <封存目錄>] | --e50-file … --td-file … --rate-file … [--start D]) [--deny <目錄>]"""
import sys, os, json, time, types, hashlib, argparse, resource, platform
from pathlib import Path

for _k in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[_k] = '1'
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE_ANCHOR = '2027-01-29'
BENCHLIB = ROOT / 'benchmark' / 'benchlib_v14.py'
BENCHLIB_SHA256 = '9a2ff4711210e306e74be022955cdf2d34504023cddbb43fefa2718f7cdaf900'          # benchmark/FREEZE.sha256 所列 v1.4
DEFAULT_DATA_SHA256 = dict(E50_FILE='54b94cda4e9aaf96b209b2e1568c20c0e56f57eb809222391b128f39f4c5e4e7',    # agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv
                           TD_FILE='eb1b083c4bcda7b30398651bc9fd34e302c7095360e05ae7acdd6a14035e1738',     # raw/ext_ownership/trading_days.txt
                           RATE_FILE='9b5fbc55ac21b950b44912ee553326ba94f9175e382a36cad5173829ff82baba')   # raw/ext_macro/cbc/…/A13Rate.csv.gz
RATE_BANK = '土地銀行'                                         # 無風險利率只看這家銀行的列（D-446 ①；登記起固定，不因臺灣銀行補值換回；benchlib 的預設是臺灣銀行，不改它、改傳 bank 參數）
SIGMA_STAR_SHA256 = '0536222b76e34a9d4334ab0f0f41641fb0dc96826aa3830203cb7ad62f3567a4'   # governance/GOV07c_PARAMS.json（D-237：MON 獨立重算逐位相同）
KEEP = ('file_sha256', 'series_sha256', '_read_lines', 'load_extension', '_fkey', 'load_calendar_and_e50', 'load_rate_monthly', 'rf_daily', 'realized_vol',
        'month_end_pos', 'vol_target_weights', 'etf_trade_cost', 'simulate', 'b_vol', 'b_0050', 'Data', 'BenchInputError')
REFUSED, VIOL, MADE = [], [], []
DENY_EVENTS = ('os.system', 'os.exec', 'os.spawn', 'os.posix_spawn', 'os.fork', 'os.forkpty', 'os.link', 'os.symlink', 'os.kill', 'os.killpg', 'os.startfile',
               'os.chown', 'os.chflags', 'os.setxattr', 'os.removexattr', 'pty.spawn', 'subprocess.Popen', 'ctypes.dlopen', 'ctypes.dlsym', 'ctypes.cdata',
               'socket.connect', 'socket.bind', 'socket.getaddrinfo', 'urllib.Request', 'ftplib.connect', 'smtplib.connect', 'http.client.connect',
               'webbrowser.open', 'winreg.OpenKey')


class Refuse(Exception):
    def __init__(self, code, name, detail=''):
        self.code, self.name, self.detail = code, name, detail


class RefusedJudgementCall(Exception):
    pass


def sha256_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _refuser(name):
    def refused(*args, **kw):
        REFUSED.append(name)
        raise RefusedJudgementCall(name)
    return refused


def _under(p, roots):
    return any(p == r or p.startswith(r + os.sep) for r in roots)


def _make_audit():
    """與進入點同一套事件（開檔、列目錄、建目錄、改名、刪除、子行程與其他禁用事件）；設定只在閉包內、只能上膛一次。"""
    armed = []

    def bad(what):
        VIOL.append(what)
        raise PermissionError('GOV07C_BENCH_GUARD ' + what)

    def audit(event, args):
        if not armed:
            return
        c = armed[0]
        if event == 'open':
            path, mode, flags = args[0], args[1], args[2]
            if isinstance(path, int):
                return
            p = os.path.realpath(os.fsdecode(path))
            if isinstance(mode, str):
                writing = any(ch in mode for ch in 'wax+')
            else:
                writing = bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)) if isinstance(flags, int) else True
            if _under(p, c['deny']):
                bad(('write ' if writing else 'read ') + p)
            if writing:
                if not (_under(p, c['write']) or p == c['devnull']):
                    bad('write ' + p)
            elif not (p in c['files'] or _under(p, c['read']) or _under(p, c['write'])):
                bad('read ' + p)
        elif event in ('os.listdir', 'os.scandir'):
            if isinstance(args[0], int):
                return
            p = os.path.realpath(os.fsdecode(args[0] if args[0] is not None else '.'))
            if _under(p, c['deny']) or not (_under(p, c['read']) or _under(p, c['write'])):
                bad('listdir ' + p)
        elif event == 'os.mkdir':
            p = os.path.realpath(os.fsdecode(args[0]))
            if not _under(p, c['write']):
                bad('mkdir ' + p)
        elif event == 'os.rename':
            src, dst = os.path.realpath(os.fsdecode(args[0])), os.path.realpath(os.fsdecode(args[1]))
            if not (_under(src, c['write']) and dst == c['out']):
                bad('rename ' + src)
        elif event in ('os.remove', 'os.rmdir', 'os.truncate', 'os.chmod', 'os.utime'):
            p = os.path.realpath(os.fsdecode(args[0])) if not isinstance(args[0], int) else ''
            if not _under(p, c['write']):
                bad(event + ' ' + p)
        elif event.startswith(DENY_EVENTS):
            bad(event)

    def arm(cfg):
        if armed:
            raise PermissionError('already armed')
        armed.append(cfg)
    return audit, arm


_audit, _arm = _make_audit()


def read_lines(p):
    return [ln.rstrip('\r\n') for ln in Path(p).read_text(encoding='utf-8').split('\n') if ln.strip()]


def make_extension(orig_e50, orig_td, tr_rows, cal_days, end):
    """A7：延伸檔的寫死規則（純函式，供測試）。orig_e50＝benchlib 預設 0050 檔各列（含欄名）；orig_td＝預設交易日檔各列；
    tr_rows＝官方含息序列各列（含欄名 date,adj）；cal_days＝實際開市日；end＝止日。回傳 (0050 延伸檔文字, 交易日延伸檔文字)。"""
    last = orig_e50[-1]; l0 = last.split(',')[0].strip(); v0 = float(last.split(',')[1])
    tr = {r.split(',')[0]: float(r.split(',')[1]) for r in tr_rows[1:]}
    if l0 not in tr:
        raise Refuse(3, 'official_tr_lacks_link_day', l0)
    new = [f'{d},{v0 * (tr[d] / tr[l0]):.10f}' for d in sorted(tr) if l0 < d <= end]
    e50_text = '\n'.join([orig_e50[0], last] + new) + '\n'
    t0 = orig_td[-1].strip()
    if t0 not in cal_days:
        raise Refuse(3, 'calendar_lacks_td_link_day', t0)
    td_text = '\n'.join([orig_td[-1]] + [d for d in cal_days if t0 < d <= end]) + '\n'
    return e50_text, td_text


def sealed_rates(F, last_month, load):
    """K3（D-240）、D-238 ①②：逐月利率一律由封存鏈導出（fwd_bench 與 fwd_judge 是同一段程式）。依 MANIFEST 的 prev 指標從 _init 走到底，
    inputs/ 下每個包都須在鏈上（鏈外、分岔、斷鏈 → 3）。利率包 _rate_<YYYY-MM>（≤ last_month）：A13Rate.csv.gz 的 sha256 須等於 MANIFEST 所記，
    包內 MON 收件檔（GOV07C-RECEIPT-1、kind rate、date＝月、evidence_sha256＝利率檔）雜湊須等於 MANIFEST 所記；月份須依鏈序逐月連續（缺月、倒序 → 3）。
    每個月份的值取鏈上首次出現那一份（首版）；後來各份對同一月份的不同值只列入揭露、不採用；修正版並列區 rates_revised/ 不讀內容、只列名稱。
    回傳 ({'YYYY-MM': 年利率小數}, [[月, 利率檔 sha256]…], 修正揭露, 並列區名稱)。"""
    H = lambda b: hashlib.sha256(b).hexdigest()
    root = Path(F) / 'inputs'
    names = sorted(p.name for p in root.iterdir() if p.is_dir() and not p.name.endswith('.tmp')) if root.is_dir() else []
    info, by_prev = {}, {}
    for n in names:
        if not (root / n / 'MANIFEST.json').is_file():
            raise Refuse(3, 'archive_chain_broken', n)
        mb = (root / n / 'MANIFEST.json').read_bytes(); man = json.loads(mb)
        if man.get('format') != 'GOV07C-ARCHIVE-1' or man.get('date') != n:
            raise Refuse(3, 'archive_chain_broken', n)
        info[n] = (man, H(mb)); by_prev.setdefault(man.get('prev_manifest_sha256'), []).append(n)
    seq, prev = [], None
    while by_prev.get(prev):
        if len(by_prev[prev]) > 1 or (not seq and by_prev[prev][0] != '_init'):
            raise Refuse(3, 'archive_chain_broken', 'fork_or_no_init')
        seq.append(by_prev[prev][0]); prev = info[seq[-1]][1]
    if not seq or len(seq) != len(names):
        raise Refuse(3, 'archive_chain_broken', 'not_on_chain')
    first, srcs, rev = {}, [], []
    for n in [x for x in seq if x.startswith('_rate_')]:
        man, M = info[n][0], n[6:]
        if man.get('kind') != 'rate' or man.get('rate_month') != M:
            raise Refuse(3, 'rate_pack_invalid', n)
        if M > last_month:
            continue
        ent = {e.get('path'): e for e in man.get('files', [])}
        rcs = [k for k in ent if k.startswith('mon_receipt_')]
        f = root / n / 'A13Rate.csv.gz'
        h = H(f.read_bytes()) if f.is_file() else None
        if h is None or ent.get('A13Rate.csv.gz', {}).get('sha256') != h or man.get('rate_sha256') != h or len(rcs) != 1 or not (root / n / rcs[0]).is_file():
            raise Refuse(3, 'rate_pack_invalid', n)
        rb = (root / n / rcs[0]).read_bytes(); r = json.loads(rb)
        if H(rb) != ent[rcs[0]].get('sha256') or H(rb) != man.get('mon_receipt_sha256') or not (
                r.get('format') == 'GOV07C-RECEIPT-1' and r.get('kind') == 'rate' and r.get('date') == M and r.get('evidence_sha256') == h):
            raise Refuse(3, 'rate_receipt_mismatch', M)
        if srcs:
            y, m = int(srcs[-1][0][:4]), int(srcs[-1][0][5:])
            if M != f'{y + m // 12:04d}-{m % 12 + 1:02d}':
                raise Refuse(3, 'rate_month_gap', f'{srcs[-1][0]}→{M}')
        for p, v in load(f, bank=RATE_BANK).items():
            k = str(p)
            if k not in first:
                first[k] = float(v)
            elif float(v) != first[k]:
                rev.append(f'{M}:{k}')
        srcs.append([M, h])
    RV = Path(F) / 'rates_revised'
    side = sorted(p.name for p in RV.iterdir()) if RV.is_dir() else []
    return first, srcs, rev, side


def run(a):
    import numpy as np, pandas as pd
    OUT = Path(a.out).resolve()
    if OUT.exists():
        raise Refuse(2, 'dir_exists')
    TMP = OUT.with_name(OUT.name + '.tmp')
    if TMP.exists():
        raise Refuse(2, 'dir_exists')
    src = BENCHLIB.read_bytes()
    if hashlib.sha256(src).hexdigest() != BENCHLIB_SHA256:
        raise Refuse(3, 'benchlib_sha_mismatch')
    SIG = Path(a.sigma_star_file).resolve()
    files = [BENCHLIB, SIG, Path(__file__).resolve()]
    synthetic = False
    if a.inputs:
        if a.e50_file or a.td_file or a.rate_file:
            raise Refuse(2, 'inputs_and_files_both_given')
        INP = Path(a.inputs).resolve()
        asm = json.loads((INP / 'ASSEMBLY.json').read_text(encoding='utf-8'))
        synthetic = asm.get('synthetic') is True
        for rel in ('etf_0050_tr.csv', 'calendar.csv'):
            if sha256_file(INP / rel) != asm['files'].get(rel):
                raise Refuse(3, 'inputs_changed_after_assembly', rel)
        files += [INP / 'ASSEMBLY.json', INP / 'etf_0050_tr.csv', INP / 'calendar.csv']
        cal_all = read_lines(INP / 'calendar.csv')[1:]
        if not synthetic and not a.forward:
            raise Refuse(2, 'forward_required', '正式模式須給 --forward（逐月封存利率檔；D-238 ①）')
    else:
        if a.forward:
            raise Refuse(2, 'forward_needs_inputs')
        if not (a.e50_file and a.td_file and a.rate_file):
            raise Refuse(2, 'inputs_missing')
        files += [Path(a.e50_file).resolve(), Path(a.td_file).resolve(), Path(a.rate_file).resolve()]
        cal_all = [x.strip() for x in read_lines(a.td_file)]
    sig_ok = SIGMA_STAR_SHA256 is not None and sha256_file(SIG) == SIGMA_STAR_SHA256
    if SIGMA_STAR_SHA256 is None and a.inputs and not synthetic:
        raise Refuse(3, 'sigma_star_not_registered', 'σ* 凍結檔的雜湊尚未寫入本檔；正式模式只准合成資料')
    if a.inputs and not synthetic and not sig_ok:             # 正式模式只收登記的凍結檔；合成資料與檔案模式不核（BENCH_ENV 記 sigma_star_registered）
        raise Refuse(3, 'sigma_star_sha_mismatch')
    base = max([d for d in cal_all if d <= BASE_ANCHOR], default='')
    start = a.start or base
    if a.inputs and start != base and not synthetic:
        raise Refuse(2, 'start_not_allowed', '正式模式的基期依日曆導出，不得另給')
    plat = platform.platform()
    rp = lambda x: os.path.realpath(str(x))
    system = {rp(x) for x in (sys.prefix, sys.base_prefix, sys.exec_prefix, Path(np.__file__).parents[1], Path(pd.__file__).parents[1], '/usr', '/etc', '/proc', '/sys', '/dev', '/lib', '/lib64')}
    benchlib = types.ModuleType('benchlib_locked')
    benchlib.__file__ = str(BENCHLIB)
    code = compile(src, str(BENCHLIB), 'exec', dont_inherit=True)        # A4(1)：由已驗過 sha256 的位元組編譯；不經 import、不讀 .pyc
    exec(code, vars(benchlib))
    defaults = dict(E50_FILE=benchlib.E50_FILE, TD_FILE=benchlib.TD_FILE, RATE_FILE=benchlib.RATE_FILE)
    if a.inputs:
        for k, want in DEFAULT_DATA_SHA256.items():                       # A4(2)：三個預設資料檔的雜湊寫死並核對
            if sha256_file(defaults[k]) != want:
                raise Refuse(3, 'default_data_sha_mismatch', k)
        files += list(defaults.values())
    rate = None
    if a.forward:                                            # D-238 ①②：現金腿用逐月封存利率（首版），與判定程式同一組檔
        rate = sealed_rates(a.forward, a.end[:7], benchlib.load_rate_monthly)
    TMP.mkdir(parents=True); MADE.append(TMP)
    _arm(dict(read=tuple(sorted(system)), files=frozenset(rp(f) for f in files), write=(rp(TMP),), out=rp(OUT), devnull=rp(os.devnull),
              deny=tuple(rp(d) for d in (a.deny or [str(HERE / 'forward' / 'outputs')]))))
    replaced = sorted(k for k, v in vars(benchlib).items() if callable(v) and getattr(v, '__module__', None) == 'benchlib_locked' and k not in KEEP)
    for k in replaced:
        setattr(benchlib, k, _refuser(k))
    sig = json.loads(SIG.read_text(encoding='utf-8'))['sigma_star']
    if not (isinstance(sig, float) and 0.01 < sig < 1.0):
        raise Refuse(2, 'sigma_star_invalid')
    ext_info = None
    if a.inputs:                                             # A7：延伸檔由本程式依寫死規則產生，寫在輸出目錄
        e50_text, td_text = make_extension(read_lines(defaults['E50_FILE']), read_lines(defaults['TD_FILE']), read_lines(INP / 'etf_0050_tr.csv'), cal_all, a.end)
        (TMP / 'ext').mkdir()
        (TMP / 'ext' / 'e50_ext.csv').write_text(e50_text, encoding='utf-8'); (TMP / 'ext' / 'td_ext.txt').write_text(td_text, encoding='utf-8')
        man = dict(version=f'gov07c_fwd_bench_{a.end}', e50=dict(path=str(TMP / 'ext' / 'e50_ext.csv'), sha256=hashlib.sha256(e50_text.encode('utf-8')).hexdigest()),
                   trading_days=dict(path=str(TMP / 'ext' / 'td_ext.txt'), sha256=hashlib.sha256(td_text.encode('utf-8')).hexdigest()))
        (TMP / 'ext' / 'EXT_MANIFEST.json').write_text(json.dumps(man, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8')
        ext_info = dict(e50_sha256=man['e50']['sha256'], td_sha256=man['trading_days']['sha256'], manifest_sha256=sha256_file(TMP / 'ext' / 'EXT_MANIFEST.json'))
    # ---- 以下＝benchlib.Data.__init__ 的內容（檔名改由參數給），另加尾端 0050 停牌日（D-220 ④）
    D = benchlib.Data.__new__(benchlib.Data)
    D.ext = str(TMP / 'ext' / 'EXT_MANIFEST.json') if a.inputs else None
    if a.inputs:
        D.IDX, D.C, D.TRADED, D.e50 = benchlib.load_calendar_and_e50(ext=D.ext)
        D.rm = benchlib.load_rate_monthly(bank=RATE_BANK) if rate is None else \
            pd.Series(list(rate[0].values()), index=pd.PeriodIndex(list(rate[0]), freq='M'), dtype=float).sort_index()
    else:
        D.IDX, D.C, D.TRADED, D.e50 = benchlib.load_calendar_and_e50(e50_file=a.e50_file, td_file=a.td_file)
        D.rm = benchlib.load_rate_monthly(rate_file=a.rate_file, bank=RATE_BANK)
    e50_last = str(D.IDX[-1].date())
    tail = [d for d in cal_all if e50_last < d <= a.end]
    if tail:                                                 # 尾端停牌：補進日曆、含息值沿用、標未成交（benchlib 對中段停牌的同一處理）
        D.IDX = D.IDX.append(pd.DatetimeIndex(tail))
        D.C = np.r_[D.C, np.full(len(tail), D.C[-1])]
        D.TRADED = np.r_[D.TRADED, np.zeros(len(tail), bool)]
    D.rf, D.rate_last = benchlib.rf_daily(D.IDX, D.rm)
    t_start, t_end = pd.Timestamp(start), pd.Timestamp(a.end)
    D.t0 = int(np.searchsorted(D.IDX.values, np.datetime64(t_start), 'left'))
    if not (D.t0 < len(D.IDX) and D.IDX[D.t0] == t_start):
        raise Refuse(5, 'base_not_trading_day')
    if D.IDX[-1] != t_end or not t_end > t_start:
        raise Refuse(5, 'end_not_in_calendar', f'日曆最後一日 {D.IDX[-1].date()}')
    if rate is not None:                                     # 窗內任一日 rf 所需月份（t−1 日所屬月的前一月）不在封存檔 → 記缺並停（不沿用最後值）
        miss = sorted({str(p) for p in pd.PeriodIndex(D.IDX[D.t0:-1], freq='M') - 1} - set(rate[0]))
        if miss:
            raise Refuse(4, 'rate_month_missing', ','.join(miss[:6]))
    D.dec = np.unique(np.r_[D.t0, benchlib.month_end_pos(D.IDX, D.t0)]).astype(int)
    b0 = benchlib.b_0050(D)
    bv = benchlib.b_vol(D, sig)
    # ---- 輸出（只搬運；不做任何運算）
    dates = [str(d.date()) for d in b0.index]
    trd = ['1' if x else '0' for x in D.TRADED[D.t0:]]
    t0 = ''.join(['date,nav,x,e50_traded\n', *[f'{d},{float(n)!r},{float(x)!r},{f}\n' for d, n, x, f in zip(dates, b0['nav'].to_numpy(), b0['x'].to_numpy(), trd)]])
    t1 = ''.join(['date,nav,x,vol_est,e50_traded\n', *[f'{d},{float(n)!r},{float(x)!r},{float(v)!r},{f}\n' for d, n, x, v, f in
                                                       zip(dates, bv['nav'].to_numpy(), bv['x'].to_numpy(), bv['vol_est'].to_numpy(), trd)]])
    (TMP / 'b0050_nav.csv').write_text(t0, encoding='utf-8'); (TMP / 'bvol_nav.csv').write_text(t1, encoding='utf-8')
    bad = sorted(m for m in sys.modules if m.split('.')[0] in ('mtlib', 'scipy', 'statsmodels', 's19lib', 's10lib', 'stlib', 'cslib', 'run_official', 'forward_entry', 'benchlib'))
    if bad or REFUSED:
        raise Refuse(7, 'forbidden_module_or_refused_call', ','.join(bad + REFUSED))
    env = dict(python=platform.python_version(), numpy=np.__version__, pandas=pd.__version__, platform=plat, benchlib=str(BENCHLIB), benchlib_sha256=BENCHLIB_SHA256,
               bench_sha256=sha256_file(__file__), sigma_star=sig, sigma_star_hex=float(sig).hex(), sigma_star_file_sha256=sha256_file(SIG),
               sigma_star_registered=sig_ok, start=start, base_anchor=BASE_ANCHOR, end=a.end, mode='inputs' if a.inputs else 'files',
               synthetic_inputs=synthetic, input_sha256={str(f): sha256_file(f) for f in files[3:]}, extension=ext_info, rate_last=D.rate_last,
               rate_mode='sealed_monthly' if rate is not None else ('default_file' if a.inputs else 'files'),
               rate_sources=rate[1] if rate is not None else None, rate_revisions_disclosed=rate[2] if rate is not None else None,
               rate_revised_area=rate[3] if rate is not None else None,
               e50_last_traded=e50_last, tail_untraded_days=tail, window_A_end=a.end, window_B_end=e50_last if tail else a.end,
               n_days=len(dates), n_untraded_days_in_window=trd.count('0'), replaced_functions=replaced, kept_functions=list(KEEP), argv=list(sys.argv),
               secs=round(time.time() - T0, 2), peak_rss_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024))
    (TMP / 'BENCH_ENV.json').write_text(json.dumps(env, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    if VIOL:
        raise Refuse(8, 'file_access_not_allowed', ' | '.join(sorted(set(VIOL))[:6]))
    TMP.rename(OUT)
    return hashlib.sha256((t0 + t1).encode('utf-8')).hexdigest()


T0 = time.time()


def drop_tmp():
    """被拒絕或出錯時刪掉本次建立的暫存輸出目錄（只刪本行程建立的那一個；不留半成品）。"""
    for t in MADE:
        for f in sorted(t.rglob('*'), key=lambda x: len(x.parts), reverse=True):
            f.rmdir() if f.is_dir() else f.unlink()
        t.rmdir()


def main():
    ap = argparse.ArgumentParser()
    for k in ('--end', '--out', '--sigma-star-file'):
        ap.add_argument(k, required=True)
    ap.add_argument('--start'); ap.add_argument('--inputs'); ap.add_argument('--forward')
    ap.add_argument('--e50-file'); ap.add_argument('--td-file'); ap.add_argument('--rate-file'); ap.add_argument('--deny', action='append')
    a = ap.parse_args()
    sys.addaudithook(_audit)
    try:
        h = run(a)
    except Refuse as e:
        drop_tmp(); print('error', e.code, e.name, e.detail); sys.exit(e.code)
    except Exception as e:
        drop_tmp()
        if REFUSED:
            print('error', 7, 'refused_judgement_call', ','.join(REFUSED)); sys.exit(7)
        if VIOL:
            print('error', 8, 'file_access_not_allowed', ' | '.join(sorted(set(VIOL))[:6])); sys.exit(8)
        print('error', 9, 'exception', type(e).__name__); sys.stderr.write(f'{e!r:.400}\n'); sys.exit(9)
    print('written', a.end, h)


if __name__ == '__main__':
    main()
