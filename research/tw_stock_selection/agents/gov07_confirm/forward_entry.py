#!/usr/bin/env python3
"""GOV07c　SURGE 確認題　每日前推進入點程式（第一階段版；尚未經數據稽核部判定，不得對真實資料執行）。
作用：以指定止日，把回測引擎鏈（s19lib → s10lib.make_signal_s10／simulate_s10 → … → stlib、cslib；五個開關全開）的 E0 標準路徑整段重播一次。
做法（設計書 1.1、1.2；DECISIONS D-193 ①）：import 引擎鏈之後、呼叫 load() 之前，以設定模組屬性覆寫
  cslib.END（止日）、stlib.START（起始日）、7 個輸入路徑、12 個模組的快取目錄；之後的呼叫順序與參數逐字照 agents/official_nav/run_official.py
  的 E0 路徑（各行註明其行號）。第一層 13 個檔一個位元組都不動；本程式不 import run_official.py。
用法：python3 -I -B forward_entry.py --end YYYY-MM-DD --inputs <fwd_inputs.py 組好的目錄> --out <輸出目錄> --cache <全新快取目錄>
        [--start 2027-01-29] [--rev-mode single|snapshots] [--engine-root <agents 目錄>]
  --start　　　預設＝基期 2027-01-29；只有歷史重播驗收與合成資料測試才給別的值（寫入 OVERRIDES.json）。
  --rev-mode　 single＝tw_revenue.csv 一個檔呼叫一次 rev_std（與 run_official.py L57 相同）；
               snapshots＝另對 inputs/rev_snap/rev_snap_<月>.csv 逐月呼叫凍結的 rev_std、只取該月那一列（設計書 2.4(5)；是否屬規則改動待判定 R3）。
  --engine-root　引擎所在的 agents 目錄；不論指到哪裡，13 個檔的 sha256 都必須等於本檔寫死的登記值，否則拒絕。
拒絕執行的情形（結束碼）：止日 ≤ 起始日、輸出或快取目錄已存在、同一行程第二次重播、營收快照缺月或與引擎算出的訊號日不符、參數錯（2）；
  13 檔 sha256 不符、載入的模組不是那 12 個檔、或覆寫前模組常數不是登記時的原值（3）；面板交易日與封存日曆不符或最後一天不是止日（4）；
  起始列不是起始日、或起始列不是「淨值＝本金、B＝30%」（5）；前推段 0050 含息序列缺值而當日 0050 有成交（6）；載入了禁用模組（7）；
  開了輸入、快取、輸出、13 個引擎檔以外的檔（稽核掛鉤當場擋下），或子行程不是讀輸入日 K 倉庫的 git（8）；引擎丟出例外（9）。
輸出（--out；全部寫完才改名成正式目錄）：nav.csv、state.csv、trades.csv、fills.csv、signals.json、counters.json、OVERRIDES.json、ENV.json。
終端只印「written <止日> <nav.csv 的 sha256>」或「error <碼> <名稱>」，不印任何淨值或報酬。
隔離（D-197 ⑦；MON_DESIGN_REVIEW 第六節）：本程式不算年化、回撤、勝率、超額或任何檢定量；不 import mtlib、benchlib、scipy；模擬之後只做寫檔與雜湊；
  稽核掛鉤使本行程打不開對照序列目錄或其他任何未列舉的檔。這些措施保證的是「這支鎖雜湊的程式本身不含這類計算」，
  不是「技術上算不出來」（行程內同時有淨值與 0050 含息序列）；其餘靠逐行審查與登記文件 11.2 的紀律。fwd_guard.py 以白名單做靜態檢查。
覆寫清單寫死在本檔（MON 5.1）：cslib.END、stlib.START、7 個輸入路徑、12 個快取屬性（同一個全新目錄）、五個開關，
  另把 E0 路徑不讀的 4 個外部路徑（cslib.E50_CSV、cslib.PEAD、cslib.DISP_CSV、s4lib.STOCK_LIST）指到不存在的路徑（被讀到就報錯）。其他一律不覆寫。
制度變動（漲跌幅、稅費率等）：期中生效者無法以屬性覆寫處理（每次都是整段重播，一個常數不能在生效日前後取兩個值），依 D-197 ⑧ 改檔並由 MON 重播驗證；本程式不處理。"""
import sys, os, json, time, hashlib, argparse, resource, platform, gc
from pathlib import Path

