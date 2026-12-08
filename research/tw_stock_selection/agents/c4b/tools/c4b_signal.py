#!/usr/bin/env python3
"""C4-B GAPUP 每月訊號工具（T1 的訊號部分；只算訊號，不算任何報酬）。

依據：agents/c4b/PREREG_v1.2.txt（定版 sha256 34ecae74f0bb215a25047f11086ba4744783fe21b1fbb0dc94d312fe47b7e18f，D-059）
      第四節 R-01～R-14、4.3 訊號帳；DECISIONS D-054～D-060、D-070、D-071（MON-C4B-B 修法 B1、I1～I5、m1～m8）。
執行（F 段，每月）：
      python3 -I -B agents/c4b/tools/c4b_signal.py --through 2027-01 --calendar <日曆版本檔> --t3 fixed --as-of <台北日期>
             [--attest YYYY-MM=kind@D:<證據 sha256> ...] [--unfetched <unfetched_events.jsonl>] [--halt-days <檔>] [--disclosed YYYY-MM=D-xxx]
執行（H 段，只輸出訊號、不寫帳、不算報酬；m7）：
      python3 -I -B agents/c4b/tools/c4b_signal.py --segment H --calendar <H 段日曆檔>
      （在 research/tw_stock_selection 下執行；預設讀 raw/ext_macro_vintage/cbc_m1b_m2_vintage.csv、寫 agents/c4b/forward/SIGNAL_LEDGER.csv）

核准（B1；D-070 Q10、D-071）：main() 在讀任何輸入前呼叫 verify_approval()。核准檔路徑寫死為 agents/c4b/CODE_C4B.sha256，
  恰好兩行 sha256sum 格式（c4b_signal.py、c4b_t1.py），兩個 sha 都須等於正在執行的程式檔；核准檔本身的 sha256 須等於
  approval_pin.txt（純文字資料，只讀、不執行；D-072 N2）所記之值；governance/DECISIONS.md 提及 CODE_C4B.sha256 的表格列中，
  最後一列須含「CODE_C4B.sha256 <pin>」與「approval_pin <pin 檔 sha>」且不含「撤銷」「停用」（D-072 J1；撤銷＝追加不含 pin 的列）。
  pin 未填 → 一律拒跑。唯一例外是測試（approval_mode＝test；D-072 N1）：系統暫存根不得是 /、repo 本身或其上層；核准檔與所有輸入輸出檔
  須在暫存目錄內、不得在 repo 內，也不得是正式帳、表、核准檔；呼叫端給核准檔 sha。測試模式寫出的帳列與 sim.attrs 一律標 approval_mode＝test。

本檔：
  * 只讀央行 vintage 表（總經數字）、市場日曆（日期）、停牌日（日期）、資料組未取得事件、MON 認定；不讀任何價格、nav 或報酬，不 import pandas／benchlib。
  * 一律十進位（decimal.Decimal）計算 gap 與 margin，不經浮點（R-02、R-03）。
  * 訊號帳只追加，並以 <帳>.sha256chain 鏈核對前版（m3）；以 exec_month 為鍵（I3）。
結束碼：0＝全部終局；2＝有「未完成（輸入不符）」或有月份與帳上終局列不符（該月未寫）；3＝有「待定」；1＝拒跑。
"""
import csv, hashlib, io, gzip, json, os, re, sys, datetime, tempfile
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation

PREREG_SHA256 = '34ecae74f0bb215a25047f11086ba4744783fe21b1fbb0dc94d312fe47b7e18f'
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))   # research/tw_stock_selection
DEFAULT_VINTAGE = os.path.join(ROOT, 'raw/ext_macro_vintage/cbc_m1b_m2_vintage.csv')
DEFAULT_LEDGER = os.path.join(ROOT, 'agents/c4b/forward/SIGNAL_LEDGER.csv')
DEFAULT_EF15 = os.path.join(ROOT, 'raw/ext_macro/cbc/6024_貨幣總計數/EF15M01.csv.gz')
APPROVAL_REL = 'agents/c4b/CODE_C4B.sha256'                     # B1：寫死
APPROVAL_PATH = os.path.join(ROOT, APPROVAL_REL)
DECISIONS_PATH = os.path.join(ROOT, 'governance/DECISIONS.md')
PIN_NAME = 'approval_pin.txt'                                       # D-072 N2：純文字資料，不執行
PIN_RX = re.compile(rb"APPROVAL_FILE_SHA256 = '([0-9a-f]{64})'\n")
PIN_EMPTY = b"APPROVAL_FILE_SHA256 = ''\n"
DEC_ROW_RX = re.compile(r'^\| \d{4}-\d{2}-\d{2} \| (D-\d{3,}) \|')
MODE_PROD, MODE_TEST = 'production', 'test'
CODE_FILES = ('agents/c4b/tools/c4b_signal.py', 'agents/c4b/tools/c4b_t1.py')
F_FIRST_EXEC_MONTH = '2027-01'          # 第六節：F 段首個執行日＝2027-01 第 2 個市場交易日（L＝2026-11、L−3＝2026-08）
H_FIRST_EXEC_MONTH, H_LAST_EXEC_MONTH = '2004-07', '2007-11'   # 第六節 H 段
EF15M01_SHA256 = '543ed18be4eb8089fba3b699f2bbd317986bc502fe1b2c87b2af388600818350'   # R-14 寫死
EF15_COL_M1B, EF15_COL_M2 = 28, 30      # R-14「第 28 欄」「第 30 欄」：0 起算索引（D-071 I1，MON-C4B-B 依括號欄名認定）
EF15_HDR_M1B, EF15_HDR_M2 = '貨幣總計數-Ｍ１Ｂ-年增率', '貨幣總計數-Ｍ２-年增率'   # 去空白後比對

VINTAGE_HEADER = ['data_month', 'release_date', 'm1b_yoy', 'm2_yoy', '口徑', 'source_url', 'source_file_sha256', 'note']
STATE_0050, STATE_CASH = '0050', '現金'
WEIGHT = {STATE_0050: 1.0, STATE_CASH: 0.0}
ST_DONE = '已定'                         # 依 R-03／R-04 定出目標
ST_R06 = 'R-06'                          # L 或 L−3 官方 x 前未公布：維持前一狀態、不交易
ST_INCOMPLETE = '未完成（輸入不符）'     # 12.3
ST_PENDING = '待定'                      # 執行日前無法認定（不寫帳）
FINAL = (ST_DONE, ST_R06)

