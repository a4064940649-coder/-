# 每日 OpenAPI 快照：說明與驗證（D-283 ②，資料組，2026-12-23；v2 依總監裁決 ①～⑤ 修改）

> 腳本：agents/data_ops/openapi_daily_snap.sh（現為 **v2**）；離線測試：agents/data_ops/test_openapi_daily_snap.sh。
> **還沒排程**。MON 核可後才鎖定雜湊並排程；排程時段暫定台北 21:35（裁決 ④）。
> 第一到四節是 v1 的說明與第一次驗證，保留原文；**v2 的改動與測試見第六節**，與前面不同處以第六節為準。
> 新資料在 MON 核對前不得用於回測。

## 一、做什麼

這些 OpenAPI 都只給當日或最新一期的資料（D-281 ② 已確認），所以只能從今天起每天存，往後累積。

存放：
- 存到 raw/official/openapi_daily/<台北日期>/<UTC 時間戳>_<名稱>.<json|csv>。
- 每發寫一列到同目錄的 MANIFEST.csv。

守則（照 agents/c4d/disp_openapi/snap.sh）：
- 請求間隔 4 秒；curl 不跟隨轉址。
- 任何非 200、curl 失敗、逾時（300 秒）、WAF 頁、JSON 或 CSV 不合法 → 立即停止整個腳本，不重試、不換網路、不換 UA、不帶個人資料。
- 失敗檔的處理：
  - 非 200 的回應檔刪掉。
  - 200 但內容不合法的檔改名成 .rejected 留證，不當資料用。
- 台北 08:00～08:50、18:15～19:10 拒跑（結束碼 4）。
- 單檔超過 5,000,000 位元組就 gzip -n -9；壓縮後仍 ≥5 MB 就記 too_big 並停止。
- MANIFEST 欄位：

  | 欄位 | 內容 |
  |---|---|
  | utc | 請求時間（UTC） |
  | name、url | 端點名稱、網址 |
  | http | HTTP 狀態碼，或 curl 錯誤碼 |
  | bytes_raw、sha256_raw | 伺服器原始位元組數與雜湊 |
  | stored_file、stored_bytes、stored_sha256 | 實際存檔的檔名、位元組數、雜湊（gzip 後的） |
  | valid | ok、invalid、waf、too_big |
  | data_date | 檔內資料日；多個值用「\|」隔開 |
  | rows | 列數 |

- 結束碼：0 全部成功；3 某端點失敗而停止；4 禁止時段；2 環境錯誤。
- 可以帶端點名，只跑列出的端點，**只供手動驗證**，例如某站停止後只驗其他站。不得用來重試已失敗的端點。

## 二、端點、欄位與資料日判斷

| 名稱 | 端點 | 格式 | 主要欄位 | 資料日怎麼判斷 |
|---|---|---|---|---|
| tpex_daily_close | www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes | JSON 陣列 | Date、SecuritiesCompanyCode、CompanyName、Close、Change、Open、High、Low、Average、TradingShares、TransactionAmount、TransactionNumber、LatestBidPrice、LatesAskPrice、Capitals、NextReferencePrice、NextLimitUp、NextLimitDown | 每列 Date（民國 yyyMMdd）。12-23 中午抓到的是 1151222，也就是前一交易日；當天收盤後何時換成當日，**還沒量** |
| tpex_exright_daily | www.tpex.org.tw/openapi/v1/tpex_exright_daily | JSON 陣列 | Date、SecuritiesCompanyCode、CompanyName、ClosePriceBeforeExRightsDiviend、ExRightsDiviendQuote、StockDividend、CashDividend、ExRightsDiviend（除權／除息）、LimitUp、LimitDown、OpeningReferencePrice，以及現增認購欄 | 每列 Date＝除權息日（D-281 探測時是 1151223，當天）。沒有事件的日子可能是空陣列；目前會被判 invalid 並停止，**要 MON 決定空陣列算不算正常** |
| twse_stock_day_all | openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL | JSON 陣列 | Date、Code、Name、TradeVolume（股）、TradeValue（元）、OpeningPrice、HighestPrice、LowestPrice、ClosingPrice、Change、Transaction | 每列 Date。12-23 中午是 1151222。選它而不選 STOCK_DAY_AVG_ALL，是因為它有開高低收量值，後者只有收盤價與月均價 |
| mops_rev_twse | mopsfin.twse.com.tw/opendata/t187ap05_L.csv | CSV（UTF-8 BOM） | 出表日期、資料年月、公司代號、公司名稱、產業別、當月營收、上月營收、去年當月營收、增減％、累計營收等 | 「資料年月」欄（民國 yyyMM）；D-281 探測時是 11511 |
| mops_rev_tpex | mopsfin.twse.com.tw/opendata/t187ap05_O.csv | 同上 | 同上 | 同上 |

