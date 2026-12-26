# 機器更換後的資料盤點（CONTAINER_RESET_20261225，資料組，2026-12-25 台北 07:00）

> **2026-12-26 補（D-430），換機器時先做這一步**：帳戶檔已移出版控（倉庫是公開的），換機器後一定不見。跑完 restore_env.sh 之後，先請總監從網站私人備份 private_backup/owner_state 還原 xq_scripts/site/state/owner/ 全部與 data/guide.json、data/guide_orders.json，並逐檔核 sha256。**還原前不得跑 owner_orders.py、owner_fills.py、make_guide.py、make_monthly.py**（會用空帳戶算出錯的表）。還原後也不得提交。

> **2026-12-26 補（D-436），換機器後還要做**：主倉庫會是淺層歷史，MIX-05 前推工具找不到定版提交 b3f82215 就拒跑。要指定分支補抓歷史、把 remote.origin.fetch 設成只抓本分支（D-438 ③），並確認本機只有本分支的遠端參照。
> 1/6 名單完成前，不得跑不指定分支的 git fetch 或 git pull。指令與檢查見 agents/data_ops/READY_MIX05_1231_0106.md。/home/user/mix05_ext/ 的延伸檔也會不見，照 agents/data_ops/mix05_rev/README.md 重做並核雜湊。

- 背景：中斷期間工作機器換新。已推送的都在（倉庫 HEAD b8be1600）；未推送的修改、兩個工作階段暫存區、被 .gitignore 排除的檔，以及研究倉庫外的本機 clone 都不在了。
- 以下是實際檢查新機器的結果（ls／du，沒有連網）。

## 一、最急：每日例行與所有引擎會直接讀、現在不在的檔

| 缺的 | 誰讀 | 怎麼補 | 狀態 |
|---|---|---|---|
| **研究倉庫外的 5 個必要檔**（/home/user/ 底下已經只剩 - 與 trend-radar）：niklavsd 的 tw_revenue.csv、jonatw 的 etf_0050.csv 與 taiex_twii.csv、tw-stock-screener 的 stock_list.csv、chijiun 的 t21sc03_107_10_0.html | stlib.REV_CSV（SURGE 所有引擎、正式管線、名單程式 make_list.py）、cslib.E50_CSV、TWII_CSV（cslib.Panel 一律讀）、s4lib.STOCK_LIST、s16lib | 照 raw/ext_vendor/RESTORE.md 與 MANIFEST.csv 放回原路徑（tw_revenue.csv 由 part00～03 串回）。sha256 依序是 02657e7c4157、771fabfbe0a3、648adb5c8c60、6edf1116538e、1fb55c7bf25c | **已還原**：台北 12-25 約 07:00，總監照 RESTORE.md 執行，不覆蓋既有檔，5 檔 sha256sum -c 全 OK。資料組 07:15 再核一次，5 檔都相符。建議把這一步加進 restore_env.sh（修改稿：agents/data_ops/restore_env_proposal/） |
| **封存 clone raw/jb7k6295r7-bot_tw-stock-data**（HEAD 3223a61） | cslib.RAW：引擎建面板快取時用 cslib._git_blobs 讀 data/universe/daily，包括正式管線的 offfix 快取、eng 快取、創新板標記；make_list.py 預設也讀它 | 重新 clone 上游 https://github.com/jb7k6295r7-bot/tw-stock-data（blob:none）放回同一路徑。新的 HEAD 會比 3223a61 新，因為上游是淺複製，3223a61 很可能取不回 | 值班人員正在跑 restore_env.sh 重新 clone 這個路徑，並取回 data/universe/daily。上游是淺複製，取到的是最新 HEAD，不是 3223a61。資料組不另外 clone，等通知後跑 rebuild_offfix_panel.py 核雜湊 |
| 正式管線面板快取 S1/offfix/cache（序 410 PX-OFF-N0） | 網站正式管線 run_official.py；快取不存在時會自動重建 | 自動重建時讀上一列的封存 clone。若上游 2015-01-05～2026-11-24 的日檔內容沒改，重建後 panel 雜湊應等於 650079605913…；要用 rebuild_offfix_panel.py 實測 | 等上一列還原後實測 |

## 二、只存在暫存區的檔：救回或消失

