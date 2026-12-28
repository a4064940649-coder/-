# 確認題專用上游複本：建立與試同步紀錄（資料組）

**現況：複本建好、內容完整；還沒試過同步。** 要等試過「上游改過舊檔」的一天，才算到位（01-15 前）。

## 建立（2026-12-28）

| 項目 | 結果 |
|---|---|
| 位置 | /home/user/gov07_work/upstream（倉庫外） |
| 指令 | `git clone --depth 1 --no-checkout https://github.com/jb7k6295r7-bot/tw-stock-data upstream`，沒有加 --filter |
| 時間 | 台北 10:05:32 開始，**116 秒** |
| 大小 | **1.5 GB**；建好後磁碟剩 27 GB |
| 版本 | def6e65eae75（上游提交時間 2026-12-27 18:33 UTC） |
| 篩選設定 | `git config --get-regexp 'promisor\|partialclone'` 沒有輸出 |
| 內容齊不齊 | 目錄裡 93,630 個檔、93,313 份不重複內容，**全部在本機**（關掉自動補抓後核對，缺 0） |

- 另把 gc.auto 設 0、maintenance.auto 設 false。沒有動現有兩份複本，沒有建正式封存資料夾。

## 試同步（每次一列）

指令：`python3 -I -B agents/gov07_confirm/fwd_archive.py sync --upstream /home/user/gov07_work/upstream`。同步後核：新版本每一份內容都在本機；比前一版列出新增幾個檔、**改了幾個舊檔**。

| 時間（台北） | 結束碼 | 秒數 | 前一版 → 新版 | 新增檔 | 改過的舊檔 | 缺的內容 | 結果 |
|---|---|---|---|---|---|---|---|