LEDGER_HEADER = ['recorded_utc', 'as_of', 'segment', 'exec_month', 'x', 'L', 'L_minus_3',
                 'L_m1b_yoy', 'L_m2_yoy', 'L_release_date', 'L_source_url', 'L_source_sha256',
                 'L3_m1b_yoy', 'L3_m2_yoy', 'L3_release_date', 'L3_source_url', 'L3_source_sha256',
                 'gap_L', 'gap_L3', 'margin', 'prev_state', 'target_state', 'target_weight', 'trade',
                 'status', 'r06_event', 'r12_event', 'r12_exec_date', 'attest', 'attest_evidence_sha256',
                 'events', 'reason', 'supersedes_row', 'disclosure_ref',
                 'vintage_sha256', 'calendar_sha256', 'halt_days_sha256', 'unfetched_sha256',
                 'tool_sha256', 'approval_sha256', 'approval_mode', 'prereg_sha256']

NUM_RX = re.compile(r'^-?\d{1,3}(\.\d{1,2})?$')    # 新聞稿印 2 位小數；表上末位 0 可能被省略（D-070 OQ-02）
YM_RX = re.compile(r'^(\d{4})-(\d{2})$')
DATE_RX = re.compile(r'^\d{4}-\d{2}-\d{2}$')
SHA_RX = re.compile(r'^[0-9a-f]{64}$')


class FormatError(ValueError):
    pass


class Refuse(RuntimeError):
    """拒跑：輸入、帳、核准或程式與規則不符。"""


# ---------------------------------------------------------------- 小工具
def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def _under(child, parent):
    return os.path.commonpath([child, parent]) == parent


def tmp_root_ok():
    """D-072 N1：暫存根（realpath）不得是 /、repo 根（ROOT）本身、ROOT 的上層，或位於 ROOT 內。"""
    t = os.path.realpath(tempfile.gettempdir())
    r = os.path.realpath(ROOT)
    return t != os.path.dirname(t) and not _under(r, t) and not _under(t, r)


def in_tmp(path):
    """path 是否位於系統暫存目錄內、且不在 repo 內（realpath 比對）；暫存根不合格時一律 False（D-072 N1）。"""
    if not path or not tmp_root_ok():
        return False
    t = os.path.realpath(tempfile.gettempdir())
    p = os.path.realpath(path)
    return _under(p, t) and p != t and not _under(p, os.path.realpath(ROOT))


def ym_add(ym, k):
    m = YM_RX.match(ym)
    if not m:
        raise FormatError('月份格式不符：%r' % ym)
    n = int(m.group(1)) * 12 + int(m.group(2)) - 1 + k
    return '%04d-%02d' % (n // 12, n % 12 + 1)


def ym_range(a, b):
    out, m = [], a
    while m <= b:
        out.append(m); m = ym_add(m, 1)
    return out


def parse_date(s, where=''):
    if not isinstance(s, str) or not DATE_RX.match(s):
        raise FormatError('%s 日期格式不符：%r' % (where, s))
    try:
        datetime.date.fromisoformat(s)
    except ValueError:
        raise FormatError('%s 日期無效：%r' % (where, s))
    return s


def parse_yoy(s, where=''):
    """新聞稿年增率字串 → Decimal（不經浮點）。格式不符 → FormatError。"""
    if not isinstance(s, str) or not NUM_RX.match(s.strip()) or s != s.strip():
        raise FormatError('%s 年增率格式不符：%r' % (where, s))
    try:
        return Decimal(s)
    except InvalidOperation:
        raise FormatError('%s 年增率無法解析：%r' % (where, s))


def taipei_today():
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo('Asia/Taipei')).date().isoformat()
    except Exception:
        return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=8)).date().isoformat()


# ---------------------------------------------------------------- 核准（B1）
def _load_pin(code_dir):
    """D-072 N2：approval_pin.txt 以 bytes 讀入，整檔須完全等於 APPROVAL_FILE_SHA256 = '<64 hex>'\\n；不 import、不執行。
    回 (pin, pin 檔 sha256)。未填（APPROVAL_FILE_SHA256 = ''）或格式不符 → Refuse。"""
    p = os.path.join(code_dir, PIN_NAME)
    if not os.path.isfile(p):
        raise Refuse('找不到 %s（核准檔 sha），拒跑' % PIN_NAME)
    with open(p, 'rb') as f:
        raw = f.read()
    if raw == PIN_EMPTY:
        raise Refuse('%s 未填（MON-C4B-B 尚未通過或總監尚未記入 DECISIONS），一律拒跑' % PIN_NAME)
    m = PIN_RX.fullmatch(raw)
    if not m:
        raise Refuse('%s 格式不符（整檔須為 APPROVAL_FILE_SHA256 = \'<64 位小寫 hex>\' 加換行），拒跑' % PIN_NAME)
    return m.group(1).decode('ascii'), hashlib.sha256(raw).hexdigest()


def decision_rows(path=None):
    """DECISIONS.md 的表格列（^| YYYY-MM-DD | D-xxx |）→ [(編號, 整列文字)]。"""
    path = path or DECISIONS_PATH
    if not os.path.isfile(path):
        raise Refuse('找不到 DECISIONS（%s）' % path)
    out = []
    with open(path, encoding='utf-8') as f:
        for ln in f:
            m = DEC_ROW_RX.match(ln)
            if m:
                out.append((m.group(1), ln.rstrip('\n')))
    return out


def check_decisions_approval(pin, pin_file_sha, path=None):
    """D-072 J1：提到 CODE_C4B.sha256 的表格列中以最後一列為準；須含「CODE_C4B.sha256 <pin>」「approval_pin <pin 檔 sha>」且不含撤銷／停用。"""
    rows = [(i, ln) for i, ln in decision_rows(path) if 'CODE_C4B.sha256' in ln]
    if not rows:
        raise Refuse('DECISIONS 沒有任何 CODE_C4B.sha256 核定列，拒跑')
    did, ln = rows[-1]
    if ('CODE_C4B.sha256 %s' % pin) not in ln or ('approval_pin %s' % pin_file_sha) not in ln:
        raise Refuse('DECISIONS 最後一個 CODE_C4B.sha256 列（%s）不是本核准檔與 pin 的核定（或已被後列取代／撤銷），拒跑' % did)
    if '撤銷' in ln or '停用' in ln:
        raise Refuse('DECISIONS 最後一個 CODE_C4B.sha256 列（%s）含撤銷／停用，拒跑' % did)
    return did


