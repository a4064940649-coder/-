# 全部資料的上傳整備（UPLOAD_READY，資料組，2026-12-25 台北 19:15～19:45）

依總監轉達產品擁有者指示「請整理資料的整理員把全部資料整理好，要上…比較好上」。資料組的解讀和總監相同：把全部資料整理成隨時可以上傳到 GitHub 或雲端的狀態。另一種可能的解讀是「上 PPT／簡報比較好上」，但上下文都在講資料上雲端，所以照上傳整備做。若產品擁有者其實是要簡報用的資料摘要，第七節的白話摘要可以直接拿去用。

這次只量大小、數檔數、讀清單：
- 沒有連網；
- 沒有搬動、刪除或改寫任何資料檔；
- 沒有打包任何第三方資料，也沒有上傳任何東西；
- 沒有讀禁讀路徑，也沒有讀帳戶相關檔的內容。

配套清單（都在 agents/data_ops/）：
- **UPLOAD_READY_CATEGORIES.csv**：每類一列，共 24 列，欄位是存放現況、大小、檔數、雜湊清單、最近一次核對、桶別、理由。
- **UPLOAD_READY_B_PLAN.csv**：乙桶各批次的打包計畫。
- **UPLOAD_READY_A_NEXT_BATCH.tsv**：甲桶下一批的 25 個檔，列出檔名、位元組數與 sha256。

## 一、盤點結果（摘要；逐類見 CSV）

**倉庫現況**
- 整個倉庫的 .git 約 3.9 GB，追蹤 46,693 個檔。
- research/tw_stock_selection 底下的追蹤量：

  | 資料夾 | 追蹤量 |
  |---|---|
  | raw/ | 1.58 GB，21,788 檔 |
  | agents/ | 4.67 GB，24,445 檔 |
  | data_panel/ | 282 MB |
  | xq_scripts/ | 30 MB |
  | governance/ | 5 MB |

| 類別 | 存放現況 | 大小約 | 雜湊清單 | 最近核對 |
|---|---|---|---|---|
| 股價（日 K、早期、漲跌停、當沖、data_panel） | 倉庫內已追蹤 | 696 MB | 有（多數子夾） | 12-25 01:02 全過 |
| 封存 clone（網站與引擎原料） | 只在機器上 | 218 MB | HEAD＋2,897 個 blob 清單 | 12-25 07:10，面板雜湊相同 |
| 月營收 | 倉庫內已追蹤 | 65 MB | 有 | 12-25 01:02、07:00 |
| 除權息與減資 | 倉庫內已追蹤 | 3 MB | 有 | 12-25 01:02 |
| 季報 | 倉庫內已追蹤；fin_hist、fs_hist 只在上游 | 103 MB | 部分 | 12-25／12-24 |
| 籌碼 | 倉庫內已追蹤 | 409 MB | 有 | 12-25 01:02 |
| 外資持股與個股籌碼（S131） | 倉庫內 114 MB；upstream_tsd 186 MB **已消失** | 300 MB | 有（含消失那 255 檔的舊雜湊） | 12-25 01:02（部分） |
| 處置、全額交割、停牌、終止清單 | 倉庫內已追蹤 | 12 MB | 有 | 12-25 01:02 |
| 0050 含息、加權指數 | 倉庫內已追蹤 | 0.9 MB | 有 | 12-25 07:00 |
| 定存利率 | 倉庫內已追蹤 | 1.7 MB | 有 | 12-25 01:02 |
| 交易日曆、休市表、申報期限例外 | 倉庫內已追蹤 | 0.3 MB | 部分 | 12-25／12-24 |
| 產業別、下市原因 | 倉庫內已追蹤 | 0.2 MB | 有 | 12-25 |
| 官方每日存檔與其他官方 | 倉庫內已追蹤；official_snapshots/derived 3 檔被 gitignore | 95 MB | 410／473 檔有 | 12-25 01:02 |
| 期交所 | 倉庫內只有程式與清單；原檔約 362 MB **已消失** | 0.2 MB＋362 MB | 有（1,270 檔舊雜湊） | 舊機器 12-25 01:02 |
| 其他外部（事件、可轉債、美股、總經、零股） | 倉庫內已追蹤 | 322 MB | 部分 | 12-25／12-24 |
| 各題面板與引擎快取（倉庫外） | 只在機器上：offfix 103 MB、短期 panel 137 MB、scr_extra 22 MB | 262 MB | offfix 有登記值 | 12-25 07:10 |
| 各題面板與引擎快取（倉庫內） | 倉庫內已追蹤 | 約 2.8 GB（依路徑樣式估計） | 各題自管 | — |
| 各題結果序列（倉庫內） | 倉庫內已追蹤 | 約 1.1 GB（依路徑樣式估計）＋保全 3 批 72 MB | 保全批有 | 12-25 02:00 |
| 各題結果序列（暫存區未上傳） | 只在機器上 | 0.5 MB | 已打包（第四節） | 12-25 19:20 |
| rep156 傾印檔 | 已消失 | 524 MB | 無 | — |

