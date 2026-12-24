# 只存在暫存目錄或不在雲端的檔（DATA_VOLATILE，資料組，2026-12-24 台北晚上）

**目標**：這台機器消失時資料不會丟。這份文件只分類和估量，**今晚沒有搬任何檔**。搬運照 CLOUD_PRESERVATION.md，排在 12-25。

**範圍**
- 兩個工作階段暫存根目錄：
  - S1＝/tmp/claude-0/-home-user--/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad（2.2 GB，9 項）
  - S2＝/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad（9.7 GB，387 項）
  - 兩個根目錄都在用：s1／stlib、eng、offfix 寫 S1；s75、s154、r2008 等寫 S2。
- 研究倉庫內被 .gitignore 排除、因此不在 GitHub 的檔。
- raw/ 下的封存 clone。
- 研究倉庫外的本機 clone（/home/user/<他人>/）。

**逐項清單**：agents/data_ops/DATA_VOLATILE_LIST.csv，sha256 0642b4a0848d1d43a7657672531c80c100d46439fb0db7be8be525cdc6c4de6c，共 396 列。欄位是根目錄、名稱、KB、分類與說明。
- 大小用 du 量。
- 分類依目錄內檔名與產生它的程式判斷，沒有打開資料內容。

**分類**（照總監 A 項）
- 1＝可由倉庫內程式與資料重建，不上傳。
- 2＝上游倉庫已在雲端，不上傳。
- 3＝不能重建，或重建要連網，必須保全到倉庫。
- 4＝工作暫存（稽核、測試、演練的中間檔），結論已寫進倉庫的報告，建議不保全。這一類需要 MON 或各組確認裡面沒有要留的序列檔。
- 1?＝看起來可重建，但產生程式待確認。

## 一、暫存目錄總量

| 分類 | 大小 | 代表項目 |
|---|---|---|
| 1 可重建 | 約 6,082 MB | s75、s154、s158_cache_w、eng、offfix、各 *_cache、W1／W1m／W5_*／W8249（GOV07c 組裝輸入）、rebuild_*、tsd_extra_work、r2008/rebuild |
| 2 上游已在雲端 | 約 1,976 MB | S1/tsd（上游 clone）、S2/dr（上游重大訊息抽出的年檔） |
| **3 必須保全** | **約 202 MB** | k8／k8cmp／k8re 57 MB、dl 26 MB、scr_extra 21 MB、小檔 301 項約 22 MB、r2008 的 dry_keep 與 lists 18.4 MB、s158_trial 15 MB、replay_pack 15 MB、各 *_out 約 6 MB、data_before 2 MB、lit 1 MB |
| 4 工作暫存 | 約 3,357 MB | mon_gov07_pre 2,166 MB、mon_w1m_d257 518 MB、mon_dv 185 MB、mon_union 61 MB、mon_amend* 133 MB、gov07_synth 61 MB 等 |
| 1? 待確認 | 約 500 MB | rep156/dump.npz（524 MB；ext_panel_check.json 與 s154 相同，疑似 S154 延伸面板傾印） |

## 二、第 1 類：重建程式、預期雜湊、耗時

| 項目 | 重建程式 | 預期雜湊（前 12 碼） | 耗時 | 前提 |
|---|---|---|---|---|
| S2/s75/cache_cont、cache_is；S2/s154/cache_ext（含 tw_revenue_ext.csv） | agents/data_ops/rebuild_s75_s154.py <工作資料夾> | panel 77a6aeee7c54、e631a6710c2b；innov 940ce4b12680、cbd2cf9b4af7；e50_ohlc 81e8f9819c2a；tw_revenue_ext 7f6df7de1034 | 約 1 分鐘、0.9 GB | raw/ext_vendor/scratchpad_eng_cache 還原 eng 快取 |
| S1/eng/cache | rebuild_eng_panel.py、rebuild_eng_aux.py；或直接從 raw/ext_vendor/scratchpad_eng_cache 還原（RESTORE.md） | 備份原檔 e88c2642758d；重建 44564a0681ce（陣列相同）；e50_ohlc 81e8f9819c2a | 各約 1 分鐘 | 封存 clone，或只用備份 |
| S1/offfix/cache | rebuild_offfix_panel.py <輸出> <比對> 2026-11-24 | panel 650079605913、e50_ohlc 2947eaebd94b | 55 秒 | **需要封存 clone**（見第五節） |
| S2/s154/cache_ext/tw_revenue_ext.csv | rebuild_tw_revenue_ext.py | 7f6df7de1034 | 數秒 | 倉庫內檔 |
| rev_union_out*、tsd_extra_work 等 | build_rev_union.py、update_daily.py | 定版已在 dataver/、raw/tsd_extra*（倉庫內） | — | — |
| W1、W1m、W1m_k3、W5_*、W8249 | agents/gov07_confirm/fwd_inputs.py（組裝） | 各包 ASSEMBLY.json 自記 | 未實測 | 上游 clone 的日 K blob |
| *_cache、s37、s140、s147、n04/cache | 各題引擎：快取不存在時自動重建 | — | 約 1 分鐘 | 封存 clone |

