#!/usr/bin/env python3
"""C4-A 0050 延伸資料產生程式（PREREG v1.7 1.5(a)～(e)；D-094 J2、D-095 P1、D-096 n1／n2、D-097 Q1／m1／m2、D-098 ①～④、D-099、D-100、D-101、D-103、D-104、
D-106 ⑧、D-107〔MON-C4A-B1 修正：B1 核准閘門、B4 日 K 路徑、m8、n9〕）。

純本機：只讀下列已指名上游（D-103），不連網、不呼叫任何抓取程式（fetch_official.py 等）、不跑 build_raw_archives.py、不呼叫 git、不寫 raw/。
核准閘門（B1；與 c4a_engine.py、c4a_fetch.py 共用 c4a_fetch.gate_verify，D-107 n9）：approval_pin.txt → CODE_C4A.sha256（須列本程式等九檔）→
  DECISIONS 核定列（P7～P9、D-116 ①②）→ 所列各檔 sha → 執行中程式即 agents/c4a/forward/tools/c4a_e50_ext.py → PREREG sha（m6）→ SRC_NAMING sha（P12）；
  另以 c4a_fetch.spec_gate(root, ctx.mode, 核准檔所列) 核對 config.json、定版列與產品擁有者列（m8、P1、P5、P6）。
  未核准一律拒跑（結束碼 2）、不讀上游、不寫任何檔。
輸入（全部只讀；路徑一律寫死，命令列與函式參數皆不得指定任何上游或輸出路徑）：
  錨    agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv（PREREG 1.1 鎖定 sha；末列＝2026-11-20，逐字抄為第一列）
        raw/ext_ownership/trading_days.txt（1.1 鎖定 sha；2026-11-20～原檔末日逐行抄錄）
  U7/U8 0050 未調整日收盤、停牌、延伸交易日＝本題專用日 K 複本 agents/c4a/forward/data/daily/（D-104 ③、D-106 ⑧：由 raw/tsd_extra/update_daily.py
        --out agents/c4a/forward/data 產生；內含 <年>/<年-月>.parquet）。每個所讀月檔之 sha256 須列於 MON 日 K 核可清單 agents/c4a/MON_SIGNOFF_DAILY.txt
        （每行「DAILY-SIGNOFF <mon_utc> <MON 代號> <sha256> <年>/<年-月>.parquet」；MON 擁有，本程式只讀不寫；同資料夾之 SHA256SUMS 不採信，B1）。
        資料夾須為實體路徑（realpath 須等於寫死路徑，不得以符號連結轉向他處）。
        交易日＝上市（twse）或上櫃（tpex）有任何列的日期（與 trading_days.txt 之 build_lists.py 同口徑）；
        0050 該日無列或 price_basis＝「無成交」＝停牌；price_basis 空白且 close 為正＝成交；其他註記 → 未完成。
  U1    除息 raw/twt49u/twse-exright/<年>/<年-月>.csv.gz（欄 date,code,prev_close,ref_price,value,type），以 raw/twt49u/SHA256SUMS 驗證（D-103 指名之共用封存）。
  U2    減資／面額變更 raw/twse_reduce/twse_reduce_events.csv（欄逐字 date,code,prev_close,ref_price,reason），以 raw/twse_reduce/SHA256SUMS 驗證。
  U3/U4 官方核對快照轉換檔 raw/official_snapshots/derived/{twt49u,twtauu}/<起>_<迄>.csv：只讀、只記核對差異於旁檔，不作判定（D-103 P2／P3）。
測試模式（唯一替身入口）：Ctx(test_root＝系統暫存目錄內、repo 外之資料夾)。上列全部上游、核准檔、pin、DECISIONS、config、簽核清單與輸出皆改在 test_root 下
  之相同相對路徑；錨檔仍讀 repo 內鎖定檔（只讀）。測試模式輸出版本字串標 C4A-E50-TEST-、旁檔標 approval_mode＝test，且絕不寫入 repo 之 agents/c4a/forward/data/。
算法（1.5(c)，寫死）：Decimal 精度 28 位；對 2026-11-20 之後每個 0050 成交日 t，t′＝前一個 0050 成交日：
  一般日   adj(t)＝ROUND_HALF_UP(Decimal(adj(t′) 檔內字串) × (Decimal(收盤 t)＋息值 t) ÷ Decimal(收盤 t′)，小數 10 位)
           息值 t＝除息交易日為 t 之每單位現金股利；除息交易日為停牌日者併入其後第一個成交日（多筆相加，D-096 n2）。
  股權變動 生效日 t（非成交日則其後第一個成交日）：adj(t)＝ROUND_HALF_UP(adj(t′) × (收盤 t＋k×D舊＋D新) ÷ (R＋k×C)，10 位)；
           本題 R＝twse_reduce ref_price、C＝0（D-101 ⑵）。只有 reason＝「面額變更」且生效日無任何息值（含停牌期間除息併入者，D-099 ⑵）才推導：
           n＝prev_close÷ref_price 最接近之 n 或 1/n（n＝1～20），核對 |ref_price×n − prev_close| ≤ prev_close 所在價位一個升降單位（ETF 檔位，D-104 ①），k＝1÷n（D-100 B1）；
           其他一律「未完成（輸入不符）」（現金減資、彌補虧損、非面額變更之分割／反分割、同日有息、核對不符；D-098 ①、D-099）。
  漲跌幅   （1.5(d)，D-098 ④）收盤 t÷收盤 t′−1 ＞ (1＋L)^m−1 或 ＜ −(1−(1−L)^m)，L＝0.10，m＝t′ 至 t 之市場交易日數（不含 t′），
           且 t 無對應公告（U1 或 U2 之生效日＝t）→ 該版不可用（不產生任何檔）。
輸出（寫死 agents/c4a/forward/data/E50/；不覆寫既有檔）：
  <UTC 時戳>_e50_ext.csv（date,adj；首列＝錨列逐字）、<UTC 時戳>_trading_days_ext.txt、
  <UTC 時戳>_MANIFEST_D_C4A.json（只含 benchlib v1.5 load_extension 之鍵 version、e50、trading_days、halt_days）、
  <UTC 時戳>_e50_ext_sources.json（旁檔：核准資訊、所讀上游檔 sha256、涵蓋、事件、檢查與核對結果；不加任何鍵到 MANIFEST）。
  寫檔後以 benchmark/benchlib.py load_extension 實際載入；失敗 → 刪除本次寫出之檔、結束碼 4。終端只印列數、日期與 sha，不印任何價格或指數值。
  E50 版本之 MON 核對、跨版比對與核可（1.5(d)）本輪未程式化（m3 不採），由 MON 依 FIX_B1_NOTES 檢核表人工執行。
用法：python3 -I -B agents/c4a/forward/tools/c4a_e50_ext.py run
      python3 -I -B agents/c4a/forward/tools/c4a_e50_ext.py daily-check --by MON-C4A-xx   # 只印日 K 月檔 sha 與建議簽核行（不印價格），不寫任何檔
結束碼：0 已寫入；1 程式錯誤；2 未核准／輸入缺／完整性不符／路徑不允許（未寫）；3 未完成（輸入不符，未寫）；4 load_extension 載入失敗（已刪除，該版不可用）；
        5 漲跌幅超限且無對應公告（該版不可用，未寫）。
"""
from __future__ import annotations
import argparse, csv, datetime as dt, glob, gzip, hashlib, io, json, math, os, re, sys, tempfile
from decimal import Decimal, Context, ROUND_HALF_UP, InvalidOperation

