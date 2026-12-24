# 機器更換後的資料盤點（CONTAINER_RESET_20261225，資料組，2026-12-25 台北 07:00）

- 背景：中斷期間工作機器換新。已推送的都在（倉庫 HEAD b8be1600）；未推送的修改、兩個工作階段暫存區、被 .gitignore 排除的檔，以及研究倉庫外的本機 clone 都不在了。
- 以下是實際檢查新機器的結果（ls／du，沒有連網）。

## 一、最急：每日例行與所有引擎會直接讀、現在不在的檔

| 缺的 | 誰讀 | 怎麼補 | 狀態 |
|---|---|---|---|
| **研究倉庫外的 5 個必要檔**（/home/user/ 底下已經只剩 - 與 trend-radar）：niklavsd 的 tw_revenue.csv、jonatw 的 etf_0050.csv 與 taiex_twii.csv、tw-stock-screener 的 stock_list.csv、chijiun 的 t21sc03_107_10_0.html | stlib.REV_CSV（SURGE 所有引擎、正式管線、名單程式 make_list.py）、cslib.E50_CSV、TWII_CSV（cslib.Panel 一律讀）、s4lib.STOCK_LIST、s16lib | 照 raw/ext_vendor/RESTORE.md 與 MANIFEST.csv 放回原路徑（tw_revenue.csv 由 part00～03 串回）。sha256 依序是 02657e7c4157、771fabfbe0a3、648adb5c8c60、6edf1116538e、1fb55c7bf25c | **未還原**。放回原路徑是在研究倉庫外寫檔，等總監核准；核准後 1 分鐘內可做完並核雜湊 |
| **封存 clone raw/jb7k6295r7-bot_tw-stock-data**（HEAD 3223a61） | cslib.RAW：引擎建面板快取時用 cslib._git_blobs 讀 data/universe/daily，包括正式管線的 offfix 快取、eng 快取、創新板標記；make_list.py 預設也讀它 | 重新 clone 上游 https://github.com/jb7k6295r7-bot/tw-stock-data（blob:none）放回同一路徑。新的 HEAD 會比 3223a61 新，因為上游是淺複製，3223a61 很可能取不回 | **未還原**。總監正在重建的是「上游日 K 暫存 clone」；cslib 寫死讀的是這個路徑，兩者可指向同一份，但路徑要對 |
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

1. 照 raw/ext_vendor/RESTORE.md 把 5 個研究倉庫外的必要檔放回原路徑，核雜湊。這是每日例行、名單程式與所有引擎的前提。
2. 重新 clone 封存 clone 的路徑，或改指到總監正在重建的上游 clone。
3. 照 scratchpad_eng_cache/RESTORE.md 還原 eng 快取；跑 rebuild_s75_s154.py；跑 rebuild_offfix_panel.py 核 650079605913。
4. 需要時連網重抓期交所資料與 upstream_tsd，並重新登記取得的版本。
