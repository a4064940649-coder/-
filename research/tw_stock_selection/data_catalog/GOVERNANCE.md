# 研究中心 GitHub 資料治理規範（2026-12-06 產品擁有者指示）

產品擁有者指示：維持目錄結構整潔、格式統一且無冗餘檔案，並確保所有交易歷史數據完整連續、零缺漏。

## 一、目錄
- 每個研究題目一個資料夾：`research/tw_stock_selection/agents/<題號>/`；題號小寫、英數與底線（例：new06、mix01、long_s133b）。
- 研究題資料夾標準檔：SELECTION.txt、PREREG.txt（＋PREREG.sha256）、CODE.sha256、FINDINGS.txt（總監轉存 FINDINGS.md）、ERRATA.txt（有勘誤才有）、HALTED.txt（中止才有）、run_log.txt、results.json、程式 .py、dry/（乾跑輸出）。
- 原始資料一律放 `research/tw_stock_selection/raw/<來源>/` 並登錄於 data_catalog/DATA_MAP.md；題目資料夾內不得另存一份原始資料副本。
- 稽核產出放 `agents/data_monitor/<稽核號>/`。

## 二、格式
- 表格：小檔 .csv（UTF-8、逗號、日期 YYYY-MM-DD），大檔 .csv.gz 或 .parquet；逐日淨值 nav_*.csv.gz、交易 trades_*.csv.gz。
- 文字：研究員寫 .txt，總監轉存 .md；全部繁體中文。
- 雜湊：sha256，檔名 *.sha256。

## 三、冗餘與垃圾
- 不提交：.DS_Store、__pycache__、*.pyc、暫存檔、可由程式重建的大型快取（放 scratchpad 並在 DATA_MAP 登錄重建方式）。
- 位元組相同的大檔只留一份正本，其他引用改指正本；刪除前須確認無程式引用或已改指向（避免原題無法重現）。
- 稽核軌跡（PREREG、sha256、run_log、ERRATA、monitor_log、trial_ledger）屬證據，不得以「冗餘」為由刪除。

## 四、交易歷史數據連續性
- 以市場層級交易日曆（上市日 K 全市場日期）檢查，不可用 0050 日期。
- 每份交易歷史資料在 DATA_MAP 註明起訖、缺漏日期與原因；區分「市場真實無交易」（休市、停牌）與「資料缺漏」。
- 資料缺漏要補：本機有第二來源就補並註明；需上網抓官方來源者，經產品擁有者同意後執行（間隔 ≥3 秒、被擋即停）。

## 五、紅線
- 期交所（TAIFEX）資料不得進 git。
- 不碰 o_g8p2a_protocol_addendum/、live_tracking/、o_forward_infra_live；不改 audit_daily/log.csv。
- 改寫 git 歷史、搬移目錄、刪除被引用檔，須產品擁有者決定。
