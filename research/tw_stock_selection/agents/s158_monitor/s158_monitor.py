#!/usr/bin/env python3
"""S158 SURGE 失效監測指標：每月只記錄的工具（不觸發任何動作、不輸出任何建議行動）。規格：GOLIVE.txt（同資料夾）。

指標、視窗、紅線、黃線照 agents/s156_revenue_momentum_eras/SPEC.txt 第六節與 S158_MONITOR_SPEC.txt 寫死在本檔常數，不重算、不調整。
計算邏輯重用 S156（s156lib.load／surge、s1_main.month_table 的口徑 A F1、F2 與 S158 滾動指標），不是獨立重現。
只讀公開的月營收與日 K；不讀 SURGE 帳戶前推淨值或任何前推紀錄。git 呼叫一律封鎖（快取不符就停，不去抓）。

用法（一律 python3 -I -B）：
  --history [--out PATH]                  重產 2006-01～2026-08 全歷史（S156 的資料版本），寫 monitor_log.csv（已存在則只准逐位相同）。
  --check-history [--log PATH] [--check-out PATH]
                                          紀錄檔對 S156 monitor_history.csv／monthly_B2.csv 的一致性（rep_s158 SPEC 門檻）→ JSON
                                          （預設寫到暫存目錄；不覆寫凍結的 history_check.json：目標已存在且內容不同 → 拒絕）。
  --status [--asof YYYY-MM-DD]            列出紀錄檔最後一月之後各營收月能否計算、待補算視窗的月份、最新列仍是資料不足的月份。
  --month YYYY-MM [--log PATH] [--asof D] [--rev PATH [--rev-reason 文字]] [--work DIR]
                                          只追加一個營收月（不改既有列；冪等：同月重跑數值逐位相同→不動，不同→拒絕；
                                          note 裡的營收檔版本、漂移核對、--rev 紀錄三段只記錄、不比對，D-185 n-1、D-194 p-3）。
                                          identical 而新 note 與紀錄檔不同時，新 note 追加到紀錄檔旁的 idempotent_notes.log（只增不改，p-4）。
                                          --rev：note 一律留「指定營收檔（--rev）：檔名（登記版本或未登記，sha256），原因」；
                                          寫正式紀錄檔時必須指到已登記的版本並附 --rev-reason，否則拒絕（p-3；補算程序見 GOLIVE 第二節）。
  --recompute-windows [--log PATH]        資料不足月補算以後，把之後「status 正常、M 為資料不足」的列依規格重算視窗（追加一列，舊列不動）。
共同參數：--cache-dir（延伸面板快取；預設＝環境變數 S158_CACHE_DIR，否則 <系統暫存區>/s158_cache/ext_v1；不存在就先重建，sha 不符就拒絕）、
  --work（前推面板暫存；預設＝環境變數 S158_WORK_DIR，否則 <系統暫存區>/s158_work）。
上線登記日：同資料夾 GOLIVE_DATE 檔（列入 code.sha256）。未設定（UNSET）時拒絕寫正式紀錄檔；寫到其他路徑一律標「試算」。
營收檔：營收月 m 預設＝revenue_versions.tsv 登記的版本 m（D-185 n-2；不是最新版。對齊歷史「次月 17 日前後快照」口徑；
  版本 m 還沒登記 → 結束碼 3、不寫列；檔不存在就依登記重建，sha 不符或登記檔對鎖定檔 revenue_versions.sha256 不符 → 拒絕；
  登記檔不見 → --month／--status 一律拒絕，結束碼 2，D-194 p-1）。
code_sha：sha256（「sha256(檔)␣␣檔名\n」依 CODE_FILES 順序串接）＝ sha256sum build_cache.py build_revenue.py s158_monitor.py | sha256sum（D-185 n-5）。
結束碼：0＝寫入或逐位相同不動；2＝拒絕（會改到既有列、跳月、檔案不合格式、快取或營收檔 sha 不符、登記檔不見或鎖定不符、
        登記日未設定、正式紀錄檔上 --rev 未指到已登記版本或沒附原因）；
        3＝還不能算（持有期未結束或日 K 封存還沒到持有期終點；不寫任何列）。"""
import sys, os, io, csv, json, hashlib, argparse, shutil, re, resource, time, tempfile
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
RS = AG.parent
S156 = AG / 's156_revenue_momentum_eras'
sys.path.insert(0, str(HERE))
import build_cache as BC                                  # noqa: E402  延伸面板快取的決定性重建（B-1）
import build_revenue as BR                                # noqa: E402  2026-10 起營收檔的固定來源與登記（B-2）
BASE = BC.cache_dir()                                     # 延伸面板快取（＝S154 build_ext.py 的 cache_ext；sha 見 build_cache.FINAL_SHA）
WORK_ROOT = Path(os.environ.get('S158_WORK_DIR') or Path(tempfile.gettempdir()) / 's158_work')
BASE_LABEL = 'scratchpad/s154/cache_ext'                  # 資料清單裡延伸面板快取的「名稱」（沿用送審版的寫法，使 data_sha 不因快取搬家而變；內容由 sha 決定）
GOLIVE_FILE = HERE / 'GOLIVE_DATE'
DAILY = RS / 'raw' / 'tsd_extra' / 'daily'               # 官方日 K 封存（資料組；data/universe/daily 的 parquet 版；2015-01-05 起）
CAL = RS / 'data_official' / 'calendar' / 'tpex_scheduled_calendar_2008_2027.csv'
DL_EXC = RS / 'raw' / 'rev_deadline_exceptions'
TWT49U = RS / 'raw' / 'twt49u' / 'twse-exright'
REDUCE = RS / 'raw' / 'twse_reduce' / 'twse_reduce_events.csv'
E50_SPLICED = AG / 's75_continuous_2008_2026' / 'v2_2026-11-21' / 'e50_spliced.csv'
LOG = HERE / 'monitor_log.csv'


def engine_lib_files():
    """已載入、位於 agents/ 之下的研究程式庫（s75lib→s71lib→r55lib→s47lib→s20lib→…→cslib 整條鏈），不含本工具。"""
    out = set()
    for mod in list(sys.modules.values()):
        f = getattr(mod, '__file__', None)
        if f and Path(f).resolve().is_relative_to(AG) and Path(f).resolve().parent != HERE:
            out.add(Path(f).resolve())
    return sorted(out)

# ---------------------------------------------------------------- 寫死的常數（S156 SPEC 第六節；數值＝results_main.json "S158" 一節，S158_MONITOR_SPEC.txt 第四節）
WINDOW = 36
RED = {'M1': 0.0, 'M2': 0.0, 'M3': 0.5}
YELLOW = {'M1': 2.1433638898848706, 'M2': 0.0365708487380747, 'M3': 0.75}   # 歷史第 10 百分位（機械產生；不得調整）
RULE = 'B2'; FIRST_MONTH = '2006-01'; START = '2006-01-02'
MIN_N = 50; MIN_K = 61                                    # 月份有效條件（同引擎／S156）
HIST_END_MONTH = '2026-08'; HIST_PANEL_END = '2026-10-22'
BASE_SHA = dict(BC.FINAL_SHA)                             # panel_cs.npz e631a671…、innov.npz cbd2cf9b…、tw_revenue_ext.csv 7f6df7de…、e50_ohlc.csv 81e8f981…
HIST_BASE_FILES = ('panel_cs.npz', 'innov.npz', 'tw_revenue_ext.csv')   # 歷史列資料清單裡的快取檔（同送審版，data_sha 不變）
REV_MIN_RATIO = 0.90                                      # 當月上市營收家數 < 前 3 個月中位數 × 0.9 → 資料不足（不猜）
COLUMNS = ['rev_month', 'sig_date', 'hold_end', 'status', 'kind', 'n', 'F1', 'F2', 'M1', 'M2', 'M3',
           'M1_flag', 'M2_flag', 'M3_flag', 'report_line', 'note', 'data_sha', 'code_sha']
VERSION_FIELDS = ('data_sha', 'code_sha')                 # 版本欄；冪等比對只看其餘（數值）欄
INFO_NOTE = re.compile(r'^(營收檔 \S+ 對前一版 |前推面板重算 |指定營收檔（--rev）：)')   # D-185 n-1：note 中只記錄、不比對的段落（營收檔版本與差異筆數、資料漂移核對；D-194 p-3 加 --rev 紀錄）
REV_NOTE = '指定營收檔（--rev）：'                          # D-194 p-3：--rev 的紀錄段開頭
IDEM_LOG = 'idempotent_notes.log'                         # D-194 p-4：identical 時新 note 的旁路紀錄檔（與紀錄檔同資料夾；只增不改）
CODE_FILES = ('build_cache.py', 'build_revenue.py', 's158_monitor.py')   # D-185 n-5：code_sha 涵蓋的程式（順序固定）
INSUFF = '資料不足'


