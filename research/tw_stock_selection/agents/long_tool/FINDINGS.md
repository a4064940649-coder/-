# LONG-TOOL 長期引擎掛勾工具（2026-12-06）

（子代理不能寫 .md，由總監依其回覆存檔；明細見 README.txt、longtool_check.json。）

- longtool.run(version, cost, rule, …, selector, entry, exit, exit_replace, size, account, sat_w, div, slots, sizing, lock, idle, band)：在記憶體內複製 s10lib.simulate_s10 並做 11 處替換（每處檢查只出現一次），既有檔不動。
- 驗收 36 項全過：不加掛勾時 v3／v2 × V_BRIDGE／V_MASK 逐日淨值與公布檔差 0、交易逐筆相同、20 條路徑相同；參數直傳與 s47lib／s10lib 逐位相同；等價掛勾結果不變；改變結果的掛勾方向正確（3 項初版預期不精確已照實記錄）；report 必填試驗數；無殘留狀態。
- 峰值記憶體約 1.34GB；每次 run 0.3～1 秒。
- 限制：**股池只有上市**（上櫃 2015 前日 K 由 DATA-03 補抓中）；2013 起營收檔存活者偏誤；2014 前除權息記 0；2020-10 前整張；2015 前 0050 無開盤價（navO 與 account 掛勾 navO_today 2015 前會偷看）；B2 校正需另報 MASK；工具不檢查掛勾前視，由研究員與監控員負責。
- 狀態：待數據監控組檢查。

## 數據監控（MON-07，2026-12-06）：有錯需修正（5 項）→ 退回修正中
引擎替換等價、驗收 36 項重跑相同、無狀態殘留；錯：entry 回傳未檢查（中高）、掛勾欄位 2015 前前視（中）、size 異常值、bench 不跟參數、有狀態掛勾。**修正並再監控通過前不得發給研究席。**

## 修正版（2026-12-06，依 MON-07）
- 現為 13 處替換；驗收 56 項全過（原 36 項＋新 G 組 20 項）；無掛勾仍等於公布值。
- 修正：(1) entry 回傳必須是 ctx.order 子集合且不重複，否則 ValueError；(2) 前視：account 掛勾 v50、B 全期改前一天收盤值、navO_today 2015-01-05 前為 NaN；entry／size 掛勾 2015-01-05 前 cash、v50、B、eq、sv 為 NaN；ctx.u 仍含當天 0050 收盤（原引擎做法），只能當金額基準；(3) size 回傳 NaN／負數／非有限值 ValueError，超額與「不到一半不買」記入 hook_warnings；(4) report(bench='base') 自動用同參數無掛勾原版；(5) 有狀態掛勾用工廠函式，paths20 支援 factory=。README 新增使用規則 8 條。
- 狀態：待 MON-07 複查。

## 數據監控複查（MON-07b，2026-12-06）：通過（有條件）→ 條件已完成
錯 1～5 以原反例重跑全部修好；56 項驗收重跑相同；ctx.u 可接受（只能當金額基準）。剩 R1 文件錯（README 誤稱 NaN 會報錯）已由總監更正，並加入 README 第十節追加規則 6（改寫）、9（新增）。**自此可發給研究席使用。**