**最重要的一件事**
- 乙桶性質的資料，**大部分早就在這個公開倉庫裡**：第三方與官方副本約 1.5 GB，加上各題衍生面板約 2.8 GB。D-353 ⑤ 已經記過這件事。
- 照 D-353、D-359，「暫不放入公開倉庫」管的是**新增**。已在倉庫的檔，就算現在刪掉也還留在 git 歷史裡，而清歷史要改寫歷史、強制推送，那是規則禁止的。
- 所以資料組不動它們。倉庫一改成私人，這個問題自然就消失。
- 還不在雲端、而且倉庫改私人後需要補上去的乙桶資料只有約 1.08 GB，見第三節。

## 二、三個桶與理由

**甲：現在就可以上傳到公開倉庫**
- 範圍只限研究中心自己的產出，以及只含檔名和雜湊的清單。
- 已在倉庫的：各題程式、文件、結果序列、DATAVER 說明與清單、保全批次 1、2、2b、下市原因表、交易日清單、申報期限例外表。
- 還沒上的：只剩暫存區 25 個小檔，已打包成 batch3a_own_small（第四節），等總監決定。

**乙：倉庫改成私人後才能上傳**
- 範圍是第三方與官方下載的副本、衍生自第三方資料的面板與快取、期交所資料、外資持股上游（D-353、D-359）。
- 已在倉庫的部分：不新增、不刪。
- 不在倉庫的部分：B1、B2、B3，以及重抓後的 B6、B7（第三節）。
- 期交所另有條款不准重製散布。私人倉庫算不算重製散布，要產品擁有者另外決定（D-353 ②）。
- s75／s154 快取不上傳，因為 1 分鐘就能逐位元重建。

**丙：不上傳**
- 任何路徑含 site/state 的檔、檔名含 owner 的檔、前推淨值、帳戶與持股相關的檔。
- 另外還有 agents/o_forward_infra_live 被 gitignore 的 logs/、raw/、work/，以及其他禁讀目錄。
- 一律排除、不讀內容，也不列大小或雜湊。

## 三、乙桶「一改私人就能一次上傳」的整備

逐批內容見 UPLOAD_READY_B_PLAN.csv。

| 批次 | 內容 | 原始大小 | 分割檔約 | 提交數 | 目的資料夾 |
|---|---|---|---|---|---|
| B1 | 正式管線面板快取（序 410） | 102.8 MB | 23 | 1 | raw/private/engine_cache/offfix_20261124/ |
| B2 | 封存 clone 的 .git（HEAD 7c1ae6d5） | 227.6 MB | 51 | 1 | raw/private/clone_archive/tw-stock-data_7c1ae6d5/ |
| B3 | 短期 panel、screener 附加檔、official_snapshots/derived | 159.1 MB | 36 | 1 | raw/private/engine_cache/short_panel/、raw/private/screener_extra/、raw/private/official_derived/ |
| B6 | 期交所（重抓後） | 約 362 MB | 約 81 | 2 | raw/private/taifex/<抓取日>/ |
| B7 | 外資持股上游 upstream_tsd（重抓後） | 約 186 MB | 約 42 | 1 | raw/private/ownership_upstream/<上游 HEAD>/ |
| 合計 | | 約 1.04 GB | 約 233 | 6，另加 1 次索引提交 | |

**打包方式**（比照已上傳的保全批次）
- 打包指令：`tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner -cf - <來源> | gzip -n -9 | split -b 4500000 -d - <名>.tar.gz.part`。每個分割檔不超過 4.5 MB。
- npz 與 parquet 本來就壓縮過，所以分割檔數照原始大小估計。
- 每批附 MANIFEST.csv、SHA256SUMS、FILES.sha256、RESTORE.md。
- 每批提交前都在暫存區做一次還原實測：串回、解開、`sha256sum -c FILES.sha256`。
- 提交用 `git commit --only -- <該批路徑>`，提交後用 `git show --stat` 核對檔數。

