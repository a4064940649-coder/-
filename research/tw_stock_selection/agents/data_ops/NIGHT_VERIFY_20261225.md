# 夜間 SHA256SUMS 逐檔核對結果（NIGHT_VERIFY_20261225，資料組，2026-12-25 台北 01:10）

- 執行：總監在台北 01:02 觸發 night_verify_20261225.sh，17 個資料夾、約 5 秒跑完。
- 原始輸出在工作暫存區 scratchpad/night_verify/（每個資料夾一份 json 與 night_verify.log）。
- 用的核對程式是 verify_sha256sums.py（666545a4d182…）；raw/official 另用修正版 verify_sha256sums_v2.py 重跑（見第二節）。
- 只讀；沒有改任何資料檔或清單。不連網。

## 一、逐資料夾結果

| # | 資料夾 | 清單數 | 相符 | 不符 | 找不到 | 結論 |
|---|---|---|---|---|---|---|
| 1 | raw/twse_reduce | 1 | 1 | 0 | 0 | 通過 |
| 2 | raw/twt49u | 1 | 156 | 0 | 0 | 通過 |
| 3 | raw/e50_tr_official | 1 | 2 | 0 | 0 | 通過 |
| 4 | raw/revenue_strategy | 1 | 1 | 0 | 0 | 通過 |
| 5 | raw/oddlot_intraday_twse | 1 | 2 | 0 | 0 | 通過 |
| 6 | raw/tsd_extra_rev | 5 | 5 | 0 | 0 | 通過 |
| 7 | raw/tsd_extra_inc | 20 | 20 | 0 | 0 | 通過 |
| 8 | agents/data_ops/dataver | 20 | 300 | 0 | 0 | 通過 |
| 9 | agents/industry/delist_reason | 1 | 5 | 0 | 0 | 通過 |
| 10 | agents/c4d/disp_pipeline | 14 | 26 | 0 | 0 | 通過（runs.jsonl 依規定跳過） |
| 11 | **raw/official** | 20 | 第一次 0；**v2 重跑 410** | 0 | 第一次 410；**v2 重跑 0** | **通過**。第一次失敗是核對程式讀法的問題，不是檔案不在（見第二節）。410 個檔的位元組數也全部相符 |
| 12 | raw/ext_tpex_hist | 10 | 2,231 | 0 | 0 | 通過 |
| 13 | raw/tsd_extra_new | 53 | 614 | 0 | 0 | 通過 |
| 14 | raw/ext_macro_vintage | 557 | 557 | 0 | 0 | 通過 |
| 15 | raw/tsd_extra | 347 | 1,734 | 0 | 0 | 通過 |
| 16 | **raw/ext_ownership** | 1 | 1,085 | **5** | 0 | **部分核對**。5 個不符是清單過期，不是損壞（見第三節）；另有 2,709 個檔不在清單內，沒有核到 |
| 17 | raw/ext_taifex | 1 | 1,270 | 0 | 0 | 通過（資料不在 git，只在本機） |

## 二、raw/official：核對程式讀法的問題（已修）

- raw/official 各日期資料夾的 SHA256SUMS 每列是三欄：`<sha256>  <路徑>  <位元組數>`，例如 `183e1130…  FB100.cshtml.js  10392`。
- 第一版程式只認兩欄，把「路徑＋兩個空白＋位元組數」整段當成檔名，所以 410 列全部找不到。
- 修正版 agents/data_ops/verify_sha256sums_v2.py（另存新版，原程式保留）：
  - 只有在「整段當路徑找不到檔、而且最後一段是純數字、去掉後檔案存在」時，才把最後一段當位元組數，並另外核檔案大小。
  - 檔名本身含空白加數字的情形照舊當路徑。
- 測試 test_verify_sha256sums_v2.py：5 項全過，涵蓋兩欄格式、三欄格式、大小不符、雜湊不符、真的不存在。
- 只對 raw/official 重跑：20 份清單 410 列，**相符 410、大小相符 410、不符 0、找不到 0**。
- 注意：raw/official 共 473 個檔、31 個子資料夾，有 SHA256SUMS 的是其中 20 份清單、410 個檔。其他子資料夾用 MANIFEST 或 _fetch_log 記雜湊，這次沒有核。

## 三、raw/ext_ownership：5 個不符的原因

**結論：清單過期，不是資料損壞。** 5 個檔的現值都等於 git HEAD 的版本（工作區與 HEAD 無差異）；清單記的都是舊版雜湊，而且都能在 git 歷史找到相同雜湊的舊版本。

