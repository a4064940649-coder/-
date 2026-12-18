# CHECK：20 年口徑改版草稿的數字核對表

產生：`python3 -I -B xq_scripts/draft_report_20y/build_draft.py`（2026-12-18；資料最後一天 2026-10-22）。草稿，未上線、未覆蓋任何原檔。

## 〇、盤點（明細 INVENTORY.tsv，由 make_inventory.py 產生）

| 檔 | 48.86 | 34.46 | 2019年起 | WFE | 容量 | 最大回撤 | 回撤準備 | 年化 | 夏普 | 合計 | 處置 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| README.md | 11 | 4 | 74 | 0 | 0 | 52 | 7 | 23 | 0 | 171 | 有草稿（3 處修改） |
| SURGE公式說明.html | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 不改（沒有績效敘述） |
| SURGE月營收驚奇_完整報告.html | 1 | 1 | 5 | 0 | 0 | 36 | 2 | 29 | 24 | 98 | 有草稿（5 處修改） |
| SURGE月營收驚奇_完整報告_手機版.html | 1 | 1 | 5 | 0 | 0 | 28 | 2 | 29 | 19 | 85 | 有草稿（5 處修改） |
| XQ回測步驟_現行策略.md | 0 | 0 | 4 | 0 | 0 | 3 | 1 | 1 | 0 | 9 | 有草稿（1 處修改） |
| site/index.html | 0 | 0 | 5 | 0 | 0 | 8 | 0 | 1 | 0 | 14 | 已上線改版（D-163、D-166），不在本草稿範圍 |
| 底倉衛星_操作說明.md | 2 | 2 | 5 | 0 | 0 | 3 | 0 | 5 | 0 | 17 | 有草稿（1 處修改） |
| 操作規則.md | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 1 | 不改（已停用的舊策略，非 SURGE） |
| 每檔金額怎麼算_補充說明.md | 1 | 1 | 3 | 0 | 0 | 2 | 1 | 0 | 0 | 8 | 有草稿（1 處修改） |
| 策略利潤圖.html | 1 | 1 | 2 | 0 | 0 | 2 | 0 | 0 | 0 | 6 | 有草稿（2 處修改） |
| 策略利潤圖_2008_2026.html | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 1 | 有草稿（1 處修改） |

不含已上線的 site/index.html，對外說明檔 10 個（*.md 5 個、*.html 5 個）共 396 處命中；其中 8 個檔出草稿。
同一行可同時命中多個類別（例如一句話同時有「2019 年起」「年化」「最大回撤」），所以處數大於行數。沒有列入修改的命中多數是各版本比較、工程驗收與回歸基準的紀錄，保留原樣並由文首區塊統一標為附註口徑。

## 一、結論

- 修改 8 個檔、19 處（每處用「原文恰好出現 1 次」定位）。
- 草稿新增或改寫的文字中，數字字樣共 546 個（同一處重複的只算一次）：longrun meta（逐字） 221、longrun 列 212、原文既有 93、非績效數字 20。
- **找不到來源的數字：0 個。**
- 新增的績效數字全部由程式從 `xq_scripts/site/data/longrun.json` 讀值排版，沒有手打；聲明、資料限制、回撤說法三段是逐字引用。
- 沒有以 20 年嚴格版重算來源的項目，草稿一律寫「資料不足」（見第五節）。

## 二、新增的績效數字 → longrun.json 列 → 來源檔行

| 草稿顯示 | longrun.json 項目 | 欄位 | 來源檔該行回查 | 回查到的位置 |
|---|---|---|---|---|
| 16 | 整體20年_嚴格版 | 贏0050（分子） | 相符 | research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/governance/DECISIONS.md:L157 |
| 21 | 整體20年_嚴格版 | 贏0050（分母） | 相符 | research/tw_stock_selection/governance/DECISIONS.md:L157 |
| 23.82% | 整體20年_嚴格版 | 現行策略 | 相符 | research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/governance/DECISIONS.md:L157 |
| −51.69% | 整體20年_嚴格版 | 策略最大回撤 | 相符 | research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/governance/DECISIONS.md:L157 |
| 14.53% | 整體20年_嚴格版 | 0050 | 相符 | research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/governance/DECISIONS.md:L157 |
| −55.75% | 整體20年_嚴格版 | 0050最大回撤 | 相符 | research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/governance/DECISIONS.md:L157 |
| 2006-10-20～2026-10-22 | 整體20年_嚴格版 | 期間 | 該行未直接出現（見說明） | — |
| 14 | 2008年起連續帳戶 | 贏0050（分子） | 相符 | research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22 |
| 19 | 2008年起連續帳戶 | 贏0050（分母） | 相符 | research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17 |
| 2008-01-02～2012-12-28 | 2008～2012 | 期間 | 該行未直接出現（見說明） | — |
| 2.55% | 2008～2012 | 現行策略 | 相符 | research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34 |
| 2.55% | 2008～2012 | 凍結規則版 | 相符 | research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34 |
| 1.58% | 2008～2012 | 0050 | 相符 | research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18 |
| −49.91% | 2008～2012 | 策略最大回撤 | 相符 | research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23 |
| 3／5 | 2008～2012 | 贏0050 | 相符 | research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28 |
| 2012-12-28～2018-12-28 | 2013～2018 | 期間 | 該行未直接出現（見說明） | — |
| 12.37% | 2013～2018 | 現行策略 | 相符 | research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19 |
| 6.93% | 2013～2018 | 凍結規則版 | 相符 | research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33 |
| 8.60% | 2013～2018 | 0050 | 相符 | research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19 |
| −22.43% | 2013～2018 | 策略最大回撤 | 相符 | research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23 |
| 4／6 | 2013～2018 | 贏0050 | 相符 | research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29 |
| 2018-12-28～2026-10-22 | 2019～2026 | 期間 | 該行未直接出現（見說明） | — |
| 49.52% | 2019～2026 | 現行策略 | 相符 | research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20 |
| 49.42% | 2019～2026 | 凍結規則版 | 相符 | research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34 |
| 28.82% | 2019～2026 | 0050 | 相符 | research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20 |
| −31.52% | 2019～2026 | 策略最大回撤 | 相符 | research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23 |
| 7／8 | 2019～2026 | 贏0050 | 相符 | research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30 |
| 2008-01-02～2026-10-22 | 2008年起連續帳戶 | 期間 | 該行未直接出現（見說明） | — |
| 23.50% | 2008年起連續帳戶 | 現行策略 | 相符 | research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22 |
| 21.53% | 2008年起連續帳戶 | 凍結規則版 | 相符 | research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 14.54% | 2008年起連續帳戶 | 0050 | 相符 | research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22 |
| −49.91% | 2008年起連續帳戶 | 策略最大回撤 | 相符 | research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16 |
| 14／19 | 2008年起連續帳戶 | 贏0050 | 相符 | research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32 |
| 48.86% | meta「2019 年起的數字」 | （文字） | meta 文字 | — |