# m3（MON_AUDIT_C1、D-118 ②）：任何本地 import（c4a_fetch、benchlib）之前，令位元組碼快取指向不可能存在之路徑，旁邊之 __pycache__（含偽造 .pyc）
# 一律不讀、不寫；值須＝c4a_fetch.PYCACHE_PREFIX（閘門 gate_check_pycache 核對；benchmark/__pycache__ 亦拒）。
PYCACHE_PREFIX = '/dev/null/c4a_no_pycache'
sys.dont_write_bytecode = True
sys.pycache_prefix = PYCACHE_PREFIX

HERE = os.path.dirname(os.path.abspath(__file__))
C4A = os.path.dirname(os.path.dirname(HERE))                      # agents/c4a
ROOT = os.path.abspath(os.path.join(C4A, '..', '..'))              # research/tw_stock_selection
RAW = os.path.join(ROOT, 'raw')
sys.path.insert(0, HERE)
import c4a_fetch as F                                              # noqa: E402  共用核准閘門（n9）；只 import，不執行抓取

# 錨（PREREG 1.1 鎖定 sha；不可由參數更改）
E50_SPLICED = os.path.join(ROOT, 'agents', 's75_continuous_2008_2026', 'v2_2026-11-21', 'e50_spliced.csv')
E50_SPLICED_SHA = '54b94cda4e9aaf96b209b2e1568c20c0e56f57eb809222391b128f39f4c5e4e7'
TD_FILE = os.path.join(RAW, 'ext_ownership', 'trading_days.txt')
TD_FILE_SHA = 'eb1b083c4bcda7b30398651bc9fd34e302c7095360e05ae7acdd6a14035e1738'
ANCHOR_DATE = '2026-11-20'
BENCHLIB_PATH = os.path.join(ROOT, 'benchmark', 'benchlib.py')        # n16：load_extension 來源（PREREG 1.1 鎖定 sha，與 c4a_engine.LOCKED 同值）
BENCHLIB_SHA = '063fab08d449c3b2c93905f7997e8a32e6512e9248cb2074f0e1cb42b2ed71e9'
E50_HEADER = 'date,adj'

# 上游（D-103 指名；相對 root 寫死）
UPSTREAM_REL = dict(
    twt49u='raw/twt49u/twse-exright',
    twt49u_sums='raw/twt49u/SHA256SUMS',
    reduce='raw/twse_reduce/twse_reduce_events.csv',
    reduce_sums='raw/twse_reduce/SHA256SUMS',
    reduce_build='raw/twse_reduce/build_info.json',
    snap_twt49u='raw/official_snapshots/derived/twt49u',
    snap_twtauu='raw/official_snapshots/derived/twtauu',
)
PATHS = {k: os.path.join(ROOT, v) for k, v in UPSTREAM_REL.items()}          # 正式路徑（只讀；供實檔核對測試引用）
DAILY_REL = F.DAILY_DIR_REL                                                 # agents/c4a/forward/data/daily（D-104 ③、D-106 ⑧、B4）
OUT_REL = 'agents/c4a/forward/data/E50'
FORMAL_DATA = os.path.join(C4A, 'forward', 'data')                          # repo 正式資料區（測試模式絕不寫入）
DAILY_SIGNOFF_RX = re.compile(r'DAILY-SIGNOFF (\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z) (MON[-A-Za-z0-9]{1,40}) ([0-9a-f]{64}) (\d{4}/\d{4}-\d{2}\.parquet)')

