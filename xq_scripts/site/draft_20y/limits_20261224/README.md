# 網站與說明文件「回測資料限制」增補：暫存複本（D-318，資料組，2026-12-24）

**狀態：未上線**，等 MON 核過。線上檔都沒有改。

**依據**：agents/s_core/SITE_LIMITATIONS_DRAFT.md v2（sha256 3ff2c314a17f…，commit b01f1fea）第四、五、六節。

**本資料夾**（照原相對路徑放暫存新檔）

| 檔案 | 說明 |
|---|---|
| site/data/longrun.json | P1 輸出（patch_longrun_limit.py）。前後差異見 LONGRUN_DIFF.txt |
| site/index.html、README.md、5 個說明檔 | stage_site_limitations.py 輸出。每處舊句或錨點都恰好 1 次才換。前後差異見 DIFF.txt（unified diff） |
| HASHES.txt | 每檔的線上原檔 sha256 與暫存新檔 sha256 |
| P2_staged.txt | P2（check_limits_live.py）對暫存新檔：54 項全部通過 |
| P2_REVERSE_TESTS.txt | P2 反向測試四次實跑，全部報「不通過」、結束碼 1 |

**界線**
- 沒有重跑 make_longrun.py 或 build_draft.py，沒有改鍵名，沒有改 check_draft.py，沒有重產其他 site/data，也沒有讀 site/state。
- 網站內文沒有加 D 編號與編號清單。
- 舊的 D-152 ④ 揭露全部保留，只換「約兩成下市公司缺營收」那一句。

**上線步驟（MON 核過後，由總監交辦）**
1. 逐檔核對線上檔的 sha256 仍等於 HASHES.txt 的「線上原檔」欄；不同就停。
2. 把本資料夾的暫存新檔照相對路徑複製回 xq_scripts/。
3. 跑 `python3 -I -B xq_scripts/site/draft_20y/check_limits_live.py`，必須 54 項全部通過。
