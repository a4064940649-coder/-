#!/usr/bin/env python3
"""C4-A T1 引擎：simulate_fx（0050＋新台幣現金＋美元現金）與 7.1 序列匯出。

依據：agents/c4a/PREREG_v1.7_DRAFT.txt（草稿；路徑與 sha256 見 c4a_fetch.PREREG_REL／PREREG_SHA256，每次執行實際核對，m6）4.0、R-01～R-11、4.1、5.1、5.2、6.1、7.1、12.1、13.3；
      DECISIONS D-092～D-107。核准機制比照 D-071～D-073（C4-B）：路徑寫死、無依資料型別的豁免；正式核准與規格判定與 c4a_fetch.py、c4a_e50_ext.py
      共用 c4a_fetch.gate_verify／spec_gate（D-107 n9、m8、B2）。
一律 python3 -I -B 執行。不連網、不呼叫 git、不寫 raw/；本檔只有 append_freeze() 會寫檔（agents/c4a/FREEZE_C4A.txt，只限正式核准模式）。

引擎（4.1，逐字）：
  simulate_fx(IDX, C, TRADED, rf, S, ru, targets, lag＝1, t0, capital＝1e7, cost_mult＝1.0, c_fx＝0.0020)；U0 時 ru≡0。
  狀態 NAV、x（0050 占比）、u（美元占比）。t＞t0：E＝NAV·x·(C[t]/C[t−1])；K＝NAV·(1−x−u)·(1＋rf[t])；
    u＝0 → U＝0，不讀 S；u＞0 → U＝NAV·u·(1＋ru[t])·S[t]/S[t−1]；NAV＝E＋K＋U；x＝E/NAV；u＝U/NAV。
  成交日：c＝etf_trade_cost(|w−x|·NAV, sign(w−x), mult＝cost_mult)＋cost_mult·c_fx·|q−u|·NAV；NAV−＝c；x＝w；u＝q。
  實作註記（不改規則）：E 以 benchlib_v14.simulate 相同的浮點運算順序 NAV*x*(1+re[t])、re＝C[t]/C[t−1]−1 計算，
    數學上等於 NAV·x·(C[t]/C[t−1])；如此 q≡0 時才能與 benchlib_v14.b_vol(D, 0.15)['nav'] 逐位元相同（4.1 驗收條件）。
  targets＝{判斷日位置 d: (w, q)}；w、q 皆 NaN → 該判斷日不調整（R-01）；只有一個 NaN → 拒跑（輸入與 R-01 不合）。
  判斷日 d 收盤決定，d＋lag 收盤成交，0050 停牌則整筆（含換匯）順延到下一個 0050 成交日（R-03；與 benchlib simulate 同）。
  R-05：S 為 7232「NTD/USD」第 t 個市場交易日當日值（NaN＝該日無值）；無值 → 用市場日曆上最近一個較早的有值日（只影響估值）。
    在評估窗 (t0, T−1] 內：任一日「連續無值」（含窗前延續之無值日）＞5 個市場交易日，或無值日數 ＞ 窗日數 1% →「未完成（輸入不符）」。
    S 只在 u＞0（讀 S[t]、S[t−1]）或成交日 q＞0（讀 S[t]）時讀取；需要讀而回補後仍無值 →「未完成（輸入不符）」。
  R-06（U1）：見 build_ru()。U0：run_cell 一律傳 ru＝None（≡0）；U0 時呼叫端給 cmt → 拒跑（m8(b)）。simulate_fx 只接受 ru＝None 或長度 T 之有限陣列。
序列匯出（7.1）：export_series()；凍結列 append_freeze()（只追加；正式核准模式才可寫）。
"""
import hashlib, json, math, os, re, sys, tempfile, datetime as _dt

# m3（MON_AUDIT_C1、D-118 ②）：任何 import（含 numpy、pandas、c4a_fetch、benchlib_v14、benchlib）之前，令位元組碼快取指向不可能存在之路徑，
# 旁邊之 __pycache__（含偽造 .pyc）一律不讀、不寫；值須＝c4a_fetch.PYCACHE_PREFIX（閘門 gate_check_pycache 核對）。
PYCACHE_PREFIX = '/dev/null/c4a_no_pycache'
sys.dont_write_bytecode = True
sys.pycache_prefix = PYCACHE_PREFIX

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
C4A = os.path.dirname(os.path.dirname(HERE))                         # agents/c4a
ROOT = os.path.abspath(os.path.join(C4A, '..', '..'))                 # research/tw_stock_selection
sys.path.insert(0, HERE)
import c4a_fetch as F            # noqa: E402  共用核准閘門、REQUIRED_LISTED、PREREG、BASE_MONTH、MANIFEST_FX 拼接（n9、m1、m6、m8）
sys.path.insert(0, os.path.join(ROOT, 'benchmark'))

PREREG_REL, PREREG_SHA256 = F.PREREG_REL, F.PREREG_SHA256           # m6：定版後於 c4a_fetch.py 改為定版檔與定版 sha
ENGINE_REL = F.ENGINE_REL
APPROVAL_REL = 'agents/c4a/CODE_C4A.sha256'                           # 4.1、13.3：寫死
APPROVAL_PATH = os.path.join(ROOT, APPROVAL_REL)
CONFIG_REL = 'agents/c4a/forward/config.json'                         # 1.4(b)：treasury_enabled（false＝U0、true＝U1）
CONFIG_PATH = os.path.join(ROOT, CONFIG_REL)
FREEZE_PATH = os.path.join(C4A, 'FREEZE_C4A.txt')                     # 7.1：寫死
DECISIONS_PATH = os.path.join(ROOT, 'governance', 'DECISIONS.md')
PIN_NAME = 'approval_pin.txt'                                         # 比照 D-072 N2：純文字資料，只讀不執行
MODE_PROD, MODE_TEST = 'production', 'test'