| 項目 | 原位置 | 大小 | 現況 | 能否重建、怎麼重建 | 對已入帳研究的影響 |
|---|---|---|---|---|---|
| 第一批（R2008 獨立複核輸出、R2008 演練結果與名單、S158 試跑、GOV07c 重播包與 7 組重播輸出、n04 紀錄） | S2 | 125 檔 86.6 MB | **救回**：raw/ext_vendor/scratchpad_preserve_20261225/batch1（commit 583649eb） | 照 RESTORE.md 還原 | 無 |
| 第二批（暫存區小檔、gitignore 結果序列） | S2、倉庫 | 253 檔 | **救回**：batch2（commit 1fa0f6da） | 同上 | 無 |
| 第二批 2b（N07b dry 檢查與訓練結果） | S2/n07b | 7 檔 | **救回**：batch2b_n07b（commit 9d709fed） | 同上 | 無 |
| 第二批掃描移出的 177 檔 | S2 小檔 | 約 9 MB | **消失** | 不能重建。內容多為倉庫程式的複本、MON 暫存腳本與紀錄、草稿備份（命中字樣多半是程式裡的欄位名稱） | 不是任何入帳題目的輸入；MON 的結論都在倉庫報告 |
| 第一、二批排除的第三方與官方副本（重播包裡的營收、指數、除權息合併檔；S158 的 rev_B_10hist.csv 等） | S2 | 約 32 MB | 消失 | 可重建：都和倉庫內檔同雜湊，或由倉庫內程式重建（PRESERVE_BATCH1_MANIFEST_DRAFT.tsv 有逐檔說明） | 無 |
| s75／s154 連續面板（序 399 PX-N0 的兩份面板） | S2 | 約 204 MB | 消失 | **可重建**：rebuild_s75_s154.py（約 1 分鐘），輸入是 raw/ext_vendor/scratchpad_eng_cache 加倉庫內檔。預期雜湊 77a6aeee7c54、e631a6710c2b、7f6df7de1034 | R2008、S-SURV、S154 重跑前要先重建並核雜湊；**要先還原第一節的 tw_revenue.csv** |
| eng 樣本內快取 S1/eng/cache | S1 | 78 MB | 消失 | 可還原：raw/ext_vendor/scratchpad_eng_cache（RESTORE.md），雜湊 e88c2642758d | 同上 |
| 各題引擎快取（*_cache、s37、s140、s147、n04/cache 等） | S1、S2 | 約 1 GB | 消失 | 快取不存在時自動重建（需第一節的封存 clone） | 無（重建後雜湊要核） |
| GOV07c 組裝輸入（W1、W1m、W5_*、W8249）與 MON 的 GOV07c 稽核暫存（約 3.4 GB） | S2 | — | 消失 | fwd_inputs.py 可由上游 clone 與倉庫檔重組；MON 的暫存屬第 4 類，結論在 agents/mon_gov07c 報告 | 確認題重播的輸出已在第一批 |
| rep156 dump.npz | S2 | 524 MB | 消失 | 產生程式未確認（疑似 S154 延伸面板傾印） | 未知；請 rep_s156 負責人確認 |
| 官方資料抓取的原始回應（C4-D 等） | 倉庫 | — | **在**：C4-D 的 snapshots 與 disp_openapi/raw 都在 git | — | 無 |
| H1 探測的原始回應 | S2/probe_h1 | — | 消失（原本就預定刪除） | 不需要；請求紀錄、雜湊與判定都在倉庫 | 無 |
| 夜間雜湊核對的輸出 json | S2/night_verify | — | 消失 | 可重跑 night_verify_20261225.sh；結果已寫在 NIGHT_VERIFY_20261225.md | 無 |
| 上游倉庫暫存 clone S1/tsd | S1 | 1.8 GB | 消失 | 重新 clone；總監正在處理 | 無 |

## 三、倉庫內被 .gitignore 排除、這次消失的

| 項目 | 大小 | 能否重建 | 影響 |
|---|---|---|---|
| raw/ext_taifex/raw、tables、github_secondary、fetch_log.jsonl | 約 356 MB | 要連網重抓（fetch_taifex.py，再跑 build_tables.py）。期交所條款不得重製散布，本來就不放進公開倉庫 | 讀它的研究（例：swing01、new03、new04、new07、s139、s138 等）重跑前要先重抓 |
| raw/ext_ownership/upstream_tsd | 186 MB | 要連網：fetch_upstream.sh，從上游 HEAD 2ac1c432 取。上游已改寫成淺複製，舊 HEAD 可能取不回 | **S144（帳本序 351）**讀它的 foreign_holding（PREREG 第 38～39 行），目前無法逐位重現；結果與判定已入帳，不受影響 |
| raw/jb7k6295r7-bot_tw-stock-data | 229 MB | 見第一節 | 見第一節 |
| agents/c4e/fix_pool/data 的 event_paths.npz、events*.parquet、fin_long.parquet、repro_old/ | 約 71 MB | 疑似由 c4e 程式重建，未確認 | C4E 重跑前要確認 |
| raw/ext_usmkt/raw_dl 的大部分 | 約 15 MB | **可還原**：倉庫內 raw_dl.tar.gz | 無 |
| agents/mon_c4d_openapi/live_trial_*、agents/data01_source_map/samples | 約 0.8 MB | 屬官方或第三方原始回應，要連網重抓 | MON 試窗紀錄的結論在 MON 報告 |
| agents/o_forward_infra_live 的未追蹤檔 | 原約 113 MB，現在只剩 2.2 MB（目前 git 追蹤的部分） | 禁讀目錄，沒有打開 | 由該線與總監判斷 |

