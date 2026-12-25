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

## 2026-12-25 台北 19:20 依稽核審查（agents/mon_gov07c/MON_RESTORE_ENV_REVIEW.txt，commit 00452f20）修改並換上

- 換上後 restore_env.sh＝restore_env_PROPOSED.sh，sha256 9895d38acaca…（舊版 1fdbe9225725…）；restore_env.diff 改為「舊現行檔 → 新版」的完整差異（bde6e89d8b1d…）。
- 必改 1（2c 真的核雜湊）：三個快取檔逐一處理。不在就先寫 .tmp，雜湊對了才改名；已在就核雜湊，不符就不覆蓋、記 EXT_BAD＝1，最後以結束碼 2 停下。
- 必改 2（第 5 段）：改指 agents/data_ops/verify_offfix_panel_hash.py <新的輸出資料夾> 2026-11-24，兩檔雜湊相同才算歷史未變；並寫明這段每次換機器都一定會出現、每次都要做。
- 必改 3（外部倉庫半套）：第 2 步改用 `done < <(…)`，讓變數留得住。略過（資料夾有檔但不是 git 倉庫）、clone 失敗、切不到登記 commit 的都記下來，結尾列成「未完整還原的外部倉庫」，並列出程式引用該路徑的舊研究資料夾數與前 20 個。這一份清單會偏多，因為包含只讀已還原檔的。現在不補抓、不連網。
- 另照建議 1、3 加了兩項：pip、clone、日 K 與事件檔取回失敗都累計，最後寫「還原部分完成；未完成：…」，否則寫「還原完成」；結尾印出每日例行的 <tsd> 用哪一份。結束碼不變：0 照舊，2 表示雜湊不符。
- 建議 2（月營收補充檔取回本機）要連網，這次沒有做。
- 試過的情形，都在暫存區，只抽出各段執行，沒有跑整支，也沒有連網：
  - 快取不存在：三檔還原、雜湊相符、EXT_BAD＝0；
  - 全部已在：不動；
  - panel_cs.npz 截成 1 MB（模擬拷到一半）：抓到、不覆蓋、EXT_BAD＝1；
  - 少一個小檔：補回、雜湊相符；
  - 第 2 步用只含 niklavsd、stevenhsiehsheng-ctrl 兩列的 data_sources：兩個都記為「資料夾已有檔但不是 git 倉庫，整個倉庫沒有抓」，結尾列出 75 個與 120 餘個引用資料夾；
  - INCOMPLETE 為空時不印。
  - `bash -n` 通過。
- 下次換機器的驗收照 MON 第三節：結束碼 0；五檔與快取三檔雜湊相符；verify_offfix_panel_hash.py 兩檔相同；每日回測檢查 PASS。四項全過才恢復例行。