# PREREG 1.1／1.2 鎖定檔（正式模式每次執行前核對；不符即停止，1.2(c)）
LOCKED = {
    'benchmark/benchlib_v14.py': '9a2ff4711210e306e74be022955cdf2d34504023cddbb43fefa2718f7cdaf900',
    'benchmark/benchlib.py': '063fab08d449c3b2c93905f7997e8a32e6512e9248cb2074f0e1cb42b2ed71e9',
}
LOCKED_DATA = {
    'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv': '54b94cda4e9aaf96b209b2e1568c20c0e56f57eb809222391b128f39f4c5e4e7',
    'raw/ext_ownership/trading_days.txt': 'eb1b083c4bcda7b30398651bc9fd34e302c7095360e05ae7acdd6a14035e1738',
    'raw/ext_macro/cbc/10359_五大銀行存放款利率歷史月資料/A13Rate.csv.gz': '9b5fbc55ac21b950b44912ee553326ba94f9175e382a36cad5173829ff82baba',
}
FX_7232_REL = 'raw/ext_macro/cbc/7232_銀行間市場新臺幣對美元收盤匯率/FTDOpenData015.csv.gz'
FX_7232_SHA = '7e68e47f01afcf8230d965889c48bf0ed11b88a4e8655c5a4e40faf18338da84'      # 1.2
FX_7232_HEADER = '日期,NTD/USD'
PAR_YIELD_CONCAT_SHA = '8d2f4d8148f4516ac5c464230432bfe561072af57f4f5349d37aed3a6417071f'   # 1.2（只限 U1）：par_yield_2007～2026 依年序串接
PAR_YIELD_YEARS = tuple(range(2007, 2027))
CMT_COL = '3 Mo'

# 參數（寫死）
CAPITAL, LAG = 1e7, 1
TARGET_VOL = 0.15                    # R-01
C_FX = 0.0020                        # R-07（D-092 ②）
USD_SPREAD = 0.75                    # R-06（百分點）
FX_MAX_GAP = 5                       # R-05：連續無值 ＞5 個市場交易日 → 未完成
FX_MAX_MISS_FRAC = 0.01              # R-05：評估窗內 ＞1% 的日數無值 → 未完成
CMT_MAX_GAP_DAYS = 10                # R-06：τ 與 IDX[t−1] 差 ＞10 個日曆天 → 未完成
ST_INCOMPLETE = '未完成（輸入不符）'

D_BASE, D_END, D_N = '2007-12-31', '2026-11-20', 4637                 # 第六節、6.1
BASE_MONTH = F.BASE_MONTH                                             # 0.3、15.2；三支程式共用寫死常數（m8(c)；順延時改 c4a_fetch.BASE_MONTH 並重新核准）
F_EVAL_DATES = ('2027-12-31', '2028-12-31', '2029-12-31', '2030-12-31')   # 7.9
CELLS = ('A1', 'A2', 'A3')                                            # 5.1
SPECS = ('U0', 'U1')
VARIANTS = {   # 5.2：main＝判定序列；其餘只報告（N_upper），只跑 A1
    'main': dict(cost_mult=1.0, specs=('U0', 'U1')),
    'cost2': dict(cost_mult=2.0, specs=('U0', 'U1')),            # 0050 成本與 c_fx 同乘 2
    'usd_nospread': dict(cost_mult=1.0, specs=('U1',)),          # R_usd＝CMT3M／100
    'usd_zero': dict(cost_mult=1.0, specs=('U1',)),              # 美元利率＝0
}


class Refuse(RuntimeError):
    """拒跑：核准、鎖定檔、參數或輸入結構與 PREREG 不符。"""


class Incomplete(RuntimeError):
    """「未完成（輸入不符）」（12.1）；info 帶原因與計數，對外一律視同未達標。"""
    def __init__(self, msg, info=None):
        super().__init__('%s：%s' % (ST_INCOMPLETE, msg)); self.info = info or {}


# ================================================================ 小工具
def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def _under(child, parent):
    return os.path.commonpath([child, parent]) == parent


def tmp_root_ok():
    """比照 D-072 N1：暫存根（realpath）不得是 /、repo（ROOT）本身、ROOT 的上層，或位於 ROOT 內。"""
    t = os.path.realpath(tempfile.gettempdir()); r = os.path.realpath(ROOT)
    return t != os.path.dirname(t) and not _under(r, t) and not _under(t, r)


def in_tmp(path):
    if not path or not tmp_root_ok():
        return False
    t = os.path.realpath(tempfile.gettempdir()); p = os.path.realpath(path)
    return _under(p, t) and p != t and not _under(p, os.path.realpath(ROOT))


def verify_locks(with_data=False, fx=False):
    items = dict(LOCKED)
    if with_data:
        items.update(LOCKED_DATA)
    if fx:
        items[FX_7232_REL] = FX_7232_SHA
    for rel, sha in items.items():
        got = sha256_file(os.path.join(ROOT, rel))
        if got != sha:
            raise Refuse('%s sha256 %s ≠ 所鎖 %s（PREREG 1.2(c)：不符即停止）' % (rel, got, sha))


verify_locks()
import benchlib_v14 as B14      # noqa: E402  （所鎖規則：w、成本、simulate 對照）
import benchlib as B15          # noqa: E402  （series_sha256、F 段 Data(ext)）


# ================================================================ 核准（比照 D-071～D-073；共用 c4a_fetch 閘門，n9）
def _load_pin(code_dir=HERE):
    return F.gate_load_pin(os.path.join(code_dir, PIN_NAME))


def check_decisions_approval(pin, pin_sha, path=None, mode=MODE_PROD):
    """核定列判定（c4a_fetch.gate_check_decisions；P7～P9、D-116 ①②）：回核定列 D 編號。mode 預設正式（取嚴；正式模式另做位置與 P9 核對）。"""
    try:
        dec = path or DECISIONS_PATH
        return F.gate_check_decisions(dec, pin, pin_sha, mode, F.tf_row(dec))['did']
    except F.Refuse as e:
        raise Refuse(str(e))


def parse_approval_file(raw):
    """核准檔嚴格格式（c4a_fetch.parse_approval_file）：須列 REQUIRED_LISTED 九檔（n9、13.3）。"""
    try:
        return F.parse_approval_file(raw)
    except F.Refuse as e:
        raise Refuse(str(e))


