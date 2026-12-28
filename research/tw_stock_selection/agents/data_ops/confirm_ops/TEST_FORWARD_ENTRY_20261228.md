# 進入點測試 test_forward_entry：19 項全過（資料組，2026-12-28，D-494 ⑪）

**結果：19 PASS、0 FAIL，結束碼 0。** 只用合成資料，沒有對真實資料執行，試驗數 +0。待稽核部核。

| 項目 | 內容 |
|---|---|
| 時間（台北） | 09:54:34 開始，09:59:37 結束，共 5 分 4 秒；不在禁跑時段 |
| 條件 | 一次一支（開跑前沒有其他 Python 程式）、nice 19；期間做過 git 提交與文字搜尋，沒有跑別的重程式 |
| 記憶體 | 最高 152 MB |
| 進入點成功執行 | 32 次 |
| 版本 | Python 3.13.18、numpy 2.5.3、pandas 3.0.5 |
| 鎖定程式 | GOV07_LOCK_20261226.sha256 所列 23 檔，跑前、跑後都全部相符 |

這次用的十支（和 12-26 重鎖後的版本相同）：forward_entry 7daf56cf4005、fwd_inputs c806bcba8884、fwd_revenue dca01ea649fd、fwd_bench b8d331f387f5、fwd_judge aa158aad8486、fwd_archive bf7b76bf2dba、fwd_events a76a1bf25d85、fwd_prefix cc8ea79ab4a2、fwd_guard 0a9badb015ac、fwd_official fe5faee2749a。

- 上次 12-23 是 19／19、362 秒；其後 fwd_revenue、fwd_archive、fwd_bench、fwd_judge 改版重鎖，這次用新版重跑，仍全過。
- 測試檔 94a89b59d744；指令：`nice -n 19 python3 -I -B agents/gov07_confirm/test_forward_entry.py --scratch <全新的暫存資料夾>`。
- 完整輸出：test_forward_entry_20261228.log。
- 這支不測的：真實資料、兩台機器比對、對照序列（檔頭有列）。真實資料那一段是 T11，由稽核部跑。