說明：回查＝到 longrun.json 該列「出處」所標的「檔:L行」找這個數字字串。「該行未直接出現」的只有期間字串（來源檔把起訖日分開寫）。
年數這類一、兩位數的整數用字串比對，證明力弱；這些列已由數據稽核部 MON-SITE-20Y 逐項核對（結構化 150 項、文字 154 個，0 不符；D-163、D-166），本草稿只轉引、沒有重算。

## 三、逐字引用的三段文字

| 段 | 來源 | 檢查 |
|---|---|---|
| 「照研究中心現行的嚴格檢定標準……這份回測沒有通過……」聲明 | `xq_scripts/site/index.html` 的 `<p class="warnbox">` 整句（已上線，D-163 阻擋項 B1）；同句前半亦見 longrun.json meta「說明」 | 程式執行時從頁面擷取；Markdown 版只把 `<b>` 拿掉、「沒有通過」加粗，字不動 |
| 資料限制（2006～2014），可信度「有保留」 | longrun.json meta「資料限制（2006～2014）」全文（D-152 ④） | 逐字 |
| 回撤怎麼講 | longrun.json meta「回撤怎麼講（D-157 ②）」全文 | 逐字 |
| 2019 年起 48.86% 降為附註 | longrun.json meta「2019 年起的數字」；數值在 `xq_scripts/site/data/risk.json`「年化_全部」＝48.86 | 原檔既有數字，草稿只改標示 |

## 四、每一處修改、每個數字的來源（完整明細見 check_numbers.tsv）


### SURGE月營收驚奇_完整報告.html｜E1 頁首新增「主要成績：整體 20 年嚴格版」區塊（含沒有通過聲明、三段、資料限制、回撤說法、2019 附註）

| 數字 | 類別 | 來源 |
|---|---|---|
| 2026-11-27 | 原文既有 | 該處原文（未改動的數字） |
| 20 | 原文既有 | 該處原文（未改動的數字） |
| 2006-10-20 | longrun meta（逐字） | longrun.json meta「說明」 |
| 2026-10-22 | longrun meta（逐字） | longrun.json meta「說明」 |
| 23.82% | longrun 列 | longrun.json「整體20年_嚴格版」.現行策略＝23.82｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| −51.69% | longrun 列 | longrun.json「整體20年_嚴格版」.策略最大回撤＝-51.69｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 21 | longrun 列 | longrun.json「整體20年_嚴格版」.贏0050（分母）＝16／21｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 16 | longrun 列 | longrun.json「整體20年_嚴格版」.贏0050（分子）＝16／21｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 0050 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 14.53% | longrun 列 | longrun.json「整體20年_嚴格版」.0050＝14.53｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| −55.75% | longrun 列 | longrun.json「整體20年_嚴格版」.0050最大回撤＝-55.75｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 2019 | longrun meta（逐字） | longrun.json meta「2019 年起的數字」 |
| 2008 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 2012 | longrun 列 | longrun.json「2008～2012」.期間＝2008-01-02～2012-12-28｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2008-01-02 | longrun 列 | longrun.json「2008年起連續帳戶」.期間＝2008-01-02～2026-10-22｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 2012-12-28 | longrun 列 | longrun.json「2008～2012」.期間＝2008-01-02～2012-12-28｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2.55% | longrun 列 | longrun.json「2008～2012」.現行策略＝2.55｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 1.58% | longrun 列 | longrun.json「2008～2012」.0050＝1.58｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| −49.91% | longrun 列 | longrun.json「2008～2012」.策略最大回撤＝-49.91｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 3／5 | longrun 列 | longrun.json「2008～2012」.贏0050＝3／5｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2013 | 非績效數字 | 年代名稱（longrun.json 列名「2013～2018」） |
| 2018 | longrun 列 | longrun.json「2013～2018」.期間＝2012-12-28～2018-12-28｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2018-12-28 | longrun 列 | longrun.json「2013～2018」.期間＝2012-12-28～2018-12-28｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 12.37% | longrun 列 | longrun.json「2013～2018」.現行策略＝12.37｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 6.93% | longrun 列 | longrun.json「2013～2018」.凍結規則版＝6.93｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 8.60% | longrun 列 | longrun.json「2013～2018」.0050＝8.6｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| −22.43% | longrun 列 | longrun.json「2013～2018」.策略最大回撤＝-22.43｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 4／6 | longrun 列 | longrun.json「2013～2018」.贏0050＝4／6｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2026 | 原文既有 | 該處原文（未改動的數字） |
| 49.52% | longrun 列 | longrun.json「2019～2026」.現行策略＝49.52｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 49.42% | longrun 列 | longrun.json「2019～2026」.凍結規則版＝49.42｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 28.82% | longrun 列 | longrun.json「2019～2026」.0050＝28.82｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| −31.52% | longrun 列 | longrun.json「2019～2026」.策略最大回撤＝-31.52｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 7／8 | longrun 列 | longrun.json「2019～2026」.贏0050＝7／8｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 23.50% | longrun 列 | longrun.json「2008年起連續帳戶」.現行策略＝23.5｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 21.53% | longrun 列 | longrun.json「2008年起連續帳戶」.凍結規則版＝21.53｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 14.54% | longrun 列 | longrun.json「2008年起連續帳戶」.0050＝14.54｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 14／19 | longrun 列 | longrun.json「2008年起連續帳戶」.贏0050＝14／19｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 2006 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 2014 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 2015 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 0 | 原文既有 | 該處原文（未改動的數字） |
| 9 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 2007 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 70 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 43 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 5 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 66% | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 64% | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 0.5 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| −49.9% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −55% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −65% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 3% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 9% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 10 | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 6% | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 19% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −50% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 48.86% | longrun 列 | longrun.json「meta「2019 年起的數字」」.（文字）＝48.86%（2019 年起、單一路徑）降為附註，數值仍放在 risk.json「年化_全部」，本檔不重複存放，避免兩處不同步。｜xq_scripts/site/data/longrun.json meta |
| 2015-07 | 非績效數字 | 「近年正式回測」起點，longrun.json meta「版本怎麼分」原文有「2015-07 起、官方資料管線」 |