class Refuse(Exception):
    code = 2


class NotYet(Exception):
    code = 3


def read_golive(path=None):
    """上線登記日（GOLIVE_DATE 檔第一個非註解行）：'UNSET' → None；YYYY-MM-DD → Timestamp；其他 → Refuse。"""
    p = Path(path or GOLIVE_FILE)
    if not p.exists():
        raise Refuse(f'找不到上線登記日檔 {p}')
    lines = [x.strip() for x in p.read_text(encoding='utf-8').splitlines() if x.strip() and not x.strip().startswith('#')]
    if len(lines) != 1:
        raise Refuse(f'{p.name} 格式不符（要剛好一行 UNSET 或 YYYY-MM-DD）')
    v = lines[0]
    if v == 'UNSET':
        return None
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', v):
        raise Refuse(f'{p.name} 格式不符：{v!r}')
    return pd.Timestamp(v)


def kind_for(sig_date, golive):
    """S158_MONITOR_SPEC 第六節：訊號日 ≤ 上線登記日＝歷史；晚於＝前推。"""
    return '前推' if pd.Timestamp(sig_date) > pd.Timestamp(golive) else '歷史'


def is_official(log):
    return Path(log).resolve() == LOG.resolve()


def sha_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def code_sha(files=CODE_FILES, d=HERE):
    """D-185 n-5：三個程式的組合 sha（決定性）＝sha256 of 依 CODE_FILES 順序逐行「<該檔 sha256>␣␣<檔名>\\n」，
    與 shell 的 `sha256sum build_cache.py build_revenue.py s158_monitor.py | sha256sum` 相同。"""
    lines = ''.join(f'{sha_file(Path(d) / f)}  {f}\n' for f in files)
    return hashlib.sha256(lines.encode()).hexdigest()


def fmt(x):
    """數值欄的唯一寫法：有限浮點 → repr（17 位有效數字，可逐位重現）；其餘照字串。"""
    if isinstance(x, (float, np.floating)):
        return repr(float(x)) if np.isfinite(x) else ''
    if isinstance(x, (int, np.integer)):
        return str(int(x))
    return '' if x is None else str(x)


# ---------------------------------------------------------------- 純函式（單元測試直接用）
def spearman_avg(a, b):
    """口徑③：斯皮爾曼秩相關＝兩邊各自取「平均名次」（同值者給名次平均；scipy.stats.rankdata method='average'）後的皮爾森相關。
    與 S156 s1_main.spear 相同（rankdata 預設即 average）；結果與資料排列順序無關。檔數 < 10 回傳 NaN（同 S156）。"""
    from scipy.stats import rankdata
    a = np.asarray(a, float); b = np.asarray(b, float)
    if len(a) < 10:
        return float('nan')
    return float(np.corrcoef(rankdata(a, method='average'), rankdata(b, method='average'))[0, 1])


def f1_f2(s, r):
    """單一訊號月：s＝股池內 SURGE（已去缺值）、r＝同股持有期含息報酬。F1＝最高 20% 平均 r − 最低 20% 平均 r（np.quantile 20%／80%，含端點）；F2＝秩相關。"""
    s = np.asarray(s, float); r = np.asarray(r, float)
    lo, hi = np.quantile(s, 0.2), np.quantile(s, 0.8)
    return float(r[s >= hi].mean() - r[s <= lo].mean()), spearman_avg(s, r)


def t_iid(x):
    """同 s156lib.t_iid（M1＝平均 ÷（標準差 ÷ √n））。"""
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))) if len(x) > 2 and x.std() > 0 else float('nan')


def window_metrics(f1, f2):
    """最近 36 個訊號月的 F1、F2 → (M1, M2, M3)。同 S156 s1_main 的 S158 滾動段。"""
    f1 = np.asarray(f1, float); f2 = np.asarray(f2, float)
    if not (len(f1) == WINDOW and len(f2) == WINDOW):
        raise Refuse(f'視窗長度不是 {WINDOW}')
    return t_iid(f1), float(f2.mean()), float((f1 > 0).mean())


def flag(name, v):
    """'紅線'（≤ 紅線）／'黃線'（≤ 黃線、> 紅線）／''。不是數值 → INSUFF。"""
    if not isinstance(v, (float, np.floating)) or not np.isfinite(v):
        return INSUFF
    if v <= RED[name]:
        return '紅線'
    if v <= YELLOW[name]:
        return '黃線'
    return ''


def report_line(month, sig_date, flags):
    """觸線時例行報告要寫的一句（只陳述，不含任何行動）。"""
    hit = [f'指標 {k} 於 {month}（視窗結尾營收月；訊號日 {sig_date}）觸及{v}' for k, v in flags.items() if v in ('黃線', '紅線')]
    return '；'.join(hit)


def insuff_line(month, sig_date, bad):
    """資料不足時例行報告要寫的一句（m-6）：讀者分得出「沒算」與「沒觸線」。只陳述，不含任何行動。"""
    return f'指標 M1～M3 於 {month}（視窗結尾營收月；訊號日 {sig_date}）未計算（資料不足）：視窗內資料不足的月份 {",".join(bad)}'


def read_log(path):
    path = Path(path)
    if not path.exists():
        return []
    with open(path, newline='', encoding='utf-8') as f:
        rd = csv.DictReader(f)
        if rd.fieldnames != COLUMNS:
            raise Refuse(f'紀錄檔欄位不符：{rd.fieldnames}')
        return list(rd)


def latest_by_month(rows):
    """同一營收月可有多列（只在舊列為「資料不足」時才准追加新列）；每月取最後一列。回傳依營收月排序的 list。"""
    d = {}
    for r in rows:
        d[r['rev_month']] = r
    return [d[k] for k in sorted(d)]


def fill_window(rows_upto, new):
    """new＝當月列（dict，含 F1、F2 字串）；rows_upto＝之前各月的最新列（依月排序）。填 M1～M3、旗標、報告句。
    視窗＝最近 36 個有效訊號月（status 為「正常」或「資料不足」；「非有效月」不計，同 S156 只滾有效月）。
    視窗內任何一月資料不足 → M＝資料不足；不足 36 個月 → 空白並註記。"""
    seq = [r for r in rows_upto if r['status'] != '非有效月'] + ([new] if new['status'] != '非有效月' else [])
    if new['status'] == '非有效月':
        for k in ('M1', 'M2', 'M3', 'M1_flag', 'M2_flag', 'M3_flag', 'report_line'):
            new[k] = ''
        return new
    if len(seq) < WINDOW:
        for k in ('M1', 'M2', 'M3', 'M1_flag', 'M2_flag', 'M3_flag', 'report_line'):
            new[k] = ''
        new['note'] = (new['note'] + '；' if new['note'] else '') + f'視窗未滿 {WINDOW} 個月'
        if new['status'] == INSUFF:
            new['report_line'] = insuff_line(new['rev_month'], new['sig_date'], [new['rev_month']])
        return new
    w = seq[-WINDOW:]
    bad = [r['rev_month'] for r in w if r['status'] != '正常' or r['F1'] in ('', INSUFF) or r['F2'] in ('', INSUFF)]
    if bad:
        for k in ('M1', 'M2', 'M3'):
            new[k] = INSUFF
        for k in ('M1_flag', 'M2_flag', 'M3_flag'):
            new[k] = INSUFF
        new['report_line'] = insuff_line(new['rev_month'], new['sig_date'], bad)
        new['note'] = (new['note'] + '；' if new['note'] else '') + f'視窗內資料不足的月份：{",".join(bad)}'
        return new
    m = window_metrics([float(r['F1']) for r in w], [float(r['F2']) for r in w])
    fl = {}
    for k, v in zip(('M1', 'M2', 'M3'), m):
        new[k] = fmt(v); fl[k] = flag(k, v); new[f'{k}_flag'] = fl[k]
    new['report_line'] = report_line(new['rev_month'], new['sig_date'], fl)
    return new