**建議的資料夾結構**
- 全部乙桶新增檔集中放在 raw/private/ 底下，按類分子夾：engine_cache、clone_archive、taifex、ownership_upstream、screener_extra、official_derived。
- 每個子夾底下再按版本或日期分。
- 一眼就看得出：raw/private/ 底下的檔不能再公開。

**上傳前提**（任一不成立就不做）
1. 產品擁有者已在 GitHub 網站把倉庫改成私人，總監也確認過（D-359 末段列的三項確認）。
2. B6 另外需要產品擁有者同意期交所資料可以放進私人倉庫。

**已消失、要重抓的**（等總監通知才抓）

| 項目 | 步驟 | 請求數 | 時間 | 核對 |
|---|---|---|---|---|
| 期交所 raw/ext_taifex | `python3 -I -B fetch_taifex.py all` → `bash fetch_github_secondary.sh <暫存>` → `build_tables.py` → `check_coverage.py`（SOURCE.txt 第四節） | 約 1,000～1,227 次，外加 2 個公開倉庫各 clone 1 次 | 約 1.5 小時（同站間隔 ≥ 3.2 秒；遇 403、429 或 3xx 即停） | SHA256SUMS.txt 1,270 檔：舊年度檔應相同，最近一段另記版本 |
| upstream_tsd | 重新 blob:none clone 上游，然後 `bash raw/ext_ownership/fetch_upstream.sh <clone>` | 1 次 clone 加 1～10 次 fetch | 數分鐘 | SHA256SUMS_20261225.txt 的 255 列。當時上游 HEAD 是 2ac1c432，上游改過歷史，可能只取得到新版：有差的檔要逐檔列出，S144（序 351）讀過的 foreign_holding 要特別標 |

**改私人之後要多久**
- 不用重抓的 B1～B3 共約 490 MB、約 110 個分割檔，打包、實測、推送約 40～60 分鐘。
- 加上重抓與 B6、B7，總共約 3 小時。

## 四、甲桶下一批（已備妥在暫存區，未上傳）

- 位置：/tmp/claude-0/s/487935851133/scratchpad/upload_ready_stage/batch3a_own_small/
- 取材：目前工作暫存區頂層的檔。
  - 排除 tsd/（上游 clone）和 rebuild_s75s154/（面板快取，乙桶；而且有別的組正在寫）。
  - 用 `git hash-object` 和 `git cat-file -e` 比對，排除倉庫裡已經有的 12 個檔。
- 內容掃描：對 38 個候選檔做全檔掃描，掃描項目同 D-388（電子郵件樣式；account、holdings、owner、持股、帳戶、成交價、手續費；路徑含 site/state、live_tracking、forward）。
  - **命中 13 檔，全部移出**，只把檔名記在 HITS_EXCLUDED_NAMES.txt。
- 剩下 25 個檔、約 0.5 MB，壓縮後 92.6 KB、1 個分割檔。
  - 內容是程式草稿、執行紀錄、R2008 搜尋輸出、營收題月序列的修正版與產業切分版等。
  - 逐檔清單見 UPLOAD_READY_A_NEXT_BATCH.tsv。
- 還原實測：25 檔逐一相符；`sha256sum -c SHA256SUMS` 全部 OK。

  | 檔 | sha256 前 12 碼 |
  |---|---|
  | own_small.tar.gz.part00 | ba331d2ed12c |
  | FILES.sha256 | 5133edba6747 |
  | MANIFEST.csv | 2f3275c8df7e |
  | RESTORE.md | 1a821d31cba0 |
  | SHA256SUMS | 29191375d22f |
  | HITS_EXCLUDED_NAMES.txt | a9722fd18f9a |

- 注意：這個暫存區是多個組共用的，檔案主人不一定是資料組。如果原主人之後自己把檔提交了，這一批就重複了，但不會出錯。
- 核准後的上傳方式同批次 1：複製到 raw/ext_vendor/scratchpad_preserve_20261225/batch3a_own_small/，在倉庫內再跑一次 `sha256sum -c`，再用 `git commit --only`。

## 五、資料夾結構整併建議（只建議，不搬動）

〔2026-12-25 晚補記〕只改清單或說明的部分已經做完，見 DATA_MASTER_INDEX.md 文末補記：第 1、2、3、5 條已加說明檔或索引；第 4 條已列成 DUP_FILES_20261225.tsv；第 6 條寫進 raw/RAW_LAYOUT_INDEX.md。第 7、8 條其實在 12-24、12-25 就已經做過了（四份舊目錄文件第一行都有「以 DATA_MASTER_INDEX 為準」，raw/ext_ownership/SOURCE_ERRATA.txt 第 1 點就是這條勘誤），原文寫成待辦是資料組的疏漏。