### SURGE月營收驚奇_完整報告.html｜E2 1.1 口徑表：最上面加一列 20 年嚴格版；原「主要樣本」改稱「本報告計算樣本」（數字不動）

| 數字 | 類別 | 來源 |
|---|---|---|
| 20 | 原文既有 | 該處原文（未改動的數字） |
| 2006-10-20 | longrun meta（逐字） | longrun.json meta「說明」 |
| 2026-10-22 | longrun meta（逐字） | longrun.json meta「說明」 |
| 23.82% | longrun 列 | longrun.json「整體20年_嚴格版」.現行策略＝23.82｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| −51.69% | longrun 列 | longrun.json「整體20年_嚴格版」.策略最大回撤＝-51.69｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 21 | longrun 列 | longrun.json「整體20年_嚴格版」.贏0050（分母）＝16／21｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 16 | longrun 列 | longrun.json「整體20年_嚴格版」.贏0050（分子）＝16／21｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 0050 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 14.53% | longrun 列 | longrun.json「整體20年_嚴格版」.0050＝14.53｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| −55.75% | longrun 列 | longrun.json「整體20年_嚴格版」.0050最大回撤＝-55.75｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 2008 | 原文既有 | 該處原文（未改動的數字） |
| 2026 | 原文既有 | 該處原文（未改動的數字） |

### SURGE月營收驚奇_完整報告.html｜E3 1.1 口徑表：2015-07 起那一列標成附註（數字不動）

| 數字 | 類別 | 來源 |
|---|---|---|
| 2015-07 | 原文既有 | 該處原文（未改動的數字） |
| 34.46% | 原文既有 | 該處原文（未改動的數字） |
| 2019 | 原文既有 | 該處原文（未改動的數字） |
| 48.86% | 原文既有 | 該處原文（未改動的數字） |
| 381 | 原文既有 | 該處原文（未改動的數字） |
| 12 | 原文既有 | 該處原文（未改動的數字） |
| 20 | 原文既有 | 該處原文（未改動的數字） |

### SURGE月營收驚奇_完整報告.html｜E4 回撤準備改引 D-157 ② 說法；−35%～−40% 降為附註

| 數字 | 類別 | 來源 |
|---|---|---|
| −49.9% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 2008 | 原文既有 | 該處原文（未改動的數字） |
| 20 | 原文既有 | 該處原文（未改動的數字） |
| −51.69% | longrun 列 | longrun.json「整體20年_嚴格版」.策略最大回撤＝-51.69｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| −55% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −65% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 5 | 原文既有 | 該處原文（未改動的數字） |
| 3% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 9% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 10 | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 6% | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 19% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 0050 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| −50% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −35% | 原文既有 | 該處原文（未改動的數字） |
| −40% | 原文既有 | 該處原文（未改動的數字） |
| 2019 | 原文既有 | 該處原文（未改動的數字） |

### SURGE月營收驚奇_完整報告.html｜E5 預期績效改以長期口徑為主；年化約 40% 降為附註

| 數字 | 類別 | 來源 |
|---|---|---|
| 20 | 原文既有 | 該處原文（未改動的數字） |
| 23.82% | longrun 列 | longrun.json「整體20年_嚴格版」.現行策略＝23.82｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| −51.69% | longrun 列 | longrun.json「整體20年_嚴格版」.策略最大回撤＝-51.69｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 2008 | 原文既有 | 該處原文（未改動的數字） |
| 2026 | 原文既有 | 該處原文（未改動的數字） |
| 23.50% | 原文既有 | 該處原文（未改動的數字） |
| -49.91% | 原文既有 | 該處原文（未改動的數字） |
| −49.9% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −55% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −65% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 5 | 原文既有 | 該處原文（未改動的數字） |
| 3% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 9% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 10 | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 6% | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 19% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 0050 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| −50% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 2019 | 原文既有 | 該處原文（未改動的數字） |
| 40% | 原文既有 | 該處原文（未改動的數字） |
| −35% | 原文既有 | 該處原文（未改動的數字） |
| −40% | 原文既有 | 該處原文（未改動的數字） |

### SURGE月營收驚奇_完整報告_手機版.html｜E1 頁首新增「主要成績：整體 20 年嚴格版」區塊（含沒有通過聲明、三段、資料限制、回撤說法、2019 附註）

| 數字 | 類別 | 來源 |
|---|---|---|
| 2026-11-27 | 原文既有 | 該處原文（未改動的數字） |
| 20 | 原文既有 | 該處原文（未改動的數字） |
| 2006-10-20 | longrun meta（逐字） | longrun.json meta「說明」 |
| 2026-10-22 | longrun meta（逐字） | longrun.json meta「說明」 |
| 23.82% | longrun 列 | longrun.json「整體20年_嚴格版」.現行策略＝23.82｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| −51.69% | longrun 列 | longrun.json「整體20年_嚴格版」.策略最大回撤＝-51.69｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 21 | longrun 列 | longrun.json「整體20年_嚴格版」.贏0050（分母）＝16／21｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 16 | longrun 列 | longrun.json「整體20年_嚴格版」.贏0050（分子）＝16／21｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 0050 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 14.53% | longrun 列 | longrun.json「整體20年_嚴格版」.0050＝14.53｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| −55.75% | longrun 列 | longrun.json「整體20年_嚴格版」.0050最大回撤＝-55.75｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 2019 | longrun meta（逐字） | longrun.json meta「2019 年起的數字」 |
| 2008 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 2012 | longrun 列 | longrun.json「2008～2012」.期間＝2008-01-02～2012-12-28｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2008-01-02 | longrun 列 | longrun.json「2008年起連續帳戶」.期間＝2008-01-02～2026-10-22｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 2012-12-28 | longrun 列 | longrun.json「2008～2012」.期間＝2008-01-02～2012-12-28｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2.55% | longrun 列 | longrun.json「2008～2012」.現行策略＝2.55｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 1.58% | longrun 列 | longrun.json「2008～2012」.0050＝1.58｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| −49.91% | longrun 列 | longrun.json「2008～2012」.策略最大回撤＝-49.91｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 3／5 | longrun 列 | longrun.json「2008～2012」.贏0050＝3／5｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2013 | 非績效數字 | 年代名稱（longrun.json 列名「2013～2018」） |
| 2018 | longrun 列 | longrun.json「2013～2018」.期間＝2012-12-28～2018-12-28｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2018-12-28 | longrun 列 | longrun.json「2013～2018」.期間＝2012-12-28～2018-12-28｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 12.37% | longrun 列 | longrun.json「2013～2018」.現行策略＝12.37｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 6.93% | longrun 列 | longrun.json「2013～2018」.凍結規則版＝6.93｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 8.60% | longrun 列 | longrun.json「2013～2018」.0050＝8.6｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| −22.43% | longrun 列 | longrun.json「2013～2018」.策略最大回撤＝-22.43｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 4／6 | longrun 列 | longrun.json「2013～2018」.贏0050＝4／6｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2026 | 原文既有 | 該處原文（未改動的數字） |
| 49.52% | longrun 列 | longrun.json「2019～2026」.現行策略＝49.52｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 49.42% | longrun 列 | longrun.json「2019～2026」.凍結規則版＝49.42｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 28.82% | longrun 列 | longrun.json「2019～2026」.0050＝28.82｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| −31.52% | longrun 列 | longrun.json「2019～2026」.策略最大回撤＝-31.52｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 7／8 | longrun 列 | longrun.json「2019～2026」.贏0050＝7／8｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 23.50% | longrun 列 | longrun.json「2008年起連續帳戶」.現行策略＝23.5｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 21.53% | longrun 列 | longrun.json「2008年起連續帳戶」.凍結規則版＝21.53｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 14.54% | longrun 列 | longrun.json「2008年起連續帳戶」.0050＝14.54｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 14／19 | longrun 列 | longrun.json「2008年起連續帳戶」.贏0050＝14／19｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 2006 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 2014 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 2015 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 0 | 原文既有 | 該處原文（未改動的數字） |
| 9 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 2007 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 70 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 43 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 5 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 66% | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 64% | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 0.5 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| −49.9% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −55% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −65% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 3% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 9% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 10 | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 6% | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 19% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −50% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 48.86% | longrun 列 | longrun.json「meta「2019 年起的數字」」.（文字）＝48.86%（2019 年起、單一路徑）降為附註，數值仍放在 risk.json「年化_全部」，本檔不重複存放，避免兩處不同步。｜xq_scripts/site/data/longrun.json meta |
| 2015-07 | 非績效數字 | 「近年正式回測」起點，longrun.json meta「版本怎麼分」原文有「2015-07 起、官方資料管線」 |

