# 每日 OpenAPI 快照：說明與第一次手動驗證（D-283 ②，資料組，2026-12-23）

> 腳本：agents/data_ops/openapi_daily_snap.sh。**還沒排程**，要等 MON 看過、總監決定時段後才併入每日程序。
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
