# 禁讀目錄程式自查：先記下的事（資料組；總報告 01-15 前交稽核部，D-496 ④）

只讀 .sh、.py 原始碼，沒有執行，沒有開資料、輸出、紀錄檔。這份只是備忘，還沒查完。**這條前推線的程式已登記雜湊，不改。**

## agents/o_forward_infra_live（2026-12-29 讀過 daily_step0.sh、make_forward.py、fwd_data.py 大部分、xlive.py、disp_sat.py 的相關段落）

**1. 月營收有兩個來源**：raw/screener 為主；上游缺的公司，用它自己抓的官方月營收補（daily_step0.sh 第 71 行、make_forward.py 第 248 行；稽核部補充）。

**2. 0050 含息資料沒有人檢查新不新**
- 新鮮度只看行情與處置來源（make_forward.py 第 275～287 行）；0050 只檢查「不能比當天還新」，沒有檢查「太舊」（make_forward.py 第 99、103、453 行；fwd_data.py 第 303～310 行）。
- xlive.py 第 71 行、disp_sat.py 第 116 行：缺的日子直接沿用最後一個值，也沒有提醒。
- **後果**：finlab 上游停更時，程式仍回 0，缺的那幾天會當成 0050 沒有漲跌；和 0050 比的數字、閒置資金放 0050 的部分都會偏。
- **會不會自己修好**：forward_returns.csv、trades.csv、decision_log.csv 每次都整份重算、整份改寫（第 493～497、514～516、518～527 行），所以上游補上後，再跑一次就會改回來。名單檔只用行情、營收與處置，不受影響。
- 加權指數（同樣來自 finlab）也只有「不能太新」的檢查。
- 要不要加外部檢查：等總報告出來由總監裁。可行做法是不改程式，另外看 finlab 那份的最後日期（要先准讀那個資料檔的日期欄）。

**3. 每天會不會算出判定量：會**
- make_forward.py 第 518～527 行：每次執行都算累計超額，寫進 decision_log.csv；滿 12 個月以前狀態寫「累積中」，滿了才寫過或不過。
- 印到畫面的那一行（第 539 行）**沒有**這些數字。

**4. 用的日 K 複本**：和網站的 tsd 無關（STEP0_CLONE_20261229.md，稽核部已對過行號）。

## agents/live_tracking
- 進版控的程式兩支：o7_capmatched/o7_paper.py、o7_regime/o7_regime_live.py。都沒有讀段落表 segments.csv 或 xq_scripts/site/state。會不會算判定量：還沒查。

## 還沒查
- o_forward_infra_live 其他程式；live_tracking 兩支的判定量；agents/mix05/forward、agents/c4a/forward、NEW-06、MIX-07；「SURGE 實盤追蹤」由哪支程式產生。