### SURGE月營收驚奇_完整報告_手機版.html｜E2 1.1 口徑表：最上面加一列 20 年嚴格版；原「主要樣本」改稱「本報告計算樣本」（數字不動）

| 數字 | 類別 | 來源 |
|---|---|---|
| 20 | 原文既有 | 該處原文（未改動的數字） |
| 2006-10-20 | longrun meta（逐字） | longrun.json meta「說明」 |
| 2026-10-22 | longrun meta（逐字） | longrun.json meta「說明」 |
| 23.82% | longrun 列 | longrun.json「整體20年_嚴格版」.現行策略＝23.82｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| −51.69% | longrun 列 | longrun.json「整體20年_嚴格版」.策略最大回撤＝-51.69｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 21 | longrun 列 | longrun.json「整體20年_嚴格版」.贏0050（分母）＝16／21｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 16 | longrun 列 | longrun.json「整體20年_嚴格版」.贏0050（分子）＝16／21｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 0050 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 14.53% | longrun 列 | longrun.json「整體20年_嚴格版」.0050＝14.53｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| −55.75% | longrun 列 | longrun.json「整體20年_嚴格版」.0050最大回撤＝-55.75｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 2008 | 原文既有 | 該處原文（未改動的數字） |
| 2026 | 原文既有 | 該處原文（未改動的數字） |

### SURGE月營收驚奇_完整報告_手機版.html｜E3 1.1 口徑表：2015-07 起那一列標成附註（數字不動）

| 數字 | 類別 | 來源 |
|---|---|---|
| 2015-07 | 原文既有 | 該處原文（未改動的數字） |
| 34.46% | 原文既有 | 該處原文（未改動的數字） |
| 2019 | 原文既有 | 該處原文（未改動的數字） |
| 48.86% | 原文既有 | 該處原文（未改動的數字） |
| 381 | 原文既有 | 該處原文（未改動的數字） |
| 12 | 原文既有 | 該處原文（未改動的數字） |
| 20 | 原文既有 | 該處原文（未改動的數字） |

### SURGE月營收驚奇_完整報告_手機版.html｜E4 回撤準備改引 D-157 ② 說法；−35%～−40% 降為附註

| 數字 | 類別 | 來源 |
|---|---|---|
| −49.9% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 2008 | 原文既有 | 該處原文（未改動的數字） |
| 20 | 原文既有 | 該處原文（未改動的數字） |
| −51.69% | longrun 列 | longrun.json「整體20年_嚴格版」.策略最大回撤＝-51.69｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| −55% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −65% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 5 | 原文既有 | 該處原文（未改動的數字） |
| 3% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 9% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 10 | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 6% | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 19% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 0050 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| −50% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −35% | 原文既有 | 該處原文（未改動的數字） |
| −40% | 原文既有 | 該處原文（未改動的數字） |
| 2019 | 原文既有 | 該處原文（未改動的數字） |

### SURGE月營收驚奇_完整報告_手機版.html｜E5 預期績效改以長期口徑為主；年化約 40% 降為附註

| 數字 | 類別 | 來源 |
|---|---|---|
| 20 | 原文既有 | 該處原文（未改動的數字） |
| 23.82% | longrun 列 | longrun.json「整體20年_嚴格版」.現行策略＝23.82｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| −51.69% | longrun 列 | longrun.json「整體20年_嚴格版」.策略最大回撤＝-51.69｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 2008 | 原文既有 | 該處原文（未改動的數字） |
| 2026 | 原文既有 | 該處原文（未改動的數字） |
| 23.50% | 原文既有 | 該處原文（未改動的數字） |
| -49.91% | 原文既有 | 該處原文（未改動的數字） |
| −49.9% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −55% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −65% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 5 | 原文既有 | 該處原文（未改動的數字） |
| 3% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 9% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 10 | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 6% | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 19% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 0050 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| −50% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 2019 | 原文既有 | 該處原文（未改動的數字） |
| 40% | 原文既有 | 該處原文（未改動的數字） |
| −35% | 原文既有 | 該處原文（未改動的數字） |
| −40% | 原文既有 | 該處原文（未改動的數字） |

### README.md｜R1 文首新增「主要成績：整體 20 年嚴格版」區塊

