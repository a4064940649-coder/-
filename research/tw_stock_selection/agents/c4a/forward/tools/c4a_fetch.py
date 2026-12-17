#!/usr/bin/env python3
"""C4-A 前推匯率／美國公債 CMT 抓取、MANIFEST_FX、版本拼接與第二來源比對（資料組 T3；PREREG v1.7 1.4、1.2(c)、R-05、R-06、12.1、13.3、13.4；
D-093 B3、D-094 N1／J3、D-104 ③、D-105 ⑨⑩、D-106 ①～⑬、D-107〔MON-C4A-B1 修正：B2～B5、m4～m8、n2、n5～n7、n9〕）。
本檔另為 C4-A 三支前推程式之「共用核准閘門」來源（D-107 n9）：c4a_engine.py 與 c4a_e50_ext.py 皆 import 本檔之 REQUIRED_LISTED、
parse_approval_file、gate_verify、spec_gate、PREREG_SHA256、BASE_MONTH 等，三支程式口徑一致（m8）。

一律 python3 -I -B 執行。不呼叫 git、不寫 raw/、不讀任何目錄檔（網址寫死）；只寫 agents/c4a/forward/ 底下（data/<F代號>/ 與 MANIFEST_FX.csv）。
本檔核准前（MON-C4A-B、CODE_C4A.sha256＋approval_pin＋DECISIONS 核定列）一律拒跑，不發任何請求。

一、網址（1.4(a)；寫死；以 UTF-8 百分比編碼送出，MANIFEST_FX 記編碼後網址；import 時核對編碼結果與寫死字串逐位元相同）
  F1 https://www.cbc.gov.tw/public/data/OpenData/外匯局/FTDOpenData015.csv
  F2 https://www.cbc.gov.tw/public/data/OpenData/經研處/EG51D01.csv
  F3 https://www.cbc.gov.tw/public/data/OpenData/經研處/BP01D01.csv
  F4 https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{Y}/all?type=daily_treasury_yield_curve&field_tdr_date_value={Y}&page&_format=csv
     （只限 U1；Y 只限執行當年與前一年〔台北日期〕，每次執行兩個年份都抓）
  只准連 www.cbc.gov.tw 與 home.treasury.gov（https）。本程式不連證交所任何網站（www.twse.com.tw 不在白名單；另設每日 3 次上限常數作為防線）。

二、兩種模式（1.4(b)、D-094 J3）：只由 agents/c4a/forward/config.json 的 treasury_enabled 決定（false＝U0：F4 停用；true＝U1：F4 啟用）。
  不讀任何環境變數、沒有任何切換參數。設定檔整檔只准 {"treasury_enabled": <bool>}。設定檔 sha 須等於核准檔（CODE_C4A.sha256）所列值，否則拒跑。
  U1 另須產品擁有者核准（4.0；D-106 ①、D-107 B2、D-112 ①、D-115 ③〔P6〕）：只認 DECISIONS 中「列首欄位為 OWNER-APPROVAL」之專用格式列，逐字：
      | OWNER-APPROVAL | <核准日期 YYYY-MM-DD> | C4-A | 產品擁有者核准美國財政部殖利率為本題可用來源 | <核准人> |
    只看位於 T_F 列之前者：核准列須日期嚴格早於 T_F 列日期；撤銷列（第 5 欄含「撤銷」或整列含 PO_NEG）日期早於或等於 T_F 列日期即納入；
    取納入者最後一列，為撤銷列、非核准句或含否定詞 → 未核准。T_F 前（無 T_F 時全部）之 C4-A OWNER 列日期須依行序不遞減且不晚於 T_F 日期，
    格式不符或日期錯置 → 不論 U0／U1 一律拒跑（spec_gate 兩種規格都呼叫）。任何一般 D 列（說明性文字，含 D-106、D-107）一律不算；定版列不存在 → U1 一律拒跑。
  T_F 列（4.0 (iv)；P1、P2）：議題欄（第 3 欄）以「C4-A 定版列」起首、含 PREREG_SHA256 之一般 D 列；議題欄以此起首者兩列以上即拒跑。
    須恰含「美元腿：U0」或「美元腿：U1」一次（不得寫「採 U0／採 U1」）、「PREREG sha256 <全長>」、「config.json sha256 <64 hex>」一處（須＝實檔與核准檔所列），
    不得含 APPROVAL_NEG／PO_NEG 任一詞、不得提及 CODE_C4A.sha256。正式模式（P5）T_F 列必須存在且所記規格＝config.json；測試模式不強制、存在時同樣核對。
  核准（比照 D-071～D-073；三支程式共用 gate_verify，D-107 n9）：approval_pin.txt（純文字）→ CODE_C4A.sha256 sha →
  DECISIONS 核定列（P7～P9、D-116 ①②；gate_check_decisions）：取議題欄含 CODE_C4A.sha256 之最後一列 R；R 之後任何列在任何欄提到 CODE_C4A.sha256 → 拒跑；
    R 為撤銷列（議題以「C4-A 撤銷 CODE_C4A.sha256」起首，或議題欄／裁決欄含「撤銷」）、或前綴不是「C4-A 核准 CODE_C4A.sha256」（一般核定列）／
    「C4-A 定版後修正核准 CODE_C4A.sha256」（定版後修正核准列；裁決含「無程式差異」者為恢復列）→ 拒跑；R 須含「核准 CODE_C4A.sha256 <pin>」
    「approval_pin <pin 檔 sha>」且不含 APPROVAL_NEG。正式模式另：一般核定列須在 T_F 列之前、定版後修正核准列須在其後（P8）；
    定版後修正核准列之 MON 報告檔與 sha 前 12 碼、核准檔 PREREG／SRC_NAMING／config.json 三行（P9 (a)(b)）；恢復列 pin＝最後一次撤銷前最後一個有效核定列之 pin（P9 (d)、D-116 ②）。
  → 核准檔須列 REQUIRED_LISTED 全部九檔且每一檔 sha 相符 → 執行中的程式即該程式之寫死路徑（正式模式）→ PREREG 檔 sha＝PREREG_SHA256（m6）→
  SRC_NAMING_15_1_0.txt 實檔與核准檔該行皆＝SRC_NAMING_SHA256（P12）。

三、抓取紀律（1.4(d)(e)；寫死）
  時刻：台北 18:30 起、2 小時內、同一台北日；只在市場交易日（證交所休市日檔 raw/official/twse_holiday，只讀，以該資料夾 SHA256SUMS 驗證；缺年份即拒跑；D-106 ④）。
  排程類別（程式依日期自行判定，不可由參數指定）：
    評估：7.9 各評估日之後第 1～20 個市場交易日（含）；匯率／CMT 部分已齊（eval_readiness＝ready_fx：F1 核可版涵蓋評估窗末日，U1 另所需年份 F4 皆有核可版）即不再抓
      （1.4(d) 完成條件之匯率部分；E50 另由 MON 判定；D-106 ⑨、n6）。
    例行：每月第 3 個市場交易日（＝上月最後市場交易日之後第 3 個市場交易日），自 FIRST_ROUTINE_MONTH（＝BASE_MONTH 之次月）起。兩者同日 → 評估。
  每個台北日最多一次執行（以 MANIFEST_FX 既有列判定，跨程序以檔案鎖保護）；單程序；相鄰請求開始時間 ≥3.2 秒。
  HTTP 401、403、407、429、307、其他 3xx（不跟重導）、驗證／挑戰頁（200 但為 HTML）→ 本次執行立即停止、不重試，其餘單位記「未請求」（m4）；
  其他錯誤（逾時、連線錯誤、5xx、其他 4xx）→ 首次＋最多 3 次重試，同一單位相鄰請求間隔 ≥10 分鐘，須在 18:30 後 2 小時內且同一台北日；
  不送 cookie、金鑰或任何個人資料；User-Agent 為中性字串。不繞過任何 WAF／挑戰頁。測試模式在呼叫傳輸期間封鎖一切 socket 連線與名稱解析（m5）。

四、輸出（1.4(c)）：agents/c4a/forward/data/<F代號>/<請求 UTC YYYYMMDDTHHMMSSZ>_<原檔名>（原樣位元組，不轉碼；以 'xb' 開檔，不覆寫既有檔）。
  原檔名：F1 FTDOpenData015.csv、F2 EG51D01.csv、F3 BP01D01.csv、F4 par_yield_<Y>.csv（與 1.2 鎖定檔名一致；D-106 ⑥）。
  只有 HTTP 200、非空、非挑戰頁的回應才寫檔；表頭與鎖定檔不同、日期不可解析、F1～F3 未嚴格遞增、F4 解析後排序仍有重複日期 → 結果碼 FORMAT_MISMATCH（檔照寫，該版不可用）。
  MANIFEST_FX.csv（只追加；UTF-8、LF；欄位見 MANIFEST_COLS，前 14 欄依 1.4(c) 順序；末欄 prev_sha256＝追加本列前整檔之 sha256，形成雜湊鏈，B5）：
  每次請求一列（row_type＝fetch），被擋後未請求的單位一列（row_type＝skip），MON 核可另追加一列（row_type＝mon_ok；D-106 ③）。

五、MON 核對與核可（1.4(f)；D-107 B5）mon_check()：重算 sha256 與位元組數；表頭與鎖定檔表頭相同；日期可解析（F1～F3 嚴格遞增；F4 排序後無重複）；首末日與列數與 MANIFEST 相符；
  與 1.2 鎖定檔及前一 MON 核可版做重疊日期比對（超過 1.4(g) 門檻者逐筆列出，只揭露）。
  核可兩步：(1) mon_approve() 追加 mon_ok 列，並回傳一行簽核文字
      FX-SIGNOFF <mon_utc> <MON 代號> <out_path> <sha256> <至 mon_ok 列為止之資料列數> <至 mon_ok 列為止之 MANIFEST_FX 位元組 sha256>
    (2) MON 本人把該行追加至 MON 簽核清單 agents/c4a/MON_SIGNOFF_FX.txt（MON 擁有、git 追蹤；本程式**從不寫入**該檔）。
  read_manifest() 每次讀取即：逐列重算雜湊鏈（刪列、改列、插列即拒跑）；簽核清單每一行之前綴 sha 須與現檔相符（截斷、改寫已簽核範圍即拒跑），
  且該行所指之列須為對應之 mon_ok 列；任何沒有對應簽核行之 mon_ok 列（偽造或未完成簽核）→ 拒跑。版本選取只認通過上述核對之 mon_ok 列。

六、版本規則（1.4(g)）assemble()：評估截止時點＝評估執行開始 UTC。每個版本單位（F1、F2、F3、F4 每年份）取「請求與 MON 核可都早於截止時點」之最新一份
  （依請求 UTC），不得挑選舊版；評估用序列＝1.2 鎖定檔（至其末日）＋該核可版在鎖定檔末日之後的值。重疊日期（鎖定檔、及同單位較早的核可版）
  差異超過門檻者記「版本不一致日」逐筆揭露：F1～F3 相對差 ＞0.1%，F4 絕對差 ＞0.01 個百分點；評估窗內 ＞5 日，或任一日匯率相對差 ＞1%／
  殖利率絕對差 ＞0.10 個百分點 →「未完成（輸入不符）」。逾期（1.4(h)）eval_readiness()。
  第二來源比對（12.1）second_source_check()：7232 對 EG51D01、7232 對 BP01D01 分別比對，只比兩者同日都有值的日期；缺值日另報不計門檻；
  相對差 ＞0.1% 的日數 ＞ 該對有值日數 1% →「未完成（輸入不符）」（R-05 仍用 7232）。D 段（鎖定檔）同樣適用：second_source_locked()。
  與引擎的介面：to_pandas()（日期 → float；None→NaN）；c4a_engine.run_cell 正式 F 段於引擎內以 assemble() 自組 F1（U1 另 F4），不接受呼叫端給值（m1）。

七、本題專用日 K 複本（D-104 ③、D-106 ⑧、D-107 B4）：daily_copy_command() 只回傳呼叫 raw/tsd_extra/update_daily.py --out agents/c4a/forward/data 的指令，
  本程式**不執行**；資料落在 agents/c4a/forward/data/daily/（DAILY_DIR_REL），c4a_e50_ext.py 寫死讀該處，並以 MON 簽核清單 agents/c4a/MON_SIGNOFF_DAILY.txt 驗證。

用法：
  python3 -I -B agents/c4a/forward/tools/c4a_fetch.py run                       # 排程執行（18:30 台北；cron 每交易日呼叫，非排定日程式自行拒絕）
  python3 -I -B agents/c4a/forward/tools/c4a_fetch.py mon-check <out_path>      # MON 核對（只印日期、計數、sha，不印匯率／殖利率數值）
  python3 -I -B agents/c4a/forward/tools/c4a_fetch.py mon-approve <out_path> --by MON-C4A-xx   # 追加 mon_ok 列並印出簽核行（MON 另行寫入簽核清單）
  python3 -I -B agents/c4a/forward/tools/c4a_fetch.py status [--cutoff <UTC>] [--eval-date YYYY-MM-DD]
  python3 -I -B agents/c4a/forward/tools/c4a_fetch.py daily-copy-cmd --tsd <tsd clone 路徑>   # 只印指令，不執行
結束碼：0 完成；1 程式錯誤；2 拒跑（未發請求）；3 有單位未取得（被擋、錯誤、格式不符或逾時限）。
"""
from __future__ import annotations
import argparse, contextlib, csv, datetime as dt, glob, gzip, hashlib, io, json, os, re, socket, sys, tempfile, time
import urllib.error, urllib.parse, urllib.request
from decimal import Decimal, InvalidOperation

# m3（MON_AUDIT_C1、D-118 ②）：任何本地 import 之前，令位元組碼快取路徑指向不可能存在之位置（/dev/null 不是目錄，無法建立），
# 旁邊之 __pycache__（含偽造 .pyc）一律不讀、亦不寫；c4a_engine.py、c4a_e50_ext.py 檔頭同設。閘門另核此設定未被改動（gate_check_pycache）。
PYCACHE_PREFIX = '/dev/null/c4a_no_pycache'
sys.dont_write_bytecode = True
sys.pycache_prefix = PYCACHE_PREFIX

HERE = os.path.dirname(os.path.abspath(__file__))
C4A = os.path.dirname(os.path.dirname(HERE))                          # agents/c4a
ROOT = os.path.realpath(os.path.join(C4A, '..', '..'))                 # research/tw_stock_selection

