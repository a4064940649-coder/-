# 網站與說明文件「回測資料限制」增補：暫存複本（D-318，資料組，2026-12-24）

**狀態：未上線**，等 MON 核過。線上檔都沒有改。

**依據**：agents/s_core/SITE_LIMITATIONS_DRAFT.md v2（sha256 3ff2c314a17f…，commit b01f1fea）第四、五、六節。

**本資料夾**（照原相對路徑放暫存新檔）

| 檔案 | 說明 |
|---|---|
| site/data/longrun.json | P1 輸出（patch_longrun_limit.py）。前後差異見 LONGRUN_DIFF.txt |
| README.md | 改好的 xq_scripts/README.md（不是本說明檔） |
| site/index.html、README.md、5 個說明檔 | stage_site_limitations.py 輸出。每處舊句或錨點都恰好 1 次才換。前後差異見 DIFF.txt（unified diff） |
| HASHES.txt | 每檔的線上原檔 sha256 與暫存新檔 sha256 |
| P2_staged.txt | P2（check_limits_live.py）對暫存新檔：54 項全部通過 |
| P2_REVERSE_TESTS.txt | P2 反向測試四次實跑，全部報「不通過」、結束碼 1 |

**界線**
- 沒有重跑 make_longrun.py 或 build_draft.py，沒有改鍵名，沒有改 check_draft.py，沒有重產其他 site/data，也沒有讀 site/state。
- 網站內文沒有加 D 編號與編號清單。
- 舊的 D-152 ④ 揭露全部保留，只換「約兩成下市公司缺營收」那一句。

**上線步驟（MON 核過後由總監執行；資料組只寫不執行）**
- 用 `bash xq_scripts/site/draft_20y/limits_20261224/GOLIVE.sh`。
  - 不加參數：只檢查，不複製。
  - 加 `--apply`：先核 8 個線上原檔的雜湊等於 HASHES.txt 原檔欄、再核 8 個暫存新檔的雜湊等於新檔欄，兩關全過才逐檔複製。只複製這 8 個檔，不整個資料夾複製。複製後跑 P2，必須 54／54 通過。
- 網站內容存在網站資料庫（D-166），本機檔改好不等於上線。要同一批更新 index.html 與 longrun 兩處；更新前先確認資料庫現版等於原檔雜湊，更新後取回比雜湊。
- 2026-12-24 更正（MON_SITE_PX_REVIEW W1）：本說明檔原名 README.md，會蓋掉暫存的 README 新檔，複製回去會毀掉正式 README。已改名為 STAGING_NOTES.md，README.md 已用 stage_site_limitations.py 重產（408c1e5e5444…）；HASHES.txt 補上 longrun.json 一列。