def note_core(note):
    """D-185 n-1：note 去掉只記錄的段落（「營收檔 X 對前一版 Y：…差異 N 筆」與「前推面板重算 …」），其餘（資料不足原因、
    人工確認停市日、視窗註記）照比。換營收版本後同月重跑，數值欄相同就回報 identical，不因營收檔名不同而拒絕。"""
    return '；'.join(x for x in note.split('；') if x and not INFO_NOTE.match(x))


def value_part(r):
    """冪等比對用：版本欄（data_sha、code_sha）以外的全部欄位；note 只比 note_core（n-1）。"""
    return {k: (note_core(r[k]) if k == 'note' else r[k]) for k in COLUMNS if k not in VERSION_FIELDS}


def value_diff(old, new):
    a, b = value_part(old), value_part(new)
    return [k for k in a if a[k] != b[k]]


def write_rows(path, rows):
    path = Path(path); tmp = path.with_name(path.name + '.tmp')
    with open(tmp, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator='\n'); w.writeheader()
        for r in rows:
            w.writerow({k: r[k] for k in COLUMNS})
    os.replace(tmp, path)


CORE_FIELDS = ('rev_month', 'sig_date', 'hold_end', 'status', 'kind', 'n', 'F1', 'F2')   # 視窗補算時必須與舊列逐位相同的欄


def window_recompute_ok(old, new):
    """m-1：舊列 status 正常、M 為資料不足；新列當月值（CORE_FIELDS）逐位相同、M 已算出 → 准追加（舊列不動）。"""
    return (old['status'] == '正常' and old['M1'] == INSUFF and new['M1'] not in ('', INSUFF)
            and all(old[k] == new[k] for k in CORE_FIELDS))


def check_prefix(before, after):
    """寫入後檢查：檔案前段位元組與寫入前完全相同（既有列一個位元組都沒動）。不符 → Refuse（m-9：不用 assert）。"""
    if after[:len(before)] != before:
        raise Refuse('寫入後檔案前段與寫入前不同（既有列被改到）；請人查原因')


def append_row(path, new):
    """只追加。回傳 'appended'｜'identical'。會改到既有列或跳月 → Refuse。
    - 同月已有列且數值欄逐位相同 → 不動（'identical'）；版本欄（data_sha、code_sha）不同、或 note 只有營收檔版本／漂移核對兩段不同（n-1），照樣不動，只回報。
    - 同月已有列、舊列 status＝資料不足、新列不是資料不足 → 追加新列（舊列不改），之後以最後一列為準。
    - 同月已有列、舊列 status＝正常但 M＝資料不足、新列當月值逐位相同且 M 已算出（視窗內的資料不足月已補算）→ 追加新列（m-1）。
    - 其餘同月不同 → 拒絕。
    - 新月必須緊接在紀錄檔最後一個營收月之後（不准跳月、不准補舊月）。"""
    path = Path(path)
    rows = read_log(path)
    if not rows:
        raise Refuse('紀錄檔不存在或是空的：先用 --history 產生歷史')
    cur = latest_by_month(rows)
    have = {r['rev_month']: r for r in cur}
    m = new['rev_month']
    if m in have:
        old = have[m]
        if value_part(old) == value_part(new):
            return 'identical'
        if old['status'] == INSUFF and new['status'] != INSUFF:
            pass
        elif window_recompute_ok(old, new):
            pass
        else:
            diff = value_diff(old, new)
            raise Refuse(f'{m} 已有紀錄且數值不同（欄位 {diff}）；本工具不改既有列')
    else:
        last = cur[-1]['rev_month']
        if pd.Period(m, 'M') != pd.Period(last, 'M') + 1:
            raise Refuse(f'只能追加紀錄檔最後一月（{last}）的下一個月；收到 {m}')
    before = path.read_bytes()
    with open(path, 'a', newline='', encoding='utf-8') as f:
        csv.DictWriter(f, fieldnames=COLUMNS, lineterminator='\n').writerow({k: new[k] for k in COLUMNS})
    check_prefix(before, path.read_bytes())                               # 既有內容一個位元組都沒動
    return 'appended'


def log_identical_note(log, old, new, now=None):
    """D-194 p-4：同月重跑 identical 而新 note 與紀錄檔那一列不同（營收檔版本、差異筆數、漂移值、--rev 紀錄）時，
    把新 note 追加到紀錄檔旁的 idempotent_notes.log（只增不改；不動紀錄檔）。每行：台北時間<TAB>營收月<TAB>data_sha<TAB>code_sha<TAB>新 note。
    同一組（營收月、data_sha、code_sha、note）已記過就不重複。回傳 'same_note'｜'already_logged'｜'logged'。"""
    if new['note'] == old['note']:
        return 'same_note'
    p = Path(log).parent / IDEM_LOG
    key = '\t'.join(str(new[k]).replace('\t', ' ').replace('\n', ' ').replace('\r', ' ') for k in ('rev_month', 'data_sha', 'code_sha', 'note'))
    before = p.read_bytes() if p.exists() else b''
    try:
        old_lines = before.decode('utf-8').splitlines()
    except UnicodeDecodeError:                                       # D-208 q-3：不丟未處理例外；旁路檔與紀錄檔都不動
        raise Refuse(f'{p.name} 含非 UTF-8 位元組（不是本工具寫的內容）；不追加，請人查原因（紀錄檔沒有動）')
    if any(l.split('\t', 1)[1:] == [key] for l in old_lines):
        return 'already_logged'
    ts = (now or pd.Timestamp.now(tz='Asia/Taipei')).strftime('%Y-%m-%d %H:%M:%S')
    with open(p, 'a', newline='', encoding='utf-8') as f:
        f.write(f'{ts}\t{key}\n')
    check_prefix(before, p.read_bytes())
    return 'logged'


def append_and_log(log, new):
    """append_row；identical 時把新 note 留到旁路紀錄檔（p-4）。紀錄檔本身的行為與 append_row 完全相同。"""
    res = append_row(log, new)
    if res == 'identical':
        old = {r['rev_month']: r for r in latest_by_month(read_log(log))}[new['rev_month']]
        log_identical_note(log, old, new)
    return res


# ---------------------------------------------------------------- 日曆與資料到齊檢查（純函式；資料不足就寫資料不足，不猜）
def calendar_days(path=CAL, closed=()):
    """交易所公告的開市日（櫃買行事曆；2024～2027 上市、上櫃休市日相同，見 twse_vs_tpex_2024_2027.csv）＋補行交易的星期六，
    再扣掉人工確認的臨時停市日（颱風等，行事曆不會事先列出；--confirm-closed）。"""
    c = pd.read_csv(path, dtype=str)
    days = set(pd.to_datetime(c.loc[c['scheduled_status'] == 'open', 'date']))
    ms = pd.read_csv(Path(path).with_name('tpex_makeup_saturdays_2008_2027.csv'), dtype=str)
    days |= set(pd.to_datetime(ms.loc[ms['trading'].isin(['yes', 'unspecified']), 'date']))
    days -= set(pd.to_datetime(list(closed)))
    return pd.DatetimeIndex(sorted(days))


def deadline_exceptions(d=DL_EXC):
    e = pd.read_csv(Path(d) / 'deadline_exceptions.csv', dtype=str)
    e = e[e['apply'].str.strip() == '1']
    return {pd.Period(r.rev_month, 'M'): pd.Timestamp(r.actual_deadline) for r in e.itertuples()}


def sig_date_cal(m, days, exc=None):
    """營收月 m 的訊號日（照 cslib.rev_avail_days(pit=True)＋DEADLINE_FIX，但用交易所公告的行事曆而非日 K）：
    次月 10 日（例外表 apply＝1 用延後的期限）當天或之後的第一個交易日，再下一個交易日。行事曆不夠長 → None。"""
    m = pd.Period(m, 'M'); exc = deadline_exceptions() if exc is None else exc
    d10 = (m + 1).to_timestamp() + pd.Timedelta(days=9)
    if m in exc:
        d10 = max(d10, exc[m])
    i = int(np.searchsorted(days.values, np.datetime64(d10), side='left'))
    return days[i + 1] if i + 1 < len(days) else None


def daily_parts(root=DAILY):
    """官方日 K 封存的分檔清單：[(檔案, 第一天, 最後一天, sha256)]（各年 _parts.tsv）。"""
    out = []
    for y in sorted(p for p in Path(root).iterdir() if p.is_dir() and p.name.isdigit()):
        t = pd.read_csv(y / '_parts.tsv', sep='\t', dtype=str)
        for r in t.itertuples(index=False):
            out.append((y / r[0], pd.Timestamp(r[2]), pd.Timestamp(r[3]), r[4]))
    return out