## 三、第 3 類：必須保全的檔（約 202 MB）

| 根 | 項目 | 大小 | 內容 | 已有倉庫內保全？ |
|---|---|---|---|---|
| S2 | k8、k8cmp、k8re | 57 MB | R2008 獨立複核（agents/indep_verify/r2008_k8）的自測淨值、名單、比對輸出 | 沒有（報告在 repo，序列檔不在） |
| S2 | dl | 26 MB | 連網下載的法規、稅務、ETF 公告 PDF／HTML | 沒有；raw/official 另有部分官方法規 |
| S1 | scr_extra | 21 MB | tw-stock-screener extras 的 daytrade_5y、etf.csv.gz 複本 | 沒有；原 repo 在 GitHub，可依 URL＋commit 取回 |
| S2 | 301 個 < 1 MB 的項目 | 22 MB | 各組臨時檔（多為 json、txt、py） | 沒有；逐一未判，建議整批保全 |
| S2 | r2008/dry_keep、r2008/lists | 18.4 MB | R2008 演練結果（DEV_RESULTS_dry.json、dry_navs_U1.csv.gz）與名單（附 .sha256） | 沒有 |
| S2 | s158_trial | 15 MB | S158 監測試跑紀錄、rev_B_10hist.csv | 沒有 |
| S2 | replay_pack | 15 MB | GOV07c 重播輸入包（PACK.json、_init 快照、MANIFEST.sha256） | 沒有 |
| S2 | C2_out、C4_out、C5_*_out、D8249_out、H1m_out | 約 6 MB | 確認題重播或演練的 nav、trades、signals、ENV、OVERRIDES | 沒有 |
| S2 | n04 的紀錄檔（cache 以外） | 約 1 MB | train／validate 執行紀錄、dry2 檢查 | 沒有 |
| S1 | data_before、ds_list、thermo_chk.json | 2 MB | 網站資料集更新前的快照與清單 | 部分（網站資料在 xq_scripts/site/data） |
| S2 | lit | 1 MB | 文獻 PDF | 沒有 |

## 四、研究倉庫內被 .gitignore 排除的檔（不在雲端）

| 路徑 | 大小 | 分類 | 說明 |
|---|---|---|---|
| raw/ext_taifex/raw/、tables/、github_secondary/、fetch_log.jsonl | 約 356 MB | 3，但**不得放進公開倉庫** | 期交所條款：未經書面同意不得重製散布（raw/ext_taifex/.gitignore 註明）。tables/ 可由 raw/ 重建（build_tables.py，約 2 分鐘）。raw/ 要連網重抓（fetch_taifex.py）。需產品擁有者決定放私人儲存，或接受連網重抓 |
| raw/ext_ownership/upstream_tsd/ | 186 MB | 2 | 上游複本；fetch_upstream.sh 可重取 |
| raw/ext_usmkt/raw_dl/ | 約 17 MB | 已保全 | 倉庫內有 raw_dl.tar.gz（sha256 d614f653f268…，見 SOURCE.txt） |
| agents/c4e/fix_pool/data/（event_paths.npz、events*.parquet、fin_long.parquet、repro_old/） | 約 71 MB | 1? 待確認 | 疑似由 pcore.py／pengine.py 用倉庫內資料產生；待 C4 組確認 |
| agents/long_s119/nav_*.csv.gz、agents/s135_hedge_switch/valid_nav_*.csv.gz | 1.3 MB | 3 | 結果序列檔 |
| agents/mon_c4d_openapi/live_trial_20261221～24/ | 0.5 MB | 3 | MON 試窗紀錄 |
| agents/data01_source_map/samples/ | 0.25 MB | 3 | 來源探測樣本 |
| raw/official_snapshots/derived/ | 0.1 MB | 1 | 由同資料夾原檔導出 |
| raw/ext_daily_snapshot/taifex_DailyOptionsDelta/2026-12-04.csv.gz | 0.06 MB | 3，但屬期交所 | 同期交所條款 |
| agents/o_forward_infra_live/logs/、raw/、work/ | 113 MB | **禁讀目錄，只記錄** | 沒有打開內容、沒有搬動。是否保全請總監與該線決定 |