# ---------------------------------------------------------------- 路徑（相對 root；寫死）
FETCH_REL = 'agents/c4a/forward/tools/c4a_fetch.py'
CONFIG_REL = 'agents/c4a/forward/config.json'
APPROVAL_REL = 'agents/c4a/CODE_C4A.sha256'
PIN_REL = 'agents/c4a/forward/tools/approval_pin.txt'
DECISIONS_REL = 'governance/DECISIONS.md'
FORWARD_REL = 'agents/c4a/forward'
DATA_REL = 'agents/c4a/forward/data'
MANIFEST_REL = 'agents/c4a/forward/MANIFEST_FX.csv'
HOLIDAY_REL = 'raw/official/twse_holiday'
UPDATE_DAILY_REL = 'raw/tsd_extra/update_daily.py'
UPDATE_DAILY_SHA = 'e56438a89433f2ff6327b63f5398f55d59260704b3f16c43021812d70928923e'   # D-103 P1
DAILY_COPY_OUT_REL = 'agents/c4a/forward/data'                                           # D-106 ⑧、D-107 B4：update_daily.py --out 目標
DAILY_DIR_REL = 'agents/c4a/forward/data/daily'                                          # 資料實際落點（D-104 ③）；c4a_e50_ext 寫死讀此處
SIGNOFF_FX_REL = 'agents/c4a/MON_SIGNOFF_FX.txt'                                         # B5：MON 簽核清單（MON 擁有；本程式不寫）
SIGNOFF_DAILY_REL = 'agents/c4a/MON_SIGNOFF_DAILY.txt'                                   # B1：日 K 複本核可清單（MON 擁有；程式不寫）
ENGINE_REL = 'agents/c4a/forward/tools/c4a_engine.py'
E50_REL = 'agents/c4a/forward/tools/c4a_e50_ext.py'
# m6（D-105 ⑦）：PREREG 檔路徑與 sha256，三支程式每次執行實際核對；**定版版本產生後、MON-C4A-B 核准前改為定版檔路徑與定版 sha**（現為 v1.7 草稿）
# 〔P4 待辦：定版檔 agents/c4a/PREREG_C4A_FINAL.txt 產生後另做；本次（FIX_P8）依任務指示不改〕
PREREG_REL = 'agents/c4a/PREREG_v1.7_DRAFT.txt'
PREREG_SHA256 = '715eb5abd5dfb20e658726d4290fa821a717739afd63ead83a6e26d64fb38d16'
# P12（D-115 ②）：上游指名文件之執行期錨；三支程式共用；T_F 後依 15.3 續 (a) 不得改
SRC_NAMING_REL = 'agents/c4a/SRC_NAMING_15_1_0.txt'
SRC_NAMING_SHA256 = '5efcc27e7f20e16c916b6218adf91434f6426b60a359aa9ef45e83b382480732'
# D-106 ⑬、MON_AUDIT_B1 第八節、n9、D-109（13.3 九行）：三支程式共用之核准檔必列清單（路徑碼位排序；只增不減）
REQUIRED_LISTED = tuple(sorted((PREREG_REL, SRC_NAMING_REL,
                                'agents/c4a/forward/config.json',
                                'agents/c4a/forward/tools/c4a_e50_ext.py',
                                'agents/c4a/forward/tools/c4a_engine.py',
                                'agents/c4a/forward/tools/c4a_fetch.py',
                                'agents/c4a/forward/tools/test_c4a_e50_ext.py',
                                'agents/c4a/forward/tools/test_c4a_engine.py',
                                'agents/c4a/forward/tools/test_c4a_fetch.py')))

PIN_RX = re.compile(rb"APPROVAL_FILE_SHA256 = '([0-9a-f]{64})'\n")
DEC_ROW_RX = re.compile(r'^\| (\d{4}-\d{2}-\d{2}) \| (D-\d{3,}) \|')
APPROVAL_NEG = ('撤銷', '停用', '不予核准', '不核准', '未核准', '駁回', '否決', '暫停', '不同意', '尚未', '未決')   # n2
PO_MARKER = '產品擁有者核准美國財政部殖利率為本題可用來源'                      # PREREG 4.0 逐字
PO_NEG = ('查無', '未核准', '不核准', '不同意', '撤銷', '尚未', '未決', '否決', '停用', '駁回', '暫停')
OWNER_TAG = 'OWNER-APPROVAL'                                                   # D-107 B2：列首欄位標記
OWNER_ROW_RX = re.compile(r'^\| OWNER-APPROVAL \| (\d{4}-\d{2}-\d{2}) \| ([^|]*?) \| ([^|]*?) \| ([^|]*?) \|[ \t]*$')
MODE_PROD, MODE_TEST = 'production', 'test'
# P2、P7～P9（D-111 ①、D-112 ②③、D-113 ①、D-114 ①②、D-115 ①、D-116 ①②）：議題欄（DECISIONS 表頭第 3 欄）前綴
CODE_TAG = 'CODE_C4A.sha256'
TOPIC_TF = 'C4-A 定版列'                                      # T_F 列（4.0 (iv)）
TOPIC_GENERAL = 'C4-A 核准 CODE_C4A.sha256'                   # 一般核定列（13.3）
TOPIC_POSTFIX = 'C4-A 定版後修正核准 CODE_C4A.sha256'         # 定版後修正核准列（15.3 續 (c)；含恢復用者 (g)）
TOPIC_REVOKE = 'C4-A 撤銷 CODE_C4A.sha256'                    # 撤銷列（13.3；D-114 ②）
CLS_GENERAL, CLS_POSTFIX, CLS_RESTORE = '一般', '定版後修正', '恢復'   # P11：FREEZE 記錄之核定列類別（15.3 續 (e)）
RESTORE_MARK = '無程式差異'                                   # P9 (d)：裁決含此字樣者視為恢復列（取嚴：全列含即視為恢復列、加做恢復核對）
REVOKE_WORD = '撤銷'                                          # D-116 ①：議題欄或裁決欄含此字且同列含 CODE_C4A.sha256 → 撤銷列
USD_LEG = ('美元腿：U0', '美元腿：U1')                        # P1：全形冒號逐字
_UNESC_PIPE = re.compile(r'(?<!\\)\|')
ROW_PIN_RX = re.compile(r'核准 CODE_C4A\.sha256 ([0-9a-f]{64})(?![0-9a-f])')
ROW_APIN_RX = re.compile(r'approval_pin ([0-9a-f]{64})(?![0-9a-f])')
TF_CONFIG_RX = re.compile(r'config\.json sha256 ([0-9a-f]{64})(?![0-9a-f])')
MON_REPORT_RX = re.compile(r'MON 報告 agents/c4a/(MON_AUDIT_[A-Za-z0-9._-]+) sha256 ([0-9a-f]{12})(?![0-9A-Za-z])')   # n2：檔名限 MON_AUDIT_ 起首
MON_REPORT_NAME_RX = re.compile(r'MON_AUDIT_[A-Za-z0-9._-]+')

# ---------------------------------------------------------------- 版本單位（1.4(a)(f)、1.2）
CBC = 'https://www.cbc.gov.tw/public/data/OpenData/'
UNITS = {
    'F1': dict(url=CBC + '外匯局/FTDOpenData015.csv',
               enc='https://www.cbc.gov.tw/public/data/OpenData/%E5%A4%96%E5%8C%AF%E5%B1%80/FTDOpenData015.csv',
               fname='FTDOpenData015.csv', kind='fx_plain',
               locked='raw/ext_macro/cbc/7232_銀行間市場新臺幣對美元收盤匯率/FTDOpenData015.csv.gz',
               locked_sha='7e68e47f01afcf8230d965889c48bf0ed11b88a4e8655c5a4e40faf18338da84', col='NTD/USD'),
    'F2': dict(url=CBC + '經研處/EG51D01.csv',
               enc='https://www.cbc.gov.tw/public/data/OpenData/%E7%B6%93%E7%A0%94%E8%99%95/EG51D01.csv',
               fname='EG51D01.csv', kind='fx_quoted',
               locked='raw/ext_macro/cbc/10818_美元即期匯率及遠期信用狀美金利率/EG51D01.csv.gz',
               locked_sha='d8ae1620747ae39fb165c7cf77e9656aa1524c8822b2aed43d087029f63d6c76', col='美元即期匯率-銀行間收盤匯率(%)'),
    'F3': dict(url=CBC + '經研處/BP01D01.csv',
               enc='https://www.cbc.gov.tw/public/data/OpenData/%E7%B6%93%E7%A0%94%E8%99%95/BP01D01.csv',
               fname='BP01D01.csv', kind='fx_quoted',
               locked='raw/ext_macro/cbc/6563_我國與主要貿易對手通貨對美元之匯率/BP01D01.csv.gz',
               locked_sha='7f1a0e1bf89226ece2256c623e93c77bf40b97b7226a19494e2b7a69ae14f3e0', col='新台幣NTD/USD'),
}
F4_URL = ('https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{Y}/all'
          '?type=daily_treasury_yield_curve&field_tdr_date_value={Y}&page&_format=csv')
F4_LOCKED_DIR = 'raw/ext_usmkt/raw_dl/ustreasury'
F4_LOCKED_YEARS = tuple(range(2007, 2027))
F4_LOCKED_CONCAT_SHA = '8d2f4d8148f4516ac5c464230432bfe561072af57f4f5349d37aed3a6417071f'   # 1.2（只限 U1）
CMT_COL = '3 Mo'
ALLOWED_HOSTS = ('www.cbc.gov.tw', 'home.treasury.gov')
HOST_DAILY_CAP = {'www.cbc.gov.tw': 12, 'home.treasury.gov': 8, 'www.twse.com.tw': 3}       # 每台北日請求上限（證交所主站 ≤3；本程式不連）

# ---------------------------------------------------------------- 參數（寫死）
GAP_S = 3.2                       # 相鄰請求開始時間（PREREG ≥3 秒；取嚴 3.2）
RETRY_GAP_S = 600                 # 同一單位重試間隔 ≥10 分鐘
MAX_RETRIES = 3                   # 首次＋最多 3 次重試
SCHED_HM = (18, 30)               # 台北 18:30
WINDOW_S = 2 * 3600               # 排定時刻後 2 小時內
TIMEOUT_S = 60
BODY_MAX = 64 << 20
UA = 'c4a-fetch/1.0 (research data pipeline)'
TPE = dt.timezone(dt.timedelta(hours=8))
F_EVAL_DATES = ('2027-12-31', '2028-12-31', '2029-12-31', '2030-12-31')    # 7.9
EVAL_MAX_TD = 20                                                             # 1.4(d)(h)
BASE_MONTH = '2027-02'            # 0.3 基期 B 所屬月份；三支程式共用（m8）；15.2 順延時改此常數並重新核准（D-106 ⑤）
FIRST_ROUTINE_MONTH = '%04d-%02d' % ((int(BASE_MONTH[:4]) + 1, 1) if BASE_MONTH[5:] == '12' else (int(BASE_MONTH[:4]), int(BASE_MONTH[5:]) + 1))   # 1.4(d)：基期月份之次月
FX_REL_TH, FX_REL_HARD = Decimal('0.001'), Decimal('0.01')     # 1.4(g)：0.1%、1%
CMT_ABS_TH, CMT_ABS_HARD = Decimal('0.01'), Decimal('0.10')    # 1.4(g)：0.01、0.10 個百分點
MAX_INCONS_DAYS = 5
SS_REL_TH, SS_FRAC = Decimal('0.001'), Decimal('0.01')         # 12.1
ST_INCOMPLETE = '未完成（輸入不符）'

MANIFEST_COLS = ['f_code', 'year', 'url_encoded', 'request_utc', 'schedule', 'http_status', 'n_bytes', 'sha256', 'out_path',
                 'first_date', 'last_date', 'n_rows', 'header_sha256', 'result_code',
                 'row_type', 'run_id', 'attempt', 'eval_date', 'spec', 'approval_mode', 'code_sha256', 'config_sha256',
                 'mon_utc', 'mon_by', 'note', 'prev_sha256']
SCHED_ROUTINE, SCHED_EVAL = '例行', '評估'
BLOCK_CODES = ('BLOCKED_401', 'BLOCKED_403', 'BLOCKED_407', 'BLOCKED_429', 'BLOCKED_307', 'BLOCKED_3XX', 'CHALLENGE')   # m4：401／407 視同驗證頁
RETRY_CODES = ('HTTP_5XX', 'HTTP_4XX', 'TIMEOUT', 'NET_ERROR')


class Refuse(RuntimeError):
    """拒跑：核准、設定、鎖定檔、排程或路徑與 PREREG 不符；未發任何請求。"""


class FormatError(ValueError):
    """格式不符（1.4(f)）：表頭不同、日期不可解析或未遞增（F4：排序後重複）、值不是十進位字串。"""


SIGNED_COPY_COLS = ('f_code', 'year', 'request_utc', 'sha256', 'out_path', 'first_date', 'last_date', 'n_rows', 'header_sha256')   # m9：mon_approve 抄入 mon_ok 列之欄位
SIGNOFF_FX_RX = re.compile(r'FX-SIGNOFF (\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z) (MON[-A-Za-z0-9]{1,40}) (agents/c4a/forward/data/[^\s]+) ([0-9a-f]{64}) ([1-9]\d*) ([0-9a-f]{64})')


# ================================================================ 網址
def encode_url(u):
    return urllib.parse.quote(u, safe=':/?&=')


def f4_url(year):
    y = int(year)
    return F4_URL.format(Y=y)


for _k, _u in UNITS.items():
    assert encode_url(_u['url']) == _u['enc'], _k                     # 編碼可逐位元重現（1.4(a)、k4）
assert encode_url(f4_url(2027)) == f4_url(2027)


def unit_url(code, year=None):
    if code in UNITS:
        if year is not None:
            raise Refuse('%s 沒有年份' % code)
        return UNITS[code]['enc']
    if code == 'F4':
        return encode_url(f4_url(year))
    raise Refuse('未知版本單位 %r' % code)


def unit_fname(code, year=None):
    return UNITS[code]['fname'] if code in UNITS else 'par_yield_%d.csv' % int(year)


def unit_key(code, year=None):
    return code if code in UNITS else 'F4:%d' % int(year)


# ================================================================ 小工具
def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def _under(child, parent):
    c, p = os.path.realpath(child), os.path.realpath(parent)
    return c == p or c.startswith(p.rstrip(os.sep) + os.sep)


def tmp_root_ok():
    """比照 D-072 N1：暫存根不得是 /、repo 本身、repo 上層或位於 repo 內。"""
    t = os.path.realpath(tempfile.gettempdir())
    return t != os.path.dirname(t) and not _under(ROOT, t) and not _under(t, ROOT)