def check_prereg():
    """m6：PREREG 檔 sha＝PREREG_SHA256（每次執行核對；正式與測試模式皆同，只讀 repo 內 PREREG）。"""
    try:
        return F.gate_check_prereg(ROOT)
    except F.Refuse as e:
        raise Refuse(str(e))


def check_src_naming(listed):
    """P12：SRC_NAMING_15_1_0.txt 實際 sha 與核准檔該行皆須＝c4a_fetch.SRC_NAMING_SHA256（測試模式亦核對 repo 實檔）。"""
    try:
        return F.gate_check_src_naming(ROOT, listed)
    except F.Refuse as e:
        raise Refuse(str(e))


def verify_approval(approval_path=None, approval_sha=None, data_paths=()):
    """回 (核准檔 sha256, 模式, 核准檔所列 {相對路徑: sha})（gate_approval 之前三項；不含核定列資訊）。"""
    g = gate_approval(approval_path, approval_sha, data_paths)
    return g['approval_sha256'], g['mode'], g['listed']


def gate_approval(approval_path=None, approval_sha=None, data_paths=()):
    """回 dict(approval_sha256, mode, listed, decisions_row, approval_class)。
    m2（MON_AUDIT_C1、D-118 ②）：P11 之核定列 D 編號與類別由本次核准之回傳值明確傳給 run_cell／append_freeze，不經模組全域狀態。
    正式模式：c4a_fetch.gate_verify（路徑寫死＋pin＋DECISIONS 核定列〔P7～P9〕＋必列九檔＋執行中程式即 ENGINE_REL〔n1〕＋PREREG sha〔m6〕＋SRC_NAMING〔P12〕）。
    測試模式（approval_path 與 approval_sha 同時給）：核准檔與 data_paths 全部須在系統暫存目錄內、不在 repo 內，且不得為正式核准檔；所列各檔對 repo 實檔核對；PREREG sha 同樣核對。"""
    if approval_path is None and approval_sha is None:
        try:
            g = F.gate_verify(ROOT, MODE_PROD, ENGINE_REL, os.path.abspath(__file__))
        except F.Refuse as e:
            raise Refuse(str(e))
        return dict(approval_sha256=g['approval_sha256'], mode=MODE_PROD, listed=g['listed'],
                    decisions_row=g['decisions_row'], approval_class=g['approval_class'])
    if not (approval_path and approval_sha):
        raise Refuse('測試核准須同時給 approval_path 與 approval_sha')
    try:
        F.gate_check_pycache(ROOT, os.path.abspath(__file__))                     # n18：測試模式亦核（正式模式由 gate_verify 核）
    except F.Refuse as e:
        raise Refuse(str(e))
    if not tmp_root_ok():
        raise Refuse('暫存根不合格（/、repo 本身、repo 上層或在 repo 內），不得使用測試核准')
    for p in [approval_path] + [x for x in data_paths if x is not None]:
        if os.path.realpath(p) in (os.path.realpath(APPROVAL_PATH), os.path.realpath(DECISIONS_PATH), os.path.realpath(CONFIG_PATH)):
            raise Refuse('測試模式不得使用正式核准檔、設定檔或 DECISIONS：%s' % p)
        if not in_tmp(p):
            raise Refuse('測試核准的核准檔與輸入檔須在系統暫存目錄內、且不在 repo 內：%s' % p)
    if not os.path.isfile(approval_path):
        raise Refuse('核准檔 %s 不存在，拒跑' % approval_path)
    with open(approval_path, 'rb') as f:
        raw = f.read()
    got = hashlib.sha256(raw).hexdigest()
    if got != approval_sha:
        raise Refuse('核准檔 sha256 %s ≠ 核定值 %s，拒跑' % (got, approval_sha))
    listed = parse_approval_file(raw)
    for rel, sha in listed.items():
        p = os.path.join(ROOT, rel)
        if not os.path.isfile(p) or sha256_file(p) != sha:
            raise Refuse('%s 不存在或 sha256 與核准檔不符（程式或設定已改動），拒跑' % rel)
    check_prereg()
    check_src_naming(listed)
    return dict(approval_sha256=got, mode=MODE_TEST, listed=listed, decisions_row=None, approval_class='test')


def spec_from_config(listed, mode):
    """4.0／1.4(b)：正式模式規格只由核准過的 config.json 決定；與抓取程式同一口徑（c4a_fetch.spec_gate：整檔只准一鍵、
    U1 須產品擁有者 OWNER-APPROVAL 列早於 T_F〔B2〕、定版列所記「美元腿：U0／U1」與 config sha 須一致〔P1〕）。
    P5（m10）：mode 由呼叫端傳入；正式模式要求 T_F 列存在。"""
    if CONFIG_REL not in listed:
        raise Refuse('核准檔未列 %s（13.3：核准檔含 config.json sha），拒跑' % CONFIG_REL)
    try:
        return F.spec_gate(ROOT, mode, listed)['spec']
    except F.Refuse as e:
        raise Refuse(str(e))


# ================================================================ 輸入
def load_fx_7232(path=None, expect_sha=FX_7232_SHA):
    """7232 FTDOpenData015.csv.gz → pd.Series（日期 → float64）。R-05：十進位字串讀入後轉 float64。
    表頭須逐字「日期,NTD/USD」（可有 UTF-8 BOM）；日期 YYYYMMDD 嚴格遞增；值為十進位字串（空白＝該日無值）；其他一律 Refuse。"""
    import gzip
    path = path or os.path.join(ROOT, FX_7232_REL)
    if expect_sha is not None and sha256_file(path) != expect_sha:
        raise Refuse('7232 匯率檔 sha256 與 1.2 鎖定值不符，拒跑')
    with gzip.open(path, 'rb') as f:
        txt = f.read().decode('utf-8-sig')
    lines = [ln for ln in txt.replace('\r\n', '\n').split('\n') if ln != '']
    if not lines or lines[0] != FX_7232_HEADER:
        raise Incomplete('7232 表頭不符（格式不符）')
    ds, vs = [], []
    for ln in lines[1:]:
        p = ln.split(',')
        if len(p) != 2 or not re.fullmatch(r'\d{8}', p[0]):
            raise Incomplete('7232 列格式不符：%r' % ln)
        d = _dt.date(int(p[0][:4]), int(p[0][4:6]), int(p[0][6:]))
        v = p[1].strip()
        if v == '':
            val = np.nan
        elif re.fullmatch(r'\d+(\.\d+)?', v):
            val = float(v)
        else:
            raise Incomplete('7232 值格式不符：%r' % ln)
        ds.append(pd.Timestamp(d)); vs.append(val)
    s = pd.Series(vs, index=pd.DatetimeIndex(ds), dtype=float)
    if not s.index.is_monotonic_increasing or s.index.has_duplicates:
        raise Incomplete('7232 日期未遞增或重複')
    return s


