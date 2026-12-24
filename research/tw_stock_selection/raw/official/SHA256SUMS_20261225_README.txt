raw/official 補建雜湊清單說明（資料組，2026-12-25 台北 02:00，D-383 ③；原檔不改）
- 下列 13 個子資料夾原本只有 MANIFEST.csv（抓取紀錄），沒有 SHA256SUMS。今天各補一份 SHA256SUMS_20261225（新增檔），內容是該資料夾內全部檔案的現值 sha256，含 MANIFEST.csv，不含清單本身。
  cbc_a13rate/20261223、datagovtw_meta/20261223、mops_revenue/20261223、mopsfin_opendata/20261223、openapi_daily/2026-12-23、
  openapi_daily/2026-12-24、probe_daily/20261224、tpex_exdailyq/20261223、tpex_openapi_probe/20261223、tpex_openapi_spendi/20261223、
  twse_mi_index/20261223、twse_openapi_delist/20261223、twse_openapi_probe/20261223
- 建清單前先拿現值對各 MANIFEST.csv 記的 sha256（name／sha256 或 stored_file／stored_sha256 欄）比對：
  - MANIFEST 有記的檔 25 個，全部相符，0 個不符。
  - MANIFEST 沒記的檔：openapi_daily/2026-12-23 的 *.rejected、CORRECTIONS.txt、STOPPED_HOSTS.txt；openapi_daily/2026-12-24 的 STOPPED_HOSTS.txt；probe_daily/20261224 的 list_mops.tsv、list_twse.tsv；tpex_openapi_probe/20261223 的 tpex_mainboard_daily_close_quotes.json.gz。
  - 這些檔的雜湊是補建當時的現值，不能證明等於抓取當時。
- raw/official 其他子資料夾原本就有 SHA256SUMS。2026-12-25 夜間用 verify_sha256sums_v2.py 核過，410／410 相符。
- 注意：核對程式 verify_sha256sums_v2.py 只認 SHA256SUMS、SHA256SUMS.txt、*.sha256 三種檔名，認不得 SHA256SUMS_20261225。請用 `sha256sum -c SHA256SUMS_20261225` 在各資料夾內核對。