def utc_iso(t):
    return t.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def utc_stamp(t):
    return t.astimezone(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')


def parse_utc(s):
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z', s or ''):
        raise ValueError('UTC 時刻格式須為 YYYY-MM-DDTHH:MM:SSZ：%r' % s)
    return dt.datetime.strptime(s, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=dt.timezone.utc)


def tpe_date(t):
    return t.astimezone(TPE).date()


# ================================================================ 執行環境（正式／測試）
def urllib_transport(url, timeout=TIMEOUT_S, proxies=None):
    """發一次 GET（不跟重導、不帶 cookie）。回 dict(status, ctype, body, kind, error)。kind：None／'timeout'／'net'。"""
    class _NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    handlers = [_NoRedirect()]
    if proxies is not None:
        handlers.append(urllib.request.ProxyHandler(proxies))
    opener = urllib.request.build_opener(*handlers)
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'text/csv,text/plain,*/*'}, method='GET')
    try:
        with opener.open(req, timeout=timeout) as r:
            body = r.read(BODY_MAX + 1)
            return dict(status=int(r.status), ctype=r.headers.get('Content-Type', '') or '', body=body, kind=None, error=None)
    except urllib.error.HTTPError as e:
        try:
            body = e.read(BODY_MAX + 1) or b''
        except Exception:
            body = b''
        return dict(status=int(e.code), ctype=(e.headers.get('Content-Type', '') if e.headers else ''), body=body, kind=None, error=None)
    except (socket.timeout, TimeoutError) as e:
        return dict(status=None, ctype='', body=b'', kind='timeout', error=str(e)[:200])
    except urllib.error.URLError as e:
        kind = 'timeout' if isinstance(getattr(e, 'reason', None), (socket.timeout, TimeoutError)) else 'net'
        return dict(status=None, ctype='', body=b'', kind=kind, error=str(e)[:200])
    except OSError as e:
        return dict(status=None, ctype='', body=b'', kind='net', error=str(e)[:200])