def align_fx(IDX, fx):
    """匯率序列 → 市場日曆上的當日值陣列（無值＝NaN；不回補，回補在 simulate_fx 內依 R-05 進行）。"""
    fx = pd.Series(fx, dtype=float)
    return fx.reindex(pd.DatetimeIndex(IDX)).to_numpy(float)


def parse_par_yield_csv(raw):
    """美國財政部 par yield CSV（只限 U1）→ pd.Series（美國日期 → 「3 Mo」值，百分點；空白＝NaN）。
    表頭須含 Date 與「3 Mo」欄（欄名改變 → 未完成，12.1）；日期 MM/DD/YYYY 或 YYYY-MM-DD；各列欄數須等於表頭欄數。
    日期口徑與 c4a_fetch.parse_unit('F4') 相同（D-107 B3）：解析後依日期排序、無重複（實檔為新到舊）。測試只以實檔表頭與日期欄＋合成數值驗證。"""
    import csv, io
    txt = raw.decode('utf-8-sig') if isinstance(raw, bytes) else raw
    rd = list(csv.reader(io.StringIO(txt)))
    if not rd:
        raise Incomplete('par yield 檔為空')
    hdr = [h.strip() for h in rd[0]]
    if 'Date' not in hdr or hdr.count(CMT_COL) != 1:
        raise Incomplete('par yield 表頭無 Date 或「3 Mo」欄（欄名改變，12.1）')
    i_d, i_v = hdr.index('Date'), hdr.index(CMT_COL)
    out = {}
    for row in rd[1:]:
        if not row or all(not c.strip() for c in row):
            continue
        if len(row) != len(hdr):
            raise Incomplete('par yield 列欄數不符')
        ds, vs = row[i_d].strip(), row[i_v].strip()
        m1 = re.fullmatch(r'(\d{2})/(\d{2})/(\d{4})', ds); m2 = re.fullmatch(r'(\d{4})-(\d{2})-(\d{2})', ds)
        if m1:
            d = _dt.date(int(m1.group(3)), int(m1.group(1)), int(m1.group(2)))
        elif m2:
            d = _dt.date(int(m2.group(1)), int(m2.group(2)), int(m2.group(3)))
        else:
            raise Incomplete('par yield 日期格式不符：%r' % ds)
        if vs == '' or vs.upper() == 'N/A':
            v = np.nan
        elif re.fullmatch(r'-?\d+(\.\d+)?', vs):
            v = float(vs)
        else:
            raise Incomplete('par yield「3 Mo」值格式不符：%r' % vs)
        if pd.Timestamp(d) in out:
            raise Incomplete('par yield 日期重複：%s' % d)
        out[pd.Timestamp(d)] = v
    return pd.Series(out, dtype=float).sort_index()


def load_par_yield_files(paths, expect_concat_sha=PAR_YIELD_CONCAT_SHA):
    """1.2（只限 U1）：依年序串接的位元組 sha256 須等於鎖定值；逐檔解析後合併（日期重複 → 未完成）。"""
    h = hashlib.sha256(); parts = []
    for p in paths:
        with open(p, 'rb') as f:
            b = f.read()
        h.update(b); parts.append(parse_par_yield_csv(b))
    if expect_concat_sha is not None and h.hexdigest() != expect_concat_sha:
        raise Refuse('par_yield 串接 sha256 與 1.2 鎖定值不符，拒跑')
    s = pd.concat(parts).sort_index()
    if s.index.has_duplicates:
        raise Incomplete('par yield 跨檔日期重複')
    return s


# ================================================================ R-06 美元利率（U1）
def build_ru(IDX, cmt, t0, variant='main', spread=USD_SPREAD):
    """R-06（U1）：ru[t]＝(1＋R_usd(t))^(日曆天數(t−1→t)/365)−1；R_usd(t)＝max(0, CMT3M(τ)−0.75)／100，
    τ＝美國日期嚴格早於 IDX[t−1]（台北日期）且「3 Mo」有值的最近一筆；τ 不存在或 IDX[t−1]−τ ＞10 個日曆天 → 未完成。
    檢查範圍＝t∈(t0, T−1]（評估窗每一日，不論當日是否持有美元；取嚴）。variant：main；usd_nospread（R_usd＝CMT3M／100，逐字不設下限）；
    usd_zero（ru≡0）。cost2 用 main 的 ru。回 (ru, info)。ru[:t0+1]＝0。"""
    IDX = pd.DatetimeIndex(IDX); T = len(IDX)
    ru = np.zeros(T)
    if variant == 'usd_zero':
        return ru, dict(variant=variant, n_checked=0)
    if variant not in ('main', 'cost2', 'usd_nospread'):
        raise Refuse('build_ru variant 不合：%r' % variant)
    c = pd.Series(cmt, dtype=float).dropna().sort_index()
    if c.index.has_duplicates:
        raise Incomplete('CMT 日期重複')
    cd = c.index.values; cv = c.to_numpy(float)
    bad, taus = [], {}
    for t in range(t0 + 1, T):
        prev = IDX[t - 1]
        j = int(np.searchsorted(cd, prev.to_datetime64(), 'left')) - 1     # 嚴格早於 IDX[t−1]
        if j < 0:
            bad.append((str(prev.date()), None)); continue
        tau = pd.Timestamp(cd[j]); gap = (prev - tau).days
        if gap > CMT_MAX_GAP_DAYS:
            bad.append((str(prev.date()), str(tau.date()))); continue
        R = (cv[j] / 100.0) if variant == 'usd_nospread' else max(0.0, cv[j] - spread) / 100.0
        dd = int((IDX[t] - prev).days)
        ru[t] = (1 + R) ** (dd / 365.0) - 1
        taus[t] = str(tau.date())
    info = dict(variant=variant, n_checked=max(0, T - t0 - 1), violations=bad)
    if bad:
        raise Incomplete('R-06：%d 日無 τ 或 τ 與 IDX[t−1] 差 ＞%d 日（首例 IDX[t−1]＝%s，τ＝%s）'
                         % (len(bad), CMT_MAX_GAP_DAYS, bad[0][0], bad[0][1]), info)
    return ru, info