| 數字 | 類別 | 來源 |
|---|---|---|
| 20 | 原文既有 | 該處原文（未改動的數字） |
| 2006-10-20 | longrun meta（逐字） | longrun.json meta「說明」 |
| 2026-10-22 | longrun meta（逐字） | longrun.json meta「說明」 |
| 2026-12-18 | 非績效數字 | 改版草稿日期（今天；D-150 日期） |
| 23.82% | longrun 列 | longrun.json「整體20年_嚴格版」.現行策略＝23.82｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| −51.69% | longrun 列 | longrun.json「整體20年_嚴格版」.策略最大回撤＝-51.69｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 21 | 原文既有 | 該處原文（未改動的數字） |
| 16 | longrun 列 | longrun.json「整體20年_嚴格版」.贏0050（分子）＝16／21｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 0050 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 14.53% | longrun 列 | longrun.json「整體20年_嚴格版」.0050＝14.53｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| −55.75% | longrun 列 | longrun.json「整體20年_嚴格版」.0050最大回撤＝-55.75｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 2019 | 原文既有 | 該處原文（未改動的數字） |
| 2008 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 2012 | longrun 列 | longrun.json「2008～2012」.期間＝2008-01-02～2012-12-28｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2008-01-02 | longrun 列 | longrun.json「2008年起連續帳戶」.期間＝2008-01-02～2026-10-22｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 2012-12-28 | longrun 列 | longrun.json「2008～2012」.期間＝2008-01-02～2012-12-28｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2.55% | longrun 列 | longrun.json「2008～2012」.現行策略＝2.55｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 1.58% | longrun 列 | longrun.json「2008～2012」.0050＝1.58｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| −49.91% | longrun 列 | longrun.json「2008～2012」.策略最大回撤＝-49.91｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 3／5 | longrun 列 | longrun.json「2008～2012」.贏0050＝3／5｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2013 | 非績效數字 | 年代名稱（longrun.json 列名「2013～2018」） |
| 2018 | longrun 列 | longrun.json「2013～2018」.期間＝2012-12-28～2018-12-28｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2018-12-28 | longrun 列 | longrun.json「2013～2018」.期間＝2012-12-28～2018-12-28｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 12.37% | longrun 列 | longrun.json「2013～2018」.現行策略＝12.37｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 6.93% | longrun 列 | longrun.json「2013～2018」.凍結規則版＝6.93｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 8.60% | longrun 列 | longrun.json「2013～2018」.0050＝8.6｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| −22.43% | longrun 列 | longrun.json「2013～2018」.策略最大回撤＝-22.43｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 4／6 | longrun 列 | longrun.json「2013～2018」.贏0050＝4／6｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2026 | 原文既有 | 該處原文（未改動的數字） |
| 49.52% | longrun 列 | longrun.json「2019～2026」.現行策略＝49.52｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 49.42% | longrun 列 | longrun.json「2019～2026」.凍結規則版＝49.42｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 28.82% | longrun 列 | longrun.json「2019～2026」.0050＝28.82｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| −31.52% | longrun 列 | longrun.json「2019～2026」.策略最大回撤＝-31.52｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 7／8 | longrun 列 | longrun.json「2019～2026」.贏0050＝7／8｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 23.50% | longrun 列 | longrun.json「2008年起連續帳戶」.現行策略＝23.5｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 21.53% | longrun 列 | longrun.json「2008年起連續帳戶」.凍結規則版＝21.53｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 14.54% | longrun 列 | longrun.json「2008年起連續帳戶」.0050＝14.54｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 14／19 | longrun 列 | longrun.json「2008年起連續帳戶」.贏0050＝14／19｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 2006 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 2014 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 2015 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 0 | 原文既有 | 該處原文（未改動的數字） |
| 9 | 原文既有 | 該處原文（未改動的數字） |
| 2007 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 70 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 43 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 5 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 66% | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 64% | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 0.5 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| −49.9% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −55% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −65% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 3% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 9% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 10 | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 6% | 原文既有 | 該處原文（未改動的數字） |
| 19% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −50% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 48.86% | 原文既有 | 該處原文（未改動的數字） |
| 2015-07 | 非績效數字 | 「近年正式回測」起點，longrun.json meta「版本怎麼分」原文有「2015-07 起、官方資料管線」 |
| 1 | 原文既有 | 該處原文（未改動的數字） |
| 33 | 非績效數字 | README 章節編號（第 1～33 節） |
| 2026-11-21 | 原文既有 | 該處原文（未改動的數字） |
| 34.46% | 原文既有 | 該處原文（未改動的數字） |
| −31.61% | 原文既有 | 該處原文（未改動的數字） |

### README.md｜R2 第 31 節開頭加長期口徑提醒

| 數字 | 類別 | 來源 |
|---|---|---|
| 2026-12-18 | 非績效數字 | 改版草稿日期（今天；D-150 日期） |
| 20 | 原文既有 | 該處原文（未改動的數字） |
| 23.82% | longrun 列 | longrun.json「整體20年_嚴格版」.現行策略＝23.82｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| −51.69% | longrun 列 | longrun.json「整體20年_嚴格版」.策略最大回撤＝-51.69｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 2019 | longrun meta（逐字） | longrun.json meta「2019 年起的數字」 |
| 48.86% | 原文既有 | 該處原文（未改動的數字） |
| 2026-11-21 | 原文既有 | 該處原文（未改動的數字） |
| 48.76% | 原文既有 | 該處原文（未改動的數字） |
| 48.99% | 原文既有 | 該處原文（未改動的數字） |

### README.md｜R3 第 31 節「心裡放約 40%、回撤準備」改引 D-157 ② 說法，原句降為附註

| 數字 | 類別 | 來源 |
|---|---|---|
| −49.9% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 2008 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 20 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| −51.69% | longrun 列 | longrun.json「整體20年_嚴格版」.策略最大回撤＝-51.69｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| −55% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −65% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 5 | 原文既有 | 該處原文（未改動的數字） |
| 3% | 原文既有 | 該處原文（未改動的數字） |
| 9% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 10 | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 6% | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 19% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 0050 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| −50% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 2019 | longrun meta（逐字） | longrun.json meta「2019 年起的數字」 |
| 40% | 原文既有 | 該處原文（未改動的數字） |
| −35% | 原文既有 | 該處原文（未改動的數字） |
| −40% | 原文既有 | 該處原文（未改動的數字） |
| 0.3% | 原文既有 | 該處原文（未改動的數字） |
| 45% | 原文既有 | 該處原文（未改動的數字） |

### 底倉衛星_操作說明.md｜B1 第 1 節績效表前加 20 年主要成績區塊；原表標成附註（數字不動）

