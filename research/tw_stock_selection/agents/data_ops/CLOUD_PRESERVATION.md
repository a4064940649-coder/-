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
  - 推送用 `git push origin claude/trusting-thompson-f9wa47`。被拒時只做 `git pull --rebase`，不 merge、不 force；GIT_NO_LAZY_FETCH=1。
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