## 三、第一次手動驗證（2026-12-23 台北 11:54～11:57）

| 次序 | 端點 | 結果 | 說明 |
|---|---|---|---|
| 1 | tpex_daily_close | curl 逾時（90 秒，收到 3,841,641／5,354,211 位元組）→ 停 | 腳本原本逾時設 90 秒太短。改成 300 秒後重跑驗證一次 |
| 2 | tpex_daily_close | **200 ok**：資料日 1151222，13,771 列；原始 5,354,211 位元組 → gzip 後 449,736 | 含權證、ETF 等全部上櫃商品 |
| 3 | tpex_exright_daily | **HTTP 525** → 停 | 櫃買 OpenAPI 間歇性 TLS 錯誤，和 D-267 試窗 1 相同。照守則沒有重試 |
| 4 | twse_stock_day_all | **200 ok**：資料日 1151222，1,406 列（四碼 1,104、五碼 134、六碼 168）；324,093 位元組 | 用端點名只跑剩下三個，沒有重打櫃買 |
| 5 | mops_rev_twse | 200 但內容是 **WAF 頁**（947 位元組，「FOR SECURITY REASONS」）→ 停，檔案改名 .rejected | 同一網址 03:52 回過正常 CSV（D-281 ②），04 分鐘後被擋。mops_rev_tpex 沒有請求 |

- 註：第 5 列 MANIFEST 的 stored_file 寫的是改名前的 .csv。改名成 .rejected 的邏輯是驗證後才加進腳本的，這次是手動改名；之後腳本會自動改名。

結論：
- 腳本的停止與記錄邏輯照設計運作。
- 五個端點中兩個成功、兩個在驗證時失敗（櫃買 525、mopsfin WAF），一個沒有請求。**這兩站目前不穩**，排程後會常常停在中途。

## 四、每天增加多少位元組

依這次與 D-281 ② 的實測，一個交易日五發全部成功時：

| 端點 | 存檔大小 |
|---|---|
| tpex_daily_close | 約 450 KB（gzip 後） |
| twse_stock_day_all | 約 324 KB |
| tpex_exright_daily | 約 5 KB（有事件時） |
| mops_rev_twse | 約 209 KB |
| mops_rev_tpex | 約 200 KB（估計，沒有實測） |
| 合計 | **約 1.2 MB／交易日**；一年約 245 個交易日 → **約 290 MB** |

月營收一個月只換一次，但每天都會存一份相同內容（約 400 KB／日，佔一半以上）。建議 MON 審時一併決定：資料年月和前一份相同時，只記 MANIFEST、不存檔（sha256 相同即可判斷）。這版腳本**還沒做**這個去重。

## 五、要 MON 與總監決定的事

1. 執行時段。建議台北 21:00 後（櫃買、證交所當日收盤資料已換成當天）、23:30 C4-D 時段之前。還要先量一次「資料日何時換成當日」。
2. 一個站失敗要不要停整支腳本。目前照 snap.sh 的守則全部停，所以櫃買 525 會讓證交所與月營收也沒抓到。可以改成「該站停、其他站照跑」，但要改守則。
3. tpex_exright_daily 空陣列算不算正常。
4. 月營收同內容要不要去重。
5. 腳本雜湊在 MON 核可後鎖定。

## 六、v2（依總監裁決 ①～⑤）

### 6.1 改了什麼