## 五、封存 clone 與倉庫外 clone

| 路徑 | 大小 | 分類 | 說明 |
|---|---|---|---|
| raw/jb7k6295r7-bot_tw-stock-data（HEAD 3223a61，2026-12-03） | 229 MB pack | **3（有條件）** | 淺複製、blob:none。上游已改寫歷史：S1/tsd 的 HEAD 1da47b5 也只有 1 個 commit，所以 3223a61 很可能無法再從 GitHub 取回（要連網才能證實）。它是 eng、offfix 快取與創新板標記的原料。保全方案見 CLOUD_PRESERVATION 批次 3 |
| S1/tsd（上游 clone，HEAD 1da47b5） | 1.8 GB | 2 | remote https://github.com/jb7k6295r7-bot/tw-stock-data |
| /home/user/niklavsd、jonatw、stevenhsiehsheng-ctrl 的必要 5 檔 | 15.8 MB | 已保全 | raw/ext_vendor（EXT_PATHS 一） |
| /home/user/leochen0727 的 100 頁、tw-stock-screener extras 等 151 檔 | 約 140 MB | 3（可連網取回） | 逐檔雜湊在 ext_uncollected_hashes_20261223.csv；各自公開 repo，可依 URL＋commit 取回 |

## 六、(3) 類總量估計

- **一定要保全、可以放進倉庫的：約 204 MB**（暫存 202 MB＋gitignore 小檔約 2 MB）。
- **有條件的：**
  - 封存 clone 229 MB。或改保全 offfix 快取本身，101.8 MB。
  - c4e 資料 71 MB，若確認不能重建。
  - 合計最多約 504 MB。
- **不得放進公開倉庫：** 期交所約 356 MB，需產品擁有者決定。
- 以上都低於 1.5 GB 門檻。第 4 類（約 3.4 GB）和 1?（rep156 500 MB）不計入；若各組要求保留，另報。

## 七、還沒核到的項目（排 12-25）

1. 第 4 類各 MON 目錄裡有沒有要留的序列檔，請 MON 指認。
2. rep156、c4e fix_pool data、S1/panel、s_surv UALL 是否真能重建：要重算雜湊比對，需要載入大檔。
3. 301 個小檔逐一判讀。
4. 封存 clone 的 3223a61 能否從 GitHub 取回，要連網。

## 八、2026-12-25 機器更換後（詳見 CONTAINER_RESET_20261225.md）

- 兩個暫存根目錄 S1、S2 已經不在。
- 第 3 類中，第一批 125 檔、第二批 253 檔、2b 的 7 檔已保全在 raw/ext_vendor/scratchpad_preserve_20261225/，**救回**。第二批掃描移出的 177 檔與其他暫存內容都已消失。
- 第 1 類照第二節的重建程式重建。但前提是先還原研究倉庫外的 5 個檔（raw/ext_vendor/RESTORE.md），以及封存 clone raw/jb7k6295r7-bot_tw-stock-data；兩者目前都不在。
- 第四節被 gitignore 排除的項目中，期交所原始檔、upstream_tsd、封存 clone、c4e 的大檔已經消失；ext_usmkt/raw_dl 可由倉庫內的 raw_dl.tar.gz 還原。