# ================================================================ R-05 匯率回補與上限
def fx_fill(S, t0):
    """R-05：回補（市場日曆上最近一個較早的有值日）並核對上限。回 (S_filled, info)；超限 → Incomplete。
    無值＝NaN 或非有限；非正值 → 未完成（不是匯率）。連續無值長度含評估窗前延續的無值日。"""
    S = np.asarray(S, dtype=float); T = len(S)
    if np.any(np.isfinite(S) & (S <= 0)):
        raise Incomplete('匯率有非正值')
    have = np.isfinite(S)
    Sf = pd.Series(S).ffill().to_numpy(float)
    run = np.zeros(T, int); r = 0
    for t in range(T):
        r = 0 if have[t] else r + 1
        run[t] = r
    win = np.arange(t0 + 1, T)
    miss = [int(t) for t in win if not have[t]]
    n = len(win); mx = int(run[win].max()) if n else 0
    info = dict(n_window=n, n_missing=len(miss), max_consecutive_missing=mx, missing_pos=miss)
    if mx > FX_MAX_GAP:
        raise Incomplete('R-05：匯率連續 %d 個市場交易日無值（上限 %d）' % (mx, FX_MAX_GAP), info)
    if n and len(miss) > FX_MAX_MISS_FRAC * n:
        raise Incomplete('R-05：評估窗內 %d／%d 日匯率無值（＞1%%）' % (len(miss), n), info)
    return Sf, info


# ================================================================ 引擎（4.1）
def simulate_fx(IDX, C, TRADED, rf, S, ru, targets, lag=LAG, t0=None, capital=CAPITAL, cost_mult=1.0, c_fx=C_FX):
    """4.1 引擎。targets＝{d: (w, q)}。ru＝None 表 U0（≡0）。回 DataFrame(index＝IDX[t0:])：
    nav、ret、x、u（收盤後 0050／美元占淨值比）、cost（當日總成本元）、cost_etf、cost_fx、traded_value（0050）、fx_value（換匯額）；
    attrs：fx（R-05 計數）、s_reads（讀 S 的日數）。任何「未完成」→ 拋 Incomplete（不回傳序列）。"""
    IDX = pd.DatetimeIndex(IDX); T = len(IDX)
    C = np.asarray(C, float); TRADED = np.asarray(TRADED, bool); rf = np.asarray(rf, float)
    if t0 is None:
        t0 = int(np.searchsorted(IDX.values, np.datetime64(B14.START), 'left'))
    if not (0 <= t0 < T) or len(C) != T or len(TRADED) != T or len(rf) != T or len(S) != T:
        raise Refuse('輸入長度或 t0 不合')
    if lag != LAG or capital != CAPITAL or c_fx != C_FX or cost_mult not in (1.0, 2.0):
        raise Refuse('lag、capital、c_fx 寫死（1、1e7、0.0020）；cost_mult 只限 1.0（判定）或 2.0（5.2 只報告）')
    if ru is None:
        ru = np.zeros(T)
    ru = np.asarray(ru, float)
    if len(ru) != T:
        raise Refuse('ru 長度不合')
    Sf, fxinfo = fx_fill(S, t0)
    exec_at = {}
    for d, wq in targets.items():
        w, q = (float(wq[0]), float(wq[1]))
        if np.isfinite(w) != np.isfinite(q):
            raise Refuse('判斷日 %d：w、q 須同為 NaN 或同為有限值（R-01）' % d)
        if d < t0 or not np.isfinite(w):
            continue
        if not (0.0 <= w <= 1.0 and 0.0 <= q <= 1.0 and w + q <= 1.0 + 1e-12):
            raise Refuse('判斷日 %d：w、q 超出 [0,1] 或 w＋q＞1（不槓桿、不借美元）' % d)
        e = d + lag
        while e < T and not TRADED[e]:
            e += 1
        if e < T:
            exec_at[e] = (w, q)                # 同 benchlib：同一成交日有兩個判斷時以後者為準
    re_ = np.r_[0.0, C[1:] / C[:-1] - 1]
    n = T - t0
    nav = np.empty(n); xa = np.empty(n); ua = np.empty(n)
    cost = np.zeros(n); ce = np.zeros(n); cf = np.zeros(n); tv = np.zeros(n); fv = np.zeros(n)
    NAV, x, u = float(capital), 0.0, 0.0
    reads = 0
    for k, t in enumerate(range(t0, T)):
        if t > t0:
            E = NAV * x * (1 + re_[t]); K = NAV * (1 - x - u) * (1 + rf[t])
            if u == 0:
                U = 0.0                                                    # 4.1 (i)：不讀 S
            else:
                if not (np.isfinite(Sf[t]) and np.isfinite(Sf[t - 1])):
                    raise Incomplete('4.1 (ii)：%s 持有美元但匯率回補後仍無值' % IDX[t].date(), fxinfo)
                if not np.isfinite(ru[t]):
                    raise Incomplete('R-06：%s 美元利率無值' % IDX[t].date())
                U = NAV * u * (1 + ru[t]) * Sf[t] / Sf[t - 1]; reads += 1
            NAV = E + K + U
            x = E / NAV if NAV > 0 else 0.0
            u = U / NAV if NAV > 0 else 0.0
        if t in exec_at:
            w, q = exec_at[t]
            if q > 0 and not np.isfinite(Sf[t]):
                raise Incomplete('4.1 (ii)：%s 成交買入／持有美元但匯率回補後仍無值' % IDX[t].date(), fxinfo)
            V = abs(w - x) * NAV
            c1 = B14.etf_trade_cost(V, 1 if w > x else -1, mult=cost_mult)
            FV = abs(q - u) * NAV
            c2 = cost_mult * c_fx * abs(q - u) * NAV
            c = c1 + c2
            NAV -= c; x = w; u = q
            cost[k] = c; ce[k] = c1; cf[k] = c2; tv[k] = V; fv[k] = FV
        nav[k] = NAV; xa[k] = x; ua[k] = u
    df = pd.DataFrame({'nav': nav, 'x': xa, 'u': ua, 'cost': cost, 'cost_etf': ce, 'cost_fx': cf,
                       'traded_value': tv, 'fx_value': fv}, index=IDX[t0:])
    df['ret'] = df['nav'].pct_change().fillna(0.0)
    df.attrs.update(fx={k: v for k, v in fxinfo.items() if k != 'missing_pos'},
                    fx_missing_dates=[str(IDX[p].date()) for p in fxinfo['missing_pos']], s_reads=reads, t0=t0)
    return df


