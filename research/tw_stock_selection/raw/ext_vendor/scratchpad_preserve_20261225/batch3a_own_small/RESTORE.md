# batch3a_own_small 還原說明（資料組，2026-12-25 台北晚上；草擬，尚未上傳）

內容：目前工作暫存區頂層的研究中心自產小檔 25 個（程式草稿、執行紀錄、R2008 搜尋輸出、營收題月序列的修正版與產業切分版等），壓縮後 1 個分割檔。
不含：上游 clone（tsd/）、面板與引擎快取（rebuild_s75s154/，屬乙桶且可重建）、已在倉庫的檔（以 git 物件比對排除）、內容掃描命中的 13 檔（只記檔名於 HITS_EXCLUDED_NAMES.txt，未上傳）。

還原：
1. `cat own_small.tar.gz.part* | gzip -dc | tar -xf - -C <目的資料夾>`
2. `cd <目的資料夾> && sha256sum -c <本資料夾>/FILES.sha256`
3. 分割檔本身先以 `sha256sum -c SHA256SUMS` 核對。
