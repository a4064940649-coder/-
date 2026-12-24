# S-SURV 逐鍵比對：獨立判定表對研究員 precheck 鍵檔（MON A6；獨立複核研究員）

- 執行：台北 2026-12-24 23:55～12-25 00:00，輕量（pandas 讀小檔）。不算任何報酬。
- 門禁檔：agents/indep_verify/SSURV_KEYS_CHECK.json，格式照 survlib.indep_gate 的說明。
- 逐項數字在 COMPARE_detail.json，比對程式是 compare_keys.py。

## 結論：三項都逐鍵相同

| 門禁欄 | 值 | 比了什麼 |
|---|---|---|
| L1_added_keys_identical | true | V_U-DEL(A) 新增鍵：研究員 del_added_keys.csv 3,872 鍵，本表 L1_added_A 中 del＝1 的 3,872 鍵；集合相同，兩邊都沒有獨有的鍵 |
| Sb1_keys_identical | true | 延後鍵：研究員 sb1_delay.csv 441 鍵，本表 sb1_delay＝1 的 441 鍵，集合相同。另比 L(c)：研究員 last_trade_day.csv 64 家，與本表逐家相同 |
| Sb2_table_identical | true | 研究員 sb2_table.csv 3,872 列對本表 SB_table_A 3,872 列：鍵一一對上，y、q、判定（S1～S7）、是否延後、D、U、L 七欄逐列相同，0 筆不同 |

- PRECHECK_sha256＝5afda5ae8c43ee6239f8bdbcdf8b72c7e1480f7b04476a9bbbe92f37f65b779c（研究員 commit e92fcd91，現行檔實測）。
- 研究員四個鍵檔實測雜湊，與總監所列相同：

  | 檔 | sha256 |
  |---|---|
  | del_added_keys.csv | b4b3343ba87f… |
  | last_trade_day.csv | 33a7b71d17ed… |
  | sb1_delay.csv | ea647279b9f8… |
  | sb2_table.csv | 9bcca47c6283… |

## 沒能比的一項：可用訊號日

- 研究員的四個鍵檔**都沒有可用訊號日欄**。可用訊號日只在本表 SB_table_A 的 sig_date、avail_sb1、avail_sb2 三欄，這次沒能比對。
- 門禁的三欄只涵蓋鍵與判定表欄位，不含可用日。所以「可用日相同」**沒有驗證**，SSURV_KEYS_CHECK.json 以 `availability_dates_compared: false` 註明。
- 可用日是由「營收月 → A10 訊號日」機械算出，延後的鍵改用下一個營收月的訊號日。若總監要求比對，請研究員補輸出可用日欄，我再比一次。

## 判定表未改動的證明

下列檔在 commit 8fe4e26d 與現在磁碟上的 sha256 前 16 碼相同：

| 檔 | sha256 前 16 碼 |
|---|---|
| s_surv_indep.py | 33814dd5251cdf3e |
| L1_added_A.csv.gz | 46016c1c2a46eeb1 |
| SB_table_A.csv.gz | 4e7a5135966dc0ec |
| L1_summary.json | f91991df9ffadbba |
| SB_summary.json | 37d912d14df932ae |

- `git log 8fe4e26d..HEAD -- agents/indep_verify/s_surv/` 只有 7f205c84 一筆，那一筆只改 README.md 與 SHA256SUMS。
- 判定表在研究員 precheck（e92fcd91）之前就已 commit，比對時沒有調整任何一方。
- 獨立性揭露：研究員能讀到我已 commit 的判定表。他的 precheck 是否參考過，我無法查證；他的程式（CODE 803319d2）由 MON 審過。