# ================================================================ 目標（R-01、R-02、5.1）
def build_targets(D, cell):
    """R-01：vol＝benchlib_v14.realized_vol(D.IDX, D.e50, 63)；w＝benchlib_v14.vol_target_weights(vol, D.dec, 0.15)。
    A1 q＝(1−w)×1.0；A2 q＝0.5·(1−w)；A3 w＝0.70、q＝0.30（每個判斷日）。vol 缺值 → w、q 同為 NaN。"""
    if cell not in CELLS:
        raise Refuse('格須為 A1／A2／A3')
    if cell == 'A3':
        return {int(d): (0.70, 0.30) for d in D.dec}
    vol = B14.realized_vol(D.IDX, D.e50, B14.L_VOL)
    w = B14.vol_target_weights(vol, D.dec, TARGET_VOL)
    if cell == 'A1':
        return {d: (v, (1.0 - v) * 1.0) for d, v in w.items()}
    return {d: (v, 0.5 * (1.0 - v)) for d, v in w.items()}


# ================================================================ 執行入口（核准）
def code_sha():
    return {ENGINE_REL: sha256_file(os.path.abspath(__file__))}


def _segment_checks(D, segment):
    IDX = pd.DatetimeIndex(D.IDX)
    if segment == 'D':
        if IDX[D.t0] != pd.Timestamp(D_BASE):
            raise Refuse('D 段基期須為 %s' % D_BASE)
    elif segment == 'F':
        base_month = BASE_MONTH
        inm = IDX[IDX.to_period('M') == pd.Period(base_month, 'M')]
        if len(inm) == 0 or IDX[-1] <= inm[-1] or IDX[D.t0] != inm[-1]:
            raise Refuse('F 段基期 B 須為 MANIFEST_D 之 IDX 中 %s 月最後一個日期（1.5(e)），且該月已完整' % base_month)
    else:
        raise Refuse('segment 須為 D 或 F')


def _f_inputs_from_manifest(D, spec, variant, eval_date):
    """m1：正式 F 段之 fx（U1 另 cmt）由引擎依 1.4(g) 以 c4a_fetch.assemble 自 MANIFEST_FX 之 MON 簽核核可版組成；截止時點＝本次執行開始 UTC。
    回 (fx Series, cmt Series 或 None, MANIFEST_FX sha256, 組成資訊)。未備妥、逾期或版本不一致超限 → Incomplete。E50 核可版綁定待 m3（見 FIX_B1_NOTES）。"""
    env = F.Env()
    cutoff = F.utc_iso(env.now())
    rd = F.eval_readiness(env, spec, str(eval_date), cutoff=cutoff)
    if rd['status'] != 'ready_fx':
        raise Incomplete('MANIFEST_FX 未備妥或逾期（1.4(h)；%s）' % rd['status'], rd)
    IDX = pd.DatetimeIndex(D.IDX)
    win = (str(IDX[D.t0 + 1].date()), rd['oos_end'])
    a1 = F.assemble(env, 'F1', cutoff, window=win)
    if a1['status'] != 'ok':
        raise Incomplete('F1 版本不一致超限（1.4(g)）：%s' % '；'.join(a1['reasons']))
    cmt = None
    if spec == 'U1' and variant != 'usd_zero':
        a4 = F.assemble(env, 'F4', cutoff, window=win, f4_years=range(F.F4_LOCKED_YEARS[-1], int(rd['oos_end'][:4]) + 1))
        if a4['status'] != 'ok':
            raise Incomplete('F4 版本不一致超限（1.4(g)）：%s' % '；'.join(a4['reasons']))
        cmt = F.to_pandas(a4['series'])
    return F.to_pandas(a1['series']), cmt, F.manifest_sha256(env), dict(cutoff=cutoff, f1=a1['chosen'], readiness=rd['status'])