| 裁決 | v2 做法 |
|---|---|
| ① 失敗只停該主機 | 某端點失敗時，只停該主機本次剩下的請求，其他主機照抓；同一主機不重試。<br>被跳過的端點也記一列 MANIFEST：valid＝skipped_host_stopped，http 與存檔欄空白（沒有發請求）。<br>主機是網址的第三段：www.tpex.org.tw、openapi.twse.com.tw、mopsfin.twse.com.tw。<br>結束碼：全部 ok 或 dup 是 0；只要有一個失敗或被跳過就是 3 |
| ② 櫃買除權息空陣列＝正常 | 只有 tpex_exright_daily 允許 []，記 valid＝ok、rows＝0。其他 JSON 端點回空陣列仍算 invalid |
| ③ 月營收去重 | mops_rev_twse、mops_rev_tpex 取得 200 且合法後，比對該端點「前一次 ok 紀錄」的 sha256_raw（跨所有日期目錄，取最新）。<br>相同 → 刪掉剛下載的檔，MANIFEST 記 valid＝dup，stored_file 寫「=<日期>/<前次存檔名>」，stored_bytes、stored_sha256 空白。<br>不同 → 正常存檔 |
| ④ 時段 | 腳本本身不排程。要先量三個交易日「資料日何時換成當天」（第五節第 1 點）再定案 |
| ⑤ 更正註記 | raw/official/openapi_daily/2026-12-23/CORRECTIONS.txt：<br>第 6 列 stored_file 應為 .csv.rejected；<br>第 2 列 curl 逾時的檔已刪。<br>MANIFEST 只追加、不改寫 |

另外修了三處（v1 的問題，離線測試時發現）：
- 時間戳加到毫秒（例如 20261223T035923653Z）。v1 只到秒，同一秒內跑兩次會撞檔名。測試中，第二次的失敗請求刪掉了第一次的成功檔。
- 下載前若同名檔已存在就拒跑（結束碼 2），絕不覆寫或刪除既有檔。
- 200 但不合法時，stored_file 寫改名後的 .rejected 檔名；非 200 時 stored_file 留空。v1 會寫一個不存在的檔名。

### 6.2 離線測試（不連網）

`bash agents/data_ops/test_openapi_daily_snap.sh <暫存目錄>`：用假 curl 回本機假資料，間隔改成 0 秒。2026-12-23 結果 **18 PASS、0 FAIL**：
- 第 1 次執行：上櫃營收回 WAF 頁 → 結束碼 3、該檔改名 .rejected；櫃買收盤 ok；櫃買除權息空陣列 ok、0 列；上市營收 ok。
- 第 2 次執行：櫃買收盤回 525 → invalid；同主機的櫃買除權息記 skipped_host_stopped；證交所照抓 ok；上市營收內容相同 → dup，沒有多存檔。
- 第 3 次：上市營收內容改變（資料年月 11512）→ ok 並存新檔。
- 約 6 MB 的 JSON → 自動 gzip，存檔小於 5 MB。
- 同名檔已存在 → 結束碼 2，既有檔沒有被刪。

### 6.3 沒有做的

- v2 **沒有連網實跑**。今天櫃買 OpenAPI 回過 525、mopsfin 回過 WAF，照「遇擋即停該站」，這兩站今天不再請求。下一次實跑等 MON 核可、總監排定時段。
- 第五節第 1 點的「資料日何時換成當天」還沒量（裁決 ④，要三個交易日）。

## 七、v3（D-287 ⑤：MON_OPENAPI_DAILY 的 W1、W2，加執行鎖）

第六節以前寫的「失敗檔刪除」「沒有日期也算 ok」「只停本次」，以本節為準。

