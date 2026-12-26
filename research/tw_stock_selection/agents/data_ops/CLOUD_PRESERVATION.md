# 資料上雲端與在新機器還原（CLOUD_PRESERVATION，資料組，2026-12-24 台北晚上，計畫版）

目標是這台機器消失時資料不會丟。分類與估量見 DATA_VOLATILE.md。**今晚只做計畫，還沒有搬任何檔。**

## 一、原則

1. 第 1 類（可重建）、第 2 類（上游已在雲端）不上傳，只記重建方法與預期雜湊。
2. 第 3 類保全到研究倉庫：
   - 放 raw/ext_vendor/scratchpad_preserve_20261225/<批次>/，是新路徑，不覆蓋既有檔，不碰 raw/ 下的 clone。
   - 做法比照 raw/ext_vendor/scratchpad_eng_cache：每個來源目錄打成一個 tar（--sort=name、固定 mtime、uid／gid 0），再 gzip -n。超過 5 MB 就切成 4.5 MB 分割檔（split -b 4500000 -d）。
   - 每批附四樣：
     - MANIFEST.csv：原路徑、原檔數、原 dir_digest、tar 名、分割檔名與 sha256；
     - SHA256SUMS：每個分割檔；
     - FILES.sha256：tar 內每個原檔的 sha256；
     - RESTORE.md。
   - 每批提交前實測一次：在暫存區把分割檔串回、解開，逐檔 sha256 必須與 FILES.sha256 相同，dir_digest 必須與 MANIFEST 相同。
3. 禁讀目錄（live_tracking、o_forward_infra_live、mix05/forward、c4a/forward、NEW-06*、MIX-07 forward、n04_regime_base 結果檔）不打開、不搬，只記目錄名與大小。
4. 期交所資料不放進公開倉庫（期交所條款），由產品擁有者決定私人儲存位置。

## 二、分批計畫（12-25 休市日；避開 F-CAP、R2008、S-SURV 重程式執行時段）

| 批次 | 內容 | 估計大小（壓縮前） | 前提 |
|---|---|---|---|
| 1 | S2 的 k8、k8cmp、k8re、r2008/dry_keep、r2008/lists、s158_trial、replay_pack、C*_out／D8249_out／H1m_out、n04 紀錄檔 | 約 113 MB | 無 |
| 2 | S2 的 dl、lit、301 個 < 1 MB 小檔；S1 的 scr_extra、data_before、ds_list、thermo_chk.json；倉庫內 gitignore 小檔（long_s119、s135 的 nav、mon_c4d_openapi live_trial、data01 samples） | 約 91 MB | 小檔裡若有 runs.jsonl 或禁讀路徑的複本，一律排除 |
| 3（有條件） | 正式管線面板快取 S1/offfix/cache（3 檔 101.8 MB）；或封存 clone raw/jb7k6295r7-bot_tw-stock-data 的 .git 物件（229 MB） | 102～229 MB | 總監二選一。資料組建議先做 offfix 快取（小、直接可用）；clone 物件等連網確認 3223a61 取不回時再做 |
| 4（有條件） | agents/c4e/fix_pool/data/ | 約 71 MB | C4 組確認不能重建 |
| 不做 | 第 4 類 MON／測試暫存約 3.4 GB、rep156 500 MB | — | 各組指認要留的檔後，另立批次 |

- 每批都在 300 MB 以內。合計約 204 MB；加上有條件的兩批，最多約 504 MB。
- 提交與推送：
  - 每批只用 `git commit --only -m … -- raw/ext_vendor/scratchpad_preserve_20261225/<批次>`，提交後用 `git show --stat` 核對檔數與路徑。
  - 推送用 `git push origin claude/trusting-thompson-f9wa47`。被拒時只做 `git pull --rebase origin claude/trusting-thompson-f9wa47`（一定要指定分支，D-436），不 merge、不 force；GIT_NO_LAZY_FETCH=1。
- 時段：避開 21:25～21:45、22:00～23:10、23:15 以後，以及 06:25～06:50、08:00～08:50、18:15～19:10。

## 三、在新機器上還原（照著做）

1. **取倉庫**：`git clone -b claude/trusting-thompson-f9wa47 <研究倉庫網址>`。research/tw_stock_selection 下所有 git 追蹤的資料都在這裡（DATA_MASTER_INDEX 存放欄標 R 的）。
2. **還原倉庫外的必要 5 檔**：照 raw/ext_vendor/MANIFEST.csv 與 RESTORE.md 放回原路徑。
   - tw_revenue.csv 由 raw/ext_vendor/niklavsd 的 part00～03 串回。
   - etf_0050.csv、taiex_twii.csv、stock_list.csv、t21sc03_107_10_0.html 原樣複製。
   - 核 sha256：02657e7c4157、771fabfbe0a3、648adb5c8c60、6edf1116538e、1fb55c7bf25c。