1. **raw/tsd_extra_inc/7e6e6ed4/ 和 raw/tsd_extra 重疊**
   - raw/tsd_extra 已由 commit fab9d8e5 補到 12-24，增量夾的 12-14～12-22 日 K 與籌碼現在和主夾重疊。
   - 建議：MON 逐列核對兩邊相同後，在增量夾的 README 加一句「已併入主夾、只作歷史留底」，不刪。
   - 帳本和 DATAVER 引用了這個路徑，所以不要搬。
2. **三個同標籤夾**（tsd_extra_inc、tsd_extra_new、tsd_extra_rev 都是 7e6e6ed4）
   - 搬動會讓已入帳的路徑失效。
   - 建議：在 raw/ 加一份索引 README，說明三者的關係和讀取順序。
3. **官方資料分在三處**（raw/official、raw/official_snapshots、data_official）
   - 建議：由 raw/official/SOURCES.csv 統一索引，另外兩處的 README 指回去。
4. **倉庫內重複檔**
   - 依 git 物件比對，有 877 個內容相同的檔重複出現；工作目錄因此多佔約 748 MB。git 存放時本來就會去重，所以雲端大小不受影響。
   - 最大的幾組在 agents/o_v6_price_panel_official（value.parquet ×4）、integrate_o5～o7（family_excess.parquet ×5）、integrate_o7／o8／o_v7_listing_exec_engine（plans_j7.csv ×3）。
   - 這些是已入帳研究的留底，不建議刪；以後新題可以改用引用路徑。
   - 禁讀目錄裡也有大量重複，這裡不列。
5. **兩份交易日檔不一致**（raw/ext_ownership/trading_days.txt 到 12-03，agents/data02_collect/ 到 12-04）
   - 建議：在 DATA_MASTER_INDEX 標明以哪一份為準，不合併。
6. **raw/ext_vendor/scratchpad_eng_cache（74 MB）**
   - 這是衍生自上游日 K 的引擎快取，性質屬乙桶，但它已經在公開倉庫裡了。
   - 記在這裡，倉庫改私人前不再新增同類檔。
7. **舊目錄文件**（DATA_CATALOG.md、LOCAL_DATA_INVENTORY.md、EXT_PATHS_20261223.md、OPS_INVENTORY.md 的資料部分）
   - 已由 DATA_MASTER_INDEX 取代。
   - 建議在各檔第一行加「以 DATA_MASTER_INDEX 為準」。這要改其他組的檔，由總監決定。
8. **raw/ext_ownership/SOURCE.txt 第 3 行**的忽略清單已經過期（D-383 已記）。建議補一份勘誤檔，不改原檔。

## 六、待決事項（給總監）

1. 甲桶 batch3a_own_small 要不要上傳。
2. 倉庫改私人一事：仍等產品擁有者在 GitHub 網站上自己改（D-359）。
3. 期交所資料可不可以放進私人倉庫：需要產品擁有者決定。
4. 重抓期交所、upstream_tsd 的時機：等總監通知。
5. rep156 傾印檔：待晚間任務 5 的結論。

## 七、給產品擁有者看的白話摘要

1. 研究用的資料共分約 20 類，例如股價、月營收、除權息、季報、籌碼、處置名單、0050、指數、利率、日曆、產業、期交所、各研究的面板與結果。
2. 已在雲端（GitHub）的約 6.5 GB（原始大小；GitHub 上壓縮後約 3.9 GB），佔絕大部分，每天的資料也照常上傳。
3. 其中一部分是從官方或別人那裡下載的資料，以及用它們算出來的面板。這些在倉庫公開時本來不該再增加，所以我們已經停止新增。
4. 還沒上雲端、等倉庫改成私人才能上傳的，約 1 GB：網站用的面板快取、上游資料的封存、期交所資料、外資持股原檔。
5. 其中期交所資料和外資持股原檔在換機器時遺失了，要重新下載，期交所約 1.5 小時、外資持股幾分鐘。
6. 研究中心自己的產出幾乎都已在雲端；剩下 25 個小檔已整理好，等總監點頭就上傳。
7. 帳戶、持股、實際淨值相關的檔一律不上傳。
8. 您在 GitHub 把倉庫改成私人以後，約 3 小時就能把全部資料補齊。
