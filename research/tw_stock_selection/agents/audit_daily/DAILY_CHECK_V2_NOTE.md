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

## 2026-12-25 晚：依 MON_DAILY_CHECK_V2_REVIEW.txt 改 3 處

1. **append_log 改用位元組處理**，只換第一行表頭，舊列原樣保留，CRLF 不會被改成 LF。
   - 測試 9 改成比對位元組，並放了 CRLF 列；另加 9b：表頭已是新的就只附加、不改寫。
   - 也在真實 log.csv 的副本上試過：46 列 CRLF 舊列的位元組不變，多出 1 列。
2. **逐日淨值比對補洞**：
   - 兩邊空值位置不同 → FAIL；
   - 非數字欄（日期）逐列不同 → FAIL；
   - 沒有數字欄 → FAIL。
   - 補了測試 10、11、12。測試 10 就是 v1 會漏掉的情形：新淨值空值被跳過，結果仍判 PASS。
3. **import pandas 移進 main 的 try**，套件不見時也會留下一列 FAIL。

另外：
- 加了常數 TRIAL＝True，試跑那一列的備註開頭會是「v2 試跑」。換上正式檔時改成 False。
- 測試現在 13／13 通過，只用假資料。
- 照 MON：12-26 每日例行結束後，在 07:00～08:00 之間、pgrep 為 0 時正式跑一次。換上現行檔之前請 MON 再看一次差異。