## 四、建議順序（等總監核准；資料組目前只做盤點與程式測試）

1. 〔已完成：12-25 約 07:00 總監執行〕照 raw/ext_vendor/RESTORE.md 把 5 個研究倉庫外的必要檔放回原路徑，核雜湊。
2. 重新 clone 封存 clone 的路徑，或改指到總監正在重建的上游 clone。
3. 照 scratchpad_eng_cache/RESTORE.md 還原 eng 快取；跑 rebuild_s75_s154.py；跑 rebuild_offfix_panel.py 核 650079605913。
4. 需要時連網重抓期交所資料與 upstream_tsd，並重新登記取得的版本。

## 五、還原後的核對（待做；等總監通知環境重建與每日例行完成，08:00～08:50 不跑）

1. 跑 rebuild_offfix_panel.py，截止日 2026-11-24，比對面板雜湊是否仍是 650079605913…。
2. 若雜湊改變，逐欄比對到 2026-10-22 為止的部分，分清楚是「只多了新日期的列」還是「歷史資料有變」。
   - 歷史資料有任何不同，立刻停下回報，不重建、不覆蓋任何快取。
3. 寫明對 R2008、S-SURV、S154、每日回測檢查的重現有沒有影響。

## 六、要連網重抓的清單與請求數估計（只列清單，沒有抓）

| 項目 | 怎麼抓 | 請求數估計 | 時間 | 核對依據 | 備註 |
|---|---|---|---|---|---|
| raw/ext_taifex（期交所，raw 218 MB、tables 129 MB） | `python3 -I -B fetch_taifex.py all`，再 `bash fetch_github_secondary.sh <暫存目錄>`、`build_tables.py`、`check_coverage.py`（SOURCE.txt 第四節） | 約 1,000～1,227 次（原紀錄 1,227 次，含逐月與年度檔）；外加 GitHub 第二來源 2 個公開倉庫各 1 次 clone | 約 1.5 小時（同站間隔 ≥ 3.2 秒） | 倉庫內 raw/ext_taifex/SHA256SUMS.txt（1,270 個檔）與 tables/manifest.json 已記雜湊：舊年度檔內容應相同，最近一段可能多出新日期 | 期交所條款不得重製散布：抓回後仍不進公開倉庫。當月與三大法人近三年會重抓，內容可能和 12-05 不同，要另記版本 |
| raw/ext_ownership/upstream_tsd（186 MB，255 檔） | `bash fetch_upstream.sh <上游 clone>`：用 git show 從上游 clone 讀出 | 上游 blob:none clone 1 次，加上 255 個 blob 的取回（git 會分批，估計 1～10 次 fetch） | 數分鐘 | 倉庫內 raw/ext_ownership/SHA256SUMS_20261225.txt 有這 255 檔當時的雜湊 | 當時上游 HEAD 是 2ac1c432。上游已改成淺複製，舊版可能取不回；取到新版時，有變動的檔要逐檔列出。S144（序 351）讀過其中的 foreign_holding |
| 封存 clone、上游暫存 clone | 由值班人員跑 restore_env.sh | — | — | — | 進行中 |

## 七、面板雜湊核對結果（2026-12-25 台北 07:09～07:10；判準 agents/mon_gov07c/MON_PANEL_RESET_PLAN.txt）

**結論：相同（MON 情形甲：只多了新日期，歷史不變）。**

- 封存 clone 重建後的 HEAD：7c1ae6d571cbf7b4d588ad1b0ac54fd2f15b8617（2026-12-24 21:17:48 UTC），和官方日 K 暫存 clone 相同。舊 HEAD 3223a61 已取不回。
- 程式：agents/data_ops/verify_offfix_panel_hash.py（commit 455c00f4，先提交後執行）。截止日 2026-11-24，原樣呼叫 stlib.build_panel()，只比登記雜湊；不改 rebuild_offfix_panel.py，不寫正式快取，不覆蓋任何檔。
- 結果：放行 2,897 個日檔，略過 22 個（2026-11-25 以後）；IDX 2015-01-05～2026-11-24，2,897 個交易日 × 2,143 個代號。

  | 檔 | 重建後 sha256 | 登記值（序 410 PX-OFF-N0） | 相同 |
  |---|---|---|---|
  | panel_cs.npz | 650079605913721901365396a1f1f33e51e55fdfb17d1e64adab72810bc97d57 | 650079605913… | 是 |
  | e50_ohlc.csv | 2947eaebd94b458d15b571ac82554aec3086c749c6e39a4140ae36edd41bbe0d | 2947eaebd94b… | 是 |