3. **還原 eng 快取**：照 raw/ext_vendor/scratchpad_eng_cache/RESTORE.md，還原到 S1/eng/cache/，核 e88c2642758d、81e8f9819c2a、162d44bf9d19。
4. **取上游倉庫**：`git clone --filter=blob:none https://github.com/jb7k6295r7-bot/tw-stock-data <S1>/tsd`。HEAD 會比 1da47b5 新，所以 7e6e6ed4 時點的檔要以 raw/tsd_extra* 的本機副本為準。
5. **封存 clone**：
   - 若批次 3 選了 clone 物件：照該批 RESTORE.md 還原到 raw/jb7k6295r7-bot_tw-stock-data，核 HEAD 3223a615bf58。
   - 若只保全 offfix 快取：照 RESTORE.md 還原到 S1/offfix/cache，核 650079605913、2947eaebd94b。這時 eng、offfix 以外需要 clone 的重建（例如重算創新板標記）就做不到。
6. **重建第 1 類**：
   - `python3 -I -B agents/data_ops/rebuild_s75_s154.py <工作資料夾>`：還原 S2/s75、S2/s154。核 77a6aeee7c54、e631a6710c2b、7f6df7de1034。約 1 分鐘。
   - `python3 -I -B agents/data_ops/rebuild_offfix_panel.py <輸出> <比對> 2026-11-24`：需封存 clone。
   - 其他引擎快取不存在時會自動重建。
7. **還原第 3 類**：照 raw/ext_vendor/scratchpad_preserve_20261225/<批次>/RESTORE.md 串回、解開到原路徑，跑 `sha256sum -c FILES.sha256`。
8. **最後核**：
   - `python3 -I -B agents/data_ops/data_master_hash.py <研究目錄> <輸出.json>`，逐項與 agents/data_ops/DATA_MASTER_HASHES.json 比對 dir_digest 與 sha256。
   - 暫存目錄項目若是重建出來的，以第二節與 DATA_VOLATILE 第二節的預期雜湊為準。
9. **不能還原的**：
   - 期交所原檔：要嘛連網用 raw/ext_taifex/fetch_taifex.py 重抓，再用 build_tables.py 重建 tables/；要嘛從產品擁有者的私人儲存取回。
   - o_forward_infra_live 的未追蹤檔：由該線決定。

## 四、要總監裁定的事

1. 批次 3 選 offfix 快取還是封存 clone 物件（或兩者都做，合計 331 MB，要分兩次提交）。
2. 期交所 356 MB 的私人儲存方式，需產品擁有者決定。
3. 第 4 類與 rep156 是否請 MON 和各組指認要留的檔。
4. 是否要連網一次，確認 3223a61 能否從 GitHub 取回，以及 extras 等第三方檔能否依 URL＋commit 取回。

## 五、執行紀錄（2026-12-25 台北 01:55～02:00，D-383）

**批次 1：已上傳**
- commit 583649eb，路徑 raw/ext_vendor/scratchpad_preserve_20261225/batch1/，共 26 個檔：
  - 22 個分割檔；
  - FILES.sha256、MANIFEST.csv、RESTORE.md；
  - SHA256SUMS（內列前面 25 個檔；先前回報的「25 個檔」指的是這 25 列，加上 SHA256SUMS 本身共 26 個）。
- 倉庫內 `sha256sum -c SHA256SUMS` 全部 OK。上傳前已在暫存區做過還原實測：8 組壓縮檔雜湊全對、125 檔逐一相符。
- 內容是研究中心自產結果 125 檔、86.6 MB，壓縮後約 70 MB。不含第三方或官方副本。
- 其中「outs」組是確認題重播的 nav、trades、state 等，屬演練輸出，不是帳戶或實際前推淨值。

**批次 2：已備妥，未上傳（等總監決定）**
- 暫存區 /tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/preserve_batch2_staging/batch2/，共 9 個檔、6.4 MB。
- 內容 430 檔、約 14.2 MB，分兩組：
  - s2_small：暫存區 < 1 MB 的自產程式、紀錄、核對輸出、草稿備份，427 檔；
  - repo_ignored：倉庫內被 gitignore 的結果序列 3 檔，agents/long_s119 兩檔、agents/s135_hedge_switch 一檔。
- 不放的 468 項逐一列在 BATCH2_LIST.tsv，附理由：
  - 官方或第三方原始回應與複本（C4-D 名單原始檔、OpenAPI 回應、日 K、終止清單、MOPS 頁、上游文件、FinMind 營收、tw50 異動、下載的 PDF）；
  - 網站資料集與網頁複本；
  - **暫存區內的帳戶檔複本（已排除）**，以及 owner 工具輸出。只看檔名就排除，沒有讀內容；清單也不記它們的雜湊與大小。〔2026-12-25 D-394 改寫與更正：原文寫成某一稽核暫存資料夾內的兩檔，經稽核部查明那兩檔是它自造的測試假資料、已刪除。真正不是研究中心自建的，是另一個稽核暫存資料夾裡倉庫複本內含的狀態檔，以及一個備份檔。這些一律不讀、不上傳；保全全部完成後，連同其餘暫存一併清除，只清暫存區。〕
  - 引擎快取；
  - 已在批次 1 的檔；
  - 正在執行中的 n07b 工作資料夾，另批處理。
