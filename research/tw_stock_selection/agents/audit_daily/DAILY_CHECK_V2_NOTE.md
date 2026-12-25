# daily_check v2 草稿說明（資料組，2026-12-25 台北 19:30；送稽核部）

依 agents/mon_gov07c/MON_DAILY_CHECK_SPEC.txt（commit 46d03104），期限 1/8。

- 草稿：agents/audit_daily/daily_check_v2_DRAFT.py。現行 daily_check.py **沒有改**，MON 核過差異才換上。
- 測試：agents/audit_daily/test_daily_check_v2.py，9／9 通過，全部用假資料、沒有跑正式管線：
  - 規格的 6 個情形全照預期：全對 PASS；380 筆而 target 仍 381 判 FAIL；缺鍵判 FAIL 並寫缺鍵；全期 34.40% 判 FAIL；只有 N 不同判 PASS；淨值差 0.01 判 FAIL。
  - 另外 3 項：381.0 不是整數判 FAIL；整個 strats 不見時判 FAIL 而不當掉；舊表頭只補表頭、舊列不變、新列對齊。
- 規格 6 項怎麼做：
  1. 筆數直接讀 std.n_trades_closed，必須是整數且等於 381，寫進 trades 欄。
  2. n_trades_all＝389，寫進新欄 trades_all。
  3. 全期年化寫進新欄 official_full_cagr。
  4. 基準值集中在檔頭常數 EXPECT。
  5. 缺鍵判 FAIL，整段包在 try 裡，例外也寫一列 FAIL。
  6. 備註寫「期望／實際」。
- 不動的部分照規格：
  - 淨值逐日差須為 0；
  - N、reduce_info、exright_info 不同視為通過；
  - 用法不變；
  - log.csv 舊列不改寫，新欄加在最後，表頭若是舊的先只改寫第一行。
- 還沒做：「改好後正式跑一次」。這一步會跑正式管線複本並寫 log.csv，等 MON 或總監指定時段再跑。跑出的結果應和前一天相同，只多兩欄。