| 檔 | 清單記的（前 12 碼） | 現在（＝git HEAD） | 清單那一版出現在 | 現在這一版來自 |
|---|---|---|---|---|
| .gitignore | 6f44c6f41ecd | 677660f37b1b | commit 3fe695bc（2026-12-05 台北 17:26） | commit c3192040（12-05 台北 18:40）：忽略範圍縮成只剩 upstream_tsd/，檔案 mtime 18:40:20，比清單（18:39:37）晚 43 秒 |
| derived/news_buyback.csv.gz | da1a65cf9851 | 0eb288d44a85 | c3192040 | commit 3fff61d1（12-06 台北 05:32，「上櫃外資持股逐日補到 2017-12-26」）；大小同為 454,720 |
| derived/news_seo.csv.gz | 22f39b47b3b1 | f58a99962169 | c3192040 | 3fff61d1；大小同為 920,070 |
| derived/tpex_qfii_daily.parquet | 7762c54f6dc2 | d9f2d48d90d2 | c3192040（10,923,139 位元組） | 3fff61d1（25,885,213 位元組，補了 2017-12-26 起的逐日資料） |
| COVERAGE.txt | 6d09e996b1ac | 8532bd0cf236 | c3192040 | 3fff61d1 |

- 清單 SHA256SUMS.txt 最後一次提交是 c3192040（12-05 台北 18:40），之後 3fff61d1 改了上面 4 個檔、新增了 tpex_qfii_daily/ 逐日原檔，但沒有重算清單。
- 所以清單內 1,090 列之外，還有 **2,709 個 tpex_qfii_daily/ 原檔不在清單內**。
- 資料組 12-23 的基準雜湊（BASELINE_HASHES_20261223.txt 第 6815～6827 行）記的就是現值（677660f37b1b、8532bd0cf236、0eb288d44a85、f58a99962169、d9f2d48d90d2）。從 12-23 到現在沒有變動。
- SOURCE.txt 第 3 行還寫舊的忽略清單（upstream_tsd/、tpex_qfii_daily/、finmind_shareholding/、derived/），和現行 .gitignore 不符，同樣是說明過期。

**有沒有已入帳的研究讀過、讀的是哪一版**
- **S144（帳本序 351，2026-12-17 入帳，不通過、結案）** 讀 derived/tpex_qfii_daily.parquet。PREREG 第 38 行寫明路徑。
  - 它 12-17 執行，晚於 3fff61d1（12-06），而這個檔在 3fff61d1 之後沒有再改，所以讀的是現在這一版（d9f2d48d90d2）。
  - data_check.json 記「rows_loaded：tpex_qfii_daily.parquet 1,728,314」，和補到 2017-12-26 之後的版本相符。
  - S144 沒有在 data_check.json 記這個檔的雜湊。
- **S127（序 204）** 讀的是自己資料夾的 agents/s127_buyback/mops_news_buyback.csv.gz（雜湊 6d0f82f04b90…），不是 raw/ext_ownership 的 derived/news_buyback.csv.gz，所以不受影響。
- 帳本 trial_registry.csv 沒有任何一列記這 5 個檔的雜湊。

**清單要不要更新（方案，等總監決定；資料組沒有改任何檔）**
1. 建議**不覆蓋** SHA256SUMS.txt，因為它本身的雜湊（c5315b822de0…）已記在 BASELINE_HASHES_20261223.txt。
2. 改在同資料夾新增 SHA256SUMS_20261225.txt：用現值重算全部 3,799 個檔（含 tpex_qfii_daily/ 2,709 檔），檔頭註明「取代 SHA256SUMS.txt；舊清單 5 列過期（列出），原因見 agents/data_ops/NIGHT_VERIFY_20261225.md」。
3. 另立 SOURCE_ERRATA.txt，註記 SOURCE.txt 第 3 行的忽略清單已過期。
4. 在 S144 的資料夾補一行備註：它讀的 tpex_qfii_daily.parquet 是 d9f2d48d90d2（以執行日推定，不是當時記錄的）。這要不要做、由誰做，請總監決定。
- 以上都是新增檔，不改資料檔。2,709 檔重算雜湊約 300 MB 讀取，屬輕量，可排在白天空檔。

## 四、資料總表的「最近一次核對」

已在 DATA_MASTER_INDEX.md 末尾加一節，列出 17 個資料夾的最近一次核對結果。raw/ext_ownership 標「部分核對（清單過期）」，其餘標「通過」。