- 還原實測：兩組壓縮檔雜湊全對，427＋3 檔逐一相符，SHA256SUMS 全部 OK。

| 檔 | sha256 前 12 碼 |
|---|---|
| SHA256SUMS | d3d9d2850ba8 |
| MANIFEST.csv | 770a05f476f2 |
| BATCH2_LIST.tsv | ff038d4f71be |
| RESTORE.md | fd4bdb766c08 |

**上傳方式（核准後）**：同批次 1，複製到 raw/ext_vendor/scratchpad_preserve_20261225/batch2/，倉庫內再核 SHA256SUMS，`git commit --only` 該路徑，git show --stat 核對 9 個檔。

**還沒保全的**
- n07b 工作資料夾：等 F-CAP 跑完。
- 封存 clone 或 offfix 快取（批次 3，待裁定）。
- c4e 資料（待確認）。
- 期交所資料：不放進公開倉庫。

## 六、D-388 執行紀錄與第三批計畫（2026-12-25 台北 02:00～02:10）

**批次 2：已上傳**（commit 1fa0f6da，raw/ext_vendor/scratchpad_preserve_20261225/batch2/，8 個檔）
- 上傳前對 430 個檔做內容掃描：在暫存區解開的副本上跑，只記檔名與命中類別。
  - 掃描項目：電子郵件樣式；account、holdings、owner、持股、帳戶、成交價、手續費；路徑含 site/state、live_tracking、forward。
  - 命中 177 檔，全部移出本批。命中類別筆數（一檔可多類）：帳戶 111、持股 109、owner 105、手續費 67、成交價 46、account 25、holdings 12、路徑 6、email 1。
  - batch2/SCAN_HITS_EXCLUDED.tsv 在 D-394 改成只留件數與類別統計，batch2/RESTORE.md 同步改字、SHA256SUMS 重算；分割檔沒變。舊版逐檔明細仍在 git 歷史 commit 1fa0f6da 內（只有檔名與類別，沒有內容）。
- 上傳 253 檔：暫存區小檔 250、gitignore 結果序列 3。
- 倉庫內 sha256sum -c 全部 OK；還原實測 250＋3 檔逐一相符。SHA256SUMS sha256 26b324c1d652…。

**批次 2b：N07b 工作資料夾，已上傳**（commit 9d709fed，raw/ext_vendor/scratchpad_preserve_20261225/batch2b_n07b/，4 個檔）
- F-CAP 01:58 跑完（commit 950690a7）後才打包。
- 內容是自產 7 檔（dry/k_checks、dry/train/seed268），不含 fcap/cache 面板快取。內容掃描 0 命中，還原實測相符。

**批次 3：只寫計畫，倉庫公開期間不上傳（D-353、D-359）**

| 項目 | 大小 | 打包方式（倉庫改為私人後才做） | 核對 |
|---|---|---|---|
| 正式管線面板快取 S1/offfix/cache（panel_cs.npz、e50_ohlc.csv、innov.npz） | 101.8 MB | 每檔 gzip -n 後 split -b 4500000，附 MANIFEST.csv、SHA256SUMS、RESTORE.md（比照 raw/ext_vendor/scratchpad_eng_cache） | 還原後 panel 650079605913、e50_ohlc 2947eaebd94b、innov f8ab8d4c0d35 |
| 封存 clone raw/jb7k6295r7-bot_tw-stock-data 的 .git | pack 228 MB | `git --no-optional-locks -C <clone> bundle` 不適用（淺複製、部分複製）。改用 tar --sort=name 打包整個 .git 資料夾，gzip -n 後分割 4.5 MB；附 HEAD、shallow、packs 清單 | 還原後 `git rev-parse HEAD`＝3223a615bf58；抽查 data/universe/daily 3 個日檔 blob 能 cat-file；再跑 rebuild_offfix_panel.py 得 650079605913 |
| S2 的 s75／s154 快取 | 約 204 MB | 不上傳；可由 rebuild_s75_s154.py 重建 | 77a6aeee7c54、e631a6710c2b |

- 兩項都衍生自第三方或上游資料。倉庫公開期間不上傳，等產品擁有者把倉庫改為私人後再議。

## 七、2026-12-25 機器更換的實例

- 第一、二、2b 批都在倉庫內，可照各自的 RESTORE.md 還原。這次證實保全有效。
- 消失而且需要連網才能補的：期交所原始檔、raw/ext_ownership/upstream_tsd、封存 clone（第三批原本就只寫了計畫，沒有上傳）。逐項見 CONTAINER_RESET_20261225.md。
- 第三節的還原步驟第 2、5 步是這次最先要做的：還原研究倉庫外的 5 個檔，以及封存 clone。
