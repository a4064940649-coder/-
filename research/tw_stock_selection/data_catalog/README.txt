台股研究中心 總資料庫（2026-12-05 建立；產品擁有者指示「抓到的資料放在一個總資料庫，以後不管誰要就去拿」）

位置：research/tw_stock_selection/raw/
  - 既有：twt49u/、twse_reduce/、e50_tr_official/、rev_deadline_exceptions/、jb7k6295r7-bot_tw-stock-data/（上游日K倉庫）等
  - 新收集：ext_usmkt/（美股與國際市場）、ext_taifex/（期貨選擇權）、ext_ownership/（個股籌碼與持股）、ext_<其他來源>/
每個 ext_* 資料夾必須有：
  SOURCE.txt   來源網址、抓取時間、sha256、使用條款摘要
  COVERAGE.txt 每個資料表的起訖日、筆數、缺值、第二來源核對結果、資料日與公開可得日
  抓取程式     可重建
總目錄：research/tw_stock_selection/data_catalog/catalog.csv（一列一個資料表：資料夾、檔案、內容、欄位、起訖、筆數、頻率、資料日→可得日規則、來源、核對狀態、最後更新）
規則：讀下載資料的 Python 一律 python3 -I -B；資料檔壓縮後進 git（>50MB 拆檔）；只放公開資料；不放任何個人資料。