def check_disclosure(ref, exec_month, path=None):
    """D-072 J2：--disclosed 的編號須為 DECISIONS 表格列，且該列同時含 C4-B、SIGNAL_LEDGER 與該執行月。回 (ok, 原因)。"""
    for did, ln in decision_rows(path):
        if did == ref:
            if 'C4-B' in ln and 'SIGNAL_LEDGER' in ln and exec_month in ln:
                return True, ''
            return False, '%s 列未同時含 C4-B、SIGNAL_LEDGER、%s' % (ref, exec_month)
    return False, 'DECISIONS 沒有 %s 表格列' % ref


def parse_approval_file(raw):
    """CODE_C4B.sha256 嚴格格式：恰好兩行、LF 結尾、無 CR／BOM／空行，依序為 c4b_signal.py、c4b_t1.py。回 {相對路徑: sha}。"""
    try:
        txt = raw.decode('ascii')
    except UnicodeDecodeError:
        raise Refuse('核准檔不是純 ASCII')
    if not txt.endswith('\n') or '\r' in txt:
        raise Refuse('核准檔須以 LF 結尾、不得含 CR')
    lines = txt[:-1].split('\n')
    if len(lines) != len(CODE_FILES):
        raise Refuse('核准檔須恰好 %d 行（現 %d 行）' % (len(CODE_FILES), len(lines)))
    out = {}
    for ln, rel in zip(lines, CODE_FILES):
        m = re.match(r'^([0-9a-f]{64})  (\S+)$', ln)
        if not m or m.group(2) != rel:
            raise Refuse('核准檔行格式不符（須為「<sha256>␣␣%s」）：%r' % (rel, ln))
        out[rel] = m.group(1)
    return out


def verify_approval(approval_path=None, approval_sha=None, code_dir=None, data_paths=()):
    """B1 共用核准。回核准檔 sha256。不符一律 Refuse。
    approval_path／approval_sha 只供測試：核准檔與 data_paths 全部須在系統暫存目錄內，且須同時給 approval_sha。"""
    code_dir = code_dir or HERE
    if approval_path is None and approval_sha is None:
        path = APPROVAL_PATH
        pin, pin_sha = _load_pin(code_dir)
        check_decisions_approval(pin, pin_sha)
        expect = pin
    else:
        if not (approval_path and approval_sha):
            raise Refuse('測試核准須同時給 approval_path 與 approval_sha')
        if not tmp_root_ok():
            raise Refuse('暫存根 %s 為 /、repo 本身、repo 上層或在 repo 內，不得使用測試核准（D-072 N1）'
                         % os.path.realpath(tempfile.gettempdir()))
        forbidden = {os.path.realpath(x) for x in (DEFAULT_LEDGER, DEFAULT_VINTAGE, DEFAULT_EF15, APPROVAL_PATH, DECISIONS_PATH)}
        for p in [approval_path] + list(data_paths):
            if p is None:
                continue
            if os.path.realpath(p) in forbidden:
                raise Refuse('測試模式不得使用正式帳、表、核准檔或 DECISIONS：%s' % p)
            if not in_tmp(p):
                raise Refuse('測試核准的核准檔與輸入／輸出檔須在系統暫存目錄內、且不在 repo 內：%s' % p)
        path, expect = approval_path, approval_sha
    if not os.path.exists(path):
        raise Refuse('核准檔 %s 不存在（MON-C4B-B 尚未通過），拒跑' % path)
    with open(path, 'rb') as f:
        raw = f.read()
    got = hashlib.sha256(raw).hexdigest()
    if got != expect:
        raise Refuse('核准檔 sha256 %s ≠ 核定值 %s，拒跑' % (got, expect))
    listed = parse_approval_file(raw)
    for rel in CODE_FILES:
        p = os.path.join(code_dir, os.path.basename(rel))
        if not os.path.exists(p):
            raise Refuse('找不到程式檔 %s，拒跑' % p)
        if sha256_file(p) != listed[rel]:
            raise Refuse('%s 現檔 sha256 與核准檔不符（程式已改動），拒跑' % rel)
    return got


# ---------------------------------------------------------------- 日曆（R-08）
def load_calendar(path):
    """市場交易日曆：每行一個 ISO 日期（# 起為註解）。只讀日期。"""
    ds = []
    with open(path, encoding='utf-8') as f:
        for ln in f:
            s = ln.split('#', 1)[0].strip()
            if s:
                ds.append(parse_date(s, '日曆'))
    if ds != sorted(set(ds)):
        raise FormatError('日曆未排序或有重複')
    return ds


def exec_date(calendar, ym):
    """R-08：ym 月第 2 個市場交易日。日曆該月不足 2 日 → FormatError。"""
    ds = [d for d in calendar if d[:7] == ym]
    if len(ds) < 2:
        raise FormatError('日曆 %s 月不足 2 個市場交易日（日曆未涵蓋？）' % ym)
    return ds[1]


def r12_exec(calendar, x, halt_days):
    """R-12：x 為 0050 停牌日 → 順延至復牌後第一個市場交易日（訊號不重算）。回 (是否事件, 實際成交日或 '')。"""
    if x not in halt_days:
        return False, ''
    for d in calendar:
        if d > x and d not in halt_days:
            return True, d
    return True, ''