@contextlib.contextmanager
def no_network():
    """m5：測試模式呼叫傳輸期間封鎖一切 socket 連線與名稱解析（含 loopback 與代理），違者 Refuse。"""
    def _deny(*a, **k):
        raise Refuse('測試模式不得連網（m5）')
    names = ('getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'create_connection')
    saved = {n: getattr(socket, n) for n in names}
    saved_m = (socket.socket.connect, socket.socket.connect_ex)
    for n in names:
        setattr(socket, n, _deny)
    socket.socket.connect = _deny; socket.socket.connect_ex = _deny
    try:
        yield
    finally:
        for n, f in saved.items():
            setattr(socket, n, f)
        socket.socket.connect, socket.socket.connect_ex = saved_m


class Env:
    """正式：Env()——root＝repo、transport／clock／sleep 不可注入。
    測試：Env(root＝系統暫存目錄內、repo 外之資料夾, transport＝假傳輸, clock, sleep)——所有讀寫都在該 root 下（含合成鎖定檔、DECISIONS、核准檔），
    不得使用真實傳輸；即使注入之傳輸包裝真實傳輸，呼叫期間 socket 亦全部封鎖（m5）。比照 D-072 N1：暫存根不合格即拒絕。"""
    def __init__(self, root=None, transport=None, clock=None, sleep=None, locked_sha=None):
        self.lsha = {c: u['locked_sha'] for c, u in UNITS.items()}
        self.lsha['F4'] = F4_LOCKED_CONCAT_SHA
        if root is None:
            if transport is not None or clock is not None or sleep is not None or locked_sha is not None:
                raise Refuse('正式模式不得注入 transport／clock／sleep／locked_sha')
            self.root, self.mode = ROOT, MODE_PROD
            self.transport, self.clock, self.sleep = urllib_transport, time.time, time.sleep
        else:
            r = os.path.realpath(root)
            if not tmp_root_ok():
                raise Refuse('暫存根不合格（/、repo 本身、repo 上層或在 repo 內），不得使用測試模式')
            if not _under(r, tempfile.gettempdir()) or r == os.path.realpath(tempfile.gettempdir()) or _under(r, ROOT):
                raise Refuse('測試 root 須在系統暫存目錄內、且不在 repo 內：%s' % root)
            if transport is None or transport is urllib_transport:
                raise Refuse('測試模式須注入假傳輸，不得使用真實傳輸')
            self.root, self.mode = r, MODE_TEST
            if locked_sha:                                     # 測試模式：合成鎖定檔的 sha（只在暫存 root 內有效）
                if set(locked_sha) - set(self.lsha):
                    raise Refuse('locked_sha 鍵不合')
                self.lsha.update(locked_sha)
            self.transport, self.clock, self.sleep = transport, (clock or time.time), (sleep or time.sleep)

    def p(self, rel):
        return os.path.join(self.root, rel)

    def now(self):
        return dt.datetime.fromtimestamp(self.clock(), dt.timezone.utc)


# ================================================================ 共用核准閘門（三支程式共用；D-107 B1、B2、m6、m8、n1、n2、n9）
def gate_load_pin(path):
    if not os.path.isfile(path):
        raise Refuse('找不到 approval_pin.txt（MON-C4A-B 尚未通過），一律拒跑')
    with open(path, 'rb') as f:
        raw = f.read()
    m = PIN_RX.fullmatch(raw)
    if not m:
        raise Refuse('approval_pin.txt 未填或格式不符（整檔須為 APPROVAL_FILE_SHA256 = \'<64 位小寫 hex>\' 加換行），拒跑')
    return m.group(1).decode('ascii'), sha256_bytes(raw)


def decision_lines(path):
    """DECISIONS 全部行 → [(行號, 行文字)]。"""
    if not os.path.isfile(path):
        raise Refuse('找不到 DECISIONS')
    with open(path, encoding='utf-8') as f:
        return [(i, ln.rstrip('\n')) for i, ln in enumerate(f, 1)]


def decision_rows_at(path):
    """一般 D 列 → [(D 編號, 行文字, 日期, 行號)]。"""
    out = []
    for i, ln in decision_lines(path):
        m = DEC_ROW_RX.match(ln)
        if m:
            out.append((m.group(2), ln, m.group(1), i))
    return out


def decision_cells(ln):
    """一般 D 列 → 各欄文字（以未跳脫之「|」切分、去首尾空白）；不是一般 D 列或列尾不是未跳脫之「|」→ None（不認列）。"""
    if not DEC_ROW_RX.match(ln):
        return None
    parts = _UNESC_PIPE.split(ln)
    if len(parts) < 3 or parts[0].strip() != '' or parts[-1].strip() != '':
        return None
    return [c.strip() for c in parts[1:-1]]


def decision_topic(ln):
    """P2、P7 共用（13.3；MON_AUDIT_P8R m2）：一般 D 列之議題欄（第 3 欄）。為空、含跳脫「\\|」或格式不明 → None（不認列）。"""
    cells = decision_cells(ln)
    if cells is None or len(cells) < 3:
        return None
    t = cells[2]
    if t == '' or '\\|' in t:
        return None
    return t


def decision_ruling(ln):
    """一般 D 列之裁決欄（DECISIONS 表頭第 5 欄）；欄數不足或格式不明 → None。"""
    cells = decision_cells(ln)
    if cells is None or len(cells) < 5:
        return None
    return cells[4]


def is_revocation_row(ln):
    """撤銷列（13.3、D-114 ②、D-116 ①〔m5 採（乙）從嚴〕）：同列含 CODE_C4A.sha256，且議題欄以「C4-A 撤銷 CODE_C4A.sha256」起首、
    或議題欄含「撤銷」、或裁決欄含「撤銷」。議題欄或裁決欄無法擷取（跳脫、欄數不足）時，全列含「撤銷」即視為撤銷列（不確定取嚴）。"""
    if CODE_TAG not in ln:
        return False
    t, r = decision_topic(ln), decision_ruling(ln)
    if t is None or r is None:
        return REVOKE_WORD in ln
    return t.startswith(TOPIC_REVOKE) or REVOKE_WORD in t or REVOKE_WORD in r


def classify_code_row(ln):
    """P7：議題欄含 CODE_C4A.sha256 之列依前綴分類 → 'revoke'、CLS_GENERAL、CLS_POSTFIX 或 None（其他前綴、暫停、格式不明）。"""
    if is_revocation_row(ln):
        return 'revoke'
    t = decision_topic(ln)
    if t is None or decision_ruling(ln) is None:
        return None
    if t.startswith(TOPIC_GENERAL):
        return CLS_GENERAL
    if t.startswith(TOPIC_POSTFIX):
        return CLS_POSTFIX
    return None


def code_row_pins(ln):
    """核定列之 (pin, approval_pin 檔 sha)：「核准 CODE_C4A.sha256 <pin>」「approval_pin <sha>」各須至少一處且各處一致，全列不含 APPROVAL_NEG；否則 None。"""
    pins, apins = set(ROW_PIN_RX.findall(ln)), set(ROW_APIN_RX.findall(ln))
    if len(pins) != 1 or len(apins) != 1 or any(w in ln for w in APPROVAL_NEG):
        return None
    return pins.pop(), apins.pop()


def _code_topic_rows(rows):
    return [r for r in rows if CODE_TAG in r[1] and (decision_topic(r[1]) or '').find(CODE_TAG) >= 0]


def _position_ok(cls, lineno, tf):
    """P8：一般核定列行號須小於 T_F 列；定版後修正核准列（含恢復）行號須大於 T_F 列（T_F 列須存在）。"""
    if tf is None:
        return False
    return lineno < tf['lineno'] if cls == CLS_GENERAL else lineno > tf['lineno']


def _check_restore(rows, R, tf, pin):
    """P9 (d)（D-115 ①、D-116 ②、MON_AUDIT_P8R2 m2）：恢復列 R 之核對。
    X＝R 之前最後一列撤銷列（is_revocation_row），須在 T_F 列之後；X 與 R 之間不得有議題欄含 CODE_C4A.sha256 之列；
    P＝X 之前最後一列「議題欄含 CODE_C4A.sha256 且非撤銷列」之列，須為依前綴、位置、pin／approval_pin 格式與 APPROVAL_NEG 判定有效之核定列
    （取嚴：P 本身無效即拒跑，不再往前找）；R 之 pin 須等於 P 之 pin。任一不符 → Refuse。"""
    before = [r for r in rows if r[3] < R[3] and CODE_TAG in r[1]]
    xs = [r for r in before if is_revocation_row(r[1])]
    if not xs:
        raise Refuse('恢復列（%s）之前無撤銷列，拒跑（15.3 續 (g)、P9 (d)）' % R[0])
    X = xs[-1]
    if X[3] <= tf['lineno']:
        raise Refuse('恢復列（%s）所對應之撤銷列（%s）不在定版列之後，拒跑（P9 (d)）' % (R[0], X[0]))
    mid = [r for r in _code_topic_rows(before) if r[3] > X[3]]
    if mid:
        raise Refuse('撤銷列（%s）與恢復列（%s）之間另有議題欄含 CODE_C4A.sha256 之列（%s），拒跑（P9 (d)）' % (X[0], R[0], mid[0][0]))
    prev = [r for r in _code_topic_rows(before) if r[3] < X[3] and not is_revocation_row(r[1])]
    if not prev:
        raise Refuse('撤銷列（%s）之前無核定列，恢復列（%s）無可恢復之 pin，拒跑（P9 (d)）' % (X[0], R[0]))
    P = prev[-1]
    cls = classify_code_row(P[1])
    pp = code_row_pins(P[1])
    if cls not in (CLS_GENERAL, CLS_POSTFIX) or pp is None or not _position_ok(cls, P[3], tf):
        raise Refuse('撤銷列（%s）之前最後一個核定列（%s）不是有效核定列，恢復列（%s）不成立，拒跑（P9 (d)）' % (X[0], P[0], R[0]))
    if pp[0] != pin:
        raise Refuse('恢復列（%s）之 pin 與最後一次撤銷（%s）前最後一個有效核定列（%s）之 pin 不同，拒跑（15.3 續 (g)、D-116 ②）' % (R[0], X[0], P[0]))
    return dict(revoke_row=X[0], restored_row=P[0])


def gate_check_decisions(path, pin, pin_sha, mode, tf):
    """P7～P9（13.3、15.3 續；D-112 ③、D-113 ①、D-114 ①②、D-115 ①、D-116 ①②）：核定列判定。回 dict(did, cls, lineno, line, mon_report, restore)。
    R＝所有一般 D 列中議題欄含 CODE_C4A.sha256 之最後一列（無 → 拒跑）。
    D-116 ①〔m5（乙）〕：R 之後若有任何一般 D 列在任何欄提到 CODE_C4A.sha256 → 拒跑（不寬於舊程式「最後一個提到該字樣之列」）。
    R 為撤銷列（is_revocation_row）、前綴不屬兩種核准前綴、格式不明 → 拒跑；R 須含「核准 CODE_C4A.sha256 <pin>」「approval_pin <pin 檔 sha>」且不含 APPROVAL_NEG。
    正式模式另：T_F 列須存在；位置（P8）；定版後修正核准列須寫「MON 報告 agents/c4a/<檔名> sha256 <12 hex>」恰一處（檔案核對見 gate_check_postfix）；
    恢復列（含「無程式差異」之定版後修正核准列）依 _check_restore（P9 (d)）。測試模式只做分類與 pin 核對，不做位置與 P9 核對（P8）。"""
    if mode not in (MODE_PROD, MODE_TEST):
        raise Refuse('mode 不合')
    rows = decision_rows_at(path)
    mention = [r for r in rows if CODE_TAG in r[1]]
    topic_rows = _code_topic_rows(rows)
    if not topic_rows:
        raise Refuse('DECISIONS 沒有任何議題欄含 CODE_C4A.sha256 之核定列，拒跑（13.3）')
    R = topic_rows[-1]
    did, ln, _, i = R
    if mention[-1][3] != i:
        raise Refuse('DECISIONS 核定列（%s）之後另有列（%s）提到 CODE_C4A.sha256，拒跑（D-116 ①、m5（乙））' % (did, mention[-1][0]))
    cls = classify_code_row(ln)
    if cls == 'revoke':
        raise Refuse('DECISIONS 議題欄含 CODE_C4A.sha256 之最後一列（%s）為撤銷列，拒跑（13.3、D-114 ②、D-116 ①）' % did)
    if cls is None:
        raise Refuse('DECISIONS 議題欄含 CODE_C4A.sha256 之最後一列（%s）不是「%s」或「%s」起首之核定列（或欄位格式不明），拒跑（P7）'
                     % (did, TOPIC_GENERAL, TOPIC_POSTFIX))
    pp = code_row_pins(ln)
    bad = [w for w in APPROVAL_NEG if w in ln]
    if bad:
        raise Refuse('DECISIONS 核定列（%s）含否定詞 %s，拒跑' % (did, '、'.join(bad)))
    if pp is None or pp != (pin, pin_sha):
        raise Refuse('DECISIONS 核定列（%s）不是「核准 CODE_C4A.sha256 <pin>」＋「approval_pin <pin 檔 sha>」之核定（或與 pin 不符），拒跑' % did)
    if cls == CLS_POSTFIX and RESTORE_MARK in ln:
        cls = CLS_RESTORE
    info = dict(did=did, cls=cls, lineno=i, line=ln, mon_report=None, restore=None)
    if mode == MODE_PROD:
        if tf is None:
            raise Refuse('正式模式 DECISIONS 須有 C4-A 定版列（T_F），拒跑（P8、D-109 m10）')
        if not _position_ok(cls, i, tf):
            raise Refuse('核定列（%s，%s）位置不符：一般核定列須在定版列（%s）之前、定版後修正核准列須在其後，拒跑（P8）' % (did, cls, tf['did']))
        if cls in (CLS_POSTFIX, CLS_RESTORE):
            mons = MON_REPORT_RX.findall(ln)
            if ln.count('MON 報告') != 1 or len(mons) != 1:
                raise Refuse('定版後修正核准列（%s）須恰一處「MON 報告 agents/c4a/<檔名> sha256 <前 12 碼>」，拒跑（P9 (a)）' % did)
            info['mon_report'] = mons[0]
        if cls == CLS_RESTORE:
            info['restore'] = _check_restore(rows, R, tf, pin)
    return info


def parse_approval_file(raw):
    """核准檔嚴格格式：ASCII、LF 結尾、無 CR、每行「<64 hex>␣␣agents/c4a/<路徑>」、路徑不重複、依路徑排序；須含 REQUIRED_LISTED 全部（n9、13.3 九行）。"""
    try:
        txt = raw.decode('ascii')
    except UnicodeDecodeError:
        raise Refuse('核准檔不是純 ASCII')
    if not txt.endswith('\n') or '\r' in txt:
        raise Refuse('核准檔須以 LF 結尾、不得含 CR')
    out = {}
    for ln in txt[:-1].split('\n'):
        m = re.fullmatch(r'([0-9a-f]{64})  (agents/c4a/[^\s]+)', ln)
        if not m or '..' in m.group(2) or m.group(2) in out:
            raise Refuse('核准檔行格式不符：%r' % ln)
        out[m.group(2)] = m.group(1)
    if list(out) != sorted(out):
        raise Refuse('核准檔各行須依路徑排序')
    miss = [r for r in REQUIRED_LISTED if r not in out]
    if miss:
        raise Refuse('核准檔未列 %s（D-106 ⑬、13.3：PREREG、SRC_NAMING、config.json、三支程式與三支測試皆須列），拒跑' % '、'.join(miss))
    return out


def gate_check_prereg(root):
    """m6：PREREG 檔 sha 須等於 PREREG_SHA256（定版後改為定版 sha）。"""
    p = os.path.join(root, PREREG_REL)
    if not os.path.isfile(p) or sha256_file(p) != PREREG_SHA256:
        raise Refuse('%s 不存在或 sha256 ≠ PREREG_SHA256（%s…），拒跑' % (PREREG_REL, PREREG_SHA256[:12]))
    return PREREG_SHA256


def gate_check_src_naming(root, listed):
    """P12（D-115 ②）：SRC_NAMING_15_1_0.txt 實際 sha256＝SRC_NAMING_SHA256，且核准檔該行 sha＝SRC_NAMING_SHA256；核准檔 PREREG 一行亦須＝PREREG_SHA256。"""
    p = os.path.join(root, SRC_NAMING_REL)
    if os.path.islink(p) or not os.path.isfile(p) or sha256_file(p) != SRC_NAMING_SHA256:
        raise Refuse('%s 不存在、為符號連結或 sha256 ≠ SRC_NAMING_SHA256（%s…），拒跑（P12）' % (SRC_NAMING_REL, SRC_NAMING_SHA256[:12]))
    if listed.get(SRC_NAMING_REL) != SRC_NAMING_SHA256:
        raise Refuse('核准檔 %s 一行之 sha256 ≠ SRC_NAMING_SHA256，拒跑（P12）' % SRC_NAMING_REL)
    if listed.get(PREREG_REL) != PREREG_SHA256:
        raise Refuse('核准檔 %s 一行之 sha256 ≠ PREREG_SHA256，拒跑' % PREREG_REL)
    return SRC_NAMING_SHA256


def gate_check_postfix(root, info, listed, tf):
    """P9 (a)(b)（只限正式模式、R 為定版後修正核准列〔含恢復〕）：
    (a) MON 報告 agents/c4a/<檔名> 存在、不是符號連結、直接位於 agents/c4a/ 下，實際 sha256 開頭＝所記 12 碼；
    (b) 核准檔 PREREG 一行＝PREREG_SHA256、SRC_NAMING 一行＝SRC_NAMING_SHA256、config.json 一行＝定版列所記 config.json sha。"""
    name, pre = info['mon_report']
    if not MON_REPORT_NAME_RX.fullmatch(name):
        raise Refuse('定版後修正核准列（%s）所記 MON 報告檔名不是 MON_AUDIT_ 起首，拒跑（P9 (a)、n2）' % info['did'])
    c4a_dir = os.path.join(root, 'agents', 'c4a')
    p = os.path.join(c4a_dir, name)
    if os.path.islink(p) or not os.path.isfile(p) or os.path.realpath(os.path.dirname(p)) != os.path.realpath(c4a_dir):
        raise Refuse('定版後修正核准列（%s）所記 MON 報告 agents/c4a/%s 不存在或為符號連結，拒跑（P9 (a)）' % (info['did'], name))
    if not sha256_file(p).startswith(pre):
        raise Refuse('MON 報告 agents/c4a/%s 之 sha256 開頭 ≠ 核准列所記 %s，拒跑（P9 (a)）' % (name, pre))
    if listed.get(PREREG_REL) != PREREG_SHA256 or listed.get(SRC_NAMING_REL) != SRC_NAMING_SHA256:
        raise Refuse('定版後修正之核准檔 PREREG／SRC_NAMING 一行與常數不符，拒跑（P9 (b)、15.3 續 (a)）')
    if tf is None or tf.get('config_sha') is None or listed.get(CONFIG_REL) != tf['config_sha']:
        raise Refuse('定版後修正之核准檔 config.json 一行與定版列所記 config.json sha 不符，拒跑（P9 (b)、15.3 續 (a)）')
    return True


TOOLS_REL = 'agents/c4a/forward/tools'


BENCHMARK_REL = 'benchmark'


def gate_check_pycache(root, self_file):
    """n18（MON_AUDIT_B2）＋m3（MON_AUDIT_C1、D-118 ②）：-B 只禁止寫 .pyc、不禁止讀既有 __pycache__。
    sys.pycache_prefix 不是 PYCACHE_PREFIX（檔頭設定被改動）→ 拒跑；
    root 下 agents/c4a/forward/tools/__pycache__、benchmark/__pycache__ 或執行中程式所在資料夾之 __pycache__ 存在（含符號連結、懸空連結）→ 拒跑。"""
    if sys.pycache_prefix != PYCACHE_PREFIX or not sys.dont_write_bytecode:
        raise Refuse('sys.pycache_prefix／dont_write_bytecode 不是程式檔頭所設（可能載入未核准之位元組碼），拒跑（m3）')
    for d in sorted({os.path.join(root, TOOLS_REL), os.path.join(root, BENCHMARK_REL), os.path.dirname(os.path.realpath(self_file))}):
        if os.path.lexists(os.path.join(d, '__pycache__')):
            raise Refuse('%s 下有 __pycache__（可能載入未核准之位元組碼），拒跑（n18）' % d)
    return True


def gate_verify(root, mode, self_rel, self_file):
    """三支程式共用之正式／測試核准（root＝repo 或測試 root）。回 dict(approval_sha256, decisions_row, approval_class, decisions_lineno, listed, prereg_sha256, src_naming_sha256)。
    步驟：mode → pin → T_F 列（P2；正式模式須存在）→ DECISIONS 核定列（P7～P9）→ 核准檔 sha＝pin → 必列九檔 → 所列每檔 sha →
    （正式）執行中程式即 self_rel（n1）→ PREREG sha（m6）→ SRC_NAMING（P12）→（正式、定版後修正核准列）P9 (a)(b)。"""
    if mode not in (MODE_PROD, MODE_TEST):
        raise Refuse('mode 不合')
    gate_check_pycache(root, self_file)
    pin, pin_sha = gate_load_pin(os.path.join(root, PIN_REL))
    dec = os.path.join(root, DECISIONS_REL)
    tf = tf_row(dec)
    if mode == MODE_PROD and tf is None:
        raise Refuse('正式模式 DECISIONS 須有 C4-A 定版列（T_F），拒跑（D-109 m10、P5／P8）')
    info = gate_check_decisions(dec, pin, pin_sha, mode, tf)
    p = os.path.join(root, APPROVAL_REL)
    if not os.path.isfile(p):
        raise Refuse('核准檔不存在（MON-C4A-B 尚未通過），拒跑')
    with open(p, 'rb') as f:
        raw = f.read()
    got = sha256_bytes(raw)
    if got != pin:
        raise Refuse('核准檔 sha256 %s ≠ pin %s，拒跑' % (got, pin))
    listed = parse_approval_file(raw)
    for rel, sha in listed.items():
        q = os.path.join(root, rel)
        if not os.path.isfile(q) or sha256_file(q) != sha:
            raise Refuse('%s 不存在或 sha256 與核准檔不符（程式或設定已改動），拒跑' % rel)
    if self_rel not in listed:
        raise Refuse('核准檔未列 %s，拒跑' % self_rel)
    if mode == MODE_PROD and os.path.realpath(self_file) != os.path.realpath(os.path.join(root, self_rel)):
        raise Refuse('執行中的程式不是 %s（不得執行複本），拒跑' % self_rel)
    prereg = gate_check_prereg(root)
    srcn = gate_check_src_naming(root, listed)
    if mode == MODE_PROD and info['cls'] in (CLS_POSTFIX, CLS_RESTORE):
        gate_check_postfix(root, info, listed, tf)
    return dict(approval_sha256=got, decisions_row=info['did'], approval_class=info['cls'], decisions_lineno=info['lineno'],
                listed=listed, prereg_sha256=prereg, src_naming_sha256=srcn)


def load_config_at(path):
    """1.4(b)：整檔須為 JSON 物件，只有 treasury_enabled 一鍵且為布林（三支程式同一口徑，m8(a)）。"""
    try:
        with open(path, encoding='utf-8') as f:
            cfg = json.load(f)
    except (OSError, ValueError) as e:
        raise Refuse('config.json 無法讀取或不是 JSON：%s' % e)
    if not isinstance(cfg, dict) or set(cfg) != {'treasury_enabled'} or not isinstance(cfg['treasury_enabled'], bool):
        raise Refuse('config.json 須為 {"treasury_enabled": true|false}，不得有其他鍵')
    return cfg


def tf_row(path):
    """B1（D-119 ②）：T_F 列之前（無 T_F 時全檔）任何一行含全長 PREREG_SHA256 → Refuse。
    P2（D-111 ①、D-112 ②；4.0 (iv)）：T_F 列＝議題欄以「C4-A 定版列」起首、且含 PREREG_SHA256 之一般 D 列；回 dict 或 None。
    議題欄以「C4-A 定版列」起首之列兩列以上（不論是否含 sha）、或議題欄有此起首但無法擷取（跳脫「\\|」）→ Refuse。
    同時解析（P1）：spec_stated（只認「美元腿：U0」「美元腿：U1」，全形冒號逐字、全列恰一次，「美元腿」字樣亦只一次）、
    config_sha（「config.json sha256 <64 hex>」恰一處）與 problems（任一項不符之說明；tf_check 時即拒跑）。"""
    cands = []
    for did, ln, date, i in decision_rows_at(path):
        cells = decision_cells(ln)
        raw_topic = cells[2] if cells is not None and len(cells) >= 3 else None
        if raw_topic is None:
            parts = _UNESC_PIPE.split(ln)
            raw_topic = parts[3].strip() if len(parts) > 3 else ''
        if raw_topic.startswith(TOPIC_TF):
            if decision_topic(ln) is None:
                raise Refuse('DECISIONS 第 %d 行（%s）議題欄以「%s」起首但無法擷取（含跳脫「\\|」或欄位格式不明），拒跑（P2）' % (i, did, TOPIC_TF))
            cands.append((did, ln, date, i))
    if len(cands) >= 2:
        raise Refuse('DECISIONS 議題欄以「%s」起首之列有 %d 列（%s），拒跑（4.0 (iv)、P2）' % (TOPIC_TF, len(cands), '、'.join(c[0] for c in cands)))
    # B1（MON_AUDIT_C1、D-118 ①；D-119 ② 從嚴）：定版列（T_F）之前任何一行（不限一般 D 列）含全長 PREREG_SHA256 → 拒跑；
    # 無 T_F 列時，DECISIONS 任何一行含全長 PREREG_SHA256 即拒跑（4.0 (iv)：T_F 之前不得寫全長定版 sha）。正式、測試模式同（tf_row 兩模式共用）。
    # 此條涵蓋 D-118 ① 之判定（第一個含 C4-A／定版／全長 sha 之列不是 T_F 列）。
    tf_ok = bool(cands) and PREREG_SHA256 in cands[0][1]
    tf_ln = cands[0][3] if tf_ok else None
    early = [i for i, l in decision_lines(path) if PREREG_SHA256 in l and (tf_ln is None or i < tf_ln)]
    if early:
        raise Refuse('DECISIONS 第 %s 行含全長 PREREG sha256，但位於定版列（議題欄以「%s」起首、含全長 sha 之唯一列）之前或無定版列，'
                     '拒跑（4.0 (iv)、B1、D-119 ②）' % ('、'.join(map(str, early)), TOPIC_TF))
    if not tf_ok:
        return None
    did, ln, date, i = cands[0]
    problems = []
    n0, n1 = ln.count(USD_LEG[0]), ln.count(USD_LEG[1])
    if n0 + n1 != 1 or ln.count('美元腿') != 1:
        problems.append('美元腿未以「美元腿：U0」或「美元腿：U1」恰記一次')
    if re.search(r'採\s*U[01]', ln):
        problems.append('含「採 U0／採 U1」寫法')
    neg = [w for w in APPROVAL_NEG + PO_NEG if w in ln]
    if neg:
        problems.append('含否定詞 %s' % '、'.join(sorted(set(neg))))
    if CODE_TAG in ln:
        problems.append('提及 CODE_C4A.sha256')
    if ('PREREG sha256 %s' % PREREG_SHA256) not in ln:
        problems.append('未含「PREREG sha256 <定版檔全長 sha256>」')
    cs = TF_CONFIG_RX.findall(ln)
    if len(cs) != 1 or ln.count('config.json sha256') != 1:
        problems.append('未恰含一處「config.json sha256 <64 hex>」')
    spec = ('U0' if n0 == 1 else 'U1') if (n0 + n1 == 1) else None
    return dict(did=did, date=date, lineno=i, line=ln, spec_stated=(spec if not problems else None),
                config_sha=(cs[0] if len(cs) == 1 else None), problems=problems)


def tf_check(tf, root, listed):
    """P1：定版列規格與 config.json 綁定。problems 非空、或所記 config.json sha ≠ 實際 config.json sha、或（給 listed 時）≠ 核准檔所列 → Refuse。回 spec_stated。"""
    if tf['problems']:
        raise Refuse('DECISIONS 定版列（%s）不合 4.0 (iv)：%s，拒跑' % (tf['did'], '；'.join(tf['problems'])))
    real = sha256_file(os.path.join(root, CONFIG_REL)) if os.path.isfile(os.path.join(root, CONFIG_REL)) else None
    if tf['config_sha'] != real or (listed is not None and listed.get(CONFIG_REL) != tf['config_sha']):
        raise Refuse('DECISIONS 定版列（%s）所記 config.json sha256 與實際 config.json 或核准檔所列不符，拒跑（P1）' % tf['did'])
    return tf['spec_stated']


def owner_approval(path):
    """D-107 B2、D-112 ①、D-115 ③（P6）：產品擁有者核准（U1 前提）。只認列首為 OWNER-APPROVAL 之專用格式列；一般 D 列一律不算。
    格式不符之 OWNER-APPROVAL 列 → Refuse（不得猜測；不論 config）。
    (b) T_F 列之前（無 T_F 時為全部）之 C4-A OWNER 列，日期須依行序不遞減，且（有 T_F 時）不得晚於 T_F 列日期；不符 → Refuse（不論 config）。
    (a) 只看行號小於 T_F 列者：核准列須日期 < T_F 列日期；撤銷列（第 5 欄含「撤銷」或整列含 PO_NEG 任一詞）日期 ≤ T_F 列日期即納入；
        取納入者最後一列，為撤銷列、第 4 欄非核准句或含 PO_NEG → 未核准。無 T_F 列 → 未核准。
    回 dict(approved, reason, row_lineno, tf)。"""
    lines = decision_lines(path)
    tf = tf_row(path)
    cands = []
    for i, ln in lines:
        if not ln.startswith('| %s |' % OWNER_TAG):
            continue
        m = OWNER_ROW_RX.match(ln)
        if not m:
            raise Refuse('DECISIONS 第 %d 行 OWNER-APPROVAL 列格式不符（須為 | OWNER-APPROVAL | YYYY-MM-DD | C4-A | <句> | <核准人> |），拒跑' % i)
        try:
            dt.date.fromisoformat(m.group(1))
        except ValueError:
            raise Refuse('DECISIONS 第 %d 行 OWNER-APPROVAL 列核准日期無效' % i)
        if m.group(2) == 'C4-A':
            revoke = ('撤銷' in m.group(4)) or any(w in ln for w in PO_NEG)
            cands.append((i, m.group(1), m.group(3), ln, revoke))
    scope = [c for c in cands if tf is None or c[0] < tf['lineno']]
    for a, b in zip(scope, scope[1:]):
        if b[1] < a[1]:
            raise Refuse('DECISIONS 產品擁有者 OWNER-APPROVAL 列日期未依行序不遞減（第 %d 行 %s 在第 %d 行 %s 之後），拒跑（4.0 (i)、P6 (b)）' % (b[0], b[1], a[0], a[1]))
    if tf is not None:
        late = [c for c in scope if c[1] > tf['date']]
        if late:
            raise Refuse('DECISIONS 產品擁有者 OWNER-APPROVAL 列（第 %d 行）位於定版列之前但日期晚於定版列日期，拒跑（4.0 (i)、P6 (b)）' % late[0][0])
    if tf is None:
        return dict(approved=False, reason='DECISIONS 尚無 C4-A 定版列（T_F），U1 不成立', row_lineno=None, tf=None)
    incl = [c for c in scope if (c[4] and c[1] <= tf['date']) or (not c[4] and c[1] < tf['date'])]
    if not incl:
        return dict(approved=False, reason='T_F 前無有效之 C4-A OWNER-APPROVAL 列', row_lineno=None, tf=tf)
    i, d, sentence, ln, revoke = incl[-1]
    if revoke or sentence != PO_MARKER or any(w in ln for w in PO_NEG):
        return dict(approved=False, reason='T_F 前最後一個納入之 OWNER-APPROVAL 列（第 %d 行）為撤銷列、不是核准句或含否定詞' % i, row_lineno=i, tf=tf)
    return dict(approved=True, reason='ok', row_lineno=i, approval_date=d, tf=tf)


def spec_gate(root, mode, listed=None):
    """三支程式共用（m8、P5〔m10〕、P1、P6）：config.json → U0／U1。
    owner_approval 在 U0／U1 下都呼叫（P6 (b)：格式不符或日期錯置一律拒跑）。
    正式模式：須給 listed（核准檔所列）、T_F 列須存在，且其「美元腿：U0／U1」與 config.json 一致、所記 config.json sha 與實檔及核准檔一致（P1）。
    測試模式：T_F 列不強制；但若存在，核對同正式模式。U1 須產品擁有者核准成立。"""
    if mode not in (MODE_PROD, MODE_TEST):
        raise Refuse('mode 不合')
    cfg = load_config_at(os.path.join(root, CONFIG_REL))
    spec = 'U1' if cfg['treasury_enabled'] else 'U0'
    dec = os.path.join(root, DECISIONS_REL)
    tf = tf_row(dec)
    oa = owner_approval(dec)
    if mode == MODE_PROD:
        if listed is None:
            raise Refuse('正式模式 spec_gate 須給核准檔所列 sha（P1）')
        if tf is None:
            raise Refuse('正式模式 DECISIONS 須有 C4-A 定版列（議題欄以「%s」起首、含 PREREG_SHA256），拒跑（4.0 (v)、D-109 m10）' % TOPIC_TF)
    if tf is not None:
        st = tf_check(tf, root, listed)
        if st != spec:
            raise Refuse('DECISIONS 定版列（%s）所記規格（%s）與 config.json（%s）不一致，拒跑（4.0）' % (tf['did'], st, spec))
    po = None
    if spec == 'U1':
        if not oa['approved']:
            raise Refuse('config.json 為 treasury_enabled＝true（U1），但產品擁有者核准不成立（%s），拒跑（4.0）' % oa['reason'])
        po = 'OWNER-APPROVAL@%d' % oa['row_lineno']
    return dict(spec=spec, po_row=po, tf=(tf['did'] if tf else None))


# ================================================================ 本程式之核准、設定、鎖定檔
def load_pin(env):
    return gate_load_pin(env.p(PIN_REL))


def decision_rows(env):
    return [(d, ln) for d, ln, _, _ in decision_rows_at(env.p(DECISIONS_REL))]


def check_decisions_approval(env, pin, pin_sha):
    dec = env.p(DECISIONS_REL)
    return gate_check_decisions(dec, pin, pin_sha, env.mode, tf_row(dec))['did']


def verify_approval(env):
    return gate_verify(env.root, env.mode, FETCH_REL, os.path.abspath(__file__))


def load_config(env):
    return load_config_at(env.p(CONFIG_REL))


def check_po_approval(env):
    """U1 前提（4.0；D-107 B2）：回 'OWNER-APPROVAL@<行號>'；不成立 → Refuse。"""
    oa = owner_approval(env.p(DECISIONS_REL))
    if not oa['approved']:
        raise Refuse('config.json 為 treasury_enabled＝true（U1），但產品擁有者核准不成立（%s），拒跑（4.0）' % oa['reason'])
    return 'OWNER-APPROVAL@%d' % oa['row_lineno']


def f4_locked_paths(env):
    return [env.p('%s/par_yield_%d.csv' % (F4_LOCKED_DIR, y)) for y in F4_LOCKED_YEARS]


def verify_locked(env, spec):
    """1.2(c)：所用鎖定檔 sha 須與 1.2 相符，不符即停止。"""
    for code, u in UNITS.items():
        p = env.p(u['locked'])
        if not os.path.isfile(p) or sha256_file(p) != env.lsha[code]:
            raise Refuse('%s 鎖定檔 %s sha256 與 1.2 不符或不存在，拒跑' % (code, u['locked']))
    if spec == 'U1':
        h = hashlib.sha256()
        for p in f4_locked_paths(env):
            if not os.path.isfile(p):
                raise Refuse('F4 鎖定檔缺 %s' % p)
            with open(p, 'rb') as f:
                h.update(f.read())
        if h.hexdigest() != env.lsha['F4']:
            raise Refuse('par_yield_2007～2026 串接 sha256 與 1.2 不符，拒跑')


def startup(env):
    """每次啟動：核准（共用閘門）→ 規格（spec_gate：設定檔、U1 產品擁有者核准、定版列一致）→ 鎖定檔。任一不符 → Refuse（未發請求）。"""
    ap = verify_approval(env)
    sg = spec_gate(env.root, env.mode, ap['listed'])                       # P5（m10）：傳 env.mode
    verify_locked(env, sg['spec'])
    return dict(spec=sg['spec'], po_row=sg['po_row'], approval_sha256=ap['approval_sha256'], decisions_row=ap['decisions_row'],
                approval_class=ap['approval_class'],
                code_sha256=ap['listed'][FETCH_REL], config_sha256=ap['listed'][CONFIG_REL], prereg_sha256=ap['prereg_sha256'])


# ================================================================ 解析（1.4(f)）
_DEC_RX = re.compile(r'-?\d+(\.\d+)?')


def _dec(s, where, allow_neg=False):
    if not _DEC_RX.fullmatch(s) or (s.startswith('-') and not allow_neg):
        raise FormatError('%s：值不是十進位字串：%r' % (where, s))
    return s


def _ymd(s, where):
    if not re.fullmatch(r'\d{8}', s):
        raise FormatError('%s：日期不是 YYYYMMDD：%r' % (where, s))
    try:
        return dt.date(int(s[:4]), int(s[4:6]), int(s[6:])).isoformat()
    except ValueError:
        raise FormatError('%s：無效日期 %r' % (where, s))


def _us_date(s, where):
    m1 = re.fullmatch(r'(\d{2})/(\d{2})/(\d{4})', s); m2 = re.fullmatch(r'(\d{4})-(\d{2})-(\d{2})', s)
    try:
        if m1:
            return dt.date(int(m1.group(3)), int(m1.group(1)), int(m1.group(2))).isoformat()
        if m2:
            return dt.date(int(m2.group(1)), int(m2.group(2)), int(m2.group(3))).isoformat()
    except ValueError:
        pass
    raise FormatError('%s：日期格式不符 %r' % (where, s))


def _text(raw):
    try:
        return raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise FormatError('不是 UTF-8')


def parse_unit(code, raw):
    """原樣位元組 → dict(header, header_sha256, rows=[(ISO 日期, 十進位字串或 None)] 依日期遞增, first_date, last_date, n_rows)。
    表頭＝第一行文字（去 BOM、去行尾）；header_sha256＝其 UTF-8 位元組 sha256。無值＝None。
    日期（1.4(f)；D-106 ②、D-107 B3）：F1～F3 依檔內順序須嚴格遞增；F4（財政部實檔為新到舊）先解析、依日期排序，再要求無重複（即排序後嚴格遞增），
    與 c4a_engine.parse_par_yield_csv 同一口徑。"""
    if not raw:
        raise FormatError('空檔')
    txt = _text(raw)
    lines = txt.replace('\r\n', '\n').replace('\r', '\n').split('\n')
    header = lines[0]
    rows = []
    if code == 'F1':
        if header.split(',') != ['日期', UNITS['F1']['col']]:
            raise FormatError('F1 表頭不符')
        for ln in lines[1:]:
            if ln == '':
                continue
            p = ln.split(',')
            if len(p) != 2:
                raise FormatError('F1 列欄數不符')
            v = p[1].strip()
            rows.append((_ymd(p[0], 'F1'), None if v == '' else _dec(v, 'F1')))
    elif code in ('F2', 'F3'):
        rd = list(csv.reader(io.StringIO(txt)))
        hdr = rd[0] if rd else []
        col = UNITS[code]['col']
        if hdr.count(col) != 1 or not hdr:
            raise FormatError('%s 表頭無「%s」欄' % (code, col))
        iv = hdr.index(col)
        for r in rd[1:]:
            if not r or all(c.strip() == '' for c in r):
                continue
            if len(r) != len(hdr):
                raise FormatError('%s 列欄數不符' % code)
            v = r[iv].strip()
            rows.append((_ymd(r[0].strip(), code), None if v in ('', '-') else _dec(v, code)))
    elif code == 'F4':
        rd = list(csv.reader(io.StringIO(txt)))
        hdr = [h.strip() for h in rd[0]] if rd else []
        if 'Date' not in hdr or hdr.count(CMT_COL) != 1:
            raise FormatError('F4 表頭無 Date 或「3 Mo」欄（欄名改變，12.1）')
        i_d, i_v = hdr.index('Date'), hdr.index(CMT_COL)
        for r in rd[1:]:
            if not r or all(c.strip() == '' for c in r):
                continue
            if len(r) != len(hdr):
                raise FormatError('F4 列欄數不符')
            v = r[i_v].strip()
            rows.append((_us_date(r[i_d].strip(), 'F4'), None if v in ('', 'N/A') else _dec(v, 'F4', allow_neg=True)))
    else:
        raise FormatError('未知單位 %r' % code)
    if not rows:
        raise FormatError('%s 無資料列' % code)
    if code == 'F4':
        rows = sorted(rows, key=lambda r: r[0])                 # B3：F4 解析後依日期排序
    ds = [d for d, _ in rows]
    if any(b <= a for a, b in zip(ds, ds[1:])):
        raise FormatError(('%s 日期重複（排序後未嚴格遞增；1.4(f)、D-106 ②）' if code == 'F4' else '%s 日期未嚴格遞增（1.4(f)）') % code)
    return dict(header=header, header_sha256=sha256_bytes(header.encode('utf-8')), rows=rows,
                first_date=ds[0], last_date=ds[-1], n_rows=len(rows))


def read_locked(env, code, year=None):
    """1.2 鎖定檔（只讀；sha 先核對）→ parse_unit 結果。F4：year 為 None 時回 2007～2026 合併（各年檔解析排序後依年序串接，須跨年嚴格遞增），
    否則回該年（Y≥2027 → 2026 年檔，供表頭比對）。"""
    if code in UNITS:
        p = env.p(UNITS[code]['locked'])
        if sha256_file(p) != env.lsha[code]:
            raise Refuse('%s 鎖定檔 sha256 與 1.2 不符' % code)
        with gzip.open(p, 'rb') as f:
            return parse_unit(code, f.read())
    verify_locked(env, 'U1')
    paths = f4_locked_paths(env)
    if year is not None:
        y = min(int(year), F4_LOCKED_YEARS[-1])
        with open(paths[F4_LOCKED_YEARS.index(y)], 'rb') as f:
            return parse_unit('F4', f.read())
    parts = []
    for p in paths:
        with open(p, 'rb') as f:
            parts.append(parse_unit('F4', f.read()))
    rows = [r for pt in parts for r in pt['rows']]
    ds = [d for d, _ in rows]
    if any(b <= a for a, b in zip(ds, ds[1:])):
        raise FormatError('F4 鎖定檔跨年日期重複或未遞增')
    return dict(header=parts[-1]['header'], header_sha256=parts[-1]['header_sha256'], rows=rows,
                first_date=ds[0], last_date=ds[-1], n_rows=len(rows))


def check_against_locked(env, code, year, raw):
    """parse_unit＋表頭與鎖定檔表頭相同（不同 → FormatError 格式不符）。"""
    got = parse_unit(code, raw)
    lk = read_locked(env, code, year if code == 'F4' else None)
    if got['header'] != lk['header']:
        raise FormatError('%s 表頭與 1.2 鎖定檔表頭不同（格式不符）' % code)
    return got


# ================================================================ 市場日曆（排程用）
def load_holidays(env, years):
    """證交所 holidaySchedule JSON（只讀；最新抓取資料夾優先，以該資料夾 SHA256SUMS 驗證）。名稱含「交易日」者為交易日，其餘為休市。缺年份 → Refuse。"""
    hol = set()
    for y in sorted(set(int(x) for x in years)):
        cands = sorted(glob.glob(os.path.join(env.p(HOLIDAY_REL), '*', 'twse_holidaySchedule_%d.json' % y)))
        if not cands:
            raise Refuse('休市日檔缺 %d 年，無法判定市場交易日，拒跑（D-106 ④：2028 年檔須於 2027-12-31 前補上）' % y)
        p = cands[-1]
        sums = os.path.join(os.path.dirname(p), 'SHA256SUMS')
        ok = False
        if os.path.isfile(sums):
            with open(sums, encoding='utf-8') as f:
                for ln in f:
                    t = ln.split()
                    if len(t) >= 2 and t[1] == os.path.basename(p):
                        ok = (t[0] == sha256_file(p))
        if not ok:
            raise Refuse('休市日檔 %s 未列於 SHA256SUMS 或 sha 不符，拒跑' % os.path.basename(p))
        with open(p, encoding='utf-8') as f:
            d = json.load(f)
        for r in d.get('data') or []:
            if len(r) >= 2 and '交易日' not in str(r[1]):
                try:
                    hol.add(dt.date.fromisoformat(str(r[0])[:10]))
                except ValueError:
                    pass
    return hol


def is_td(d, hol):
    return d.weekday() < 5 and d not in hol


def tds_after(d, n, hol):
    out, x = [], d
    while len(out) < n:
        x += dt.timedelta(days=1)
        if is_td(x, hol):
            out.append(x)
    return out


def last_td_on_or_before(d, hol):
    x = d
    while not is_td(x, hol):
        x -= dt.timedelta(days=1)
    return x


def nth_td_of_month(y, m, n, hol):
    x, k = dt.date(y, m, 1), 0
    while x.month == m:
        if is_td(x, hol):
            k += 1
            if k == n:
                return x
        x += dt.timedelta(days=1)
    return None


def eval_days(env, eval_date):
    """評估日之後第 1～20 個市場交易日（含）。"""
    e = dt.date.fromisoformat(eval_date)
    hol = load_holidays(env, [e.year, e.year + 1])
    return tds_after(e, EVAL_MAX_TD, hol), last_td_on_or_before(e, hol)


def classify_schedule(env, t):
    """回 (排程類別, 評估日或 '')；不符排程 → Refuse。"""
    lt = t.astimezone(TPE); today = lt.date()
    hol = load_holidays(env, [today.year])
    if not is_td(today, hol):
        raise Refuse('今日（台北 %s）不是市場交易日，不執行' % today)
    st = dt.datetime(today.year, today.month, today.day, SCHED_HM[0], SCHED_HM[1], tzinfo=TPE)
    if not (st <= lt < st + dt.timedelta(seconds=WINDOW_S)):
        raise Refuse('執行時刻 %s（台北）不在 18:30 後 2 小時內，不執行' % lt.strftime('%H:%M'))
    for e in F_EVAL_DATES:
        ed = dt.date.fromisoformat(e)
        if ed < today <= ed + dt.timedelta(days=60):          # 20 個市場交易日必在 60 個日曆天內
            days, _ = eval_days(env, e)
            if today in days:
                return SCHED_EVAL, e
    if today.strftime('%Y-%m') >= FIRST_ROUTINE_MONTH and nth_td_of_month(today.year, today.month, 3, hol) == today:
        return SCHED_ROUTINE, ''
    raise Refuse('今日（台北 %s）不是例行（每月第 3 個市場交易日）或評估排程日，不執行' % today)


# ================================================================ MANIFEST_FX（只追加；雜湊鏈＋MON 簽核清單，D-107 B5）
def read_signoffs(env):
    """MON 簽核清單（agents/c4a/MON_SIGNOFF_FX.txt；本程式只讀不寫）。每行：
    FX-SIGNOFF|FX-VOID <mon_utc> <MON 代號> <out_path> <sha256> <至該 mon_ok 列之資料列數> <至該列之 MANIFEST_FX 位元組 sha256>。
    FX-VOID＝MON 宣告該 mon_ok 列作廢（不核可，亦不視為偽造）。格式不符 → Refuse。"""
    p = env.p(SIGNOFF_FX_REL)
    if not os.path.exists(p):
        return []
    with open(p, 'rb') as f:
        raw = f.read()
    try:
        txt = raw.decode('ascii')
    except UnicodeDecodeError:
        raise Refuse('MON_SIGNOFF_FX.txt 不是純 ASCII，拒跑')
    if txt and (not txt.endswith('\n') or '\r' in txt):
        raise Refuse('MON_SIGNOFF_FX.txt 須以 LF 結尾、不得含 CR，拒跑')
    out = []
    for i, ln in enumerate(txt.split('\n')[:-1], 1):
        m = re.fullmatch(r'(FX-SIGNOFF|FX-VOID) ' + SIGNOFF_FX_RX.pattern[len('FX-SIGNOFF '):], ln)
        if not m:
            raise Refuse('MON_SIGNOFF_FX.txt 第 %d 行格式不符，拒跑' % i)
        out.append(dict(kind=m.group(1), mon_utc=m.group(2), mon_by=m.group(3), out_path=m.group(4), sha256=m.group(5),
                        n=int(m.group(6)), head=m.group(7), lineno=i))
    return out


def _manifest_lines(raw):
    """MANIFEST 位元組 → (表頭行, [(資料行文字, 該行結束後之位元組位置)])。"""
    try:
        txt = raw.decode('utf-8')
    except UnicodeDecodeError:
        raise Refuse('MANIFEST_FX.csv 不是 UTF-8（疑遭改動），拒跑')
    if not txt.endswith('\n') or '\r' in txt:
        raise Refuse('MANIFEST_FX.csv 不以 LF 結尾或含 CR（疑遭改動），拒跑')
    parts = raw.split(b'\n')[:-1]
    off = len(parts[0]) + 1
    out = []
    for b in parts[1:]:
        off += len(b) + 1
        out.append((b.decode('utf-8'), off))
    return parts[0].decode('utf-8'), out


def read_manifest(env):
    """讀 MANIFEST_FX 並核對：表頭、欄數、逐列雜湊鏈（prev_sha256＝追加該列前整檔 sha256）、MON 簽核清單（B5）。
    回 [dict]；通過簽核之 mon_ok 列帶 '_signed'＝True、作廢者 '_void'＝True。任何不符 → Refuse（拒跑）。"""
    p = env.p(MANIFEST_REL)
    sig = read_signoffs(env)
    if not os.path.exists(p):
        if sig:
            raise Refuse('MANIFEST_FX.csv 不存在但 MON 簽核清單有紀錄（疑遭刪除），拒跑')
        return []
    with open(p, 'rb') as f:
        raw = f.read()
    hdr, lines = _manifest_lines(raw)
    if next(csv.reader([hdr]), None) != MANIFEST_COLS:
        raise Refuse('MANIFEST_FX.csv 表頭與程式不符（疑遭改動），拒跑')
    out, start = [], len(hdr.encode('utf-8')) + 1
    for j, (ln, end) in enumerate(lines):
        rr = list(csv.reader([ln]))
        if len(rr) != 1 or len(rr[0]) != len(MANIFEST_COLS):
            raise Refuse('MANIFEST_FX.csv 第 %d 列欄數不符，拒跑' % (j + 1))
        r = dict(zip(MANIFEST_COLS, rr[0]))
        if r['prev_sha256'] != sha256_bytes(raw[:start]):
            raise Refuse('MANIFEST_FX.csv 第 %d 列雜湊鏈不符（列被刪除、改寫或插入），拒跑' % (j + 1))
        r['_end'] = end
        out.append(r); start = end
    # m9（MON_AUDIT_B2）：fetch 列 out_path 不得重複；out_path 須為 data/<F代號>/<request_utc 之時戳>_<原檔名>（檔名時戳＝request_utc）
    paths = set()
    for j, r in enumerate(out):
        if r['row_type'] != 'fetch' or not r['out_path']:
            continue
        if r['out_path'] in paths:
            raise Refuse('MANIFEST_FX 第 %d 列 out_path 與前列重複（%s），拒跑（m9）' % (j + 1, r['out_path']))
        paths.add(r['out_path'])
        try:
            want = '%s/%s/%s_%s' % (DATA_REL, r['f_code'], utc_stamp(parse_utc(r['request_utc'])),
                                    unit_fname(r['f_code'], int(r['year']) if r['year'] else None))
        except (ValueError, KeyError, TypeError, Refuse):
            want = None
        if r['out_path'] != want:
            raise Refuse('MANIFEST_FX 第 %d 列 out_path 檔名時戳或路徑與 request_utc／F代號不符，拒跑（m9）' % (j + 1))
    seen = set()
    for s_ in sig:
        n = s_['n']
        if n > len(out) or sha256_bytes(raw[:out[n - 1]['_end']]) != s_['head']:
            raise Refuse('MON 簽核清單第 %d 行之 MANIFEST_FX 前綴 sha 與現檔不符（已簽核範圍被刪改或截斷），拒跑' % s_['lineno'])
        r = out[n - 1]
        if (r['row_type'], r['out_path'], r['sha256'], r['mon_utc'], r['mon_by']) != ('mon_ok', s_['out_path'], s_['sha256'], s_['mon_utc'], s_['mon_by']):
            raise Refuse('MON 簽核清單第 %d 行所指第 %d 列不是對應之 mon_ok 列，拒跑' % (s_['lineno'], n))
        if n in seen:
            raise Refuse('MON 簽核清單對第 %d 列重複簽核，拒跑' % n)
        seen.add(n)
        fr = [x for x in out[:n - 1] if x['row_type'] == 'fetch' and x['result_code'] == 'OK' and x['out_path'] == r['out_path'] and x['sha256'] == r['sha256']]
        if len(fr) != 1:
            raise Refuse('MON 簽核清單第 %d 行所指之版本在 MANIFEST_FX 中無（或不只一列）對應之 OK 抓取列，拒跑' % s_['lineno'])
        if any(fr[0][k] != r[k] for k in SIGNED_COPY_COLS):                     # m9：已簽 mon_ok 列所帶欄位須與其簽核前綴內之抓取列一致
            raise Refuse('MON 簽核清單第 %d 行所指 mon_ok 列之欄位與對應抓取列不一致，拒跑（m9）' % s_['lineno'])
        r['_signed' if s_['kind'] == 'FX-SIGNOFF' else '_void'] = True
    signed_paths = set()
    for j, r in enumerate(out):                                                 # n5（D-118 ③，從嚴）：同一檔兩列已簽 mon_ok → 拒跑
        if r['row_type'] == 'mon_ok' and r.get('_signed'):
            if r['out_path'] in signed_paths:
                raise Refuse('MANIFEST_FX 第 %d 列：同一檔（%s）已有另一列已簽核之 mon_ok，拒跑（n5）' % (j + 1, r['out_path']))
            signed_paths.add(r['out_path'])
    bad = [j + 1 for j, r in enumerate(out) if r['row_type'] == 'mon_ok' and not (r.get('_signed') or r.get('_void'))]
    if bad:
        raise Refuse('MANIFEST_FX 第 %s 列為 mon_ok 但 MON 簽核清單無對應簽核（偽造或未完成簽核），拒跑' % '、'.join(map(str, bad)))
    return out


def manifest_sha256(env):
    return sha256_file(env.p(MANIFEST_REL))


def append_manifest(env, row):
    """只追加一列；檔不存在則以 'x' 建立並寫表頭。不改既有內容。prev_sha256 由本函式計算（呼叫端不得給）；值內換行一律改為空白。"""
    p = env.p(MANIFEST_REL)
    if not _under(p, env.p(FORWARD_REL)) or _under(p, env.p('raw')):
        raise Refuse('MANIFEST_FX 路徑不合')
    if 'prev_sha256' in row:
        raise Refuse('prev_sha256 由程式計算，不得由呼叫端給')
    read_manifest(env)                              # 既有內容先核對（鏈與簽核）
    buf = io.StringIO(); w = csv.writer(buf, lineterminator='\n')
    if not os.path.exists(p):
        w.writerow(MANIFEST_COLS)
        with open(p, 'x', encoding='utf-8', newline='') as f:
            f.write(buf.getvalue())
        buf = io.StringIO(); w = csv.writer(buf, lineterminator='\n')
    full = {k: '' for k in MANIFEST_COLS}
    for k, v in row.items():
        if k not in full:
            raise Refuse('MANIFEST 欄位不合：%s' % k)
        full[k] = '' if v is None else str(v).replace('\r', ' ').replace('\n', ' ')
    full['prev_sha256'] = sha256_file(p)
    w.writerow([full[k] for k in MANIFEST_COLS])
    with open(p, 'a', encoding='utf-8', newline='') as f:
        f.write(buf.getvalue())


def signoff_line_for_last(env, kind='FX-SIGNOFF'):
    """MANIFEST 最後一列須為 mon_ok；回 MON 應追加至 MON_SIGNOFF_FX.txt 的一行（本程式不寫該檔）。"""
    p = env.p(MANIFEST_REL)
    with open(p, 'rb') as f:
        raw = f.read()
    _, lines = _manifest_lines(raw)
    r = dict(zip(MANIFEST_COLS, next(csv.reader([lines[-1][0]]))))
    if r['row_type'] != 'mon_ok':
        raise Refuse('MANIFEST_FX 最後一列不是 mon_ok')
    return '%s %s %s %s %s %d %s' % (kind, r['mon_utc'], r['mon_by'], r['out_path'], r['sha256'], len(lines), sha256_bytes(raw))


@contextlib.contextmanager
def manifest_lock(env):
    import fcntl
    os.makedirs(env.p(FORWARD_REL), exist_ok=True)
    with open(env.p(MANIFEST_REL + '.lock'), 'a') as lk:
        try:
            fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Refuse('另一個 c4a_fetch 程序執行中（單程序），拒跑')
        try:
            yield
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)