for _k in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):      # 固定執行緒數（跨機器逐位元相同；記入 ENV.json）
    os.environ[_k] = '1'
for _k in [k for k in os.environ if k.startswith('GIT_')]:                                           # 引擎的 git 子行程沿用本行程環境：清掉會改讀別的倉庫的設定
    del os.environ[_k]

T_BEGIN = time.time()
HERE = Path(__file__).resolve().parent
BASE_DAY = '2027-01-29'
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
FORBIDDEN_MODULES = ('mtlib', 'benchlib', 'benchlib_v14', 'scipy.stats', 'run_official')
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
TRADE_COLS = 'sig_t,ent_t,exit_t,cost,proceeds,why,shares,code,ret,pnl,hold_days,sig_date,ent_date,exit_date,market,score'
GUARD = dict(on=False, read=[], write=[], files=set(), repo=None, n_open=0, n_git=0, viol=[])
_RAN = []


def _under(p, roots):
    return any(p == r or p.startswith(r + os.sep) for r in roots)


def _audit(event, args):
    """直譯器稽核掛鉤：守門開啟後，開檔與子行程不在列舉範圍內就當場丟 PermissionError（並記入 GUARD['viol']）。"""
    if not GUARD['on']:
        return
    if event == 'open':
        path, mode, flags = args[0], args[1], args[2]
        if isinstance(path, int):
            return
        p = os.path.realpath(os.fsdecode(path))
        GUARD['n_open'] += 1
        if isinstance(mode, str):
            writing = any(c in mode for c in 'wax+')
        else:
            writing = bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)) if isinstance(flags, int) else True
        if writing:
            ok = _under(p, GUARD['write']) or p == os.path.realpath(os.devnull)
        else:
            ok = p in GUARD['files'] or _under(p, GUARD['read']) or _under(p, GUARD['write'])
        if not ok:
            GUARD['viol'].append(('write ' if writing else 'read ') + p)
            raise PermissionError('GOV07C_GUARD open ' + p)
    elif event == 'subprocess.Popen':
        argv = [os.fsdecode(x) for x in args[1]]
        GUARD['n_git'] += 1
        if not (len(argv) >= 4 and argv[0] == 'git' and argv[1] == '-C' and os.path.realpath(argv[2]) == GUARD['repo'] and argv[3] in ('ls-tree', 'cat-file')):
            GUARD['viol'].append('subprocess ' + ' '.join(argv[:4]))
            raise PermissionError('GOV07C_GUARD subprocess')
    elif event in ('os.system', 'ctypes.dlopen', 'socket.connect'):
        GUARD['viol'].append(event)
        raise PermissionError('GOV07C_GUARD ' + event)


class Refuse(Exception):
    def __init__(self, code, name, detail=''):
        self.code, self.name, self.detail = code, name, detail


def sha256_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def verify_first_layer(agents_root, table=FIRST_LAYER):
    """回傳 sha256 與登記值不符（或讀不到）的檔名清單；空 list＝全部相符。"""
    bad = []
    for sha, rel, _ in table:
        p = Path(agents_root) / rel
        if not p.is_file() or sha256_file(p) != sha:
            bad.append(rel)
    return bad