# ---------------------------------------------------------------- vintage 表（R-01、R-05、R-07）
def load_vintage(path):
    """回 (rows, table_sha)。rows[data_month]＝dict(原欄位＋'_errors'、'_events'、'_m1b'、'_m2')。
    整表結構錯（表頭不符、資料月重複）→ FormatError（整表不可用）；單列錯 → 該列 _errors（只影響用到該列的月份）。"""
    with open(path, 'rb') as fh:
        raw = fh.read()
    sha = hashlib.sha256(raw).hexdigest()
    try:
        txt = raw.decode('utf-8')
    except UnicodeDecodeError:
        raise FormatError('vintage 表不是 UTF-8')
    rd = csv.reader(io.StringIO(txt, newline=''))
    hdr = next(rd, None)
    if hdr != VINTAGE_HEADER:
        raise FormatError('vintage 表頭不符：%r' % (hdr,))
    rows = {}
    for i, r in enumerate(rd, start=2):
        if not r:
            continue
        if len(r) != len(VINTAGE_HEADER):
            raise FormatError('vintage 第 %d 行欄數 %d ≠ %d' % (i, len(r), len(VINTAGE_HEADER)))
        d = dict(zip(VINTAGE_HEADER, r))
        dm = d['data_month']
        if not YM_RX.match(dm):
            raise FormatError('vintage 第 %d 行資料月格式不符：%r' % (i, dm))
        if dm in rows:
            raise FormatError('vintage 資料月 %s 重複（初值須唯一，R-01／R-07）' % dm)
        errs, ev = [], []
        try:
            parse_date(d['release_date'], '%s release_date' % dm)
            if d['release_date'] <= ym_add(dm, 1) + '-00':
                errs.append('release_date %s 不晚於資料月 %s' % (d['release_date'], dm))
        except FormatError as e:
            errs.append(str(e))
        for k in ('m1b_yoy', 'm2_yoy'):
            try:
                d['_' + k.split('_')[0]] = parse_yoy(d[k], '%s %s' % (dm, k))
            except FormatError as e:
                errs.append(str(e))
        if d['口徑'] != '日平均':      # 第二道防線；第一道在 cbc_parse（m6）
            errs.append('口徑＝%r，不是「日平均」（R-01：EF15 日平均；不得用月底數）' % d['口徑'])
        note = d['note']
        if '⚠' in note or '未見「日平均」' in note:
            errs.append('「貨幣總計數」段未見「日平均」字樣（R-01）')
        if '解析：table_only' in note:
            errs.append('數字只取自新聞稿表格、內文文字無該數字（R-01 以文字為準；待 MON 依 R-01 認定，D-070 OQ-01）')
        if '取表' in note:
            errs.append('文字與表不一致且取表值（R-01 須用文字）')
        elif '新聞稿文字與表不一致' in note:
            ev.append('R-01 文字與表不符，取文字（揭露）：' + note)
        if '同資料月另有' in note:
            ev.append('R-01 同資料月另有更正／重發稿，初值取最早一則（揭露）')
        if not d['source_url'].startswith('https://www.cbc.gov.tw/'):
            errs.append('source_url 不是央行官方網址：%r' % d['source_url'])
        if not SHA_RX.match(d['source_file_sha256']):
            errs.append('source_file_sha256 格式不符')
        d['_errors'], d['_events'] = errs, ev
        rows[dm] = d
    return rows, sha


def load_unfetched(path):
    """monthly_snapshot 的 snapshots/unfetched_events.jsonl（只讀事件文字）。"""
    out = []
    if not path:
        return out
    with open(path, encoding='utf-8') as f:
        for ln in f:
            ln = ln.strip()
            if ln:
                out.append(json.loads(ln))
    return out


def unfetched_for(events, dm, as_of=None):
    """m5：只掛「文字提到該資料月」的事件，或該次執行（run＝as_of）中未指名資料月的央行 403／429 事件。"""
    hit = []
    run_tag = as_of.replace('-', '') if as_of else None
    for e in events:
        w = '%s %s' % (e.get('what', ''), e.get('reason', ''))
        if dm in w:
            hit.append(w.strip())
        elif (run_tag and str(e.get('run', '')) == run_tag and '央行' in w and ('403' in w or '429' in w)
              and not re.search(r'\d{4}-\d{2}', e.get('what', ''))):
            hit.append(w.strip())
    return hit


def parse_attest(items, as_of):
    """MON 認定（D-070 Q5、D-071 I2），格式 YYYY-MM=kind@D:<證據 sha256>（證據＝央行新聞稿清單頁快照的 sha256）：
      unreleased@D          截至台北日期 D 央行尚未發布該資料月「金融情況」新聞稿；D 須等於 --as-of
      released@D            央行已於台北日期 D 發布（資料組未取得或未解析）；D ≤ as_of
      absent_in_release@D   D 日新聞稿內確實沒有該月日平均 M1B／M2 年增率（R-01：視同未公布）；D ≤ as_of
    回 {資料月: (kind, D, 證據 sha, 原字串)}。"""
    out = {}
    for it in items or []:
        m = re.match(r'^(\d{4}-\d{2})=(unreleased|released|absent_in_release)@(\d{4}-\d{2}-\d{2}):([0-9a-f]{64})$', it)
        if not m:
            raise FormatError('--attest 格式不符（須為 YYYY-MM=kind@YYYY-MM-DD:<64 位證據 sha256>）：%r' % it)
        dm, kind, d, ev = m.groups()
        parse_date(d, '--attest')
        if as_of is None:
            raise FormatError('有 --attest 時須給 as_of')
        if d > as_of:
            raise FormatError('--attest 日期 %s 晚於 as_of %s（不得預先認定未來）' % (d, as_of))
        if kind == 'unreleased' and d != as_of:
            raise FormatError('unreleased 認定日期 %s 須等於 as_of %s（當日出具）' % (d, as_of))
        if dm in out:
            raise FormatError('--attest 資料月 %s 重複' % dm)
        out[dm] = (kind, d, ev, it)
    return out


def month_input(dm, x, rows, unfetched=(), attest=None, as_of=None, table_error=None):
    """單一資料月在執行日 x 的可用性。回 dict(kind=ok|r06|incomplete|pending, row, reason, attest)。"""
    attest = attest or {}
    if table_error:
        return dict(kind='incomplete', row=None, reason='vintage 表整表不可用：%s（m4）' % table_error, attest=None)
    r = rows.get(dm)
    if r is not None:
        rel_ok = not any('release_date' in e for e in r['_errors'])
        if rel_ok and r['release_date'] >= x:       # R-05／R-06：官方公布日（台北）不早於 x
            return dict(kind='r06', row=r, reason='%s 初值官方公布日 %s ≥ x %s（R-05、R-06）' % (dm, r['release_date'], x), attest=None)
        if r['_errors']:
            return dict(kind='incomplete', row=r, reason='%s 輸入不符：%s' % (dm, '；'.join(r['_errors'])), attest=None)
        return dict(kind='ok', row=r, reason='', attest=None)
    uf = unfetched_for(unfetched, dm, as_of)
    ufs = ('；資料組未取得事件：' + ' | '.join(uf)) if uf else ''
    a = attest.get(dm)
    if a:
        kind, d = a[0], a[1]
        if kind == 'absent_in_release':
            res = dict(kind='r06', row=None, reason='%s：MON 認定 %s 新聞稿內確實沒有該數字，視同未公布（R-01、R-06）' % (dm, d))
        elif kind == 'released':
            if d >= x:
                res = dict(kind='r06', row=None, reason='%s：MON 認定官方公布日 %s ≥ x %s（R-06）' % (dm, d, x))
            else:
                res = dict(kind='incomplete', row=None,
                           reason='%s：央行已於 %s 公布，但 vintage 表無此列（未取得／未解析；不適用 R-06）%s' % (dm, d, ufs))
        else:   # unreleased（D＝as_of）
            res = dict(kind='r06', row=None, reason='%s：MON 認定截至 %s 央行尚未公布（R-06）' % (dm, d))
        if res['kind'] == 'r06' and (as_of is None or as_of < x):
            res = dict(kind='pending', row=None, reason='%s：as_of %s 早於 x %s，R-06 尚無法認定（不寫帳；I2）' % (dm, as_of, x))
        res['attest'] = a
        return res
    return dict(kind='incomplete', row=None, attest=None,
                reason='%s：vintage 表無此列，且無 MON 官方公布狀態認定 → 不得推定未公布（fail-closed，R-06 只限官方 release_date ≥ x）%s' % (dm, ufs))


