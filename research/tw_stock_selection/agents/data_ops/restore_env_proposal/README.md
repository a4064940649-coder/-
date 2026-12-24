# restore_env.sh 修改稿說明（資料組，2026-12-25 台北 07:20；只交總監看，**現行 research/tw_stock_selection/restore_env.sh 沒有改**）

- 現行檔：research/tw_stock_selection/restore_env.sh，sha256 1fdbe92257252dbcedea1746dec312192e17d3f879b73cf9d8d9a11123287356。
- 修改稿：restore_env_PROPOSED.sh（同資料夾）。差異：restore_env.diff。`bash -n` 語法檢查通過。

## 加了什麼（三段，都插在原第 2 步「clone 外部來源」之後、第 3 步之前，以及檔尾）

| 段 | 內容 | 為什麼 |
|---|---|---|
| 2b 還原倉庫外 5 個必要檔 | 依 raw/ext_vendor/MANIFEST.csv 逐檔處理：**不存在**就從 ext_vendor 放回（tw_revenue.csv 由 part00～03 串回）；**存在而雜湊相同**就不動；**存在但雜湊不同**就不覆蓋，印「與登記版本不同」，並在腳本最後以結束碼 2 停下 | 原第 2 步的 clone，在上游 commit 取不回時會改用最新版，可能讓引擎讀到和登記版本（DATAVER-REV-N0 02657e7c4157 等）不同的檔，而且不會報錯。這次 12-25 是總監手動照 RESTORE.md 還原的 |
| 2c 還原 eng 樣本內快取 | 從 raw/ext_vendor/scratchpad_eng_cache 還原到 $S/eng/cache（已存在就不動） | s75／s154 面板重建（rebuild_s75_s154.py）的前提；12-25 這一項也消失了 |
| 5 封存 clone HEAD 提醒 | 封存 clone 的 HEAD 不是 3223a615bf58（登記值）時，提醒「正式管線面板快取要先用 rebuild_offfix_panel.py 核 650079605913 才可沿用」 | 上游是淺複製，新機器一定拿到新 HEAD |

## 怎麼試過

- 只在本機用唯讀方式試跑 2b 的雜湊核對迴圈：5 個檔都「雜湊相符」，EXT_BAD＝0。
- 沒有跑整支修改稿。原因是第 2 步會 clone、第 3 步會 pip 與 fetch，而且值班人員正在跑現行腳本，不可同時動同一路徑。

## 要總監決定

1. 是否採用。採用時把修改稿覆蓋為 restore_env.sh，並記錄新 sha256。
2. 「雜湊不同就停」是否合適。另一種做法是把 clone 來的檔改名保留、再放回登記版本，但這樣會改動外部 clone 的工作區。