def run_cell(D, segment, cell, spec, eval_date, variant='main', *, fx=None, cmt=None, base_month=None,
             fx_manifest_sha256=None, approval_path=None, approval_sha=None, data_paths=()):
    """一個（段、格、規格、變體）的序列。正式模式：核准（共用閘門）；鎖定檔 sha；規格須與 config.json／spec_gate 一致；
    D 段：D 須為 benchlib_v14.Data('2007-12-31')（無 ext），匯率一律讀 1.2 鎖定之 7232；U1 之 CMT 一律讀 1.2 鎖定之 par_yield_2007～2026（m2）；
    F 段：D 須為 benchlib.Data(B, ext＝MANIFEST_D_C4A.json)；fx（U1 另 cmt）與 MANIFEST_FX sha 由引擎自 MANIFEST_FX 組成（m1）。
    正式模式一律不接受呼叫端給 fx、cmt、fx_manifest_sha256。
    測試模式：D 不得是 benchlib Data、不得帶 ext；fx（與 U1 的 cmt）必須由呼叫端給（合成）。
    U0：一律 ru≡0；呼叫端給 cmt → 拒跑（m8(b)）。基期月份寫死 BASE_MONTH（m8(c)）；base_month 參數只容許 None 或等於 BASE_MONTH。
    eval_date：D 段＝2026-11-20；F 段限 7.9 四個日期。模擬只跑到 tE＝searchsorted(IDX, eval_date, 'right')−1（7.1），
    R-05／R-06 上限只核對評估窗 (t0, tE]；targets 以完整 D 計算（R-01 只用 t 日以前資料，截斷不改變 tE 以前之值）。"""
    ginfo = gate_approval(approval_path, approval_sha, data_paths)                # m2：本次核准之回傳值（含 P11 核定列）明確傳遞
    appr, mode, listed = ginfo['approval_sha256'], ginfo['mode'], ginfo['listed']
    if segment not in ('D', 'F') or cell not in CELLS or spec not in SPECS or variant not in VARIANTS:
        raise Refuse('segment／cell／spec／variant 不合')
    if base_month is not None and base_month != BASE_MONTH:
        raise Refuse('基期月份寫死為 %s（0.3、15.2；順延須改程式並重新核准）' % BASE_MONTH)
    if spec not in VARIANTS[variant]['specs']:
        raise Refuse('變體 %s 只限規格 %s（5.2）' % (variant, VARIANTS[variant]['specs']))
    if variant != 'main' and cell != 'A1':
        raise Refuse('敏感度序列只跑 A1（5.2）')
    if segment == 'D' and cell != 'A1':
        raise Refuse('D 段閘門只跑 A1（5.2、6.1）')
    if spec == 'U0' and cmt is not None:
        raise Refuse('U0：美元利率≡0，不得給 cmt（m8(b)）')
    is_real = isinstance(D, (B14.Data, B15.Data)) or getattr(D, 'ext', None) is not None
    ext = getattr(D, 'ext', None)
    fxinfo = None
    if mode == MODE_TEST:
        if is_real:
            raise Refuse('測試核准不得用於 benchlib Data 或帶 MANIFEST 的資料（真實資料），拒跑')
        if fx is None or (spec == 'U1' and variant != 'usd_zero' and cmt is None):
            raise Refuse('測試模式須由呼叫端給合成 fx（U1 另給 cmt）')
        fsha = None
    else:
        if spec_from_config(listed, mode) != spec:
            raise Refuse('規格 %s 與 config.json（4.0／1.4(b)）不符，拒跑' % spec)
        if fx is not None or cmt is not None or fx_manifest_sha256 is not None:
            raise Refuse('正式模式之 fx、cmt 與 MANIFEST_FX sha 一律由引擎自鎖定檔／MANIFEST_FX 組成，不得由呼叫端給（m1、m2）')
        verify_locks(with_data=True, fx=(segment == 'D'))
        if segment == 'D':
            if type(D) is not B14.Data or ext is not None:
                raise Refuse('D 段 D 須為 benchlib_v14.Data(\'2007-12-31\')（4.1）')
            fx = load_fx_7232()
            fsha = FX_7232_SHA
            if spec == 'U1' and variant != 'usd_zero':
                cmt = load_par_yield_files([os.path.join(ROOT, F.F4_LOCKED_DIR, 'par_yield_%d.csv' % y) for y in PAR_YIELD_YEARS])
        else:
            if type(D) is not B15.Data or ext is None:
                raise Refuse('F 段 D 須為 benchlib.Data(B, ext＝MANIFEST_D_C4A.json)（4.1）')
            fx, cmt, fsha, fxinfo = _f_inputs_from_manifest(D, spec, variant, eval_date)
    _segment_checks(D, segment)
    if (segment == 'D' and str(eval_date) != D_END) or (segment == 'F' and str(eval_date) not in F_EVAL_DATES):
        raise Refuse('評估日不合（D 段 %s；F 段 %s）' % (D_END, F_EVAL_DATES))
    IDX = pd.DatetimeIndex(D.IDX)
    tE = int(np.searchsorted(IDX.values, np.datetime64(pd.Timestamp(eval_date)), side='right')) - 1
    if tE <= D.t0 + 1:
        raise Refuse('評估日早於 strategy_start')
    n = tE + 1
    IDXn = IDX[:n]
    S = align_fx(IDXn, fx)
    if spec == 'U0':
        ru, ruinfo = None, dict(variant='U0', n_checked=0)
    else:
        ru, ruinfo = build_ru(IDXn, cmt if cmt is not None else pd.Series(dtype=float), D.t0, variant=variant)
    targets = {d: wq for d, wq in build_targets(D, cell).items() if d < n}
    sim = simulate_fx(IDXn, np.asarray(D.C, float)[:n], np.asarray(D.TRADED, bool)[:n], np.asarray(D.rf, float)[:n], S, ru, targets,
                      lag=LAG, t0=D.t0, capital=CAPITAL, cost_mult=VARIANTS[variant]['cost_mult'], c_fx=C_FX)
    sim.attrs.update(segment=segment, eval_date=str(eval_date), cell=cell, spec=spec, variant=variant, base_month=(BASE_MONTH if segment == 'F' else None),
                     manifest_d_sha256=(sha256_file(ext) if ext else None), manifest_fx_sha256=fsha, fx_assembly=fxinfo, ru=ruinfo,
                     approval_sha256=appr, approval_mode=mode, code_sha256=code_sha(), prereg_sha256=check_prereg(),
                     decisions_row=ginfo['decisions_row'], approval_class=ginfo['approval_class'],
                     pandas_version=pd.__version__, numpy_version=np.__version__)
    return sim