def ef15_header_check(path, expect_sha=EF15M01_SHA256):
    """R-14：只核對檔案 sha 與表頭（不讀數值列）。回表頭清單。"""
    if sha256_file(path) != expect_sha:
        raise Refuse('EF15M01 檔 sha256 不符 R-14 寫死值')
    op = gzip.open if path.endswith('.gz') else open
    with op(path, 'rt', encoding='utf-8-sig', newline='') as f:
        hdr = [c.replace(' ', '') for c in next(csv.reader(f))]
    i1, i2 = EF15_COL_M1B, EF15_COL_M2
    if len(hdr) <= i2 or hdr[i1] != EF15_HDR_M1B or hdr[i2] != EF15_HDR_M2:
        raise Refuse('EF15M01 0 起算第 %d／%d 欄欄名不是 %s／%s：%r／%r（D-071 I1）'
                     % (i1, i2, EF15_HDR_M1B, EF15_HDR_M2, hdr[i1] if len(hdr) > i1 else None, hdr[i2] if len(hdr) > i2 else None))
    return hdr


def ef15_revised(path=DEFAULT_EF15, expect_sha=EF15M01_SHA256):
    """R-14：H 段訊號資料（EF15M01 日平均修正值，0 起算第 28／30 欄）。檔案 sha 不符或欄名不符 → Refuse。
    回 {'YYYY-MM': (m1b, m2)}（Decimal(原字串).quantize(0.01, ROUND_HALF_UP)，不經浮點）。"""
    ef15_header_check(path, expect_sha)
    op = gzip.open if path.endswith('.gz') else open
    out = {}
    q = Decimal('0.01')
    with op(path, 'rt', encoding='utf-8-sig', newline='') as f:
        rd = csv.reader(f)
        next(rd)
        for r in rd:
            m = re.match(r'^(\d{4})M(\d{2})$', r[0].strip()) if r else None
            if not m:
                continue
            try:
                out['%s-%s' % m.groups()] = (Decimal(r[EF15_COL_M1B].strip()).quantize(q, ROUND_HALF_UP),
                                             Decimal(r[EF15_COL_M2].strip()).quantize(q, ROUND_HALF_UP))
            except (InvalidOperation, IndexError):
                pass       # 該月缺值 → 用到時記未完成
    return out


# ---------------------------------------------------------------- 規則（R-02～R-06、R-09）
def gap(m1b, m2):
    """R-02：十進位精確相減。"""
    assert isinstance(m1b, Decimal) and isinstance(m2, Decimal)
    return m1b - m2


def target_from_margin(margin):
    """R-04：margin＞0 → 0050；否則（含 0）→ 現金。"""
    assert isinstance(margin, Decimal)
    return STATE_0050 if margin > 0 else STATE_CASH


def decide(x, prev_state, rows, unfetched=(), attest=None, as_of=None, t3_fixed=True, first=False, segment='F', table_error=None):
    """單一執行日 x 的訊號紀錄（dict，欄位同 LEDGER_HEADER 的子集）。prev_state＝前一狀態（None＝前月未完成而未定）。"""
    ym = x[:7]
    L = ym_add(ym, -2); L3 = ym_add(L, -3)        # R-03
    rec = dict(segment=segment, exec_month=ym, x=x, L=L, L_minus_3=L3, prev_state=prev_state or '', as_of=as_of or '',
               gap_L='', gap_L3='', margin='', target_state='', target_weight='', trade='',
               r06_event='', events='', reason='', attest='', attest_evidence_sha256='')
    ins = {}
    for tag, dm in (('L', L), ('L3', L3)):
        if segment == 'H':
            v = rows.get(dm)
            ins[tag] = dict(kind='ok', row=dict(_m1b=v[0], _m2=v[1], _events=[], release_date='', source_url='', source_file_sha256='',
                                                m1b_yoy=str(v[0]), m2_yoy=str(v[1])), reason='', attest=None) if v else \
                dict(kind='incomplete', row=None, reason='%s：EF15M01 無該月數值（R-14）' % dm, attest=None)
        else:
            ins[tag] = month_input(dm, x, rows, unfetched, attest, as_of, table_error)
        r = ins[tag]['row'] if ins[tag]['kind'] == 'ok' else None     # 只記 x 前已公布、可用的初值（R-05）；其餘情形寫在 reason
        for k, src in (('m1b_yoy', 'm1b_yoy'), ('m2_yoy', 'm2_yoy'), ('release_date', 'release_date'),
                       ('source_url', 'source_url'), ('source_sha256', 'source_file_sha256')):
            rec['%s_%s' % (tag, k)] = (r or {}).get(src, '')
    att = [ins[t]['attest'] for t in ('L', 'L3') if ins[t].get('attest')]
    rec['attest'] = ' '.join(a[3] for a in att)
    rec['attest_evidence_sha256'] = ' '.join(a[2] for a in att)
    events = []
    for t in ('L', 'L3'):
        r = ins[t]['row']
        if r and ins[t]['kind'] == 'ok':
            events += r.get('_events', [])
    kinds = [ins['L']['kind'], ins['L3']['kind']]
    reasons = [ins[t]['reason'] for t in ('L', 'L3') if ins[t]['reason']]
    if segment == 'F' and first and not t3_fixed:
        kinds.append('incomplete'); reasons.append('D-055：T3 未修好前首月訊號記「未完成」')
    if 'incomplete' in kinds:                  # 取嚴：任一輸入不符即未完成（含另一輸入屬 R-06 時；D-070 OQ-04）
        rec.update(status=ST_INCOMPLETE, reason='；'.join(reasons))
    elif 'pending' in kinds:
        rec.update(status=ST_PENDING, reason='；'.join(reasons))
    elif 'r06' in kinds:
        if prev_state is None:
            rec.update(status=ST_INCOMPLETE, reason='；'.join(reasons + ['R-06 維持前一狀態，但前一狀態因前月未完成而未定']))
        else:
            rec.update(status=ST_R06, r06_event='是', target_state=prev_state, target_weight=repr(WEIGHT[prev_state]),
                       trade='否', reason='；'.join(reasons + ['R-06：維持前一狀態、當月不交易；不以其他月份替代、不延後補執行']))
    else:
        gL = gap(ins['L']['row']['_m1b'], ins['L']['row']['_m2'])
        gL3 = gap(ins['L3']['row']['_m1b'], ins['L3']['row']['_m2'])
        mg = gL - gL3                            # R-03：十進位精確相減
        tgt = target_from_margin(mg)
        rec.update(gap_L=str(gL), gap_L3=str(gL3), margin=str(mg), target_state=tgt, target_weight=repr(WEIGHT[tgt]),
                   status=ST_DONE, trade=('未定' if prev_state is None else ('是' if tgt != prev_state else '否')))
        if mg == 0:
            events.append('R-04 平手（margin＝0）→ 現金')
    rec['events'] = '；'.join(events)
    return rec