- 合起來看：截止版雜湊與登記值逐位元相同；值班人員的每日回測檢查 PASS，四項數字相符、逐日淨值差 0（commit fab9d8e5）。MON 情形甲的三個條件全部成立。
- PX-OFF-N0 不必改版。上游雖換了 HEAD，2015-01-05～2026-11-24 的日檔內容沒有變。
- 重建出的截止版面板只是核對用，已從工作暫存區刪除，沒有進倉庫：它衍生自上游資料，倉庫公開期間不放（D-353、D-359）。
  - 改把重建所用的 2,897 個上游日檔 blob 清單存進倉庫：agents/data_ops/offfix_daily_blobs_upto_20261124.tsv（sha256 46954516f1f1…）。這只是檔名與 git blob 雜湊，下次可以直接比對上游有沒有改舊檔。
- 對重現的影響：
  - 每日回測檢查：沒有影響，已 PASS。
  - R2008、S-SURV、S154：用另一份連續面板（eng 快取加倉庫內檔），與本項無關；重跑前照 rebuild_s75_s154.py 重建並核雜湊即可。

## 八、值班人員回報的兩項例行警告（只讀倉庫內檔，沒有連網）

**① 上市除權息事件檔只到 12-23、12-24 沒有檔**
- 倉庫內的 TWT49U 封存（raw/twt49u/twse-exright/2026/2026-12.csv.gz）只到 12-11，是 12-11 訊號日那次抓的。訊號日快照（raw/official_snapshots）最後一次是 12-11，都涵蓋不到 12-24。
- 倉庫內有一份 12-21 抓的證交所除權除息預告表：raw/official/twse_openapi/20261221/TWT48U_ALL.json，抓取時間 2026-12-21 07:51 UTC，59 筆。
  - 各日期筆數：12-16 28、12-17 7、12-18 2、12-21 3、12-22 3、12-23 4、12-30 4、12-31 1、1-04 3、1-05 3、1-06 1。
  - **12-24 一筆都沒有。**
- 判定：依 12-21 的預告表，12-24 上市沒有排定的除權息事件，所以 12-24 沒有事件檔是預期中的，不是漏抓。
  - 但 12-21 以後才公告、排在 12-24 的事件，這份預告表看不到。12-24 本身的官方除權息結果檔，倉庫內沒有。
  - 結論是「**大概率無事件；確定與否資料不足**」。要確定，需要下次訊號日（1 月）抓 TWT49U 時涵蓋 12-24。

**② 沒跑的兩項例行**

| 程式 | 用途 | 最後一次 | 是否每日必做 | 現況與建議 |
|---|---|---|---|---|
| agents/eng_official_second_source/daily_source_check.py | 官方第二來源快照，與 GitHub 倉庫比對月營收、除權息；結果寫 agents/audit_daily/source_check_log.csv | 紀錄最後一列 2026-12-11 | 檔頭寫「每日例行多加的一步」，每次 3 個官方請求。程式永遠回 0、不影響其他例行，屬核對用，不是網站必要步驟 | 12-11 之後沒有紀錄。停的原因在可讀的檔裡查不到，排程與 daily_step0 屬禁讀路徑。12-11 那列三個來源都是 200；之前 12-08 那列 TWT49U 是 307。建議由總監確認排程裡還有沒有這一步。要恢復的話，照 D-278 的請求規則，被擋就停、不重試 |
| xq_scripts/site/make_screener.py | 網站盤後選股表（screener 資料集） | 網站 screener.json 的基準日 2026-12-10（1,161 檔：上市 742、上櫃 419；營收月 2026-10；外資持股資料日 2026-11-30） | 檔頭寫「每天收盤後跑一次」。但 OPS_INVENTORY 第 4 項列的每日網站更新步驟只有 build_site_data、make_thermo --check、make_guide，沒有它 | 這次新機器的 clone 是淺複製，git 歷史裡看不到它停的時點與原因。它用的 --extra（raw/tsd_extra）停在 12-10、12-11；這些資料集的最後一天不是基準日時，該組欄位會整組給 null。建議總監確認它是否在每日排程；要恢復，先決定 raw/tsd_extra 要不要恢復每日更新（OPS_INVENTORY 建議 4）。網站沒有上傳 |
