# 上游改了既有日期的檔（7e6e6ed4 對本機 raw/tsd_extra）（D-301）

- 本機舊檔原樣保留，這裡只放上游新版的列，格式同 raw/tsd_extra。
- REVISIONS.tsv 是來源檔與新舊 blob sha。DIFF.csv 是逐鍵比對（agents/data_ops/tsd_extra_revision_diff.py）。
- 2026-12-11 的五類：
  - daily：1,379 列，只有 shares 欄由空白補上值。
  - inst_twse：22 列投信等數字更正，另多出 3 檔。
  - inst_tpex：8 列更正。
  - instamt 兩類：全市場合計更正。
- 要不要改用新版，由 MON 核定。