def run_sequence(exec_dates, rows, unfetched=(), attest=None, as_of=None, t3_fixed=True, halt_days=(), calendar=None,
                 segment='F', table_error=None, as_of_by_month=None):
    """自第一個執行日起逐月計算（R-09：起始狀態現金）。回紀錄清單。
    as_of_by_month：{執行月: as_of}，引擎依訊號帳重算時用各列當時的 as_of（I4）。"""
    prev = STATE_CASH                            # R-09：基期收盤全現金
    out = []
    for i, x in enumerate(exec_dates):
        ao = (as_of_by_month or {}).get(x[:7], as_of)
        rec = decide(x, prev, rows, unfetched, attest, ao, t3_fixed, first=(i == 0), segment=segment, table_error=table_error)
        ev12, d12 = r12_exec(calendar or [], x, set(halt_days))
        rec['r12_event'] = '是' if ev12 else ''
        rec['r12_exec_date'] = d12
        out.append(rec)
        if rec['status'] in FINAL:
            prev = rec['target_state']
        elif rec['status'] == ST_INCOMPLETE:
            prev = None
        if rec['status'] == ST_PENDING:          # 其後月份同樣待定（不前進）
            break
    return out


def h_sequence(ef15, calendar):
    """H 段（R-14）：執行月 2004-07～2007-11，x＝各月第 2 個市場交易日；不適用 R-05／R-06（修正值、非 PIT）。"""
    xs = [exec_date(calendar, ym) for ym in ym_range(H_FIRST_EXEC_MONTH, H_LAST_EXEC_MONTH)]
    return run_sequence(xs, ef15, segment='H', calendar=calendar)


def months_to_process(calendar, through, as_of):
    """m1：只處理 x ≤ as_of 的月份，再加上 as_of 之後（含當日）的第一個執行月；其餘略過、不寫帳。"""
    out = []
    for ym in ym_range(F_FIRST_EXEC_MONTH, through):
        x = exec_date(calendar, ym)
        out.append(x)
        if x >= as_of:
            break
    return out


# ---------------------------------------------------------------- 訊號帳（4.3；只追加；I3、m3）
KEY_FIELDS = ('x', 'L', 'L_minus_3', 'L_m1b_yoy', 'L_m2_yoy', 'L_release_date', 'L3_m1b_yoy', 'L3_m2_yoy', 'L3_release_date',
              'gap_L', 'gap_L3', 'margin', 'target_state', 'status')


def chain_path(ledger_path):
    return ledger_path + '.sha256chain'


CHAIN_OK_RX = re.compile(r'^ok (\S+) ([0-9a-f]{64}) (\d+) (\d+)$')
CHAIN_PEND_RX = re.compile(r'^pending (\S+) ([0-9a-f]{64}) (\d+) (\d+)$')


def verify_chain(raw, chain_text):
    """s1／s2：sha 鏈逐筆核對前綴。行格式：
         ok <utc> <sha> <長度> <列數>        帳的前 <長度> 位元組 sha＝<sha>（長度不減）
         pending <utc> <sha> <長度> <列數>   追加前先記；若為最後一行：帳＝該前綴（寫入完成、未收尾）或＝前一 ok（中斷、未寫入）都可接受
       回 (是否需收尾, 收尾行)；不符 → Refuse。"""
    lines = chain_text.split('\n')
    if lines and lines[-1] == '':
        lines = lines[:-1]
    if not lines:
        raise Refuse('sha 鏈為空，拒跑')
    prev_len, prev_sha, pend = 0, hashlib.sha256(b'').hexdigest(), None
    for k, ln in enumerate(lines):
        m, mp = CHAIN_OK_RX.match(ln), CHAIN_PEND_RX.match(ln)
        if mp:
            pend = mp                                    # 後面接 ok＝正常；接 pending＝前次中斷於寫帳前
            continue
        if not m:
            raise Refuse('sha 鏈第 %d 行格式不符，拒跑' % (k + 1))
        n = int(m.group(3))
        if n < prev_len or n > len(raw) or hashlib.sha256(raw[:n]).hexdigest() != m.group(2):
            raise Refuse('sha 鏈第 %d 行與帳的前 %d 位元組不符（舊列被改動或刪列），拒跑' % (k + 1, n))
        prev_len, prev_sha, pend = n, m.group(2), None
    if pend is not None:
        n = int(pend.group(3))
        if n == len(raw) and hashlib.sha256(raw).hexdigest() == pend.group(2):
            return True, 'ok %s %s %s %s' % pend.groups()
        if len(raw) == prev_len:
            return False, ''                                   # 中斷於寫帳前：帳未變
        raise Refuse('sha 鏈 pending 與帳不符（寫入中斷於半途），須人工修復並記入 DECISIONS，拒跑')
    if prev_len != len(raw):
        raise Refuse('帳長度 %d ≠ sha 鏈最後一筆 %d（帳在工具外被改動），拒跑' % (len(raw), prev_len))
    return False, ''