CODE = '0050'
TWT_COLS = ['date', 'code', 'prev_close', 'ref_price', 'value', 'type']
REDUCE_COLS = ['date', 'code', 'prev_close', 'ref_price', 'reason']      # D-100 m2 逐字
PARVALUE = '面額變更'                                                     # D-100 m2 逐字
DIV_TYPE = '息'
L_LIMIT = Decimal('0.10')                                                  # 1.5(d) 現行漲跌幅限制
N_MAX = 20                                                                  # D-098 ① n＝1～20
DAILY_COLS = ['date', 'code', 'market', 'close', 'price_basis']
MARKETS = ('twse', 'tpex')
HALT_BASIS = '無成交'
CTX = Context(prec=28)                                                      # 1.5(c) 精度 28 位
Q10 = Decimal('1E-10')
MANIFEST_KEYS = ['version', 'e50', 'trading_days', 'halt_days']            # benchlib v1.5 load_extension 所接受之鍵（不得加欄）


class Stop(Exception):
    def __init__(self, code, msg):
        super().__init__(msg); self.code = code


class Ctx:
    """執行環境。正式：Ctx()——root＝repo、全部路徑寫死。測試：Ctx(test_root)——root 須在系統暫存目錄內、不在 repo 內（同 D-072 N1），
    上游、核准檔與輸出皆在 test_root 下之相同相對路徑；輸出絕不落入 repo 正式資料區（B1）。沒有其他替身入口。"""
    def __init__(self, test_root=None):
        if test_root is None:
            self.root, self.mode = os.path.realpath(ROOT), F.MODE_PROD
        else:
            r = os.path.realpath(test_root); t = os.path.realpath(tempfile.gettempdir())
            if not F.tmp_root_ok():
                raise Stop(2, '暫存根不合格（/、repo 本身、repo 上層或在 repo 內），不得使用測試模式')
            if not F._under(r, t) or r == t or F._under(r, ROOT):
                raise Stop(2, f'測試 root 須在系統暫存目錄內、且不在 repo 內：{test_root}')
            self.root, self.mode = r, F.MODE_TEST
        self.paths = {k: os.path.join(self.root, v) for k, v in UPSTREAM_REL.items()}
        self.raw = os.path.join(self.root, 'raw')
        self.daily = os.path.join(self.root, DAILY_REL)
        self.signoff_daily = os.path.join(self.root, F.SIGNOFF_DAILY_REL)
        self.out = os.path.join(self.root, OUT_REL)
        if self.mode == F.MODE_TEST and F._under(self.out, FORMAL_DATA):
            raise Stop(2, '測試模式不得寫入正式資料區')


# ================================================================ 小工具
def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def rel(p):
    a = os.path.realpath(p)
    return os.path.relpath(a, ROOT) if a == ROOT or a.startswith(ROOT + os.sep) else a


def under(p, base):
    a, b = os.path.realpath(p), os.path.realpath(base)
    return a == b or a.startswith(b + os.sep)


def iso(s, where):
    if not re.match(r'^\d{4}-\d{2}-\d{2}$', s or ''):
        raise Stop(3, f'{where}：日期不是 ISO：{s!r}')
    try:
        dt.date.fromisoformat(s)
    except ValueError:
        raise Stop(3, f'{where}：無效日期 {s!r}')
    return s


def dec(s, where, positive=True):
    try:
        v = Decimal(str(s).strip())
    except InvalidOperation:
        raise Stop(3, f'{where}：不是數值：{s!r}')
    if not v.is_finite() or (positive and v <= 0):
        raise Stop(3, f'{where}：非正或非有限：{s!r}')
    return v


def read_sums(path):
    if not os.path.isfile(path):
        raise Stop(2, f'缺校驗清單 {rel(path)}')
    out = {}
    with open(path, encoding='utf-8') as fh:
        for ln in fh:
            ln = ln.rstrip('\r\n')
            if not ln.strip():
                continue
            sha, name = ln.split(None, 1)
            out[name.lstrip('*').strip()] = sha
    return out


def verified(path, sums, key, log):
    """讀檔前以 SHA256SUMS 驗證；不符或未列 → 結束碼 2。回傳 sha 並記入旁檔清單。"""
    sha = sha256_file(path)
    if sums.get(key) != sha:
        raise Stop(2, f'{rel(path)} 與 SHA256SUMS 不符或未列（{key}）')
    log.append(dict(path=rel(path), sha256=sha))
    return sha


def tick(price):
    """prev_close 所在價位之一個升降單位：ETF 檔位（未滿 50 元 0.01；50 元以上 0.05）。0050 為 ETF，升降單位採 ETF 檔位（D-104 ①；n17）。"""
    return Decimal('0.01') if price < 50 else Decimal('0.05')


def q10(x):
    return x.quantize(Q10, rounding=ROUND_HALF_UP, context=CTX)


def close_dec(v, where):
    """parquet 之 float64 收盤 → 十進位字串（repr 最短還原）；須來回相等且不超過 2 位小數，否則未完成。"""
    if v is None or not isinstance(v, float) or not math.isfinite(v) or v <= 0:
        raise Stop(3, f'{where}：收盤非正或缺值')
    d = Decimal(repr(v))
    if float(d) != v or d.as_tuple().exponent < -2:
        raise Stop(3, f'{where}：收盤無法無誤差轉為 2 位小數十進位')
    return d