def daily_dates(a, b, root=DAILY):
    """日 K 封存中 (a, b] 的所有日期（只讀 date 欄）。"""
    out = set()
    for path, d0, d1, sha in daily_parts(root):
        if d1 > pd.Timestamp(a) and d0 <= pd.Timestamp(b):
            d = pd.to_datetime(pd.read_parquet(path, columns=['date'])['date']).unique()
            out |= {x for x in pd.DatetimeIndex(d) if pd.Timestamp(a) < x <= pd.Timestamp(b)}
    return out


def daily_coverage_gaps(have_days, cal_days, a, b):
    """(a, b] 之間行事曆有開市、日 K 卻沒有的日子。"""
    need = cal_days[(cal_days > pd.Timestamp(a)) & (cal_days <= pd.Timestamp(b))]
    return [str(d.date()) for d in need if d not in set(have_days)]


def revenue_complete(rev, m, market='sii'):
    """rev：營收表（month 欄為 YYYY-MM-01 字串）。回傳 (是否到齊, 說明)。當月上市家數 ≥ 前 3 個月中位數 × 0.9 才算到齊。"""
    key = f'{pd.Period(m, "M")}-01'
    cnt = rev[rev['market'] == market].groupby('month').size()
    n = int(cnt.get(key, 0))
    prev = [int(cnt.get(f'{pd.Period(m, "M") - i}-01', 0)) for i in (1, 2, 3)]
    ref = float(np.median(prev))
    if n == 0:
        return False, f'營收檔沒有 {pd.Period(m, "M")} 的資料'
    if ref > 0 and n < REV_MIN_RATIO * ref:
        return False, f'營收檔 {pd.Period(m, "M")} 上市只有 {n} 家（前 3 個月中位數 {ref:.0f}）'
    return True, f'營收檔 {pd.Period(m, "M")} 上市 {n} 家'


# ---------------------------------------------------------------- 面板（重用 S156／S154 引擎；git 封鎖）
def _libs():
    sys.path.insert(0, str(AG / 's75_continuous_2008_2026'))
    import s75lib as K
    from s75lib import cslib, stlib

    def _no_git(*a, **k):
        raise RuntimeError('s158_monitor 不准呼叫 git（快取不符）')
    cslib._git_blobs = _no_git
    return K, cslib, stlib


def verify_base():
    """延伸面板快取（四檔，含 e50_ohlc.csv）：不存在 → 先用 build_cache.py 從主倉庫原始資料重建（sha 須等於登記值）；
    存在但 sha 不符 → 拒絕（結束碼 2，不覆寫、不呼叫 git）。"""
    try:
        d, rebuilt, rep = BC.ensure(BASE)
    except BC.BuildError as e:
        raise Refuse(f'延伸面板快取：{e}')
    bad = {f: s for f, s in BASE_SHA.items() if not (BASE / f).exists() or sha_file(BASE / f) != s}
    if bad:
        raise Refuse(f'延伸面板快取不符或不存在：{sorted(bad)}（{BASE}）')
    return rebuilt


def build_forward_cache(work, cut, cal_days):
    """前推面板＝S156 延伸面板（2005-01-03～2026-10-30，sha 寫死）＋官方日 K 封存（raw/tsd_extra/daily）中 2026-10-30 之後、cut 以前的列。
    欄＝延伸面板的欄 ∪ 新增列中曾為上市的代號（新代號的 2015 起全部列（含上櫃期間）一併補上，維持口徑①）。
    創新板旗標：延伸面板旗標只到 2026-10-22，之後依日 K 名稱（s4lib.INNOV_PAT）補。回傳 (目錄, 用到的日 K 分檔 [(path, sha)])；日 K 缺日 → Refuse 不會發生，改由呼叫端先檢查。"""
    K, cslib, stlib = _libs()
    work = Path(work); work.mkdir(parents=True, exist_ok=True)
    z = np.load(BASE / 'panel_cs.npz', allow_pickle=False)
    IDX0 = pd.DatetimeIndex(z['IDX']); COLS0 = np.array(z['COLS']).astype(str); T0, N0 = len(IDX0), len(COLS0)
    zi = np.load(BASE / 'innov.npz', allow_pickle=False); IDXI = pd.DatetimeIndex(zi['IDX'])
    if not np.array_equal(zi['COLS'].astype(str), COLS0):
        raise Refuse('延伸面板快取的創新板旗標欄位與面板不符')
    cut = pd.Timestamp(cut); a = IDXI[-1]                         # 讀日 K 的起點：創新板旗標的最後一天之後
    parts = [p for p in daily_parts() if p[2] > a and p[1] <= cut]
    used = []; fr = []
    for path, d0, d1, sha in parts:
        got = sha_file(path)
        if got != sha:
            raise Refuse(f'日 K 分檔 sha 不符：{path}')
        used.append((str(path.relative_to(RS)), sha))
        d = pd.read_parquet(path, columns=['date', 'code', 'name', 'market', 'open', 'high', 'low', 'close', 'volume', 'amount', 'change'])
        d = d[d['code'].str.fullmatch(r'[1-9]\d{3}') & d['market'].isin(['twse', 'tpex'])]
        d['date'] = pd.to_datetime(d['date']); d = d[(d['date'] > a) & (d['date'] <= cut)]
        fr.append(d)
    d = pd.concat(fr, ignore_index=True) if fr else pd.DataFrame(columns=['date', 'code', 'name', 'market'])
    if d.duplicated(['date', 'code']).any():
        raise Refuse('日 K 封存有重複的 (日期, 代號)')
    newd = pd.DatetimeIndex(sorted(d.loc[d['date'] > IDX0[-1], 'date'].unique()))
    gaps = daily_coverage_gaps(set(newd), cal_days, IDX0[-1], cut)
    if gaps:
        raise Refuse(f'日 K 缺日：{gaps[:5]}')
    # 重疊期（2026-10-23～2026-10-30）核對：封存日 K 與延伸面板逐格相同
    ov = d[d['date'] <= IDX0[-1]]
    if len(ov):
        ri = {t: i for i, t in enumerate(IDX0)}; ci0 = {c: j for j, c in enumerate(COLS0)}
        o = ov[ov['code'].isin(ci0)]
        ti = o['date'].map(ri).to_numpy(); tj = o['code'].map(ci0).to_numpy()
        for k, c in (('C', 'close'), ('AMT', 'amount'), ('CHG', 'change')):
            x = z[k][ti, tj]; y = o[c].to_numpy(float)
            if not np.array_equal(np.nan_to_num(x, nan=-1.234), np.nan_to_num(y, nan=-1.234)):
                raise Refuse(f'重疊期（延伸面板與日 K 封存）{k} 不符')
    # 新欄：新增列中曾為上市、延伸面板沒有的代號
    nd = d[d['date'] > IDX0[-1]]
    newc = sorted(set(nd.loc[nd['market'] == 'twse', 'code']) - set(COLS0))
    hist = None
    if newc:
        hf = []
        for path, d0, d1, sha in daily_parts():
            if d0 > IDX0[-1]:
                continue
            if sha_file(path) != sha:
                raise Refuse(f'日 K 分檔 sha 不符：{path}')
            used.append((str(path.relative_to(RS)), sha))
            h = pd.read_parquet(path, columns=['date', 'code', 'market', 'open', 'high', 'low', 'close', 'volume', 'amount', 'change'])
            h = h[h['code'].isin(newc) & h['market'].isin(['twse', 'tpex'])]; h['date'] = pd.to_datetime(h['date']); hf.append(h)
        hist = pd.concat(hf, ignore_index=True)
    ALL = np.array(sorted(set(COLS0) | set(newc)), dtype=str); ai = {c: j for j, c in enumerate(ALL)}; jo = np.array([ai[c] for c in COLS0])
    IDX = IDX0.append(newd); T, N = len(IDX), len(ALL); ri = {t: i for i, t in enumerate(IDX)}
    nd = nd[nd['code'].isin(ai)]                                  # 只放曾為上市的代號（同 S75 build_panel：純上櫃代號永遠不在股池）
    out = {}
    for k, c in (('O', 'open'), ('H', 'high'), ('L', 'low'), ('C', 'close'), ('VOL', 'volume'), ('AMT', 'amount'), ('CHG', 'change')):
        X = np.full((T, N), np.nan); X[:T0, jo] = z[k]
        X[nd['date'].map(ri).to_numpy(), nd['code'].map(ai).to_numpy()] = nd[c].to_numpy(float)
        if hist is not None:
            hh = hist[hist['date'].isin(ri)]
            X[hh['date'].map(ri).to_numpy(), hh['code'].map(ai).to_numpy()] = hh[c].to_numpy(float)
        out[k] = X
    MK = np.zeros((T, N), np.int8); MK[:T0, jo] = z['MK']
    MK[nd['date'].map(ri).to_numpy(), nd['code'].map(ai).to_numpy()] = np.where(nd['market'] == 'twse', 1, 2)
    if hist is not None:
        hh = hist[hist['date'].isin(ri)]
        MK[hh['date'].map(ri).to_numpy(), hh['code'].map(ai).to_numpy()] = np.where(hh['market'] == 'twse', 1, 2)
    np.savez(work / 'panel_cs.npz', IDX=IDX.values.astype('datetime64[ns]'), COLS=ALL, MK=MK, **out)
    del out, MK
    # 創新板旗標
    A = np.zeros((T, N), bool); A[:len(IDXI), jo] = zi['A']
    pat = K.s4lib.INNOV_PAT
    dn = d[d['code'].isin(ai) & d['name'].astype(str).str.strip().map(lambda s: bool(pat.search(s)))]
    # 核對：舊旗標期間內沒有重疊（a 之後才補），這裡只補 a 之後
    A[dn['date'].map(ri).to_numpy(), dn['code'].map(ai).to_numpy()] = True
    codes = list(zi['codes'].astype(str)); names = list(zi['names'].astype(str))
    for c_, n_ in dn[['code', 'name']].drop_duplicates('code').itertuples(index=False):
        if c_ not in codes:
            codes.append(c_); names.append(str(n_).strip())
    np.savez(work / 'innov.npz', A=A, IDX=IDX.values.astype('datetime64[ns]'), COLS=ALL, codes=np.array(codes, dtype=str), names=np.array(names, dtype=str))
    shutil.copy2(BASE / 'e50_ohlc.csv', work / 'e50_ohlc.csv')          # sha 已由 verify_base 核對（BASE_SHA）
    return work, used, dict(new_rows=int(len(newd)), new_cols=newc, last=str(IDX[-1].date()))


