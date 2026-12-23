# 研究倉庫原本沒有的上游類別：上游 commit 7e6e6ed4（D-301 批次 2，資料組，2026-12-23）

- 只收與上市櫃個股直接相關、體積小的類別；單檔都 < 1 MB，合計 157,256,163 位元組。
- 用的工具是 agents/data_ops/update_daily_ext.py：原工具 raw/tsd_extra/update_daily.py 原文一字不改，另加本批的資料集定義。輸出格式相同：
  - 表格類是 `<資料集>/<年>/<YYYY-MM>.parquet`，附 SHA256SUMS、_parts.tsv、_sources.tsv；
  - 原檔快照類是 first/、rev/、_index.tsv。
- 本目錄自帶 manifest.json，raw/tsd_extra 的 manifest 與既有檔都沒有動。

| 資料集 | 上游來源 | 範圍 | 列數或檔數 | 位元組 |
|---|---|---|---|---|
| daily_early | data/early/daily | 2004-02-11～2014-12-31（上市 2,114,976 列；上櫃自 2007-07-02 起 1,483,076 列） | 3,598,052 列 | 77,267,356 |
| pricelimit_twse | data/universe/pricelimit | 2015-01-05～2026-12-22 | 3,295,224 列 | 33,154,914 |
| pricelimit_tpex | data/universe/otcpricelimit | 同上 | 2,492,948 列 | 14,057,905 |
| daytrade_twse | data/universe/daytrade | **只有 2015-01-05～2019-12-31 與 2026-12-15～12-22**（上游 1,229 個日檔；2020-01～2026-12-14 上游沒有）——**暫不開放**（MON_DATA_REFRESH 四） | 944,634 列 | 10,131,867 |
| daytrade_tpex | data/universe/otcdaytrade | 2015～2025 每年 239～247 日；**2026 年只有 26 日**——**暫不開放** | 1,646,776 列 | 17,935,976 |
| events_raw | universe/exright、early/exright、universe/reduce、early/reduce、universe/parvalue、universe/etfsplit | 2003-05 起 | 3,520 個原檔 | 892,630 |
| revenue_filed | data/meta/revenue_filed | 申報月 2013-01～2026-12 | 168 個原檔 | 3,720,535 |
| meta_lists | delisted.csv、otc_to_twse.csv、longhalt.csv、halt_spans.csv、stocks.csv、otc_delist_reason/、industry_hist/ | 截至 7e6e6ed4 | 14 個原檔 | 94,980 |

- 依 D-278，新資料經 MON 核對前不得用於回測。
- revenue_filed 與 MOPS 彙總頁一樣，只含現存公司（DATA_CATALOG ② G6），不能當已下市公司營收的公告日。
- 更新：`python3 -I -B agents/data_ops/update_daily_ext.py <上游 clone> --out raw/tsd_extra_new/<新 commit>`。舊版目錄不要覆蓋。