# ================================================================ 讀上游
def read_anchor():
    for p, sha in ((E50_SPLICED, E50_SPLICED_SHA), (TD_FILE, TD_FILE_SHA)):
        if not os.path.isfile(p):
            raise Stop(2, f'缺錨檔 {rel(p)}')
        if sha256_file(p) != sha:
            raise Stop(2, f'{rel(p)} 與 PREREG 1.1 鎖定 sha 不符')
    with open(E50_SPLICED, encoding='utf-8', newline='') as fh:
        e = [ln.rstrip('\r\n') for ln in fh if ln.strip()]
    with open(TD_FILE, encoding='utf-8', newline='') as fh:
        td = [ln.rstrip('\r\n') for ln in fh if ln.strip()]
    if e[0] != E50_HEADER:
        raise Stop(3, 'e50_spliced 表頭不是 date,adj')
    anchor = e[-1]
    a_date, a_val = anchor.split(',')
    if a_date != ANCHOR_DATE:
        raise Stop(3, f'e50_spliced 末日不是 {ANCHOR_DATE}')
    a_adj = dec(a_val, 'e50_spliced 末值')
    td_ov = [x for x in td if x.strip() >= ANCHOR_DATE]
    if not td_ov or td_ov[0] != ANCHOR_DATE:
        raise Stop(3, f'trading_days.txt 不含 {ANCHOR_DATE}')
    for x in td_ov:
        iso(x, 'trading_days.txt')
    return dict(header=e[0], anchor_line=anchor, anchor_adj=a_adj, td_overlap=td_ov,
                inputs=[dict(path=rel(E50_SPLICED), sha256=E50_SPLICED_SHA), dict(path=rel(TD_FILE), sha256=TD_FILE_SHA)])


def read_daily_signoffs(ctx):
    """B1：MON 日 K 核可清單 → {相對路徑 '<年>/<年-月>.parquet': {sha256, ...}}；格式不符 → Stop(2)。本程式不寫此檔。"""
    p = ctx.signoff_daily
    if not os.path.isfile(p):
        raise Stop(2, f'缺 MON 日 K 核可清單 {F.SIGNOFF_DAILY_REL}（B1：日 K 只認核可清單），拒跑')
    with open(p, 'rb') as fh:
        raw = fh.read()
    try:
        txt = raw.decode('ascii')
    except UnicodeDecodeError:
        raise Stop(2, 'MON 日 K 核可清單不是純 ASCII')
    if not txt.endswith('\n') or '\r' in txt:
        raise Stop(2, 'MON 日 K 核可清單須以 LF 結尾、不得含 CR')
    out = {}
    for i, ln in enumerate(txt.split('\n')[:-1], 1):
        m = DAILY_SIGNOFF_RX.fullmatch(ln)
        if not m:
            raise Stop(2, f'MON 日 K 核可清單第 {i} 行格式不符')
        out.setdefault(m.group(4), set()).add(m.group(3))
    return out, hashlib.sha256(raw).hexdigest()


def daily_month_files(ctx):
    """本題專用日 K 複本中 2026-11 起之月檔（須連續）。資料夾 realpath 須等於寫死路徑（不得以符號連結轉向）。"""
    if not os.path.isdir(ctx.daily):
        raise Stop(2, f'缺本題專用日 K 複本 {DAILY_REL}（D-106 ⑧）')
    if os.path.realpath(ctx.daily) != os.path.join(ctx.root, DAILY_REL):
        raise Stop(2, f'{DAILY_REL} 須為實體資料夾（不得以符號連結轉向他處）')
    first = ANCHOR_DATE[:7]
    files = sorted(f for f in glob.glob(os.path.join(ctx.daily, '[0-9][0-9][0-9][0-9]', '[0-9][0-9][0-9][0-9]-[0-9][0-9].parquet'))
                   if os.path.basename(f)[:7] >= first)
    if not files or os.path.basename(files[0])[:7] != first:
        raise Stop(2, f'日 K 複本缺 {first} 月檔')
    months = [os.path.basename(f)[:7] for f in files]
    for a, b in zip(months, months[1:]):
        y, m = int(a[:4]), int(a[5:7])
        nxt = f'{y + (m == 12):04d}-{m % 12 + 1:02d}'
        if b != nxt:
            raise Stop(2, f'日 K 複本月檔不連續（{a} 之後為 {b}）')
    for f in files:
        if os.path.islink(f) or os.path.realpath(f) != f:
            raise Stop(2, f'日 K 月檔不得為符號連結：{os.path.basename(f)}')
    return files


def read_daily(ctx, log):
    """本題專用日 K 複本（寫死 agents/c4a/forward/data/daily/）。只讀 2026-11 起月檔；每檔 sha256 須列於 MON 日 K 核可清單（B1；SHA256SUMS 不採信）。"""
    import pyarrow.parquet as pq
    approved, sig_sha = read_daily_signoffs(ctx)
    log.append(dict(path=rel(ctx.signoff_daily), sha256=sig_sha))
    td, z = set(), {}
    for f in daily_month_files(ctx):
        key = os.path.relpath(f, ctx.daily).replace(os.sep, '/')
        sha = sha256_file(f)
        if sha not in approved.get(key, ()):
            raise Stop(2, f'日 K 月檔 {key} 之 sha256 未列於 MON 日 K 核可清單（B1），拒跑')
        log.append(dict(path=rel(f), sha256=sha))
        t = pq.read_table(f, columns=DAILY_COLS)
        cols = {c: t.column(c).to_pylist() for c in DAILY_COLS}
        for i in range(t.num_rows):
            d = cols['date'][i]
            d = d.isoformat() if hasattr(d, 'isoformat') else str(d)
            if d < ANCHOR_DATE:
                continue
            if cols['market'][i] in MARKETS:
                td.add(d)
            if cols['code'][i] == CODE:
                if d in z:
                    raise Stop(3, f'日 K {d} 有多列 {CODE}')
                z[d] = (cols['market'][i], cols['close'][i], cols['price_basis'][i] or '')
    for d in td:
        iso(d, '日 K 日期')
    return sorted(td), z