def read_ledger(path, check_chain=True):
    """讀訊號帳；check_chain 時逐筆核對 sha 鏈（s1：前綴性質；刪列、改舊列、刪整本都可察覺）。"""
    if not os.path.exists(path):
        if check_chain and os.path.exists(chain_path(path)):
            raise Refuse('訊號帳不存在但 sha 鏈存在（帳被刪？），拒跑')
        return []
    with open(path, 'rb') as fh:
        raw = fh.read()
    if check_chain:
        cp = chain_path(path)
        if not os.path.exists(cp):
            raise Refuse('訊號帳存在但缺 sha 鏈 %s，拒跑' % cp)
        with open(cp, encoding='utf-8') as f:
            verify_chain(raw, f.read())
    rd = csv.reader(io.StringIO(raw.decode('utf-8'), newline=''))
    hdr = next(rd, None)
    if hdr != LEDGER_HEADER:
        raise Refuse('訊號帳表頭與本工具不符，拒絕追加：%r' % (hdr,))
    return [dict(zip(LEDGER_HEADER, r)) for r in rd if r]


def latest_by_month(ledger_rows):
    """訊號帳 → 每個執行月最後一列（補正／作廢／揭露列取代前列；I3）。依執行月排序。"""
    d = {}
    for r in ledger_rows:
        d[r['exec_month']] = r
    return [d[k] for k in sorted(d)]


latest_by_x = latest_by_month     # 相容舊名（I3 起以 exec_month 為鍵）


def _append_fsync(path, data):
    with open(path, 'ab') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def append_ledger(path, recs, vintage_sha, tool_sha, now_utc=None, disclosed=None, approval_sha='', file_shas=None,
                  approval_mode=MODE_TEST):
    """依 4.3 只追加。回 (寫入列數, 訊息清單, 不符月份清單)。
    I3：x 改變（臨時休市）→ 新列 supersedes 舊列並記 x_changed；終局列與重算不符 → 只拒寫該月並列出差異，
        其他月份照常追加；該月有 --disclosed（DECISIONS 編號）時追加揭露列（disclosure_ref），不覆寫原列。
    R-07：同一資料月已入帳的初值不得與新列不同（不符 → 該月不寫、列為不符）。"""
    if approval_mode not in (MODE_PROD, MODE_TEST):
        raise Refuse('approval_mode 不符')
    old = read_ledger(path)
    if any(r['approval_mode'] != approval_mode for r in old):
        raise Refuse('訊號帳既有列的 approval_mode 與本次（%s）不同，不得混寫（D-072 N1）' % approval_mode)
    disclosed = disclosed or {}
    file_shas = file_shas or {}
    now_utc = now_utc or datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
    msgs, new, mism = [], [], []
    seen = {}
    for r in old:
        for t, dmk in (('L', 'L'), ('L3', 'L_minus_3')):
            if r.get('%s_m1b_yoy' % t):
                v = (r['%s_m1b_yoy' % t], r['%s_m2_yoy' % t], r['%s_release_date' % t])
                if r[dmk] in seen and seen[r[dmk]] != v and not r.get('disclosure_ref'):
                    raise Refuse('訊號帳內資料月 %s 初值前後不一（R-07）' % r[dmk])
                seen.setdefault(r[dmk], v)
    for rec in recs:
        ym = rec['exec_month']
        if rec['status'] == ST_PENDING:
            msgs.append('%s 待定，不寫帳：%s' % (ym, rec['reason'])); continue
        r07 = []
        for t, dmk in (('L', 'L'), ('L3', 'L_minus_3')):
            if rec.get('%s_m1b_yoy' % t) and rec[dmk] in seen:
                v = (rec['%s_m1b_yoy' % t], rec['%s_m2_yoy' % t], rec['%s_release_date' % t])
                if seen[rec[dmk]] != v:
                    r07.append('資料月 %s 初值與帳上不同（帳 %s；vintage 表 %s）' % (rec[dmk], seen[rec[dmk]], v))
        prior = [(i, r) for i, r in enumerate(old) if r['exec_month'] == ym]
        extra = {}
        if prior:
            i, last = prior[-1]
            same = all(str(last.get(k, '')) == str(rec.get(k, '')) for k in KEY_FIELDS)
            if last['x'] != rec['x']:
                extra = dict(supersedes_row=str(i + 1))
                rec = dict(rec, events='；'.join(e for e in (rec['events'], 'x_changed：%s → %s（日曆改變，舊列作廢；I3）' % (last['x'], rec['x'])) if e))
            elif last['status'] in FINAL:
                if same and not r07:
                    msgs.append('%s 已有終局列（帳第 %d 列），與重算相同，不重寫' % (ym, i + 1)); continue
                diff = {k: (last.get(k), rec.get(k)) for k in KEY_FIELDS if str(last.get(k, '')) != str(rec.get(k, ''))}
                if ym in disclosed:
                    extra = dict(supersedes_row=str(i + 1), disclosure_ref=disclosed[ym])
                    msgs.append('%s 終局列與重算不符，依 %s 追加揭露列：%s' % (ym, disclosed[ym], diff))
                else:
                    mism.append(ym)
                    msgs.append('%s 帳上終局列（第 %d 列）與規則重算不符，該月不寫：%s %s → 依 4.3 以重算值為準，'
                                '須先在 DECISIONS 立揭露紀錄，再以 --disclosed %s=D-xxx 追加揭露列' % (ym, i + 1, diff, r07, ym))
                    continue
            else:
                if same and last['reason'] == rec['reason'] and not r07:
                    msgs.append('%s 仍為%s，與帳第 %d 列相同，不重寫' % (ym, rec['status'], i + 1)); continue
                extra = dict(supersedes_row=str(i + 1))
        if r07 and 'disclosure_ref' not in extra:
            mism.append(ym)
            msgs.append('%s R-07 不符，該月不寫：%s' % (ym, r07)); continue
        row = dict(rec, recorded_utc=now_utc, vintage_sha256=vintage_sha, tool_sha256=tool_sha, approval_sha256=approval_sha,
                   approval_mode=approval_mode, prereg_sha256=PREREG_SHA256, **file_shas, **extra)
        new.append({k: row.get(k, '') for k in LEDGER_HEADER})
        msgs.append('%s 追加：%s %s' % (ym, rec['status'], rec.get('target_state', '')))
    if new:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        cp = chain_path(path)
        before = b''
        if os.path.exists(path):
            with open(path, 'rb') as f:
                before = f.read()
            if before and not before.endswith(b'\n'):
                raise Refuse('訊號帳末行未以換行結尾（可能被截斷），拒絕追加')
            with open(cp, encoding='utf-8') as f:
                fin, line = verify_chain(before, f.read())
            if fin:                                              # s2：上次寫入完成但未收尾 → 先補 ok 行
                _append_fsync(cp, (line + '\n').encode('utf-8'))
        buf = io.StringIO(newline='')
        w = csv.DictWriter(buf, fieldnames=LEDGER_HEADER, lineterminator='\n')
        if not before:
            w.writeheader()
        w.writerows(new)
        data = buf.getvalue().encode('utf-8')
        after = before + data
        sha_after, n_rows = hashlib.sha256(after).hexdigest(), len(old) + len(new)
        _append_fsync(cp, ('pending %s %s %d %d\n' % (now_utc, sha_after, len(after), n_rows)).encode('utf-8'))   # s2：先記 pending
        _append_fsync(path, data)
        _append_fsync(cp, ('ok %s %s %d %d\n' % (now_utc, sha_after, len(after), n_rows)).encode('utf-8'))
    return len(new), msgs, mism


