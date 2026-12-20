# 策略用月營收長表（封存）

- 檔案：`tw_revenue_ae3126d.csv.gz`（gzip -n -9；解壓後 sha256 `02657e7c415783020f16255d42f66b0d40d69823fa294113557be6f4584a3898`，14,980,016 位元組）
- 來源：公開 GitHub 倉庫 NiklavsD/bottleneck-signals，commit `ae3126d40a9c0fdf9b8198687e46ddbfd80dd15f`，路徑 `data/processed/tw_revenue.csv`（git blob `71304b6afb9f9f22e55af3407886d5541b893c42`）。
  本機原位置 `/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv`（agents/audit_data_integrity/data_manifest.json D04）。
- 內容：2005-01～2026-09 月營收（month, market, code, name, revenue_k_twd；千元）。SURGE 引擎（stlib.REV_CSV）與 S154／S156 延伸營收檔用的就是這一份。
- 為什麼放這裡：S158 監測工具的延伸面板快取（agents/s158_monitor/build_cache.py）要能只靠主倉庫重建；原檔在別人的家目錄（D-183 B-1）。
- 不更新。2026-10 起的營收改用 raw/tsd_extra/revenue_raw（見 agents/s158_monitor/build_revenue.py）。
- 封存日：2026-12-20（台北），資料組。
