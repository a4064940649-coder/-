# 整理過程發現的不一致（DATA_INCONSISTENCIES，資料組，2026-12-24 台北晚上）

- 本檔只列出問題，沒有改任何資料檔、README、已入帳的說明檔或其他組的文件。
- 「建議」欄交總監決定。標「已處理」的是先前已用勘誤檔處理過、這次再確認一次的。

| # | 類型 | 在哪裡 | 不一致 | 建議處理 |
|---|---|---|---|---|
| 1 | README 與實檔不符 | raw/twse_reduce/README.md | README 寫到 2026-11-16、320 列、退還股款 178；實檔到 11-23、321 列、179 | 已處理：README_ERRATA.md（序 411 註記） |
| 2 | README 與實檔不符 | raw/e50_tr_official/README.md | README 寫「～2026-11-20，2,890 個交易日」；實檔 etf_0050_tr.csv 到 2026-12-11，2,905 日（SHA256SUMS 是新的） | 比照 #1 另立 README_ERRATA.md；或下次重產時由產生程式改寫 README |
| 3 | 雜湊／版本記錄過期 | DATA_CATALOG.md、DELISTED_REVENUE_OPTIONS.md、tsd_extra_new／inc 等多處 | 都寫上游 commit 7e6e6ed4；scratchpad 上游 clone 現在 HEAD 是 1da47b5（2026-12-23 21:21 UTC），而且是淺複製，只有 1 個 commit，本機已讀不到 7e6e6ed4 的樹 | 本機副本（raw/tsd_extra*）以 7e6e6ed4 為準，照舊。之後的文件寫明「讀的是哪個 HEAD」 |
| 4 | 來源 HEAD 記錄不一 | raw/e50_tr_official/README.md 寫封存 clone HEAD 107f90739a3d；raw/twse_reduce/README.md 寫 tsd df9a1360a2f8；build_info.json 寫 tsd a88e4b529b6a、raw 3223a615bf58 | 封存 clone 現在 HEAD 是 3223a61 | README 記的是首次產生時的 HEAD，build_info 是最後重產時的 HEAD。建議 README_ERRATA 一併註明以 build_info 為準 |
| 5 | 雲端保全缺口 | raw/jb7k6295r7-bot_tw-stock-data | EXT_PATHS 第四節寫「blob 已在本機，但沒有遠端備份」。上游已改寫成淺複製，3223a61 可能取不回；整個 clone 被 .gitignore 排除 | 見 CLOUD_PRESERVATION 批次 3 |
| 6 | 說法過期 | EXT_PATHS_20261223.md 第一節 | 寫 stock_list.csv 被 s4lib「創新板判定」讀、網站正式管線讀 etf_0050.csv 與 stock_list.csv。實際上創新板由日 K 名稱導出（序 413）；正式管線 2026-11-21 起用 etf_0050_tr.csv（E50_SOURCE）；SURGE 引擎不讀 stock_list.csv | 以 IND-E50-RATE-OTH-N0（序 406～409）與 DATA_MASTER_INDEX 為準；EXT_PATHS 原文保留 |
| 7 | 重複存放 | 現用營收檔 tw_revenue.csv | 三處：/home/user/niklavsd/…（原檔）、raw/ext_vendor/niklavsd/（split 4 份）、raw/revenue_strategy/tw_revenue_ae3126d.csv.gz（gzip）。內容雜湊都是 02657e7c4157；暫存區還有 W*、mon_*、rebuild_ext* 等十多份 | 倉庫內兩份都保留（一份給 RESTORE，一份是策略封存）；暫存區的複本屬第 1 類，不保全 |
| 8 | 同內容不同位置 | S2/s75/cache_is 與 S1/eng/cache | dir_digest 都是 b91d3e6a3c14 | 正常（s75 build_panel 會複製）。文件提到「scratchpad/s75」時要寫清楚是 S2（-home-user）；eng 在 S1（-home-user--） |
| 9 | 兩個暫存根目錄 | 程式寫死的路徑 | stlib／eng／offfix 用 /tmp/claude-0/-home-user--/…；s75／s154／r2008 用 /tmp/claude-0/-home-user/…。PX-N0 等說明檔只寫「scratchpad/…」 | 之後的說明檔一律寫完整根目錄（DATA_MASTER_INDEX 用 S1／S2 標示） |
| 10 | npz 雜湊不同、內容相同 | eng/cache 的 panel_cs.npz | 備份 e88c2642758d、重建 44564a0681ce，10 個陣列相同 | 已處理（EXT_PATHS 第六節更正）：重建後的新雜湊當核對值 |
| 11 | 資料內部不一致 | A13Rate.csv.gz | 土地銀行有 115 年 11 月的列；臺灣銀行等 4 家只到 114 年 11 月；彰化銀行到 97 年 11 月 | 已揭露（序 408）。下次重抓官方檔時再比 |
| 12 | 名單未更新 | raw/rev_deadline_exceptions/ins15_list.csv | 2867 已在 2026-09-01 終止上市，end_month 仍空白 | 已揭露（REV-N0 ERRATA）。下次改名單時補 |
| 13 | 被 gitignore 的官方檔 | raw/official_snapshots/derived/（twt49u 7 檔、revenue_hist 1 檔、twtauu） | 同資料夾的原檔在 git 裡，導出檔不在 | 可由原檔重導出，屬第 1 類。若換股例行要用導出檔留底，另議 |
| 14 | 授權限制 | raw/ext_taifex、raw/ext_daily_snapshot/taifex_DailyOptionsDelta | 期交所條款不得重製散布，資料不進 git；雲端沒有任何備份 | 見 CLOUD_PRESERVATION 第四節 2 |
| 15 | 涵蓋起訖說法不一 | DATA_CATALOG ① 寫 raw/tsd_extra 的 margin、sbl 停在 12-10、daily 停在 12-11；manifest 相同；增量夾補到 12-22 | 不是錯，但讀 12-11 以後要併讀 inc 夾 | DATA_MASTER_INDEX 已註明 |
| 16 | 工作複本可能過期 | S2/tsd_extra_work、tsd_extra_new_work、rev_union_out（第一版）、rev_union_out2 | 與倉庫定版不一定相同；例如 rev_union_out 的 U1 gz 大小 4,942,204，定版是 4,941,900 | 不要從暫存區取用；以倉庫 dataver/ 與 raw/ 為準 |
| 17 | 樣本內面板位置 | S1/panel（short_term/stlib 讀）與 data_panel/panel 同名檔 | 是否逐位元相同未核 | 12-25 核 |