# ================================================================ 請求
def classify_response(resp):
    """回結果碼：OK（待解析）、BLOCK_CODES 之一、RETRY_CODES 之一、或 FORMAT_MISMATCH（空本體）。"""
    if resp.get('kind') == 'timeout':
        return 'TIMEOUT'
    if resp.get('kind') == 'net' or resp.get('status') is None:
        return 'NET_ERROR'
    s = int(resp['status'])
    if s == 401:
        return 'BLOCKED_401'                                   # m4：驗證 → 當日即停
    if s == 407:
        return 'BLOCKED_407'
    if s == 403:
        return 'BLOCKED_403'
    if s == 429:
        return 'BLOCKED_429'
    if s == 307:
        return 'BLOCKED_307'
    if 300 <= s < 400:
        return 'BLOCKED_3XX'
    if s >= 500:
        return 'HTTP_5XX'
    if s != 200:
        return 'HTTP_4XX' if 400 <= s < 500 else 'NET_ERROR'
    body = resp.get('body') or b''
    head = body[:4096].lstrip(b'\xef\xbb\xbf \t\r\n').lower()
    if head.startswith(b'<') or b'<html' in head or b'captcha' in head or b'challenge' in head or b'access denied' in head:
        return 'CHALLENGE'
    if len(body) > BODY_MAX:
        return 'FORMAT_MISMATCH'
    if not body:
        return 'FORMAT_MISMATCH'
    return 'OK'