| 數字 | 類別 | 來源 |
|---|---|---|
| 20 | 原文既有 | 該處原文（未改動的數字） |
| 2006-10-20 | longrun meta（逐字） | longrun.json meta「說明」 |
| 2026-10-22 | longrun meta（逐字） | longrun.json meta「說明」 |
| 2026-12-18 | 非績效數字 | 改版草稿日期（今天；D-150 日期） |
| 23.82% | longrun 列 | longrun.json「整體20年_嚴格版」.現行策略＝23.82｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| −51.69% | longrun 列 | longrun.json「整體20年_嚴格版」.策略最大回撤＝-51.69｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 21 | 原文既有 | 該處原文（未改動的數字） |
| 16 | longrun 列 | longrun.json「整體20年_嚴格版」.贏0050（分子）＝16／21｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 0050 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 14.53% | longrun 列 | longrun.json「整體20年_嚴格版」.0050＝14.53｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| −55.75% | longrun 列 | longrun.json「整體20年_嚴格版」.0050最大回撤＝-55.75｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 2019 | longrun meta（逐字） | longrun.json meta「2019 年起的數字」 |
| 2008 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 2012 | longrun 列 | longrun.json「2008～2012」.期間＝2008-01-02～2012-12-28｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2008-01-02 | longrun 列 | longrun.json「2008年起連續帳戶」.期間＝2008-01-02～2026-10-22｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 2012-12-28 | longrun 列 | longrun.json「2008～2012」.期間＝2008-01-02～2012-12-28｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2.55% | longrun 列 | longrun.json「2008～2012」.現行策略＝2.55｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 1.58% | longrun 列 | longrun.json「2008～2012」.0050＝1.58｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| −49.91% | longrun 列 | longrun.json「2008～2012」.策略最大回撤＝-49.91｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 3／5 | longrun 列 | longrun.json「2008～2012」.贏0050＝3／5｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2013 | 非績效數字 | 年代名稱（longrun.json 列名「2013～2018」） |
| 2018 | longrun 列 | longrun.json「2013～2018」.期間＝2012-12-28～2018-12-28｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2018-12-28 | longrun 列 | longrun.json「2013～2018」.期間＝2012-12-28～2018-12-28｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 12.37% | longrun 列 | longrun.json「2013～2018」.現行策略＝12.37｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 6.93% | longrun 列 | longrun.json「2013～2018」.凍結規則版＝6.93｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 8.60% | longrun 列 | longrun.json「2013～2018」.0050＝8.6｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| −22.43% | longrun 列 | longrun.json「2013～2018」.策略最大回撤＝-22.43｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 4／6 | longrun 列 | longrun.json「2013～2018」.贏0050＝4／6｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2026 | 原文既有 | 該處原文（未改動的數字） |
| 49.52% | longrun 列 | longrun.json「2019～2026」.現行策略＝49.52｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 49.42% | longrun 列 | longrun.json「2019～2026」.凍結規則版＝49.42｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 28.82% | longrun 列 | longrun.json「2019～2026」.0050＝28.82｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| −31.52% | longrun 列 | longrun.json「2019～2026」.策略最大回撤＝-31.52｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 7／8 | longrun 列 | longrun.json「2019～2026」.贏0050＝7／8｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 23.50% | longrun 列 | longrun.json「2008年起連續帳戶」.現行策略＝23.5｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 21.53% | longrun 列 | longrun.json「2008年起連續帳戶」.凍結規則版＝21.53｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 14.54% | longrun 列 | longrun.json「2008年起連續帳戶」.0050＝14.54｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 14／19 | longrun 列 | longrun.json「2008年起連續帳戶」.贏0050＝14／19｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 2006 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 2014 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 2015 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 0 | 原文既有 | 該處原文（未改動的數字） |
| 9 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 2007 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 70 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 43 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 5 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 66% | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 64% | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 0.5 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| −49.9% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −55% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −65% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 3% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 9% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 10 | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 6% | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 19% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −50% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 48.86% | longrun 列 | longrun.json「meta「2019 年起的數字」」.（文字）＝48.86%（2019 年起、單一路徑）降為附註，數值仍放在 risk.json「年化_全部」，本檔不重複存放，避免兩處不同步。｜xq_scripts/site/data/longrun.json meta |
| 2015-07 | 非績效數字 | 「近年正式回測」起點，longrun.json meta「版本怎麼分」原文有「2015-07 起、官方資料管線」 |
| 2026-11-21 | 原文既有 | 該處原文（未改動的數字） |

### XQ回測步驟_現行策略.md｜X1 第 4 節對帳表前加口徑提醒

| 數字 | 類別 | 來源 |
|---|---|---|
| 2026-12-18 | 非績效數字 | 改版草稿日期（今天；D-150 日期） |
| 2019 | longrun meta（逐字） | longrun.json meta「2019 年起的數字」 |
| 20 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 2006-10-20 | longrun meta（逐字） | longrun.json meta「說明」 |
| 2026-10-22 | longrun meta（逐字） | longrun.json meta「說明」 |
| 23.82% | longrun 列 | longrun.json「整體20年_嚴格版」.現行策略＝23.82｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| −51.69% | longrun 列 | longrun.json「整體20年_嚴格版」.策略最大回撤＝-51.69｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 21 | longrun 列 | longrun.json「整體20年_嚴格版」.贏0050（分母）＝16／21｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 16 | longrun 列 | longrun.json「整體20年_嚴格版」.贏0050（分子）＝16／21｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 0050 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 14.53% | longrun 列 | longrun.json「整體20年_嚴格版」.0050＝14.53｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| −55.75% | longrun 列 | longrun.json「整體20年_嚴格版」.0050最大回撤＝-55.75｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 70 | 原文既有 | 該處原文（未改動的數字） |

### 每檔金額怎麼算_補充說明.md｜M1 第 5 節版本對照表前加口徑提醒

| 數字 | 類別 | 來源 |
|---|---|---|
| 2026-12-18 | 非績效數字 | 改版草稿日期（今天；D-150 日期） |
| 2019 | longrun meta（逐字） | longrun.json meta「2019 年起的數字」 |
| 2015-07 | 非績效數字 | 「近年正式回測」起點，longrun.json meta「版本怎麼分」原文有「2015-07 起、官方資料管線」 |
| 20 | 原文既有 | 該處原文（未改動的數字） |
| 2006-10-20 | longrun meta（逐字） | longrun.json meta「說明」 |
| 2026-10-22 | longrun meta（逐字） | longrun.json meta「說明」 |
| 23.82% | longrun 列 | longrun.json「整體20年_嚴格版」.現行策略＝23.82｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| −51.69% | longrun 列 | longrun.json「整體20年_嚴格版」.策略最大回撤＝-51.69｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 21 | longrun 列 | longrun.json「整體20年_嚴格版」.贏0050（分母）＝16／21｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 16 | longrun 列 | longrun.json「整體20年_嚴格版」.贏0050（分子）＝16／21｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 0050 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 14.53% | longrun 列 | longrun.json「整體20年_嚴格版」.0050＝14.53｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| −55.75% | longrun 列 | longrun.json「整體20年_嚴格版」.0050最大回撤＝-55.75｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 2026-11-15 | 原文既有 | 該處原文（未改動的數字） |