def load_panel(cache, end):
    """照 s156lib.load()：延伸面板＋現行股池（上市 & ~創新板）；0050 含息改用 S75 v2 拼接檔、減資修正開、除權息與期限例外開。
    只多一個參數 end（cslib.END；S156 是 2026-10-22）。漲跌停價重設（只影響成交模擬）不做，與 F1、F2 無關。"""
    K, cslib, stlib = _libs()
    cslib.E50_SOURCE = E50_SPLICED; cslib.REDUCE_FIX = True
    K.R.point_cache(cache); stlib.START = pd.Timestamp(START); cslib.END = pd.Timestamp(end)
    if not (cslib.EXRIGHT_FIX and cslib.DEADLINE_FIX and cslib.INS15_MASK):
        raise Refuse('引擎口徑旗標（EXRIGHT_FIX、DEADLINE_FIX、INS15_MASK）沒有全開')
    P = K.s20lib.load(); INNOV, _ = K.s4lib.innov_panel(P); U = stlib.universe(P, 'twse') & ~INNOV
    if P.IDX[-1] != pd.Timestamp(end):
        raise Refuse(f'面板最後一天 {P.IDX[-1].date()} 不是 {pd.Timestamp(end).date()}')
    return P, U


def surge(P, rev_csv):
    K, cslib, stlib = _libs()
    old = stlib.REV_CSV; stlib.REV_CSV = str(rev_csv)
    try:
        return K.S71.rev_rule(P, RULE, FIRST_MONTH)
    finally:
        stlib.REV_CSV = old


def enough_names(n):
    """月份有效條件之一：股池內 SURGE 有值 ≥ MIN_N（50）檔（同引擎／S156）。"""
    return n >= MIN_N


def month_values(P, U, F, m):
    """單一營收月 → dict(valid, k, k2, n, F1, F2)。邏輯逐行照 S156 s1_main.month_table（口徑 A）。k2 不在面板內 → k2＝None。"""
    K, cslib, stlib = _libs()
    Z = F['S']['STD']; av = F['av']
    if m not in Z.index:
        return dict(valid=False, why='營收檔沒有這個月')
    k = av[m]
    if not (MIN_K <= k < P.T):
        return dict(valid=False, why=f'訊號日不在面板內或暖機不足（k={k}）')
    zrow = Z.loc[m].to_numpy()
    if not enough_names(int((U[k] & np.isfinite(zrow)).sum())):
        return dict(valid=False, why=f'股池內 SURGE 有值 < {MIN_N} 檔', k=k)
    k2 = av.get(m + 1)
    if k2 is None:
        k2 = cslib.rev_avail_days(P, [m + 1], True)[m + 1]
    if k2 >= P.T:
        return dict(valid=True, k=k, k2=None)
    s = cslib.ins15_mask_row(P, m, k, zrow)
    fin = U[k] & np.isfinite(s)
    r = P.G[k2] / P.G[k] - 1
    f1, f2 = f1_f2(s[fin], r[fin])
    return dict(valid=True, k=int(k), k2=int(k2), n=int(fin.sum()), F1=f1, F2=f2)


def input_manifest(files):
    """[(名稱, sha256)] → data_sha＝sha256(依名稱排序的「名稱 sha」逐行)。"""
    lines = '\n'.join(f'{n} {s}' for n, s in sorted(files)) + '\n'
    return hashlib.sha256(lines.encode()).hexdigest(), lines


def aux_inputs(upto):
    """除權息、減資、期限例外、金控保險 15 日名單、行事曆（只列到 upto 所在月份的 TWT49U 分檔）。"""
    upto = pd.Timestamp(upto); out = []
    for f in sorted(TWT49U.glob('*/*.csv.gz')):
        if pd.Period(f.name[:7], 'M') <= upto.to_period('M'):
            out.append((str(f.relative_to(RS)), sha_file(f)))
    for f in (REDUCE, DL_EXC / 'deadline_exceptions.csv', DL_EXC / 'ins15_list.csv', CAL, CAL.with_name('tpex_makeup_saturdays_2008_2027.csv')):
        out.append((str(Path(f).relative_to(RS)), sha_file(f)))
    for f in engine_lib_files():                                     # 重用的引擎程式庫（改了就是新版本）
        out.append(('code:' + str(f.relative_to(RS)), sha_file(f)))
    out.append(('agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv', sha_file(E50_SPLICED)))
    return out


def save_manifest(dirpath, data_sha, lines):
    d = Path(dirpath) / 'inputs'; d.mkdir(parents=True, exist_ok=True)
    p = d / f'{data_sha}.txt'
    if not p.exists():
        p.write_text(lines, encoding='utf-8')
    return p


# ---------------------------------------------------------------- 模式
def history_rows(manifest_dir=None):
    """歷史 2006-01～HIST_END_MONTH 各列（S156 的資料版本：延伸面板到 HIST_PANEL_END）。manifest_dir 有值就把資料清單存到該處 inputs/。"""
    verify_base()
    P, U = load_panel(BASE, HIST_PANEL_END)
    F = surge(P, BASE / 'tw_revenue_ext.csv')
    files = [(f'{BASE_LABEL}/{f}', BASE_SHA[f]) for f in HIST_BASE_FILES] + aux_inputs(HIST_PANEL_END)
    dsha, lines = input_manifest(files)
    if manifest_dir is not None:
        save_manifest(manifest_dir, dsha, lines)
    csha = code_sha()
    rows = []
    for m in F['S']['STD'].index:
        if m > pd.Period(HIST_END_MONTH, 'M'):
            break
        v = month_values(P, U, F, m)
        if not v['valid'] or v.get('k2') is None:
            continue                                                       # S156 也不列（無效月或沒有完整持有期）
        new = dict(rev_month=str(m), sig_date=str(P.IDX[v['k']].date()), hold_end=str(P.IDX[v['k2']].date()), status='正常', kind='歷史',
                   n=fmt(v['n']), F1=fmt(v['F1']), F2=fmt(v['F2']), note='', data_sha=dsha, code_sha=csha)
        rows.append(fill_window(rows, new))
    if not (rows and rows[-1]['rev_month'] == HIST_END_MONTH and rows[0]['rev_month'] == FIRST_MONTH):
        raise Refuse(f'歷史列範圍不是 {FIRST_MONTH}～{HIST_END_MONTH}')
    return rows, dsha, csha