class Fetcher:
    def __init__(self, env, st, schedule, eval_date, run_id):
        self.env, self.st, self.schedule, self.eval_date, self.run_id = env, st, schedule, eval_date, run_id
        self.last_req = None
        self.host_count = {}

    def _gap(self):
        if self.last_req is not None:
            d = GAP_S - (self.env.clock() - self.last_req)
            if d > 0:
                self.env.sleep(d)

    def base_row(self, code, year, url, attempt):
        return dict(f_code=code, year=('' if year is None else int(year)), url_encoded=url, schedule=self.schedule,
                    run_id=self.run_id, attempt=attempt, eval_date=self.eval_date, spec=self.st['spec'],
                    approval_mode=self.env.mode, code_sha256=self.st['code_sha256'], config_sha256=self.st['config_sha256'])

    def request(self, code, year, attempt):
        url = unit_url(code, year)
        u = urllib.parse.urlsplit(url)
        if u.scheme != 'https' or u.hostname not in ALLOWED_HOSTS:
            raise Refuse('網址不在白名單：%s' % url)
        if code == 'F4' and self.st['spec'] != 'U1':
            raise Refuse('U0 不得請求 F4')
        cap = HOST_DAILY_CAP.get(u.hostname, 0)
        if self.host_count.get(u.hostname, 0) >= cap:
            raise Refuse('%s 本日請求已達上限 %d' % (u.hostname, cap))
        self._gap()
        t0 = self.env.clock(); self.last_req = t0
        self.host_count[u.hostname] = self.host_count.get(u.hostname, 0) + 1
        treq = dt.datetime.fromtimestamp(t0, dt.timezone.utc)
        with (no_network() if self.env.mode == MODE_TEST else contextlib.nullcontext()):
            resp = self.env.transport(url)
        code_r = classify_response(resp)
        row = self.base_row(code, year, url, attempt)
        row.update(request_utc=utc_iso(treq), http_status=('' if resp.get('status') is None else resp['status']),
                   n_bytes=len(resp.get('body') or b''), row_type='fetch')
        if code_r == 'OK':
            body = resp['body']
            d = self.env.p('%s/%s' % (DATA_REL, code))
            os.makedirs(d, exist_ok=True)
            out = os.path.join(d, '%s_%s' % (utc_stamp(treq), unit_fname(code, year)))
            if not _under(out, self.env.p(DATA_REL)) or _under(out, self.env.p('raw')):
                raise Refuse('輸出路徑不合：%s' % out)
            with open(out, 'xb') as f:                    # 不覆寫既有檔
                f.write(body)
            row.update(sha256=sha256_bytes(body), out_path=os.path.relpath(out, self.env.root))
            try:
                pr = check_against_locked(self.env, code, year, body)
                row.update(first_date=pr['first_date'], last_date=pr['last_date'], n_rows=pr['n_rows'],
                           header_sha256=pr['header_sha256'], result_code='OK')
            except FormatError as e:
                code_r = 'FORMAT_MISMATCH'
                row.update(result_code=code_r, note=str(e)[:200])
        else:
            row.update(result_code=code_r, note=(resp.get('error') or '')[:200])
        append_manifest(self.env, row)
        return code_r, t0

    def skip(self, code, year, why, attempt):
        row = self.base_row(code, year, unit_url(code, year), attempt)
        row.update(request_utc=utc_iso(self.env.now()), row_type='skip', result_code=why)
        append_manifest(self.env, row)