### 策略利潤圖.html｜G1 標題下新增 20 年主要成績區塊；說明下面的卡片與圖是 2015-07 起的附註口徑

| 數字 | 類別 | 來源 |
|---|---|---|
| 20 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 2006-10-20 | longrun meta（逐字） | longrun.json meta「說明」 |
| 2026-10-22 | longrun meta（逐字） | longrun.json meta「說明」 |
| 23.82% | longrun 列 | longrun.json「整體20年_嚴格版」.現行策略＝23.82｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| −51.69% | longrun 列 | longrun.json「整體20年_嚴格版」.策略最大回撤＝-51.69｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 21 | longrun 列 | longrun.json「整體20年_嚴格版」.贏0050（分母）＝16／21｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 16 | longrun 列 | longrun.json「整體20年_嚴格版」.贏0050（分子）＝16／21｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 0050 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 14.53% | longrun 列 | longrun.json「整體20年_嚴格版」.0050＝14.53｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| −55.75% | longrun 列 | longrun.json「整體20年_嚴格版」.0050最大回撤＝-55.75｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 2019 | longrun meta（逐字） | longrun.json meta「2019 年起的數字」 |
| 2008 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 2012 | longrun 列 | longrun.json「2008～2012」.期間＝2008-01-02～2012-12-28｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2008-01-02 | longrun 列 | longrun.json「2008年起連續帳戶」.期間＝2008-01-02～2026-10-22｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 2012-12-28 | longrun 列 | longrun.json「2008～2012」.期間＝2008-01-02～2012-12-28｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2.55% | longrun 列 | longrun.json「2008～2012」.現行策略＝2.55｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 1.58% | longrun 列 | longrun.json「2008～2012」.0050＝1.58｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| −49.91% | longrun 列 | longrun.json「2008～2012」.策略最大回撤＝-49.91｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 3／5 | longrun 列 | longrun.json「2008～2012」.贏0050＝3／5｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2013 | 非績效數字 | 年代名稱（longrun.json 列名「2013～2018」） |
| 2018 | longrun 列 | longrun.json「2013～2018」.期間＝2012-12-28～2018-12-28｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2018-12-28 | longrun 列 | longrun.json「2013～2018」.期間＝2012-12-28～2018-12-28｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 12.37% | longrun 列 | longrun.json「2013～2018」.現行策略＝12.37｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 6.93% | longrun 列 | longrun.json「2013～2018」.凍結規則版＝6.93｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 8.60% | longrun 列 | longrun.json「2013～2018」.0050＝8.6｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| −22.43% | longrun 列 | longrun.json「2013～2018」.策略最大回撤＝-22.43｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 4／6 | longrun 列 | longrun.json「2013～2018」.贏0050＝4／6｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2026 | longrun meta（逐字） | longrun.json meta「說明」 |
| 49.52% | longrun 列 | longrun.json「2019～2026」.現行策略＝49.52｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 49.42% | longrun 列 | longrun.json「2019～2026」.凍結規則版＝49.42｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 28.82% | longrun 列 | longrun.json「2019～2026」.0050＝28.82｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| −31.52% | longrun 列 | longrun.json「2019～2026」.策略最大回撤＝-31.52｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 7／8 | longrun 列 | longrun.json「2019～2026」.贏0050＝7／8｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 23.50% | longrun 列 | longrun.json「2008年起連續帳戶」.現行策略＝23.5｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 21.53% | longrun 列 | longrun.json「2008年起連續帳戶」.凍結規則版＝21.53｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 14.54% | longrun 列 | longrun.json「2008年起連續帳戶」.0050＝14.54｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 14／19 | longrun 列 | longrun.json「2008年起連續帳戶」.贏0050＝14／19｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 2006 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 2014 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 2015 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 0 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 9 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 2007 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 70 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 43 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 5 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 66% | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 64% | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 0.5 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| −49.9% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −55% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −65% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 3% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 9% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 10 | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 6% | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 19% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −50% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 48.86% | longrun 列 | longrun.json「meta「2019 年起的數字」」.（文字）＝48.86%（2019 年起、單一路徑）降為附註，數值仍放在 risk.json「年化_全部」，本檔不重複存放，避免兩處不同步。｜xq_scripts/site/data/longrun.json meta |
| 2015-07 | 非績效數字 | 「近年正式回測」起點，longrun.json meta「版本怎麼分」原文有「2015-07 起、官方資料管線」 |
| 2015-07-01 | 非績效數字 | 策略利潤圖.html 原頁副標的起始日（原文既有） |

### 策略利潤圖.html｜G2 卡片上的「2019 年起每年」前加「附註口徑」字樣（數字不動）

| 數字 | 類別 | 來源 |
|---|---|---|
| 2019 | 原文既有 | 該處原文（未改動的數字） |

### 策略利潤圖_2008_2026.html｜L1 標題下新增 20 年主要成績區塊；說明本圖是 2008 年起連續帳戶