| 項目 | v3 做法 |
|---|---|
| W1 WAF 頁留證 | 有 HTTP 狀態碼的失敗回應一律改名 .rejected 保留，含 307、403、429、525 等；只有 curl 錯誤（逾時、斷線，http 記 curl_<碼>）的殘檔才刪。<br>內容含 WAF 字樣，或狀態碼是 307、403、429 → valid＝waf；其他非 200 → invalid |
| W2 沒有資料日不得記 ok | 三個 JSON 端點：只要有資料列，每列 Date 都必須是 7 位數字（民國 yyyMMdd），否則 invalid。除權息空陣列照舊算正常。<br>月營收：每列「資料年月」都必須是 5 位數字（民國 yyyMM） |
| 執行鎖：同日已停的主機不再請求 | 主機一失敗，就寫一行到 <日期目錄>/STOPPED_HOSTS.txt（主機、時間、端點、原因）。同一台北日之後再跑（任何端點名組合），這些主機一律記 skipped_host_stopped，不發請求。<br>flock 防同時執行：鎖檔 /tmp/openapi_daily_snap.lock，在倉庫外，不會被 git add；拿不到鎖 → 結束碼 2、不發請求 |
| MON 建議 S2 | 端點名打錯 → 結束碼 2、不發請求 |
| MON 建議 S3 | curl -q，不讀使用者設定檔 |
| MON 建議 S4 | 判 dup 前先確認前次存檔還在；不在就照常存檔 |
| MON 建議 S1（排程說明） | 每個交易日排程一次；失敗當天不補跑，STOPPED_HOSTS 也會擋 |
| MON 建議 S5 | 21:30 的 C4-D 補充快照（agents/c4d/disp_openapi/snap.sh）若當次被某主機擋下，v3 **不會**自動知道，因為兩支腳本各記各的。排程說明要寫：21:30 有任何非 200，21:35 那次不跑或只跑另一台主機。要不要讓 v3 讀 C4-D 的 MANIFEST，請總監決定 |

離線測試 agents/data_ops/test_openapi_daily_snap.sh（v3）：**34 PASS、0 FAIL**（2026-12-23）。
- 第六節的項目都在：只停該主機、空陣列、去重、>5 MB 自動 gzip、同名檔拒跑。
- 新增的項目：
  - 307＋WAF 頁、403 都記 waf 並留 .rejected；525 記 invalid 並留證；curl 錯誤的殘檔刪除。
  - 沒有 Date 欄、Date 格式不對、資料年月空白，都記 invalid。
  - 同日再跑時，已停的主機記 skipped_host_stopped，假 curl 的呼叫紀錄確認沒有再發請求。
  - 鎖被占用、端點名打錯：都是結束碼 2、零請求。
  - 判 dup 前的前次存檔被移走 → 照常存新檔。
  - 用沒改過間隔的原腳本實跑三發，間隔都 ≥3.2 秒。

v3 沒有連網實跑，排程仍等 MON 核可。

- 2026-12-23（第 1 個交易日，21:35 排程）：twse_stock_day_all 200、資料日見檔內 Date 欄；tpex_daily_close 下載中斷（curl 92，約 88 萬位元組後中止），依規則停該主機、tpex_exright_daily 跳過；mopsfin 兩端點因當日中午已回 WAF 頁，照遇擋即停該站未請求。
- 2026-12-24（第 2 個交易日，台北 21:35 執行，結束碼 3）：twse_stock_day_all 200、資料日 1151223（＝12-23，仍是前一交易日，不等於當天）；mops_rev_twse 200、資料月 11511；tpex_daily_close 下載中斷（curl 92，1,375,849 位元組、無效），依規則當日停止 www.tpex.org.tw，tpex_exright_daily 未請求；mops_rev_tpex 回 947 位元組的阻擋頁（存為 .rejected），依規則當日停止 mopsfin.twse.com.tw。連兩個交易日 21:35 取得的證交所資料日都是前一交易日、櫃買日收盤檔都下載中斷。
- 2026-12-28（第 3 個交易日，台北 21:35 執行，結束碼 3）：twse_stock_day_all 200、資料日 1151224（＝12-24，仍是前一交易日，不等於當天）；tpex_daily_close 下載中斷（curl 92，約 273 萬位元組後中止），依規則停該主機、tpex_exright_daily 跳過；mops_rev_twse 回 200 但內容是擋頁（947 位元組，存成 .rejected），依規則停 mopsfin、mops_rev_tpex 跳過。頭三個交易日小結：證交所收盤檔三天都是前一交易日的資料（21:35 抓不到當天）；櫃買收盤檔三天都在下載中途斷線（curl 92），沒有一次成功；mopsfin 三天中只有 12-24 取得一次。時段定案與櫃買斷線原因由資料組提、稽核部核，本列只記事實。