# ---------------------------------------------------------------- CLI
def _sha_or_empty(p):
    return sha256_file(p) if p else ''


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description='C4-B GAPUP 每月訊號（只算訊號，不算報酬）')
    ap.add_argument('--segment', default='F', choices=('F', 'H'))
    ap.add_argument('--through', help='F 段：最後一個執行月 YYYY-MM（自 2027-01 起逐月重算；實際只處理到 as_of 後第一個執行月，m1）')
    ap.add_argument('--calendar', required=True, help='市場交易日曆版本檔（每行一個 ISO 日期）')
    ap.add_argument('--t3', choices=('fixed', 'not_fixed'), help='F 段必填：T3 狀態（D-055；D-060 已核准上線）')
    ap.add_argument('--vintage', default=DEFAULT_VINTAGE)
    ap.add_argument('--ledger', default=DEFAULT_LEDGER)
    ap.add_argument('--ef15', default=DEFAULT_EF15)
    ap.add_argument('--unfetched', default=None, help='snapshots/unfetched_events.jsonl')
    ap.add_argument('--attest', action='append', default=[], help='MON 認定，見 parse_attest')
    ap.add_argument('--disclosed', action='append', default=[], help='YYYY-MM=D-xxx：DECISIONS 已立揭露紀錄的月份（I3）')
    ap.add_argument('--halt-days', default=None, help='0050 停牌日（每行一個 ISO 日期）')
    ap.add_argument('--as-of', default=None, help='台北日期（預設今日）')
    ap.add_argument('--dry', action='store_true', help='只印不寫帳')
    ap.add_argument('--approval', default=None, help='僅測試：系統暫存目錄內的核准檔')
    ap.add_argument('--approval-sha', default=None, help='僅測試：上項核准檔的 sha256')
    ap.add_argument('--ef15-sha', default=None, help='僅測試：暫存目錄內合成 EF15 檔的 sha256')
    ap.add_argument('--decisions', default=None, help='僅測試：暫存目錄內的 DECISIONS（核對 --disclosed）')
    a = ap.parse_args(argv)
    try:
        data_paths = [a.vintage, a.ledger, a.calendar, a.unfetched, a.halt_days, a.decisions] if a.segment == 'F' else [a.ef15, a.calendar]
        appr = verify_approval(a.approval, a.approval_sha, data_paths=data_paths)       # B1：讀任何輸入前
        mode = MODE_TEST if a.approval is not None else MODE_PROD
        if a.decisions is not None and mode != MODE_TEST:
            raise Refuse('--decisions 只限測試模式')
        dec_path = a.decisions or DECISIONS_PATH
        cal = load_calendar(a.calendar)
        if a.segment == 'H':
            if a.ef15_sha and not (a.approval and in_tmp(a.ef15)):
                raise Refuse('--ef15-sha 只限測試（暫存目錄）')
            ef = ef15_revised(a.ef15, a.ef15_sha or EF15M01_SHA256)
            for r in h_sequence(ef, cal):
                print(json.dumps({k: r.get(k, '') for k in ('x', 'L', 'L_minus_3', 'gap_L', 'gap_L3', 'margin', 'status',
                                                          'target_state', 'reason')}, ensure_ascii=False))
            return 0
        if not a.through or not YM_RX.match(a.through) or a.through < F_FIRST_EXEC_MONTH:
            raise FormatError('--through 須為 %s 以後的 YYYY-MM' % F_FIRST_EXEC_MONTH)
        if not a.t3:
            raise FormatError('F 段須給 --t3')
        as_of = parse_date(a.as_of, '--as-of') if a.as_of else taipei_today()
        halts = load_calendar(a.halt_days) if a.halt_days else []
        table_error, rows, vsha = None, {}, _sha_or_empty(a.vintage)
        try:
            rows, vsha = load_vintage(a.vintage)
        except FormatError as e:                  # m4：整表不可用 → 仍逐月寫「未完成」
            table_error = str(e)
        unf = load_unfetched(a.unfetched)
        att = parse_attest(a.attest, as_of)
        disc = {}
        for it in a.disclosed:
            m = re.match(r'^(\d{4}-\d{2})=(D-\d{3,})$', it)
            if not m:
                raise FormatError('--disclosed 格式不符：%r' % it)
            ok, why = check_disclosure(m.group(2), m.group(1), dec_path)       # D-072 J2
            if ok:
                disc[m.group(1)] = m.group(2)
            else:
                print('--disclosed %s 不採用：%s（該月不寫）' % (it, why))
        xs = months_to_process(cal, a.through, as_of)
        recs = run_sequence(xs, rows, unf, att, as_of, a.t3 == 'fixed', halts, cal, table_error=table_error)
        for r in recs:
            print(json.dumps({k: r.get(k, '') for k in ('x', 'L', 'L_minus_3', 'gap_L', 'gap_L3', 'margin', 'status',
                                                      'target_state', 'trade', 'r12_event', 'reason', 'events')}, ensure_ascii=False))
        mism = []
        if not a.dry:
            fs = dict(calendar_sha256=sha256_file(a.calendar), halt_days_sha256=_sha_or_empty(a.halt_days),
                      unfetched_sha256=_sha_or_empty(a.unfetched))
            n, msgs, mism = append_ledger(a.ledger, recs, vsha, sha256_file(os.path.abspath(__file__)), disclosed=disc,
                                          approval_sha=appr, file_shas=fs, approval_mode=mode)
            for m in msgs:
                print(m)
    except (FormatError, Refuse) as e:
        print('拒跑：%s' % e, file=sys.stderr)
        return 1
    st = {r['status'] for r in recs}
    if ST_PENDING in st:
        return 3
    if ST_INCOMPLETE in st or mism:
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
