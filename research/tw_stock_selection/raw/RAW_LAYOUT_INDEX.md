# raw/ 資料夾配置索引（資料組，2026-12-25；只是索引，不搬任何檔）

全部資料的總表是 agents/data_ops/DATA_MASTER_INDEX.md。本檔只說明幾組名字相近、容易混淆的資料夾之間的關係。

## 一、上游官方日 K 轉存（jb7k6295r7-bot/tw-stock-data）

| 資料夾 | 是什麼 | 讀取順序 |
|---|---|---|
| raw/tsd_extra/ | 主副本。每日例行用 update_daily.py 更新；目前每日類到 2026-12-24 | **先讀這裡** |
| raw/tsd_extra_inc/7e6e6ed4/ | 2026-12-23 另存的增量（12-11、12-14～12-22），現在和主副本重疊（見該夾 OVERLAP_NOTE_20261225.md） | 只作歷史；12-11 以後以主副本為準 |
| raw/tsd_extra_rev/7e6e6ed4/ | 上游在 7e6e6ed4 改版的 12-11 檔（shares 欄補值等） | 只作比對；是否採用待 MON 定 |
| raw/tsd_extra_new/7e6e6ed4/ | 主副本沒有的新資料集：早期日 K、漲跌停、當沖、事件原檔、meta_lists、申報日 | 各資料集獨立；MON 核前只作揭露 |
| raw/jb7k6295r7-bot_tw-stock-data/ | 封存 clone（被 gitignore，只在機器上），正式管線與引擎讀這裡 | 由 restore_env.sh 重建 |

三個 7e6e6ed4 資料夾的標籤是同一個上游 commit，但內容互不重複：inc 是新日期的列，rev 是改版檔，new 是新資料集。

## 二、官方資料分在三處

| 資料夾 | 是什麼 |
|---|---|
| raw/official/ | 官方網站與開放資料的抓取存檔（31 個子資料夾）。總索引 raw/official/SOURCES.csv |
| raw/official_snapshots/ | 訊號日換股例行抓的官方原檔；derived/ 部分被 gitignore |
| data_official/ | 早期（11 月）的官方資料檢查：日曆、可轉債、工具、FINDINGS |

以後新抓的官方資料一律放 raw/official/<來源>/<日期>/，並在 SOURCES.csv 登記。

## 三、raw/ext_vendor/

- 研究倉庫外的必要檔：5 個檔加 MANIFEST.csv，由 restore_env.sh 第 2b 步還原。
- scratchpad_eng_cache/：引擎樣本內快取（74 MB）。它衍生自上游日 K，性質屬 UPLOAD_READY 的乙桶，但已經在公開倉庫裡。倉庫改私人之前不再新增同類檔。
- scratchpad_preserve_20261225/：暫存區保全批次 1、2、2b、3a。只放研究中心自產的檔。