def plan_units(spec, t):
    units = [('F1', None), ('F2', None), ('F3', None)]
    if spec == 'U1':
        y = tpe_date(t).year
        units += [('F4', y - 1), ('F4', y)]
    return units


def ran_today(rows, today):
    return [r for r in rows if r['row_type'] in ('fetch', 'skip') and tpe_date(parse_utc(r['request_utc'])) == today]


def run(env):
    """排程執行。回 (結束碼, 摘要 dict)。拒跑 → Refuse（未發請求、不寫 MANIFEST）。"""
    st = startup(env)
    t = env.now()
    schedule, eval_date = classify_schedule(env, t)
    today = tpe_date(t)
    deadline = dt.datetime(today.year, today.month, today.day, SCHED_HM[0], SCHED_HM[1], tzinfo=TPE) + dt.timedelta(seconds=WINDOW_S)
    with manifest_lock(env):
        rows = read_manifest(env)
        if ran_today(rows, today):
            raise Refuse('台北 %s 已執行過（每個市場交易日最多一次），拒跑' % today)
        if schedule == SCHED_EVAL:                                         # D-106 ⑨；n6：U1 亦於所需 F4 年份皆核可後停止
            rd = eval_readiness(env, st['spec'], eval_date, now=t, cutoff=utc_iso(t), rows=rows)
            if rd['status'] == 'ready_fx':
                raise Refuse('評估日 %s：F1 已有涵蓋評估窗末日 %s 的 MON 核可版%s，評估抓取已完成，不再抓'
                             % (eval_date, rd['oos_end'], ('，且所需 F4 年份皆有核可版' if st['spec'] == 'U1' else '')))
        F = Fetcher(env, st, schedule, eval_date, utc_stamp(t))
        pending = plan_units(st['spec'], t)
        last = {}
        result = {unit_key(c, y): None for c, y in pending}
        attempt = 0
        while pending:
            nxt = []
            for i, (c, y) in enumerate(pending):
                k = unit_key(c, y)
                if attempt > 0:
                    w = last[k] + RETRY_GAP_S - env.clock()
                    if w > 0:
                        env.sleep(w)
                if env.now() >= deadline or tpe_date(env.now()) != today:
                    F.skip(c, y, 'SKIPPED_DEADLINE', attempt); result[k] = 'SKIPPED_DEADLINE'
                    continue
                code_r, t0 = F.request(c, y, attempt)
                last[k] = t0; result[k] = code_r
                if code_r in BLOCK_CODES:                                  # 立即停止，不重試
                    rest = pending[i + 1:] + nxt
                    for c2, y2 in rest:
                        F.skip(c2, y2, 'SKIPPED_BLOCKED', attempt)
                    return 3, dict(stopped=code_r, schedule=schedule, eval_date=eval_date, spec=st['spec'], result=result)
                if code_r in RETRY_CODES and attempt < MAX_RETRIES:
                    nxt.append((c, y))
            pending = nxt; attempt += 1
    bad = [k for k, v in result.items() if v != 'OK']
    return (3 if bad else 0), dict(schedule=schedule, eval_date=eval_date, spec=st['spec'], result=result)


# ================================================================ MON 核對（1.4(f)）與核可
def _diff(code, new, old):
    a, b = Decimal(new), Decimal(old)
    if code == 'F4':
        return abs(a - b)
    if b == 0:
        return Decimal('Infinity')
    return abs(a - b) / abs(b)


def _thresholds(code):
    return (CMT_ABS_TH, CMT_ABS_HARD) if code == 'F4' else (FX_REL_TH, FX_REL_HARD)


def overlap_diffs(code, new_rows, old_rows, upto=None):
    """重疊日期（兩者都有值；upto 為 None 或日期 ≤ upto）中差異超過門檻者 → [(日期, 差異)]。"""
    th, _ = _thresholds(code)
    old = {d: v for d, v in old_rows if v is not None and (upto is None or d <= upto)}
    out = []
    for d, v in new_rows:
        if v is not None and d in old:
            x = _diff(code, v, old[d])
            if x > th:
                out.append((d, x))
    return out


def find_fetch_row(rows, out_path):
    hit = [r for r in rows if r['row_type'] == 'fetch' and r['out_path'] == out_path]
    if len(hit) != 1:
        raise Refuse('MANIFEST_FX 中 out_path＝%s 的抓取列數為 %d（須恰為 1）' % (out_path, len(hit)))
    return hit[0]


def approved(rows):
    """{(out_path, sha256): mon_utc}（每檔只認第一筆、且經 read_manifest 核對 MON 簽核清單之 mon_ok；B5）。"""
    out = {}
    for r in rows:
        if r['row_type'] == 'mon_ok' and r.get('_signed') and not r.get('_void'):
            out.setdefault((r['out_path'], r['sha256']), r['mon_utc'])
    return out


def approved_versions(rows, code, year, cutoff):
    """請求 UTC 與 MON 核可 UTC 都嚴格早於 cutoff 的核可版（依請求 UTC 排序）。
    m9：只用「已簽 mon_ok 列本身」所帶欄位（f_code、year、request_utc、out_path、sha256、first_date、last_date；位於簽核前綴內、受雜湊鏈保護），
    不採簽核前綴之外任何 fetch 列之欄位；同一 (out_path, sha256) 只認第一筆已簽 mon_ok 列。"""
    yk = '' if year is None else str(int(year))
    seen, out = set(), []
    for r in rows:
        if r['row_type'] != 'mon_ok' or not r.get('_signed') or r.get('_void'):
            continue
        k = (r['out_path'], r['sha256'])
        if k in seen:
            continue
        seen.add(k)
        if r['f_code'] == code and r['year'] == yk and r['request_utc'] < cutoff and r['mon_utc'] < cutoff:
            out.append(r)
    return sorted(out, key=lambda r: (r['request_utc'], r['out_path']))


def choose_version(rows, code, year, cutoff):
    v = approved_versions(rows, code, year, cutoff)
    return v[-1] if v else None


def load_version(env, row):
    """核可版檔 → parse_unit 結果。n3（MON_AUDIT_C1、D-118 ③）：檔案不存在、無法讀取、解析錯誤等任何例外一律轉為 Refuse（eval_readiness、assemble、mon_check 共用）。"""
    p = env.p(row['out_path'])
    if not _under(p, env.p(DATA_REL)):
        raise Refuse('版本檔不在 data/ 底下')
    try:
        with open(p, 'rb') as f:
            raw = f.read()
        if sha256_bytes(raw) != row['sha256']:
            raise Refuse('%s sha256 與 MANIFEST_FX 不符' % row['out_path'])
        return parse_unit(row['f_code'], raw)
    except Refuse:
        raise
    except Exception as e:                                                        # noqa: BLE001（不確定一律拒跑）
        raise Refuse('核可版 %s 無法讀取或解析（%s: %s），拒跑（n3）' % (row['out_path'], type(e).__name__, e))


def mon_check(env, out_path):
    """1.4(f)。回 dict(ok, problems, incons_locked, incons_prev, ...)；不印、不回傳任何匯率／殖利率數值（只日期與差異量）。"""
    rows = read_manifest(env)
    r = find_fetch_row(rows, out_path)
    probs = []
    if r['result_code'] != 'OK':
        probs.append('抓取結果碼 %s，不可核可' % r['result_code'])
    if (r['out_path'], r['sha256']) in approved(rows):
        probs.append('已核可過')
    st = startup(env)                                                               # m9：與現行核准比對（防測試列混入）
    if r['approval_mode'] != env.mode:                                               # 正式模式只核可 approval_mode＝production 之列
        probs.append('approval_mode＝%s 與本次執行模式 %s 不符，不可核可' % (r['approval_mode'] or '空', env.mode))
    if r['code_sha256'] != st['code_sha256'] or r['config_sha256'] != st['config_sha256']:
        probs.append('code_sha256／config_sha256 與現行核准檔所列不符，不可核可')
    code = r['f_code']; year = int(r['year']) if r['year'] else None
    p = env.p(out_path)
    if not os.path.isfile(p):
        return dict(ok=False, problems=probs + ['檔案不存在'])
    with open(p, 'rb') as f:
        raw = f.read()
    if sha256_bytes(raw) != r['sha256'] or str(len(raw)) != r['n_bytes']:
        probs.append('sha256 或位元組數與 MANIFEST_FX 不符')
    try:
        pr = check_against_locked(env, code, year, raw)
    except FormatError as e:
        return dict(ok=False, problems=probs + ['格式不符：%s' % e])
    for k in ('first_date', 'last_date', 'header_sha256'):
        if str(pr[k]) != r[k]:
            probs.append('%s 與 MANIFEST_FX 不符' % k)
    if str(pr['n_rows']) != r['n_rows']:
        probs.append('n_rows 與 MANIFEST_FX 不符')
    lk = read_locked(env, code)
    inc_l = overlap_diffs(code, pr['rows'], lk['rows'], upto=lk['last_date'])
    prevs = [x for x in approved_versions(rows, code, year, '9999-12-31T23:59:59Z') if x['request_utc'] < r['request_utc']]
    prev = prevs[-1] if prevs else None                     # 前一 MON 核可版
    inc_p = overlap_diffs(code, pr['rows'], load_version(env, prev)['rows']) if prev else []
    return dict(ok=not probs, problems=probs, f_code=code, year=year, first_date=pr['first_date'], last_date=pr['last_date'],
                n_rows=pr['n_rows'], sha256=r['sha256'], prev_approved=(prev['out_path'] if prev else None),
                incons_locked=[(d, str(x)) for d, x in inc_l], incons_prev=[(d, str(x)) for d, x in inc_p])