| 數字 | 類別 | 來源 |
|---|---|---|
| 20 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 2006-10-20 | longrun meta（逐字） | longrun.json meta「說明」 |
| 2026-10-22 | longrun meta（逐字） | longrun.json meta「說明」 |
| 23.82% | longrun 列 | longrun.json「整體20年_嚴格版」.現行策略＝23.82｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| −51.69% | longrun 列 | longrun.json「整體20年_嚴格版」.策略最大回撤＝-51.69｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 21 | longrun 列 | longrun.json「整體20年_嚴格版」.贏0050（分母）＝16／21｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 16 | longrun 列 | longrun.json「整體20年_嚴格版」.贏0050（分子）＝16／21｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 0050 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 14.53% | longrun 列 | longrun.json「整體20年_嚴格版」.0050＝14.53｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| −55.75% | longrun 列 | longrun.json「整體20年_嚴格版」.0050最大回撤＝-55.75｜research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L89；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L34；research/tw_stock_selection/governance/DECISIONS.md:L157（D-152 ③） |
| 2019 | longrun meta（逐字） | longrun.json meta「2019 年起的數字」 |
| 2008 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 2012 | longrun 列 | longrun.json「2008～2012」.期間＝2008-01-02～2012-12-28｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2008-01-02 | longrun 列 | longrun.json「2008年起連續帳戶」.期間＝2008-01-02～2026-10-22｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 2012-12-28 | longrun 列 | longrun.json「2008～2012」.期間＝2008-01-02～2012-12-28｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2.55% | longrun 列 | longrun.json「2008～2012」.現行策略＝2.55｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 1.58% | longrun 列 | longrun.json「2008～2012」.0050＝1.58｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| −49.91% | longrun 列 | longrun.json「2008～2012」.策略最大回撤＝-49.91｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 3／5 | longrun 列 | longrun.json「2008～2012」.贏0050＝3／5｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L28；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L18；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2013 | 非績效數字 | 年代名稱（longrun.json 列名「2013～2018」） |
| 2018 | longrun 列 | longrun.json「2013～2018」.期間＝2012-12-28～2018-12-28｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2018-12-28 | longrun 列 | longrun.json「2013～2018」.期間＝2012-12-28～2018-12-28｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 12.37% | longrun 列 | longrun.json「2013～2018」.現行策略＝12.37｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 6.93% | longrun 列 | longrun.json「2013～2018」.凍結規則版＝6.93｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 8.60% | longrun 列 | longrun.json「2013～2018」.0050＝8.6｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| −22.43% | longrun 列 | longrun.json「2013～2018」.策略最大回撤＝-22.43｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 4／6 | longrun 列 | longrun.json「2013～2018」.贏0050＝4／6｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L29；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L19；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L33；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 2026 | longrun meta（逐字） | longrun.json meta「說明」 |
| 49.52% | longrun 列 | longrun.json「2019～2026」.現行策略＝49.52｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 49.42% | longrun 列 | longrun.json「2019～2026」.凍結規則版＝49.42｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 28.82% | longrun 列 | longrun.json「2019～2026」.0050＝28.82｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| −31.52% | longrun 列 | longrun.json「2019～2026」.策略最大回撤＝-31.52｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 7／8 | longrun 列 | longrun.json「2019～2026」.贏0050＝7／8｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L30；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L20；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L34（凍結規則版）；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L23（段內最大回撤） |
| 23.50% | longrun 列 | longrun.json「2008年起連續帳戶」.現行策略＝23.5｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 21.53% | longrun 列 | longrun.json「2008年起連續帳戶」.凍結規則版＝21.53｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 14.54% | longrun 列 | longrun.json「2008年起連續帳戶」.0050＝14.54｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 14／19 | longrun 列 | longrun.json「2008年起連續帳戶」.贏0050＝14／19｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 2006 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 2014 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 2015 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 0 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 9 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 2007 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 70 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 43 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 5 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 66% | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 64% | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 0.5 | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| −49.9% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −55% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −65% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 3% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 9% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 10 | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 6% | longrun meta（逐字） | longrun.json meta「資料限制（2006～2014）」 |
| 19% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| −50% | longrun meta（逐字） | longrun.json meta「回撤怎麼講（D-157 ②）」 |
| 48.86% | longrun 列 | longrun.json「meta「2019 年起的數字」」.（文字）＝48.86%（2019 年起、單一路徑）降為附註，數值仍放在 risk.json「年化_全部」，本檔不重複存放，避免兩處不同步。｜xq_scripts/site/data/longrun.json meta |
| 2015-07 | 非績效數字 | 「近年正式回測」起點，longrun.json meta「版本怎麼分」原文有「2015-07 起、官方資料管線」 |
| 19 | longrun 列 | longrun.json「2008年起連續帳戶」.贏0050（分母）＝14／19｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |
| 14 | longrun 列 | longrun.json「2008年起連續帳戶」.贏0050（分子）＝14／19｜research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md:L32；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L15；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L16；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L17；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L21；research/tw_stock_selection/agents/rep_s154/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L22；research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt:L32 |

## 五、寫「資料不足」的項目

| 項目 | 原因 | 依據 |
|---|---|---|
| 20 年嚴格版帳戶自己的三段拆解 | 三段是 2008 年起連續帳戶的 | longrun.json「嚴格版_三段拆解」 |
| 完整報告正文（檢定、圖表、蒙地卡羅、滾動報酬、夏普）改用 20 年嚴格版 | 報告正文樣本是 2008～2026 連續帳戶；20 年夏普、20 年樣本蒙地卡羅皆無已複核來源 | longrun.json「夏普_整體20年」「蒙地卡羅_整體20年樣本」 |
| README 第 31 節「實盤可預期」各檔位的長期口徑 | 只有 2019 年起樣本算過 | longrun.json 無對應列 |
| 底倉衛星說明、每檔金額對照表、XQ 對帳表各格的 20 年數字 | 各版本（W7、WN、RW10、XQ 固定門檻版等）沒有 20 年口徑回測 | longrun.json 無對應列 |
| 20 年嚴格版的利潤圖 | 兩個利潤圖頁面的內嵌資料是 2015-07 起與 2008 年起 | 本草稿不重畫圖 |
| 完全照現行凍結規則、帳戶 2006-10-20 開張的 20 年數字 | 沒有人算過 | longrun.json「嚴格版_凍結規則版20年」 |

## 六、沒有改、請知悉

- SURGE 的選股、出場、資金配置規則文字：一字未動（修改處都不在規則段落；見各 patch）。
- 回歸基準與工程紀錄（README 第 12 節「2026-11-21 起正式數字」的 48.86%／34.46%／46.42%／381 筆等）：不改。稽核部意見「48.86 等回歸基準不要因主呈現改口徑而更動」（MON_AUDIT_SITE20Y.txt 第四節）。
- 完整報告第 673 行（手機版第 650 行）「警戒線門檻用 2019 年起樣本訂」：口徑說明，照稽核部建議保留。
- WFE／滾動推進：xq_scripts/ 各說明檔可見文字 0 處（與稽核部盤點一致）。容量上限：0 處。
- `操作規則.md` 第 40 行「回測最大回撤 25.2%」是已停用的 02＋03 號舊策略，不是 SURGE；沒有 20 年來源，未改。
- `策略利潤圖_2008_2026.html` 第 111 行既有句「對未來比較合理的期待是長期每年 20% 出頭」：longrun.json 沒有對應來源，本草稿未動；建議送稽核另審是否保留。
- `SURGE公式說明.html`：沒有績效敘述，不改。`site/index.html`：已上線改版，不在本草稿範圍。
- 草稿未經數據稽核部稽核；未上傳、未 commit。