def run_history(out):
    t0 = time.time()
    out = Path(out)
    rows, dsha, csha = history_rows(out.parent)
    if out.exists():
        old = read_log(out)
        if [value_part(r) for r in old] != [value_part(r) for r in rows]:
            raise Refuse(f'{out} 已存在且內容不同；不覆寫（請改 --out 到新檔比對）')
        return dict(result='identical', rows=len(rows), out=str(out), runtime_s=round(time.time() - t0, 1), maxrss_mb=_rss())
    write_rows(out, rows)
    return dict(result='written', rows=len(rows), out=str(out), data_sha=dsha, code_sha=csha, runtime_s=round(time.time() - t0, 1), maxrss_mb=_rss())


def _rss():
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)


def today_taipei():
    return pd.Timestamp.now(tz='Asia/Taipei').tz_localize(None).normalize()


# ---------------------------------------------------------------- 營收檔（B-2）
def resolve_revenue(rev_arg=None, month=None):
    """回傳 (路徑, 名稱, 前一版路徑或 None, 前一版名稱)。
    rev_arg 沒給 → 登記的版本＝month（D-185 n-2：月 m 用版本 m，不用最新版；month 沒給才用最新版）。
      版本 month 還沒登記 → NotYet（結束碼 3，不寫列）；檔不存在就依登記重建；sha 或登記檔鎖定不符 → 拒絕。前一版＝登記檔裡的上一版。
    rev_arg 有給 → 用該檔（只記錄 sha），前一版＝版本營收月早於該檔最後一月的最新登記版。"""
    try:
        if rev_arg is None:
            if month is None:
                v = BR.latest_version()
            else:
                v = str(pd.Period(month, 'M'))
                if v not in BR.registered_versions():
                    raise NotYet(f'營收檔版本 {v} 還沒登記（月 m 預設用版本 m；資料組先跑 build_revenue.py --register {v}）；不寫任何列')
            p = BR.ensure_version(v, BASE)
            pv = BR.previous_version(v)
            return p, p.name, (BR.ensure_version(pv, BASE) if pv else None), (BR.version_path(pv, BASE).name if pv else '')
        p = Path(rev_arg)
        if not p.exists():
            raise Refuse(f'營收檔不存在：{p}')
        last = pd.read_csv(p, dtype=str, usecols=['month'])['month'].max()[:7]
        pv = BR.previous_version(last)
        return p, p.name, (BR.ensure_version(pv, BASE) if pv else None), (BR.version_path(pv, BASE).name if pv else '')
    except (BR.RevError, BC.BuildError) as e:
        raise Refuse(f'營收檔：{e}')


def ledger_guard():
    """D-194 p-1：營收登記檔必須在而且與鎖定檔相符，否則一律拒絕（結束碼 2）；--month、--status 一進來就查，
    不讓「登記檔不見」被當成「版本還沒登記」（結束碼 3）或照常列狀態。"""
    try:
        return BR.read_ledger()
    except BR.RevError as e:
        raise Refuse(f'營收檔登記：{e}')


def rev_note(rev_csv, rev_name, reason, official):
    """D-194 p-3：--rev 的紀錄段（寫進該列 note；只記錄、不列入冪等比對）：哪一個檔、是登記的哪一版、sha256、為何。
    寫正式紀錄檔時：檔必須是已登記的版本（sha256 等於登記值，可依登記重建）而且必須附原因，否則拒絕（結束碼 2）。
    不帶 --rev 時不會走到這裡：月 m 預設用版本 m、值不隨執行時點改變（n-2）照舊。"""
    reason = (reason or '').strip()
    if re.search(r'[；\t\r\n]', reason):
        raise Refuse('--rev-reason 不可含全形分號、定位字元或換行')
    if re.search(r'[；\t\r\n]', str(rev_name)):                       # D-208 q-3：檔名會寫進 note，同樣不可破壞 note 的分段
        raise Refuse('--rev 的檔名不可含全形分號、定位字元或換行（檔名會寫進 note）')
    sha = sha_file(rev_csv)
    vs = [r['version'] for r in ledger_guard() if r['sha256'] == sha]
    if official:
        if not vs:
            raise Refuse(f'正式紀錄檔上 --rev 只准指到已登記的營收檔版本（{Path(rev_csv).name} 的 sha256 {sha[:12]}… 不在 revenue_versions.tsv）；試算請用 --log 指到其他路徑')
        if not reason:
            raise Refuse('正式紀錄檔上使用 --rev 必須附 --rev-reason（為何不用預設的版本 m；會寫進該列 note）')
    return f'{REV_NOTE}{rev_name}（{"登記版本 " + vs[0] if vs else "未登記的檔"}，sha256 {sha}），原因：{reason or "未填"}'


def revenue_diff_note(rev, rev_name, prev, prev_name):
    """B-2：新營收檔與前一版比，已記錄月份的差異筆數（只記錄，不拒絕）。"""
    if prev is None:
        return ''
    d = BR.revenue_diff(rev, prev)
    s = f'營收檔 {rev_name} 對前一版 {prev_name}：已記錄月份（≤{d["prev_last_month"]}）差異 {d["n_diff"]} 筆'
    if d['n_diff']:
        s += f'（月份 {",".join(d["months"][:12])}{"…" if len(d["months"]) > 12 else ""}）'
    return s


def pending_window_recompute(rows):
    """m-1：status 正常、M 為資料不足，而且視窗內已沒有資料不足月（已補算）的月份。"""
    cur = latest_by_month(rows); out = []
    for i, r in enumerate(cur):
        if r['status'] == '正常' and r['M1'] == INSUFF:
            new = fill_window(cur[:i], _strip_window(r))
            if new['M1'] not in ('', INSUFF):
                out.append(r['rev_month'])
    return out


def _strip_window(r):
    new = dict(r)
    new['note'] = '；'.join(x for x in r['note'].split('；') if x and not x.startswith('視窗內資料不足的月份') and not x.startswith('視窗補算'))
    for k in ('M1', 'M2', 'M3', 'M1_flag', 'M2_flag', 'M3_flag', 'report_line'):
        new[k] = ''
    return new


def recompute_windows(log):
    """m-1：依規格重算「status 正常、M 為資料不足」而視窗內資料不足月已補算的列。每月追加一列（當月值、kind、data_sha 沿用舊列），舊列不動。"""
    done = []
    for m in pending_window_recompute(read_log(log)):
        cur = latest_by_month(read_log(log))
        i = [r['rev_month'] for r in cur].index(m)
        new = fill_window(cur[:i], _strip_window(cur[i]))
        new['note'] = '；'.join(([new['note']] if new['note'] else []) + ['視窗補算：原列 M 為資料不足，視窗內的資料不足月已補算'])
        new['code_sha'] = code_sha()
        done.append(dict(rev_month=m, result=append_row(log, new), M1=new['M1'], M2=new['M2'], M3=new['M3'], report_line=new['report_line']))
    return done


def status_table(log, asof, rev_arg=None, closed=(), n_ahead=6):
    rows_all = read_log(log); rows = latest_by_month(rows_all)
    ledger_guard()                                                           # p-1：登記檔不見或鎖定不符 → 拒絕（結束碼 2）
    if not rows:
        raise Refuse('紀錄檔不存在或是空的：先用 --history 產生歷史')
    last = pd.Period(rows[-1]['rev_month'], 'M'); cal = calendar_days(closed=closed); exc = deadline_exceptions()
    dl = max(p[2] for p in daily_parts())
    out = []; files = []
    for i in range(1, n_ahead + 1):
        m = last + i; sd = sig_date_cal(m, cal, exc); he = sig_date_cal(m + 1, cal, exc)
        try:
            rev_csv, rev_name, _, _ = resolve_revenue(rev_arg, m)          # n-2：每月用自己的版本
            ok_rev, rv = revenue_complete(pd.read_csv(rev_csv, dtype=str, usecols=['month', 'market']), m)
        except NotYet as e:
            rev_name, ok_rev, rv = '', None, str(e)
        files.append(rev_name)
        if he is None or sd is None:
            st = '行事曆不夠長'
        elif he > asof:
            st = '持有期未結束'
        elif dl < he:
            st = f'日 K 封存未到（只到 {dl.date()}；不寫列，結束碼 3）'
        elif ok_rev is None:
            st = f'營收檔版本 {m} 未登記（結束碼 3，不寫列）'
        elif not ok_rev:
            st = f'{INSUFF}（{rv}）'
        else:
            st = '可計算'
        out.append(dict(rev_month=str(m), sig_date=str(sd.date()) if sd is not None else '', hold_end=str(he.date()) if he is not None else '',
                        hold_ended=bool(he is not None and he <= asof), revenue=f'{rv}（{rev_name}）' if rev_name else rv, daily_last=str(dl.date()), status=st))
    return dict(months=out, pending_window_recompute=pending_window_recompute(rows_all),
                insufficient_months=[r['rev_month'] for r in rows if r['status'] == INSUFF], revenue_files=files)