def guard_on(INP, CACHE, TMPOUT, AG):
    """設定並開啟守門：可讀＝組好的輸入目錄、13 個引擎檔與其 __pycache__、本檔、直譯器與套件目錄；可寫＝快取與輸出暫存目錄。"""
    import numpy as np, pandas as pd
    rp = lambda x: os.path.realpath(str(x))
    system = {rp(x) for x in (sys.prefix, sys.base_prefix, sys.exec_prefix, Path(np.__file__).parents[1], Path(pd.__file__).parents[1],
                              '/usr', '/etc', '/proc', '/sys', '/dev', '/lib', '/lib64', '/bin')}
    GUARD['read'] = sorted(system | {rp(INP)} | {rp((AG / rel).parent / '__pycache__') for _, rel, _ in FIRST_LAYER})
    GUARD['files'] = {rp(AG / rel) for _, rel, _ in FIRST_LAYER} | {rp(__file__)}
    GUARD['write'] = [rp(CACHE), rp(TMPOUT)]
    GUARD['repo'] = rp(INP / 'daily_repo')
    GUARD['on'] = True


def run(a):
    import numpy as np, pandas as pd
    if _RAN:
        raise Refuse(2, 'second_replay_in_process', '一個行程只做一次重播（引擎模組內有行程內快取）')
    _RAN.append(a.end)
    INP, OUT, CACHE = Path(a.inputs).resolve(), Path(a.out).resolve(), Path(a.cache).resolve()
    AG = Path(a.engine_root).resolve() if a.engine_root else HERE.parent
    try:
        END, START = pd.Timestamp(a.end), pd.Timestamp(a.start)
    except Exception:
        raise Refuse(2, 'bad_date')
    if END <= START:
        raise Refuse(2, 'end_not_after_start', '止日必須晚於起始日（基期日當天不能跑引擎：simulate_s10 結尾會除以零）')
    if OUT.exists() or CACHE.exists():
        raise Refuse(2, 'dir_exists', '輸出目錄與快取目錄都必須不存在')
    if not (INP / 'ASSEMBLY.json').is_file():
        raise Refuse(2, 'inputs_not_assembled')
    bad = verify_first_layer(AG)
    if bad:
        raise Refuse(3, 'first_layer_sha_mismatch', ','.join(bad))
    TMPOUT = OUT.with_name(OUT.name + '.tmp')
    if TMPOUT.exists():
        raise Refuse(2, 'dir_exists', str(TMPOUT))
    CACHE.mkdir(parents=True)
    plat = platform.platform()                               # 會起子行程，須在守門開啟前取
    guard_on(INP, CACHE, TMPOUT, AG)
    overrides = []

    def rec(name, old, new):
        overrides.append(dict(name=name, old=str(old), new=str(new)))

    sys.path.insert(0, str(AG / 's19_xq_threshold'))                                   # run_official.py L36
    import s19lib                                                                      # L37
    from s19lib import s10lib, s9lib, s8lib, s7lib, s6lib, s5lib, s4lib, s3lib, s2lib, stlib, cslib, COSTS   # L38
    files = dict(s19lib=s19lib.__file__, s10lib=s10lib.__file__, s9lib=s9lib.__file__, s8lib=s8lib.__file__, s7lib=s7lib.__file__, s6lib=s6lib.__file__,
                 s5lib=s5lib.__file__, s4lib=s4lib.__file__, s3lib=s3lib.__file__, s2lib=s2lib.__file__, stlib=stlib.__file__, cslib=cslib.__file__)
    for sha, rel, name in FIRST_LAYER:                       # 實際載入的就是那 12 個檔（MON 5.1 第 6 點）
        if name and Path(files[name]).resolve() != (AG / rel).resolve():
            raise Refuse(3, 'module_not_from_engine_root', name)
    # ---- 覆寫前：常數等於登記時的原值、12 個快取屬性同一目錄、期限表快取為空（MON 5.1 第 4、5 點）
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
    assert cslib.EXRIGHT_FIX is False and cslib.DEADLINE_FIX is False and cslib.INS15_MASK is False, '共用引擎預設必須是關閉'   # L42
    assert cslib.REDUCE_FIX is False and cslib.E50_SOURCE is None, '共用引擎預設必須是關閉'                                  # L43
    # ---- 覆寫：止日、起始日、7 個輸入路徑（型別與原值相同：Path 或 str）
    rec('cslib.END', cslib.END, END); rec('stlib.START', stlib.START, START)
    rec('cslib.RAW', cslib.RAW, INP / 'daily_repo'); rec('cslib.TWT49U_DIR', cslib.TWT49U_DIR, INP / 'twt49u' / 'twse-exright')
    rec('cslib.REDUCE_CSV', cslib.REDUCE_CSV, INP / 'twse_reduce_events.csv'); rec('cslib.REV_DEADLINE_DIR', cslib.REV_DEADLINE_DIR, INP / 'rev_deadline')
    rec('cslib.E50_OFFICIAL_CSV', cslib.E50_OFFICIAL_CSV, INP / 'etf_0050_tr.csv'); rec('cslib.TWII_CSV', cslib.TWII_CSV, INP / 'taiex_twii.csv')
    rec('stlib.REV_CSV', stlib.REV_CSV, INP / 'tw_revenue.csv')
    cslib.END = END
    stlib.START = START
    cslib.RAW = INP / 'daily_repo'
    cslib.TWT49U_DIR = INP / 'twt49u' / 'twse-exright'
    cslib.REDUCE_CSV = INP / 'twse_reduce_events.csv'
    cslib.REV_DEADLINE_DIR = INP / 'rev_deadline'
    cslib.E50_OFFICIAL_CSV = INP / 'etf_0050_tr.csv'
    cslib.TWII_CSV = str(INP / 'taiex_twii.csv')
    stlib.REV_CSV = str(INP / 'tw_revenue.csv')
    # ---- E0 路徑不讀的 4 個外部路徑：指到不存在的路徑（被讀到就報錯＝實證只用封存輸入；MON 5.1 第 3 點）
    NOPE = INP / '_not_read_by_E0'
    rec('cslib.E50_CSV', cslib.E50_CSV, NOPE / 'etf_0050.csv'); rec('cslib.PEAD', cslib.PEAD, NOPE / 'pead')
    rec('cslib.DISP_CSV', cslib.DISP_CSV, NOPE / 'universe_announce.csv'); rec('s4lib.STOCK_LIST', s4lib.STOCK_LIST, NOPE / 'stock_list.csv')
    cslib.E50_CSV = str(NOPE / 'etf_0050.csv')
    cslib.PEAD = NOPE / 'pead'
    cslib.DISP_CSV = NOPE / 'universe_announce.csv'
    s4lib.STOCK_LIST = str(NOPE / 'stock_list.csv')
    # ---- 五個開關（L44～48）；E50_SOURCE 必須在路徑覆寫之後設（MON E1）
    cslib.EXRIGHT_FIX = True
    cslib.DEADLINE_FIX = True
    cslib.INS15_MASK = True
    cslib.REDUCE_FIX = True
    cslib.E50_SOURCE = cslib.E50_OFFICIAL_CSV

    P = s19lib.load()                                                                  # L50
    assert P.exright_fix and P.reduce_fix and P.e50_source == str(cslib.E50_OFFICIAL_CSV)   # L51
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
    if a.rev_mode == 'snapshots':                                                      # 設計書 2.4(5)：逐訊號月快照，只取該月那一列
        if not len(S.index):
            raise Refuse(2, 'rev_base_empty')
        m0 = S.index.max() + 1                                                         # 第一個快照月＝基準檔最後一個月的次月
        cand = list(pd.period_range(m0, pd.Period(END, 'M'), freq='M'))
        av_c = s19lib.a10_rows(P, cand)                                                # 訊號日一律由凍結的引擎函式算（MON 5.3 條件）
        due = [m for m in cand if av_c[m] < P.T]                                       # 訊號日已到（≤ 止日）的月份：每個都必須有快照
        packed = {pd.Period(x['month'], 'M'): x['pack_day'] for x in json.loads((INP / 'ASSEMBLY.json').read_text(encoding='utf-8'))['rev_snapshots']}
        if sorted(packed) != due or [packed[m] for m in due] != [str(P.IDX[av_c[m]].date()) for m in due]:
            raise Refuse(2, 'rev_snapshots_not_match_engine_signal_days', f'引擎 {[str(m) for m in due]}、封存 {sorted(str(m) for m in packed)}')
        rows = []
        for m in due:
            f = INP / 'rev_snap' / f'rev_snap_{m}.csv'
            rec('stlib.REV_CSV', stlib.REV_CSV, f)
            stlib.REV_CSV = str(f)
            Sm, _ = s19lib.rev_std(P)
            if m not in Sm.index or Sm.index.max() != m:                               # 快照沒有該月任何一列、或含更晚月份：報錯，不靜默略過
                raise Refuse(2, 'rev_snapshot_month_rows', str(m))
            rows.append(Sm.loc[m]); rev_used.append(dict(month=str(m), file=f'rev_snap/{f.name}'))
            del Sm
        if rows:
            S = pd.concat([S, pd.DataFrame(rows, index=pd.PeriodIndex(due, freq='M'), columns=S.columns)])
    avA = s19lib.a10_rows(P, list(S.index))                                            # L59
    for attr in ('H', 'L', 'VOL', 'CHG', 'HF', 'VOLF', 'adjH', 'HI240', 'MA60', 'nbar', 'F_HI', 'IDXC', 'listed', 'NEARHI', 'V60', 'liq', 'has'):   # L61～63
        if hasattr(P, attr):
            delattr(P, attr)
    gc.collect()
    Sg = s10lib.make_signal_s10(P, U, dict(S=S, av=avA), shift=0)                      # L76（位移 0）
    nav, lg, st = s10lib.simulate_s10(P, Sg, U, sat_w=0.7, sizing='W10', lock=False, cost=COSTS['strict'], capital=1e6)   # L82（本金 100 萬）

    # ---- 輸出（只搬運引擎回傳的東西；不做任何運算）
    TMPOUT.mkdir(parents=True)
    dates = [str(d.date()) for d in nav.index]
    w = lambda name, text: (TMPOUT / name).write_text(text, encoding='utf-8')
    nav_rows = [f'{d},{float(v)!r}\n' for d, v in zip(dates, nav.to_numpy())]
    state_rows = [f'{d},{float(x)!r},{float(b)!r}\n' for d, x, b in zip(dates, st['stockfrac'].to_numpy(), st['B'].to_numpy())]
    fill_rows = [f'{P.IDX[t].date()},{P.COLS[j]},{sd},{px!r}\n' for t, j, sd, px in st['fills']]
    nav_text = 'date,nav\n' + ''.join(nav_rows)
    w('nav.csv', nav_text)
    w('state.csv', 'date,stockfrac,B\n' + ''.join(state_rows))
    if len(lg):
        lg.drop(columns=['j'], errors='ignore').to_csv(TMPOUT / 'trades.csv', index=False)                      # 同 run_official.py L139
    else:                                                                              # 沒有任何交易時引擎回傳的表沒有 code 等欄：寫固定欄名的空表
        w('trades.csv', TRADE_COLS + '\n')
    if nav_rows[0] != f'{a.start},1000000.0\n' or state_rows[0] != f'{a.start},nan,{BASE_B}\n':                 # 起始列：淨值＝本金、無持股、B＝30%
        raise Refuse(5, 'base_row_not_all_cash')
    w('fills.csv', 'date,code,side,px\n' + ''.join(fill_rows))
    dig = lambda x: hashlib.sha256(np.ascontiguousarray(x).tobytes()).hexdigest()
    sig_info = [dict(x, keep=[str(c) for c in P.COLS[~Sg['X'][x['k']]]]) for x in Sg['info']]
    w('signals.json', json.dumps(dict(info=sig_info, sig_sha256=dig(Sg['sig']), rank_sha256=dig(Sg['rank']), X_sha256=dig(Sg['X']),
                                      A2_mismatch=int(Sg['A2_mismatch'])), ensure_ascii=False, indent=1, sort_keys=True) + '\n')
    cnt = {k: v for k, v in st.items() if k not in ('stockfrac', 'B', 'fills')}
    w('counters.json', json.dumps(cnt, ensure_ascii=False, indent=1, sort_keys=True, default=float) + '\n')
    w('OVERRIDES.json', json.dumps(dict(overrides=overrides, flags=dict(EXRIGHT_FIX=True, DEADLINE_FIX=True, INS15_MASK=True, REDUCE_FIX=True, E50_SOURCE='E50_OFFICIAL_CSV'),
                                        end=a.end, start=a.start, start_is_base_day=(a.start == BASE_DAY), rev_mode=a.rev_mode, rev_used=rev_used),
                                   ensure_ascii=False, indent=1, sort_keys=True) + '\n')
    panel = dict(O=dig(P.O), C=dig(P.C), CF=dig(P.CF), R=dig(P.R), REF=dig(P.REF), AMT=dig(P.AMT), MK=dig(P.MK), LIMUP=dig(P.LIMUP), LIMDN=dig(P.LIMDN), G=dig(P.G),
                 E50=dig(P.E50), E50O=dig(P.E50O), E50O_raw=dig(P.E50O_raw))
    panel['U'] = dig(U); panel['IDX'] = dig(P.IDX.values); panel['COLS'] = hashlib.sha256(','.join(P.COLS).encode()).hexdigest()
    loaded_bad = sorted(m for m in sys.modules if m in FORBIDDEN_MODULES or m.split('.')[0] in ('mtlib', 'benchlib', 'benchlib_v14', 'run_official'))
    if loaded_bad:
        raise Refuse(7, 'forbidden_module_loaded', ','.join(loaded_bad))
    bad = verify_first_layer(AG)                                                       # 結束前再驗一次
    if bad:
        raise Refuse(3, 'first_layer_sha_mismatch_at_end', ','.join(bad))
    if GUARD['viol']:
        raise Refuse(8, 'file_access_outside_inputs', ' | '.join(sorted(set(GUARD['viol']))[:8]))
    env = dict(python=platform.python_version(), numpy=np.__version__, pandas=pd.__version__, platform=plat,
               T=int(P.T), N=int(P.N), t0=int(P.t0), panel_first=str(P.IDX[0].date()), panel_last=str(P.IDX[-1].date()),
               exright_info=P.exright_info, reduce_info=P.reduce_info, e50_missing_days=int(P.e50_missing), twii_missing_days=int(P.twii_missing),
               e50_noopen_days_from_start=e50_noopen, panel_sha256=panel, entry_sha256=sha256_file(__file__),
               first_layer={rel: sha for sha, rel, _ in FIRST_LAYER}, assembly_sha256=sha256_file(INP / 'ASSEMBLY.json'),
               engine_modules_loaded=sorted(m for m in sys.modules if m in files), n_files_opened=GUARD['n_open'], n_git_calls=GUARD['n_git'],
               threads={k: os.environ.get(k) for k in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS')},
               secs=round(time.time() - T_BEGIN, 2), peak_rss_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024))
    w('ENV.json', json.dumps(env, ensure_ascii=False, indent=1, sort_keys=True) + '\n')
    if GUARD['viol']:
        raise Refuse(8, 'file_access_outside_inputs', ' | '.join(sorted(set(GUARD['viol']))[:8]))
    TMPOUT.rename(OUT)
    return hashlib.sha256(nav_text.encode('utf-8')).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--end', required=True); ap.add_argument('--inputs', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--cache', required=True); ap.add_argument('--start', default=BASE_DAY)
    ap.add_argument('--rev-mode', choices=('single', 'snapshots'), default='single'); ap.add_argument('--engine-root')
    a = ap.parse_args()
    sys.addaudithook(_audit)
    try:
        h = run(a)
    except Refuse as e:
        print('error', e.code, e.name, e.detail); sys.exit(e.code)
    except Exception as e:                                   # 引擎或其他例外：只印類別，不印內容（內容可能含數字）
        if GUARD['viol']:
            print('error', 8, 'file_access_outside_inputs', ' | '.join(sorted(set(GUARD['viol']))[:8])); sys.exit(8)
        print('error', 9, 'exception', type(e).__name__); sys.stderr.write(repr(e)[:500] + '\n'); sys.exit(9)
    print('written', a.end, h)


if __name__ == '__main__':
    main()