def months_between(a, b):
    y, m = int(a[:4]), int(a[5:7])
    out = []
    while f'{y:04d}-{m:02d}' <= b[:7]:
        out.append(f'{y:04d}-{m:02d}')
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def read_twt49u(paths, last_day, log):
    sums = read_sums(paths['twt49u_sums'])
    log.append(dict(path=rel(paths['twt49u_sums']), sha256=sha256_file(paths['twt49u_sums'])))
    rows, cover = [], None
    for ym in months_between(ANCHOR_DATE, last_day):
        f = os.path.join(paths['twt49u'], ym[:4], ym + '.csv.gz')
        if not os.path.isfile(f):
            raise Stop(2, f'除息封存缺月檔 {rel(f)}')
        verified(f, sums, f'twse-exright/{ym[:4]}/{ym}.csv.gz', log)
        with gzip.open(f, 'rt', encoding='utf-8-sig', newline='') as fh:
            r = csv.DictReader(fh)
            if r.fieldnames != TWT_COLS:
                raise Stop(3, f'{rel(f)} 欄位不是 {",".join(TWT_COLS)}')
            for x in r:
                cover = max(cover or x['date'], x['date'])
                if x['code'] == CODE:
                    rows.append(x)
    return rows, cover


def read_reduce(paths, log):
    sums = read_sums(paths['reduce_sums'])
    log.append(dict(path=rel(paths['reduce_sums']), sha256=sha256_file(paths['reduce_sums'])))
    verified(paths['reduce'], sums, 'twse_reduce_events.csv', log)
    info = {}
    if os.path.isfile(paths['reduce_build']):
        log.append(dict(path=rel(paths['reduce_build']), sha256=sha256_file(paths['reduce_build'])))
        with open(paths['reduce_build'], encoding='utf-8') as fh:
            b = json.load(fh)
        info = dict(heads=b.get('heads'))
    with open(paths['reduce'], encoding='utf-8-sig', newline='') as fh:
        r = csv.DictReader(fh)
        if r.fieldnames != REDUCE_COLS:
            raise Stop(3, f'twse_reduce 欄位不是逐字 {",".join(REDUCE_COLS)}（D-100 m2）')
        allr = list(r)
    info['last_event_date'] = max((x['date'] for x in allr), default=None)
    info['n_rows'] = len(allr)
    return [x for x in allr if x['code'] == CODE], info


def read_snapshots(paths, lo, hi, log):
    """官方核對快照（只讀轉換檔；期間與 (lo, hi] 重疊者）。回傳 {種類: [(期間起, 期間迄, 0050 列)]}。"""
    out = {}
    for kind, key, cols in (('twt49u', 'snap_twt49u', TWT_COLS), ('twtauu', 'snap_twtauu', REDUCE_COLS)):
        out[kind] = []
        for f in sorted(glob.glob(os.path.join(paths[key], '*.csv'))):
            m = re.match(r'^(\d{4}-\d{2}-\d{2})_(\d{4}-\d{2}-\d{2})\.csv$', os.path.basename(f))
            if not m or m.group(2) <= lo or m.group(1) > hi:
                continue
            log.append(dict(path=rel(f), sha256=sha256_file(f)))
            with open(f, encoding='utf-8-sig', newline='') as fh:
                r = csv.DictReader(fh)
                if r.fieldnames != cols:
                    out[kind].append((m.group(1), m.group(2), None))
                    continue
                out[kind].append((m.group(1), m.group(2), [x for x in r if x['code'] == CODE]))
    return out