def mon_approve(env, out_path, by):
    """1.4(f)、B5：核對通過 → 追加 mon_ok 列，回傳 rep['signoff_line']；**須由 MON 本人追加至 agents/c4a/MON_SIGNOFF_FX.txt 才生效**
    （未簽核前，任何讀 MANIFEST_FX 的動作都會拒跑；MON 不擬核可時以 FX-VOID 行作廢）。"""
    if not re.fullmatch(r'MON[-A-Za-z0-9]{1,40}', by or ''):
        raise Refuse('--by 須為 MON 稽核代號（如 MON-C4A-F1）')
    st = startup(env)
    with manifest_lock(env):
        rep = mon_check(env, out_path)
        if not rep['ok']:
            return rep
        r = find_fetch_row(read_manifest(env), out_path)
        append_manifest(env, dict(f_code=r['f_code'], year=r['year'], url_encoded=r['url_encoded'], request_utc=r['request_utc'],
                                  schedule=r['schedule'], sha256=r['sha256'], out_path=r['out_path'], first_date=r['first_date'],
                                  last_date=r['last_date'], n_rows=r['n_rows'], header_sha256=r['header_sha256'], result_code='MON_OK',
                                  row_type='mon_ok', run_id=r['run_id'], spec=st['spec'], approval_mode=env.mode,
                                  code_sha256=st['code_sha256'], config_sha256=st['config_sha256'],
                                  mon_utc=utc_iso(env.now()), mon_by=by))
        rep['signoff_line'] = signoff_line_for_last(env)
    rep['approved'] = 'pending_signoff'
    return rep


# ================================================================ 版本拼接（1.4(g)）與第二來源（12.1）
def _in(d, window):
    return window is None or (window[0] <= d <= window[1])


def assemble(env, code, cutoff, window=None, rows=None, f4_years=None):
    """1.4(g)。code＝F1／F2／F3，或 F4（f4_years＝需要的年份；預設 2026～cutoff 年）。window＝(首日, 末日) 含兩端（評估窗）。
    回 dict(series＝[(日期, 十進位字串或 None)] 依日期, locked_end, chosen＝[out_path], incons＝[(日期, 差異, 對照)], status, reasons, last_date)。
    status＝'ok' 或 ST_INCOMPLETE（版本不一致超限）。涵蓋與逾期另由 eval_readiness() 判定。"""
    rows = read_manifest(env) if rows is None else rows
    parse_utc(cutoff)
    lk = read_locked(env, code)
    lend = lk['last_date']
    series = dict(lk['rows'])
    chosen, incons = [], {}
    if code == 'F4':
        ys = f4_years if f4_years is not None else range(F4_LOCKED_YEARS[-1], parse_utc(cutoff).year + 1)
        keys = [('F4', int(y)) for y in ys]
    else:
        keys = [(code, None)]
    for c, y in keys:
        ch = choose_version(rows, c, y, cutoff)
        if ch is None:
            continue
        v = load_version(env, ch)
        chosen.append(ch['out_path'])
        for d, x in overlap_diffs(code, v['rows'], lk['rows'], upto=lend):
            incons.setdefault(d, []).append((x, 'locked'))
        for older in approved_versions(rows, c, y, cutoff)[:-1]:
            for d, x in overlap_diffs(code, v['rows'], load_version(env, older)['rows']):
                incons.setdefault(d, []).append((x, older['out_path']))
        for d, val in v['rows']:
            if d > lend:
                series[d] = val
    th, hard = _thresholds(code)
    inc_list = sorted((d, max(x for x, _ in lst), [w for _, w in lst]) for d, lst in incons.items())
    in_win = [(d, x) for d, x, _ in inc_list if _in(d, window)]
    reasons = []
    if len(in_win) > MAX_INCONS_DAYS:
        reasons.append('評估窗內版本不一致日 %d ＞%d' % (len(in_win), MAX_INCONS_DAYS))
    big = [d for d, x in in_win if x > hard]
    if big:
        reasons.append('評估窗內有 %d 日差異超過 %s（首例 %s）' % (len(big), hard, big[0]))
    ser = sorted(series.items())
    return dict(code=code, series=ser, locked_end=lend, chosen=chosen, incons=inc_list, n_incons_window=len(in_win),
                status=(ST_INCOMPLETE if reasons else 'ok'), reasons=reasons, last_date=(ser[-1][0] if ser else None), cutoff=cutoff)


def second_source_check(main, other, window, dates=None):
    """12.1：main＝7232 序列、other＝EG51D01 或 BP01D01 序列（[(日期, 值或 None)]）。只比兩者同日都有值的日期（window 內，含兩端；
    dates 給定時只限其中的日期，例如市場日曆）。缺值日另報不計門檻。相對差＝|other−main|／main。
    相對差 ＞0.1% 的日數 ＞ 有值日數 × 1% → ST_INCOMPLETE。有值日數 0 → 'ok'（F2／F3 落後不影響執行），另以 n_both 揭露。"""
    m = {d: v for d, v in main if _in(d, window)}
    o = {d: v for d, v in other if _in(d, window)}
    universe = sorted(set(dates) if dates is not None else (set(m) | set(o)))
    universe = [d for d in universe if _in(d, window)]
    both, miss, over = [], [], []
    for d in universe:
        a, b = m.get(d), o.get(d)
        if a is None or b is None:
            miss.append(d); continue
        both.append(d)
        if Decimal(a) == 0 or abs(Decimal(b) - Decimal(a)) / abs(Decimal(a)) > SS_REL_TH:
            over.append(d)
    bad = Decimal(len(over)) > SS_FRAC * Decimal(len(both))
    return dict(n_dates=len(universe), n_both=len(both), n_missing=len(miss), n_over=len(over), over_dates=over,
                status=(ST_INCOMPLETE if bad else 'ok'))


def second_source_locked(env, window=('2008-01-02', '2026-11-20'), dates=None):
    """D 段（只用 1.2 鎖定檔；6.1、12.1）：7232 對 EG51D01、7232 對 BP01D01。"""
    f1, f2, f3 = (read_locked(env, c)['rows'] for c in ('F1', 'F2', 'F3'))
    return dict(EG51D01=second_source_check(f1, f2, window, dates), BP01D01=second_source_check(f1, f3, window, dates))


def eval_readiness(env, spec, eval_date, now=None, cutoff=None, rows=None):
    """1.4(d)(h)（匯率／CMT 部分；E50 另由 MON 依 FIX_B1_NOTES 檢核表判定，m3）。評估窗末日 oos_end 以休市日檔推得（n4 揭露：颱風停市等不在休市日檔者可能與 MANIFEST_D 之 IDX 不同）。
    ready：F1 核可版涵蓋評估窗末日，且（U1）2027～末日年份每年都有核可版。now 已過評估日之後第 20 個市場交易日（台北日期）仍未 ready → 'overdue'（未完成，終局）。"""
    if eval_date not in F_EVAL_DATES:
        raise Refuse('評估日須為 %s 之一' % (F_EVAL_DATES,))
    rows = read_manifest(env) if rows is None else rows
    now = now or env.now()
    cutoff = cutoff or utc_iso(now)
    days, oos_end = eval_days(env, eval_date)
    f1 = choose_version(rows, 'F1', None, cutoff)
    f1_last = load_version(env, f1)['last_date'] if f1 is not None else None      # m9：涵蓋由核可檔重算，不讀 MANIFEST 欄位
    f1_ok = f1_last is not None and f1_last >= oos_end.isoformat()
    years = list(range(int(BASE_MONTH[:4]), oos_end.year + 1)) if spec == 'U1' else []
    f4 = {y: choose_version(rows, 'F4', y, cutoff) for y in years}
    f4_missing = [y for y, r in f4.items() if r is None]
    ready = f1_ok and not f4_missing
    over = tpe_date(now) > days[-1]
    status = 'ready_fx' if ready else ('overdue：' + ST_INCOMPLETE if over else 'pending')
    return dict(eval_date=eval_date, oos_end=oos_end.isoformat(), day20=days[-1].isoformat(), f1_version=(f1['out_path'] if f1 else None),
                f1_last=f1_last, f4_missing_years=f4_missing,
                status=status)


def to_pandas(series):
    """[(日期, 十進位字串或 None)] → pd.Series（DatetimeIndex → float64；None→NaN）；供 c4a_engine（fx：F1；cmt：F4）。"""
    import numpy as np
    import pandas as pd
    return pd.Series([np.nan if v is None else float(v) for _, v in series], index=pd.DatetimeIndex([d for d, _ in series]), dtype=float)


# ================================================================ 本題專用日 K 複本（D-104 ③、D-106 ⑧、D-107 B4；只組指令，不執行）
def daily_copy_command(tsd_repo, root=ROOT):
    """回 dict(argv, env_add, note)。本程式不執行此指令（D-106 ⑧：首次由總監以既有共用日 K 複製起算後，再以 update_daily.py 增量）。
    指令：python3 -I -B raw/tsd_extra/update_daily.py <tsd clone> --out agents/c4a/forward/data --only daily
    update_daily.py sha 須為 D-103 P1 所記值；tsd clone 不得在 raw/ 底下（不碰共用 clone）。
    update_daily.py 會在 --out 下寫 daily/ 與 manifest.json → 資料落在 agents/c4a/forward/data/daily/（DAILY_DIR_REL），即 c4a_e50_ext.py 寫死讀取之處；
    其後 MON 以 c4a_e50_ext.py daily-check 列出月檔 sha，簽入 agents/c4a/MON_SIGNOFF_DAILY.txt 方可使用（B1）。
    注意：update_daily.py 遇本機缺 blob 時會 git fetch 補抓（網路動作；屬既有 tsd 上游）。"""
    upd = os.path.join(root, UPDATE_DAILY_REL)
    if not os.path.isfile(upd) or sha256_file(upd) != UPDATE_DAILY_SHA:
        raise Refuse('update_daily.py sha256 與 D-103 P1 所記不符或不存在')
    repo = os.path.realpath(tsd_repo)
    if _under(repo, os.path.join(root, 'raw')):
        raise Refuse('tsd clone 不得在 raw/ 底下（不碰共用 clone）')
    out = os.path.join(root, DAILY_COPY_OUT_REL)
    return dict(argv=[sys.executable, '-I', '-B', upd, repo, '--out', out, '--only', 'daily'],
                env_add={'GIT_NO_LAZY_FETCH': '1'},
                note='不由 c4a_fetch 執行；執行時機由總監另定（D-106 ⑧）。資料落於 %s；update_daily 可能 git fetch 補抓 blob。' % DAILY_DIR_REL)


# ================================================================ CLI
def main(argv=None):
    ap = argparse.ArgumentParser(description='C4-A 前推匯率／CMT 抓取（PREREG 1.4）；模式只由 config.json 決定')
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('run')
    a1 = sub.add_parser('mon-check'); a1.add_argument('out_path')
    a2 = sub.add_parser('mon-approve'); a2.add_argument('out_path'); a2.add_argument('--by', required=True)
    a3 = sub.add_parser('status'); a3.add_argument('--cutoff'); a3.add_argument('--eval-date')
    a4 = sub.add_parser('daily-copy-cmd'); a4.add_argument('--tsd', required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'daily-copy-cmd':
            c = daily_copy_command(a.tsd)
            print(' '.join(['%s=%s' % kv for kv in c['env_add'].items()] + c['argv']))
            print('# ' + c['note'])
            return 0
        env = Env()
        if a.cmd == 'run':
            rc, info = run(env)
            print(json.dumps(info, ensure_ascii=False))
            return rc
        if a.cmd == 'mon-check':
            startup(env)
            rep = mon_check(env, a.out_path)
            print(json.dumps(rep, ensure_ascii=False))
            return 0 if rep['ok'] else 3
        if a.cmd == 'mon-approve':
            rep = mon_approve(env, a.out_path, a.by)
            print(json.dumps({k: v for k, v in rep.items()}, ensure_ascii=False))
            if rep.get('signoff_line'):
                print('# 請 MON 本人把下一行追加至 %s（本程式不寫該檔；未簽核前 MANIFEST_FX 一律拒跑）：' % SIGNOFF_FX_REL)
                print(rep['signoff_line'])
            return 0 if rep.get('approved') else 3
        if a.cmd == 'status':
            st = startup(env)
            cutoff = a.cutoff or utc_iso(env.now())
            out = {}
            for code in ('F1', 'F2', 'F3') + (('F4',) if st['spec'] == 'U1' else ()):
                r = assemble(env, code, cutoff)
                out[code] = dict(chosen=r['chosen'], locked_end=r['locked_end'], last_date=r['last_date'],
                                 n_incons_all_dates=len(r['incons']), note='n_incons_all_dates 為全期計數，未限評估窗（n7）；評估窗判定見 assemble(window＝…)')
            if a.eval_date:
                out['readiness'] = eval_readiness(env, st['spec'], a.eval_date, cutoff=cutoff)
            out['manifest_fx_sha256'] = manifest_sha256(env) if os.path.exists(env.p(MANIFEST_REL)) else None
            print(json.dumps(out, ensure_ascii=False))
            return 0
    except Refuse as e:
        print('拒跑：%s' % e, file=sys.stderr)
        return 2
    return 1


if __name__ == '__main__':
    sys.exit(main())
