# 雲端保全批次 2：還原方法（資料組，2026-12-25，D-388）

內容：研究中心自己的產出，共 253 檔，分兩組。
- s2_small：工作階段暫存區 /tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/ 裡 < 1 MB 的程式、紀錄、核對輸出，250 檔。
- repo_ignored：研究倉庫內被 .gitignore 排除的 3 個結果序列檔（agents/long_s119 兩檔、agents/s135_hedge_switch 一檔），路徑相對於 research/tw_stock_selection。

上傳前做過內容掃描（D-388）：
- 掃描項目：電子郵件樣式；account、holdings、owner、持股、帳戶、成交價、手續費等字樣；路徑含 site/state、live_tracking、forward。
- 命中的 177 檔一律移出本批，只列件數與類別統計，見 SCAN_HITS_EXCLUDED.tsv（逐檔明細不公開，D-394）。
- 更早排除的官方、第三方、帳戶與快取檔，見倉庫 agents/data_ops/CLOUD_PRESERVATION.md 第五節。

還原步驟：
1. `sha256sum -c SHA256SUMS`。
2. 每組：`cat <組>.tar.gz.part* > <組>.tar.gz`，核 MANIFEST.csv 的 tar_gz_sha256。
3. `tar -xzf <組>.tar.gz -C <source_root>`。
4. 在 source_root 跑 `sha256sum -c` 對應的 FILES_*.sha256。