# ================================================================ 核心（純函式；合成測試直接用）
def compute(anchor_adj, anchor_line, td_overlap, up_td, z, divs, reduces):
    """回傳 dict(e50_lines, td_lines, halt_days, end, events, limit_checks)；違規 → Stop(3) 或 Stop(5)。
    anchor_adj：錨值 Decimal；td_overlap：trading_days.txt 自錨日起之原列文字；up_td：日 K 交易日（≥錨日）；
    z：日 K 之 0050 {日: (market, close float, price_basis)}；divs：U1 之 0050 列；reduces：U2 之 0050 列。"""
    td_end = td_overlap[-1]
    ov_up = [d for d in up_td if d <= td_end]
    if ov_up != [x.strip() for x in td_overlap]:
        raise Stop(3, f'日 K 交易日與 trading_days.txt 在 {ANCHOR_DATE}～{td_end} 不一致（重疊段須相同，1.5(b)）')
    all_td = [x.strip() for x in td_overlap] + [d for d in up_td if d > td_end]
    traded = {}
    for d in all_td:
        r = z.get(d)
        if r is None or r[2] == HALT_BASIS:
            continue
        mk, cl, basis = r
        if mk != 'twse' or basis != '':
            raise Stop(3, f'日 K {d} {CODE} 市場別或 price_basis 非預期（{mk!r}／{basis!r}）')
        traded[d] = close_dec(cl, f'日 K {d} {CODE}')
    extra = sorted(set(z) - set(all_td))
    if extra:
        raise Stop(3, f'日 K {CODE} 有非交易日列 {extra[0]}')
    if ANCHOR_DATE not in traded:
        raise Stop(3, f'日 K {ANCHOR_DATE} 無 {CODE} 成交（錨日須有成交）')
    tdays = [d for d in all_td if d in traded]
    end = tdays[-1]
    td_cut = max(end, td_end)
    td_lines = [x for x in td_overlap] + [d for d in all_td if td_end < d <= td_cut]
    halt_days = [d for d in all_td if ANCHOR_DATE < d <= end and d not in traded]
    all_set = set(all_td)

    def eff_day(d):
        nx = [t for t in tdays if t >= d]
        return nx[0] if nx else None

    # U1 除息（只取 錨日 < 除息交易日 ≤ end）
    ev = dict(dividends=[], reduces=[], after_end=[])
    div_at, seen = {}, set()
    for x in sorted(divs, key=lambda r: r['date']):
        d = iso(x['date'], 'twt49u')
        if d <= ANCHOR_DATE:
            continue
        if d > end:
            ev['after_end'].append(dict(kind='除息', date=d)); continue
        if d in seen:
            raise Stop(3, f'twt49u {d} {CODE} 有多列')
        seen.add(d)
        if x['type'] != DIV_TYPE:
            raise Stop(3, f'twt49u {d} {CODE} 種類為「{x["type"]}」，非現金息（無法依 1.5(c) 處理）')
        if d not in all_set:
            raise Stop(3, f'twt49u {d} {CODE} 除息交易日不是市場交易日')
        v = dec(x['value'], f'twt49u {d} 息值')
        t = eff_day(d)
        div_at.setdefault(t, []).append((d, v))
        ev['dividends'].append(dict(ex_date=d, effective=t, value=x['value'], merged_from_halt=(d != t)))
    # U2 減資／面額變更
    red_at = {}
    for x in sorted(reduces, key=lambda r: r['date']):
        d = iso(x['date'], 'twse_reduce')
        if d <= ANCHOR_DATE:
            continue
        t = eff_day(d)
        if t is None:
            ev['after_end'].append(dict(kind='股權變動', date=d)); continue
        if t in red_at:
            raise Stop(3, f'twse_reduce {CODE} 同一生效日 {t} 有多筆')
        red_at[t] = x
    # 遞推
    lines, prev_d, prev_adj = [], ANCHOR_DATE, anchor_adj
    for t in tdays[1:]:
        c_t, c_p = traded[t], traded[prev_d]
        dv = sum((v for _, v in div_at.get(t, [])), Decimal(0))
        if t in red_at:
            x = red_at[t]
            if x['reason'] != PARVALUE:
                raise Stop(3, f'twse_reduce {x["date"]} {CODE} reason「{x["reason"]}」非「{PARVALUE}」→ 未完成（D-098 ①、D-099 ⑶）')
            if t in div_at:
                raise Stop(3, f'股權變動生效日 {t} 同日有息值（含停牌期間除息併入，D-099 ⑵）→ 未完成')
            pc, R = dec(x['prev_close'], 'twse_reduce prev_close'), dec(x['ref_price'], 'twse_reduce ref_price')
            ratio = CTX.divide(pc, R)
            cands = [(Decimal(i), Decimal(i), f'{i}') for i in range(1, N_MAX + 1)] + \
                    [(CTX.divide(Decimal(1), Decimal(i)), Decimal(i), f'1/{i}') for i in range(2, N_MAX + 1)]
            dist = sorted((abs(CTX.subtract(ratio, c[0])), j) for j, c in enumerate(cands))
            if dist[0][0] == dist[1][0]:
                raise Stop(3, f'股權變動 {t}：比值同時最接近兩個 n → 未完成')
            nval, m_, ntxt = cands[dist[0][1]]
            refn = CTX.multiply(R, m_) if '/' not in ntxt else CTX.divide(R, m_)          # ref_price×n
            if abs(CTX.subtract(refn, pc)) > tick(pc):
                raise Stop(3, f'股權變動 {t}：|ref_price×n − prev_close| 超過一個升降單位（n＝{ntxt}）→ 未完成（D-100 B1）')
            k = CTX.divide(Decimal(1), m_) if '/' not in ntxt else m_                      # k＝1÷n
            C, D_old, D_new = Decimal(0), Decimal(0), Decimal(0)                            # D-101 ⑵；同日有息已排除
            num = CTX.add(CTX.add(c_t, CTX.multiply(k, D_old)), D_new)
            den = CTX.add(R, CTX.multiply(k, C))
            adj = q10(CTX.divide(CTX.multiply(prev_adj, num), den))
            ev['reduces'].append(dict(date=x['date'], effective=t, reason=x['reason'], n=ntxt, k=str(k)))
        else:
            adj = q10(CTX.divide(CTX.multiply(prev_adj, CTX.add(c_t, dv)), c_p))
        s = format(adj, 'f')
        if not re.match(r'^\d+\.\d{10}$', s) or adj <= 0:
            raise Stop(3, f'{t} 指數值格式異常')
        lines.append(f'{t},{s}')
        prev_d, prev_adj = t, Decimal(s)
    # 1.5(d) 漲跌幅檢查
    pos = {d: i for i, d in enumerate(all_td)}
    viol, exempt, mmax = [], [], 0
    for a, b in zip(tdays, tdays[1:]):
        m = pos[b] - pos[a]
        mmax = max(mmax, m)
        r = CTX.subtract(CTX.divide(traded[b], traded[a]), Decimal(1))
        up = CTX.subtract(CTX.power(CTX.add(Decimal(1), L_LIMIT), m), Decimal(1))
        dn = CTX.subtract(Decimal(1), CTX.power(CTX.subtract(Decimal(1), L_LIMIT), m))
        if r > up or r < -dn:
            if b in div_at or b in red_at:
                exempt.append(dict(date=b, m=m))
            else:
                viol.append(dict(date=b, m=m))
    if viol:
        raise Stop(5, '漲跌幅超限且無對應股權變動公告 → 該版不可用（1.5(d)）：' + '、'.join(f'{v["date"]}(m={v["m"]})' for v in viol))
    return dict(e50_lines=[anchor_line] + lines, td_lines=td_lines, halt_days=halt_days, end=end, events=ev,
                trailing_halts=[d for d in all_td if d > end],
                limit_checks=dict(pairs=len(tdays) - 1, max_m=mmax, exceeded_with_announcement=exempt))


