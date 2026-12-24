# README 勘誤（D-345 ④）

資料組，2026-12-24。原 README.md 不改，本檔只記它和現行實檔不一致的地方。實測對象：
- twse_reduce_events.csv，sha256 9044fa822fdcefa610232b08a79a1ed51a843f5e7d4e891af54f6b23ca2edd45，與 SHA256SUMS 相同；倉庫最後一次修改是 commit 307f01e0（2026-12-04）。
- 同資料夾 build_info.json。

| README 原文（第幾行） | 現行實檔／build_info.json | 以哪個為準 |
|---|---|---|
| 第 3 行：「2015-08-24～2026-11-16，320 列」 | 2015-08-24～2026-11-23，321 列（最後一筆 2026-11-23 1808 退還股款） | 實檔 |
| 第 3 行：「彌補虧損 132、退還股款 178、面額變更 10」 | 彌補虧損 132、退還股款 179、面額變更 10（build_info by_reason 相同） | 實檔 |
| 第 4 行：來源 tsd「git HEAD `df9a1360a2f8`」 | build_info heads.tsd＝a88e4b529b6a…、heads.raw＝3223a615bf58… | build_info |
| 第 4 行：「原始 321 列，同一天同一代號重複的 1 列已去掉」 | build_info：原始 328 列（reduce 221 檔 318 列＋parvalue 10 檔 10 列）；去重 3 列；另有 4 列列在 tail_only_dropped（2015-01-23 3040、2015-03-20 3536、2015-04-10 9929、2015-04-16 2434），沒有收進本檔；最後 321 列 | build_info |
| 第 5 行：「讀不到的事件檔：2015-01-23、2015-03-20、2015-04-10、2015-04-16 四天（本機沒有這幾個檔的內容）」 | build_info 的 unreadable 是空的；這四天現在讀得到內容，但是被列在 tail_only_dropped，沒有收進本檔。所以本檔仍從 2015-08-24 起 | build_info；本檔沒有這四天的結論不變 |
| 第 8 行「誰在讀」：make_list.py、monthly_rebalance.py、make_thermo.py | 打開核對後：make_list.py 命令列預設讀；monthly_rebalance.py 以 reduce=True 呼叫，會讀；make_thermo.py 只在帶 --reduce-fix 時讀，預設不讀 | 見 agents/data_ops/dataver/AUX-N0/DATAVER.txt 第 7 條 |

- README 第 6～7 行（產生程式、用途）、第 9 行（已知限制）、第 10 行（更新方式）沒有發現不一致。
- 引用本檔時請寫明 sha256。本檔會隨官方日 K 倉庫更新重產。前一版是 commit 6c0c633f，sha256 a3fe609e22876d32f787627a66098dabd71ed255639ec5a8178ccf8f44b7332e，到 2026-11-16 為止、320 列。
