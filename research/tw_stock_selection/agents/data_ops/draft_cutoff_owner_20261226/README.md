# 兩份修改稿（資料組，2026-12-26；稽核部已核；12-26 已換上正式檔，D-431 ⑤）

| 檔 | 改什麼 | 依據 |
|---|---|---|
| 1_cutoff.diff | 營收截止的預設與範例由 T14:00:00Z 改成 T22:00:00Z（＝台北出名單日 22:00）：rebalance_readiness.py 的預設值；另三支只改檔頭範例與參數說明；check_revenue_ready.py 沒給 --cutoff 時多印一行提醒 | 產品擁有者 12-05 決定（state/README.md 第 216 行）；D-428 ④ |
| 2_owner_list_check.diff | owner_orders.py 找不到正式名單時改成停止；`--force` 才產生，並在 txt、json 標「不可發出」 | D-428 ⑤ |

- **不動**股數、價格、選股、帳戶計算。名單相同時，新舊下單表逐字相同。
- 更正：總檢查的預設確實是 T14；check_revenue_ready.py **沒有預設值**，沒給就完全不檢查截止（state/README.md 第 216 行寫它預設 T14，不正確）。所以改成提醒，不替它補預設。
- make_list.py 的說明文字也寫著 T14 的例子，**這次不動**：KY 示警登記了它的雜湊，改一個字就會示警。只是說明文字，不影響計算。
- 測試：`python3 -I -B test_drafts.py --tsd <官方日K倉庫>`，15 項全過（約 70 秒，只寫暫存，用假帳戶）。含有名單相同、名單不同、沒有名單、`--force` 四種。測試是拿「目前的正式檔」當舊版，所以要在換上之前跑。
- 稽核部要求補的一處已補：到齊檢查顯示首見時間不再多加 8 小時（檔名就是台北時間）。
- 換上紀錄：換上前 15 項測試全過；換上後在暫存沙盒用假帳戶跑 test_owner_tools.py，49 項過、0 失敗。test_drafts.py 換上後不能再直接跑（正式檔已經不是舊版）。新雜湊：check_revenue_ready 0a9d46a7a1c6、rebalance_readiness 0a0d795edf3b、monthly_rebalance e6febb04f9a2、owner_orders b53bc6d3fd04。
- 換上的做法：在倉庫根目錄 `patch -p1 --batch -i <diff>`，先 1 後 2；換後測試一定在沙盒用假帳戶跑（原地跑會讀真帳戶、印出金額）。