def snapshot_diffs(snaps, divs, reduces, end):
    """官方快照 vs U1／U2（只記錄，不判定）：快照期間內、錨日後 0050 列之差異。"""
    out = []
    for kind, base, key in (('twt49u', divs, ('date', 'value', 'type')), ('twtauu', reduces, ('date', 'prev_close', 'ref_price', 'reason'))):
        for lo, hi, rows in snaps.get(kind, []):
            if rows is None:
                out.append(dict(kind=kind, period=f'{lo}_{hi}', diff='表頭不符')); continue
            a_lo, a_hi = max(lo, ANCHOR_DATE), min(hi, end)
            s = {tuple(x[k] for k in key) for x in rows if a_lo < x['date'] <= a_hi}
            b = {tuple(x[k] for k in key) for x in base if a_lo < x['date'] <= a_hi}
            if kind == 'twtauu':                                                  # TWTAUU 不含面額變更
                b = {x for x in b if x[3] != PARVALUE}
            if s != b:
                out.append(dict(kind=kind, period=f'{lo}_{hi}', only_snapshot=sorted(s - b), only_archive=sorted(b - s)))
    return out


# ================================================================ 主流程
def check_benchlib(module=None):
    """n16：benchmark/benchlib.py 須為實體檔且 sha256＝BENCHLIB_SHA；給 module 時另核其 __file__ 即該檔；m3：benchmark/__pycache__ 不得存在。不符 → Stop(2)。"""
    p = BENCHLIB_PATH
    if os.path.lexists(os.path.join(os.path.dirname(p), '__pycache__')):           # m3：benchmark/__pycache__ 存在（含懸空連結）→ 拒跑
        raise Stop(2, 'benchmark/__pycache__ 存在（可能載入未核准之位元組碼），拒跑（m3、n18）')
    if os.path.islink(p) or not os.path.isfile(p) or sha256_file(p) != BENCHLIB_SHA:
        raise Stop(2, f'benchmark/benchlib.py 不存在、為符號連結或 sha256 ≠ 鎖定值 {BENCHLIB_SHA[:12]}…，拒跑（n16、PREREG 1.1）')
    if module is not None:
        f = getattr(module, '__file__', None)
        if not f or os.path.realpath(f) != os.path.realpath(p) or sha256_file(f) != BENCHLIB_SHA:
            raise Stop(2, '已載入之 benchlib 模組不是鎖定之 benchmark/benchlib.py，拒跑（n16）')
    return BENCHLIB_SHA


def gate(ctx):
    """B1：與引擎、抓取程式相同之核准閘門（c4a_fetch.gate_verify）＋設定檔口徑（spec_gate，m8）。不符 → Stop(2)。"""
    try:
        ap = F.gate_verify(ctx.root, ctx.mode, F.E50_REL, os.path.abspath(__file__))
        sg = F.spec_gate(ctx.root, ctx.mode, ap['listed'])                        # P5（m10）：傳 ctx.mode；P1 定版列 config sha 對核准檔
    except F.Refuse as e:
        raise Stop(2, f'未核准或核准不符，拒跑：{e}')
    return dict(approval_sha256=ap['approval_sha256'], decisions_row=ap['decisions_row'], approval_class=ap['approval_class'],
                prereg_sha256=ap['prereg_sha256'], src_naming_sha256=ap['src_naming_sha256'],
                code_sha256=ap['listed'][F.E50_REL], spec=sg['spec'], approval_mode=ctx.mode)