# ================================================================ 7.1 序列匯出與凍結
def export_series(sim, D, eval_date):
    """7.1：tE＝searchsorted(IDX, 評估日, 'right')−1；r＝nav.loc[IDX[t0]:IDX[tE]].pct_change() 去首列；strategy_start＝IDX[t0+1]。
    回凍結欄位 dict（不寫檔、不算任何指標）。D 段評估日＝2026-11-20 且 r 筆數＝4,637；F 段評估日限 7.9 四個日期。"""
    a = sim.attrs
    seg = a.get('segment')
    if a.get('eval_date') != str(eval_date):
        raise Refuse('export 評估日須與 run_cell 相同')
    if seg == 'D' and str(eval_date) != D_END:
        raise Refuse('D 段評估日（窗末）須為 %s' % D_END)
    if seg == 'F' and str(eval_date) not in F_EVAL_DATES:
        raise Refuse('F 段評估日須為 %s 之一（7.9）' % (F_EVAL_DATES,))
    if seg not in ('D', 'F'):
        raise Refuse('sim 不是 run_cell 的輸出')
    IDX = pd.DatetimeIndex(D.IDX); t0 = D.t0
    if a.get('t0') != t0 or sim.index[0] != IDX[t0]:
        raise Refuse('sim 與 D 的基期不一致')
    tE = int(np.searchsorted(IDX.values, np.datetime64(pd.Timestamp(eval_date)), side='right')) - 1
    if tE <= t0 + 1 or tE >= len(IDX):
        raise Refuse('評估日早於 strategy_start 或超出資料')
    r = sim['nav'].loc[IDX[t0]:IDX[tE]].pct_change().iloc[1:]
    ss = IDX[t0 + 1]
    if r.isna().any() or not np.isfinite(r.to_numpy(float)).all() or len(r) != tE - t0 or r.index[0] != ss:
        raise Refuse('未完成（序列不一致）：r 有缺值或長度／首日不符')
    if seg == 'D' and len(r) != D_N:
        raise Refuse('未完成（序列不一致）：D 段 r 筆數 %d ≠ %d（6.1）' % (len(r), D_N))
    # R-05 上限以評估窗 (t0, tE] 重核（sim 可能跑到窗後）
    miss = [d for d in a.get('fx_missing_dates', []) if pd.Timestamp(d) <= IDX[tE]]
    if len(miss) > FX_MAX_MISS_FRAC * len(r):
        raise Incomplete('R-05：評估窗內 %d／%d 日匯率無值（＞1%%）' % (len(miss), len(r)))
    return dict(utc=_dt.datetime.now(_dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), segment=seg, eval_date=str(eval_date),
                cell=a['cell'], spec=a['spec'], variant=a['variant'], strategy_start=str(ss.date()), oos_end=str(IDX[tE].date()),
                n=int(len(r)), series_sha256=B15.series_sha256(r), manifest_d_sha256=a.get('manifest_d_sha256'),
                manifest_fx_sha256=a.get('manifest_fx_sha256'), code_sha256=a.get('code_sha256'), approval_sha256=a.get('approval_sha256'),
                approval_mode=a.get('approval_mode'), prereg_sha256=a.get('prereg_sha256'),
                decisions_row=a.get('decisions_row'), approval_class=a.get('approval_class'),
                fx_missing_in_window=len(miss), r=r)


def check_prefix(rec, prev):
    """7.1：延長評估日的序列前綴 sha 須等於前次凍結值。prev＝前次凍結 dict（含 oos_end、series_sha256）。"""
    r = rec['r']
    pre = r.loc[:pd.Timestamp(prev['oos_end'])]
    if B15.series_sha256(pre) != prev['series_sha256']:
        raise Refuse('未完成（序列不一致）：前綴 sha 與前次凍結值不符（7.1）')
    return True


FREEZE_FIELDS = ('utc', 'segment', 'eval_date', 'cell', 'spec', 'variant', 'strategy_start', 'oos_end', 'n', 'series_sha256',
                 'manifest_d_sha256', 'manifest_fx_sha256', 'code_sha256', 'approval_sha256', 'prereg_sha256',   # m6：PREREG sha 列入凍結欄位
                 'decisions_row', 'approval_class')   # P11（15.3 續 (e)）：當次生效核定列之 D 編號與類別（一般、定版後修正或恢復）


def freeze_line(rec):
    d = {k: rec[k] for k in FREEZE_FIELDS}
    return json.dumps(d, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def check_freeze_rec(rec, appr, listed, info):
    """n10＋P11：rec 不得只信 approval_mode；approval_sha256 須＝現行正式核准檔 sha、code_sha256 須＝核准檔所列引擎 sha、
    prereg_sha256 須＝PREREG_SHA256、decisions_row 與 approval_class 須＝現行生效核定列（且類別限一般、定版後修正、恢復）。不符 → Refuse。"""
    bad = []
    if rec.get('approval_mode') != MODE_PROD:
        bad.append('approval_mode')
    if rec.get('approval_sha256') != appr:
        bad.append('approval_sha256')
    if rec.get('code_sha256') != listed.get(ENGINE_REL):
        bad.append('code_sha256')
    if rec.get('prereg_sha256') != F.PREREG_SHA256:
        bad.append('prereg_sha256')
    if rec.get('decisions_row') != info.get('decisions_row') or not rec.get('decisions_row'):
        bad.append('decisions_row')
    if rec.get('approval_class') != info.get('approval_class') or rec.get('approval_class') not in (F.CLS_GENERAL, F.CLS_POSTFIX, F.CLS_RESTORE):
        bad.append('approval_class')
    if bad:
        raise Refuse('FREEZE 紀錄與現行正式核准不符（%s），拒寫（n10、P11）' % '、'.join(bad))
    return True


def append_freeze(rec):
    """7.1：把凍結欄位追加寫入 agents/c4a/FREEZE_C4A.txt（路徑寫死、只追加）。只限正式核准模式的序列；
    寫入前重新核准並以 check_freeze_rec 核對 rec（n10、P11）。"""
    if rec.get('approval_mode') != MODE_PROD:
        raise Refuse('只有正式核准模式的序列可寫入 FREEZE_C4A.txt')
    g = gate_approval()                                                            # m2：本次正式核准之回傳值（含 P11 核定列）
    if g['mode'] != MODE_PROD:
        raise Refuse('FREEZE 寫入須為正式核准')
    check_freeze_rec(rec, g['approval_sha256'], g['listed'], g)
    with open(FREEZE_PATH, 'a', encoding='utf-8') as f:
        f.write(freeze_line(rec) + '\n')
    return FREEZE_PATH