def recheck_history_month(m, log):
    """m-4：營收月 ≤ HIST_END_MONTH 的重跑：用歷史資料版本重算該月，與紀錄檔逐位比對（數值欄）。相同 → 'identical'；不同 → 拒絕。不建前推面板、不寫檔。"""
    cur = {r['rev_month']: r for r in latest_by_month(read_log(log))}
    if str(m) not in cur:
        raise Refuse(f'{m} ≤ {HIST_END_MONTH}（歷史段），紀錄檔卻沒有這一列；歷史只能用 --history 產生')
    rows, _, _ = history_rows(None)
    mine = {r['rev_month']: r for r in rows}
    if str(m) not in mine:
        raise Refuse(f'{m} 不在歷史段的有效月份內')
    old, new = cur[str(m)], mine[str(m)]
    if value_part(old) != value_part(new):
        diff = value_diff(old, new)
        raise Refuse(f'{m} 已有紀錄且重算數值不同（欄位 {diff}）；本工具不改既有列')
    return 'identical', old


def run_month(m, log, asof, rev_arg, work, closed=(), official=None, golive='file', rev_reason=None):
    """official：是否寫正式紀錄檔（None＝依路徑判斷）。golive：'file'＝讀 GOLIVE_DATE；或直接給 None／日期（測試用）。
    kind：正式紀錄檔＝依登記日判定歷史／前推（未設定 → 拒絕，結束碼 2）；其他路徑一律「試算」。
    rev_reason：--rev 的原因（p-3；正式紀錄檔上帶 --rev 時必填）。"""
    m = pd.Period(m, 'M'); asof = pd.Timestamp(asof)
    official = is_official(log) if official is None else official
    cur = latest_by_month(read_log(log))
    if not cur:
        raise Refuse('紀錄檔不存在或是空的：先用 --history 產生歷史')
    ledger_guard()                                                           # p-1：登記檔不見或鎖定不符 → 一律拒絕（結束碼 2），不論月份
    if rev_reason and rev_arg is None:
        raise Refuse('--rev-reason 只能和 --rev 一起用')
    if m <= pd.Period(HIST_END_MONTH, 'M'):
        return recheck_history_month(m, log)
    if str(m) not in {r['rev_month'] for r in cur} and m != pd.Period(cur[-1]['rev_month'], 'M') + 1:
        raise Refuse(f'只能追加紀錄檔最後一月（{cur[-1]["rev_month"]}）的下一個月；收到 {m}')
    cal = calendar_days(closed=closed); exc = deadline_exceptions()
    sd = sig_date_cal(m, cal, exc); he = sig_date_cal(m + 1, cal, exc)
    if sd is None or he is None:
        raise Refuse('行事曆不夠長，無法決定訊號日')
    if he > asof:
        raise NotYet(f'{m} 的持有期到下一個訊號日 {he.date()} 收盤才結束（asof {asof.date()}）；不寫任何列')
    dl = max(p[2] for p in daily_parts())
    if dl < he:                                                              # m-2：日 K 還沒抓到 → 還不能算，不寫列
        raise NotYet(f'日 K 封存只到 {dl.date()}，持有期到 {he.date()}；等資料組封存到 {he.date()} 再跑（不寫任何列）')
    if rev_arg is None:                                                      # n-2：版本 m 未登記 → 還不能算，不寫列（不建面板）
        try:
            if str(m) not in BR.registered_versions():
                raise NotYet(f'營收檔版本 {m} 還沒登記（月 m 預設用版本 m）；資料組先跑 build_revenue.py --register {m}（不寫任何列）')
        except BR.RevError as e:
            raise Refuse(f'營收檔：{e}')
    if official:
        gl = read_golive() if golive == 'file' else golive
        if gl is None:
            raise Refuse('上線登記日未設定（GOLIVE_DATE＝UNSET）：拒絕寫正式紀錄檔；試算請用 --log 指到其他路徑')
        kind = kind_for(sd, gl)
    else:
        kind = '試算'
    verify_base()
    csha = code_sha()
    base = dict(rev_month=str(m), sig_date=str(sd.date()), hold_end=str(he.date()), kind=kind, n='', F1='', F2='', note='', code_sha=csha)
    # ---- 資料到齊檢查（不到齊 → 資料不足列，不猜）
    rev_csv, rev_name, prev_csv, prev_name = resolve_revenue(rev_arg, m)
    rev = pd.read_csv(rev_csv, dtype=str, usecols=['month', 'market'])
    ok_rev, rv = revenue_complete(rev, m)
    why = []
    if not ok_rev:
        why.append(rv)
    b_end = pd.Timestamp(np.load(BASE / 'panel_cs.npz', allow_pickle=False)['IDX'][-1])
    gaps = daily_coverage_gaps(daily_dates(b_end, he), cal, b_end, he)
    if gaps:
        why.append(f'行事曆開市但日 K 封存沒有的日子：{",".join(gaps)}（若為臨時停市，經人工確認後以 --confirm-closed 註明再跑）')
    rev_files = [(f'revenue:{rev_name}', sha_file(rev_csv))] + [(f'confirm_closed:{d}', 'manual') for d in closed]
    notes = ([f'人工確認臨時停市：{",".join(closed)}'] if closed else [])
    if rev_arg is not None:                                                  # p-3：--rev 一律留紀錄；正式紀錄檔另須已登記版本＋原因
        notes.append(rev_note(rev_csv, rev_name, rev_reason, official))
    dn = revenue_diff_note(rev_csv, rev_name, prev_csv, prev_name)
    if dn:
        notes.append(dn)
    base['note'] = '；'.join(notes)
    if why:
        dsha, lines = input_manifest(rev_files + [('daily_last', str(dl.date()))])
        save_manifest(Path(log).parent, dsha, lines)
        new = dict(base, status=INSUFF, note='；'.join(notes + why), data_sha=dsha)
        new = fill_window([r for r in cur if r['rev_month'] < str(m)], new)
        return append_and_log(log, new), new
    wk, used, binfo = build_forward_cache(work, he, cal)
    P, U = load_panel(wk, he)
    F = surge(P, rev_csv)
    v = month_values(P, U, F, m)
    files = [(f'{BASE_LABEL}/{f}', s) for f, s in BASE_SHA.items() if f != 'tw_revenue_ext.csv'] + used + aux_inputs(he) + rev_files
    dsha, lines = input_manifest(files); save_manifest(Path(log).parent, dsha, lines)
    if not v['valid']:
        new = dict(base, status='非有效月', note='；'.join(notes + [v['why']]), data_sha=dsha)
    elif v.get('k2') is None or str(P.IDX[v['k']].date()) != str(sd.date()) or str(P.IDX[v['k2']].date()) != str(he.date()):
        new = dict(base, status=INSUFF, note='；'.join(notes + [f'日 K 的訊號日／持有期終點與行事曆不符（{P.IDX[v["k"]].date()}／{P.IDX[v["k2"]].date() if v.get("k2") is not None else "無"}）']), data_sha=dsha)
    else:
        new = dict(base, status='正常', n=fmt(v['n']), F1=fmt(v['F1']), F2=fmt(v['F2']), data_sha=dsha)
        # 資料漂移核對（只註記，不改既有列）：用同一份前推面板重算上一月，與紀錄檔比
        prev = [r for r in cur if r['rev_month'] == str(m - 1)]
        if prev and prev[0]['status'] == '正常':
            pv = month_values(P, U, F, m - 1)
            if pv.get('k2') is not None:
                d1 = abs(pv['F1'] - float(prev[0]['F1'])); d2 = abs(pv['F2'] - float(prev[0]['F2']))
                new['note'] = '；'.join(notes + [f'前推面板重算 {m - 1}：F1 差 {d1:.2e}、F2 差 {d2:.2e}'])
    new = fill_window([r for r in cur if r['rev_month'] < str(m)], new)
    return append_and_log(log, new), new