def run(ctx, now=None):
    """產生一版 E50。ctx＝Ctx()（正式）或 Ctx(test_root)（測試）；沒有任何路徑參數（B1）。先過核准閘門，未核准不讀上游、不寫檔。"""
    if not isinstance(ctx, Ctx):
        raise Stop(2, 'ctx 須為 Ctx')
    G = gate(ctx)
    check_benchlib()                                                              # n16：未讀上游、未寫檔前先核
    p, out, daily = ctx.paths, ctx.out, ctx.daily
    if under(out, ctx.raw) or under(out, RAW):
        raise Stop(2, '輸出不得在 raw/ 底下（1.5(a)）')
    if ctx.mode == F.MODE_TEST and under(out, ROOT):
        raise Stop(2, '測試模式不得寫入 repo')
    ts = (now or dt.datetime.now(dt.timezone.utc)).strftime('%Y%m%dT%H%M%SZ')
    names = dict(e50=f'{ts}_e50_ext.csv', td=f'{ts}_trading_days_ext.txt', man=f'{ts}_MANIFEST_D_C4A.json', src=f'{ts}_e50_ext_sources.json')
    for n in names.values():
        if os.path.exists(os.path.join(out, n)):
            raise Stop(2, f'不得覆寫既有檔 {n}')
    log = []
    A = read_anchor()
    up_td, z = read_daily(ctx, log)
    last_day = up_td[-1] if up_td else ANCHOR_DATE
    if last_day < A['td_overlap'][-1]:
        raise Stop(2, f'日 K 複本只到 {last_day}，未涵蓋 trading_days.txt 末日 {A["td_overlap"][-1]}')
    divs, div_cover = read_twt49u(p, last_day, log)
    reds, red_info = read_reduce(p, log)
    R = compute(A['anchor_adj'], A['anchor_line'], A['td_overlap'], up_td, z, divs, reds)
    snaps = read_snapshots(p, ANCHOR_DATE, R['end'], log)
    # 寫檔（新檔、不覆寫）
    os.makedirs(out, exist_ok=True)
    fp = {k: os.path.join(out, n) for k, n in names.items()}
    written = []

    def put(key, data):
        tmp = fp[key] + '.tmp'
        with open(tmp, 'xb') as fh:
            fh.write(data)
        if os.path.exists(fp[key]):
            os.remove(tmp); raise Stop(2, f'不得覆寫既有檔 {names[key]}')
        os.replace(tmp, fp[key]); written.append(fp[key])

    try:
        e50_txt = (A['header'] + '\n' + '\n'.join(R['e50_lines']) + '\n').encode('utf-8')
        td_txt = ('\n'.join(R['td_lines']) + '\n').encode('utf-8')
        put('e50', e50_txt); put('td', td_txt)
        man = dict(version=(f'C4A-E50-{ts}' if ctx.mode == F.MODE_PROD else f'C4A-E50-TEST-{ts}'),
                   e50=dict(path=rel(fp['e50']), sha256=hashlib.sha256(e50_txt).hexdigest()),
                   trading_days=dict(path=rel(fp['td']), sha256=hashlib.sha256(td_txt).hexdigest()),
                   halt_days=R['halt_days'])
        assert list(man) == MANIFEST_KEYS
        put('man', (json.dumps(man, ensure_ascii=False, indent=1) + '\n').encode('utf-8'))
        # benchlib v1.5 load_extension 實際載入
        sys.path.insert(0, os.path.join(ROOT, 'benchmark'))
        try:
            import benchlib
        finally:
            sys.path.pop(0)
        check_benchlib(benchlib)                                                  # n16：載入後核對模組來源與 sha（失敗則刪除已寫檔）
        try:
            X = benchlib.load_extension(fp['man'])
        except Exception as e:                                                    # noqa: BLE001（任何載入錯誤皆＝該版不可用）
            raise Stop(4, f'benchlib.load_extension 載入失敗：{type(e).__name__} {e}')
        got = [(str(d.date()), v) for d, v in X['e50_rows']]
        want = [(ln.split(',')[0], float(ln.split(',')[1])) for ln in R['e50_lines'][1:]]
        if got != want or [str(h.date()) for h in X['halt_days']] != R['halt_days'] \
                or [str(d.date()) for d in X['td_days']] != [d for d in R['td_lines'] if d > A['td_overlap'][-1]]:
            raise Stop(4, 'load_extension 載入內容與本程式輸出不一致')
        src = dict(program=dict(path=rel(__file__), sha256=sha256_file(__file__)),
                   run_utc=ts, version=man['version'], manifest=dict(path=rel(fp['man']), sha256=sha256_file(fp['man'])),
                   approval=G, approval_mode=ctx.mode,
                   daily_dir=rel(daily), daily_note='本題專用日 K 複本（D-106 ⑧）；各月檔 sha 經 MON 日 K 核可清單核對（B1）',
                   inputs=A['inputs'] + log,
                   coverage=dict(daily_last_day=last_day, twt49u_last_row_date=div_cover, twse_reduce=red_info,
                                 snapshots={k: [f'{lo}_{hi}' for lo, hi, _ in v] for k, v in snaps.items()}),
                   output=dict(e50_rows_total=len(R['e50_lines']), e50_first=ANCHOR_DATE, e50_last=R['end'],
                               td_rows=len(R['td_lines']), td_last=R['td_lines'][-1], halt_days=R['halt_days'],
                               trailing_halts_not_listed=R['trailing_halts']),
                   events=R['events'], limit_check=R['limit_checks'],
                   snapshot_check=snapshot_diffs(snaps, divs, reds, R['end']),
                   load_extension=X['info'])
        put('src', (json.dumps(src, ensure_ascii=False, indent=1, sort_keys=True) + '\n').encode('utf-8'))
    except BaseException:
        for f in written:
            try:
                os.remove(f)
            except OSError:
                pass
        raise
    return dict(files=fp, rows=len(R['e50_lines']), end=R['end'], td_rows=len(R['td_lines']), halt_days=R['halt_days'],
                sha=dict(e50=man['e50']['sha256'], td=man['trading_days']['sha256'], man=sha256_file(fp['man'])),
                snapshot_diffs=len(src['snapshot_check']))


def daily_check(ctx, by, now=None):
    """MON 工具：列出日 K 複本 2026-11 起各月檔 sha 與建議簽核行（不讀內容、不印價格、不寫任何檔）。"""
    if not re.fullmatch(r'MON[-A-Za-z0-9]{1,40}', by or ''):
        raise Stop(2, '--by 須為 MON 稽核代號')
    u = (now or dt.datetime.now(dt.timezone.utc)).strftime('%Y-%m-%dT%H:%M:%SZ')
    return ['DAILY-SIGNOFF %s %s %s %s' % (u, by, sha256_file(f), os.path.relpath(f, ctx.daily).replace(os.sep, '/'))
            for f in daily_month_files(ctx)]


def main(argv=None):
    """正式 CLI：只有 run 與 daily-check；不接受任何路徑參數（B1）。"""
    ap = argparse.ArgumentParser(description='C4-A 0050 延伸檔（PREREG v1.7 1.5）；路徑寫死、核准後才可執行')
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('run')
    a1 = sub.add_parser('daily-check'); a1.add_argument('--by', required=True)
    a = ap.parse_args(argv)
    try:
        ctx = Ctx()
        if a.cmd == 'daily-check':
            for ln in daily_check(ctx, a.by):
                print(ln)
            print(f'# 請 MON 核對後本人追加至 {F.SIGNOFF_DAILY_REL}（本程式不寫該檔）')
            return 0
        r = run(ctx)
        print(f'written e50_ext rows {r["rows"]}（含錨列） last {r["end"]}；trading_days_ext rows {r["td_rows"]}；halt_days {len(r["halt_days"])}；'
              f'snapshot diffs {r["snapshot_diffs"]}')
        for k, v in r['sha'].items():
            print(f'  sha256 {k} {v}')
        return 0
    except Stop as e:
        print(f'停止（{e.code}）：{e}'); return e.code
    except (OSError, KeyError, ValueError, ImportError) as e:
        print('錯誤：', type(e).__name__, str(e)[:300]); return 1


if __name__ == '__main__':
    sys.exit(main())
