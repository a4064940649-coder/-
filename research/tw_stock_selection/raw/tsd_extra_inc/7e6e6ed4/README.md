# raw/tsd_extra 增量：上游 commit 7e6e6ed4（2026-12-22T22:35Z）（D-301，資料組，2026-12-23）

- 內容：raw/tsd_extra 各資料集在上游 7e6e6ed4 新出現的來源檔（多數是 2026-12-11 或 12-14～12-22 的新日期）的列。
- 格式與原副本相同：`<資料集>/<年>/<YYYY-MM>.parquet`（zstd 19、同欄位、同排序），附 `_sources.tsv`、`SHA256SUMS`。
- **raw/tsd_extra 既有檔一個都沒改**（MON 提醒）。補副本前後，raw／data_panel／倉庫外 5 檔共 18,669 檔逐檔 sha256 相同，見 agents/data_ops/BASELINE_HASHES_20261223.txt。
- 讀法：同一資料集要把 raw/tsd_extra/<資料集> 與這裡的 <資料集> 兩邊的 parquet 一起讀（union）。來源鍵（日期）不重疊，所以不必去重。
- 上游改了既有日期的檔，例如 2026-12-11 的 daily、inst、otcinst、instamt、otcinstamt：**不在這裡**，另存在 raw/tsd_extra_rev/7e6e6ed4/，差異清單是那裡的 DIFF.csv。
- revenue_raw：新首見檔照原樣存 first/，上游改版的檔存 rev/（檔名帶 blob sha 前 12 碼）；`_index_inc.tsv` 是新增或變動的索引列。
- 產生方式：
  1. 用原工具 raw/tsd_extra/update_daily.py（未改）對 scratchpad 的整份複本增量更新；
  2. 再用 agents/data_ops/tsd_extra_increment.py 拆出新來源鍵的列。
  manifest_inc.json 記每一類的來源檔數、鍵範圍、列數、各檔 sha256。
- 依 D-278，新資料經 MON 核對前不得用於回測。