def check_history(log):
    """紀錄檔對 S156（monitor_history.csv、monthly_B2.csv）的一致性，門檻照 agents/rep_s158/SPEC.txt 第二節。"""
    L = pd.DataFrame(latest_by_month(read_log(log)))
    L = L[L['rev_month'] <= HIST_END_MONTH]
    mh = pd.read_csv(S156 / 'monitor_history.csv', dtype={'end_month': str}, float_precision='round_trip')
    mb = pd.read_csv(S156 / 'monthly_B2.csv', dtype={'month': str}, float_precision='round_trip')
    a = L.set_index('rev_month'); out = {}
    months_same = list(a.index) == list(mb['month'])
    f1 = a.loc[mb['month'], 'F1'].astype(float).to_numpy() - mb['F1_A'].to_numpy()
    f2 = a.loc[mb['month'], 'F2'].astype(float).to_numpy() - mb['F2_A'].to_numpy()
    nn = (a.loc[mb['month'], 'n'].astype(int).to_numpy() == mb['n_A'].to_numpy())
    w = a[a['M1'] != '']
    win_same = list(w.index) == list(mh['end_month'])
    d = {k: np.abs(w.loc[mh['end_month'], k].astype(float).to_numpy() - mh[k].to_numpy()) for k in ('M1', 'M2', 'M3')}
    sig_same = bool((a.loc[mb['month'], 'sig_date'].to_numpy() == mb['sig_date'].to_numpy()).all())
    flags = {}
    for k in ('M1', 'M2', 'M3'):
        mine = set(w.index[w[f'{k}_flag'].isin(['黃線', '紅線'])])
        orig = set(mh['end_month'][mh[k] <= YELLOW[k]])
        flags[k] = dict(mine=len(mine), orig=len(orig), symdiff=len(mine ^ orig), red_mine=int((w[f'{k}_flag'] == '紅線').sum()))
    out = {
        '1_months': dict(n_months=int(len(a)), n_windows=int(len(w)), same_months=bool(months_same), same_windows=bool(win_same), same_sig_dates=sig_same, pass_=bool(months_same and win_same and len(w) == 213)),
        '2_F1': dict(max_abs=float(np.abs(f1).max()), share_le_0001=float((np.abs(f1) <= 0.001).mean()), pass_=bool((np.abs(f1) <= 0.001).mean() >= 0.95 and np.abs(f1).max() <= 0.005)),
        '3_F2': dict(max_abs=float(np.abs(f2).max()), share_le_0005=float((np.abs(f2) <= 0.005).mean()), pass_=bool((np.abs(f2) <= 0.005).mean() >= 0.95 and np.abs(f2).max() <= 0.02)),
        '4_n': dict(share_same=float(nn.mean()), pass_=bool(nn.mean() >= 0.95)),
        '5_M1': dict(max_abs=float(d['M1'].max()), pass_=bool(d['M1'].max() <= 0.05)),
        '6_M2': dict(max_abs=float(d['M2'].max()), pass_=bool(d['M2'].max() <= 0.001)),
        '7_M3': dict(max_abs=float(d['M3'].max()), n_diff=int((d['M3'] > 0).sum()), pass_=bool((d['M3'] > 0).sum() == 0)),
        '9_flags': dict(flags, last_M2_below_yellow_mine=bool(float(w['M2'].iloc[-1]) <= YELLOW['M2']), last_M2_below_yellow_orig=bool(mh['M2'].iloc[-1] <= YELLOW['M2']),
                        pass_=bool(all(v['symdiff'] <= 2 for v in flags.values()) and (float(w['M2'].iloc[-1]) <= YELLOW['M2']) == bool(mh['M2'].iloc[-1] <= YELLOW['M2']))),
        'last': dict(month=w.index[-1], M1=w['M1'].iloc[-1], M2=w['M2'].iloc[-1], M3=w['M3'].iloc[-1], flags=[w[f'{k}_flag'].iloc[-1] for k in ('M1', 'M2', 'M3')]),
        'exact_bitwise': dict(F1=bool(np.all(f1 == 0)), F2=bool(np.all(f2 == 0)), M1=bool(np.all(d['M1'] == 0)), M2=bool(np.all(d['M2'] == 0)), M3=bool(np.all(d['M3'] == 0))),
    }
    out['all_pass'] = all(v['pass_'] for k, v in out.items() if isinstance(v, dict) and 'pass_' in v)
    return out


def write_check(res, out):
    """m-7：一致性結果寫到 out。out 已存在且內容不同 → 拒絕（不覆寫凍結檔）；相同 → identical。"""
    out = Path(out); txt = json.dumps(res, ensure_ascii=False, indent=1)
    if out.exists():
        if out.read_text(encoding='utf-8') != txt:
            raise Refuse(f'{out} 已存在且內容不同；不覆寫（請改 --check-out）')
        return 'identical'
    out.parent.mkdir(parents=True, exist_ok=True); out.write_text(txt, encoding='utf-8')
    return 'written'


def main(argv=None):
    global BASE
    ap = argparse.ArgumentParser(description='S158 SURGE 失效監測指標（只記錄，不觸發任何動作）')
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--history', action='store_true'); g.add_argument('--month'); g.add_argument('--status', action='store_true'); g.add_argument('--check-history', action='store_true')
    g.add_argument('--recompute-windows', action='store_true')
    ap.add_argument('--out', default=str(LOG)); ap.add_argument('--log', default=str(LOG))
    ap.add_argument('--check-out', default=None, help='--check-history 的輸出檔；預設 <--work 的上層>/history_check.json（不寫進本資料夾）')
    ap.add_argument('--asof', default=None); ap.add_argument('--rev', default=None, help='營收檔；預設＝revenue_versions.tsv 登記的版本 m（m＝--month；D-185 n-2）。note 會留紀錄；正式紀錄檔上須指到已登記版本並附 --rev-reason')
    ap.add_argument('--rev-reason', default=None, help='--rev 的原因（寫進該列 note；正式紀錄檔上帶 --rev 時必填；D-194 p-3）')
    ap.add_argument('--cache-dir', default=None, help='延伸面板快取目錄；預設＝環境變數 S158_CACHE_DIR，否則 <系統暫存區>/s158_cache/ext_v1')
    ap.add_argument('--work', default=None, help='前推面板暫存；預設＝環境變數 S158_WORK_DIR，否則 <系統暫存區>/s158_work')
    ap.add_argument('--confirm-closed', default='', help='人工確認的臨時停市日，逗號分隔（例 2026-10-23）；會寫進該列 note 與資料清單')
    a = ap.parse_args(argv)
    if a.cache_dir:
        BASE = Path(a.cache_dir)
    work_root = Path(a.work) if a.work else WORK_ROOT
    asof = pd.Timestamp(a.asof) if a.asof else today_taipei()
    closed = tuple(x.strip() for x in a.confirm_closed.split(',') if x.strip())
    try:
        if a.history:
            res = run_history(a.out)
        elif a.check_history:
            res = check_history(a.log)
            out = Path(a.check_out) if a.check_out else work_root / 'history_check.json'
            res = dict(result=write_check(res, out), out=str(out), all_pass=res['all_pass'], exact_bitwise=res['exact_bitwise'])
        elif a.status:
            res = dict(asof=str(asof.date()), **status_table(a.log, asof, a.rev, closed))
        elif a.recompute_windows:
            res = dict(recomputed=recompute_windows(a.log))
        else:
            r, row = run_month(a.month, a.log, asof, a.rev, work_root / 'fwd_cache', closed, rev_reason=a.rev_reason)
            res = dict(result=r, row=row, pending_window_recompute=pending_window_recompute(read_log(a.log)), maxrss_mb=_rss())
    except (Refuse, NotYet) as e:
        print(json.dumps(dict(result='refused' if isinstance(e, Refuse) else 'not_yet', reason=str(e)), ensure_ascii=False))
        return e.code
    print(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    return 0


if __name__ == '__main__':
    sys.exit(main())
