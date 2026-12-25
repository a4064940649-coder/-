# rep156 傾印檔 dump.npz（524 MB）：產生程式與是否還需要（資料組，2026-12-25 台北晚上；晚間任務 5）

只讀程式與文件，沒有重建，也沒有載入大檔。

## 結論

1. **產生程式已查到**：agents/rep_s156/r0_dump_panel.py。
   - 它用 S154 的載入函式（s154lib），把延伸面板 S2/s154/cache_ext 載入。
   - 載入時用 E50_SOURCE＝v2 e50_spliced.csv、REDUCE_FIX、上市股池排除創新板，從 2006-01-02 起。
   - 寫出 S2/rep156/dump.npz，內容是 IDX、COLS、U、INNOV、not91，以及 R、G、C、O、MK、V60、AMT、has、F_MA60、RET20、E50、CF、REF、liq 等陣列。
   - 先前「疑似 S154 延伸面板傾印」的推測正確。
2. **誰讀它**：
   - 只有 rep_s156/r1_main.py 第 12 行 `np.load(TMP/'rep156'/'dump.npz')`。
   - r3、r4、r6、r7 用 exec 執行 r1_main.py 的前段，所以也間接讀它。
   - 倉庫裡沒有其他程式讀這個檔（禁讀路徑沒有查）。
   - rep_s158 檔頭寫明不 import rep_s156。
3. **還需不需要：不需要保留。**
   - REP-S156 已在 D-173（2026-12-18）結案，判定為「部分確認」，選股試驗數 +0。
   - 結果都已在倉庫：rep_results.json、rep_monthly_B2.csv、rep_monthly_MASK.csv、diff_*、diag.json、r6_extra.json、r7_gap_bounds.json、s4_edge.json。
   - 正式管線、網站、確認題、每日例行都不讀它。
4. **要重現時怎麼做**（現在不做；要載入大檔，跑之前需避開禁止時段，並先確認記憶體與其他程式）：
   1. 跑 `python3 -I -B agents/data_ops/rebuild_s75_s154.py <工作資料夾>` 重建 s154/cache_ext，核 e631a6710c2b、7f6df7de1034。
   2. r0、r1 寫死了舊暫存路徑 /tmp/claude-0/-home-user/4a4e…/scratchpad。要把重建結果放到該路徑的 s154/cache_ext；或者另寫路徑可改的複本，原程式不改。
   3. 跑 r0_dump_panel.py 產生 dump.npz，再跑 r1_main.py。
   4. 判準：rep_results.json 與倉庫版逐位元組相同。FINDINGS 寫過「重跑逐位元組相同」。
   - dump.npz 本身當時沒有記雜湊，所以只能用結果檔來判斷重現成功。
5. **對其他文件的處理**：
   - DATA_VOLATILE.md 第 33 行的「1? 待確認」，以及 CONTAINER_RESET_20261225.md 第 27 行的「產生程式未確認」，以本檔為準：歸為第 1 類，可以重建、不保全。
   - 原檔不改。
   - UPLOAD_READY_CATEGORIES.csv 的「rep156 傾印檔」一列，桶別由「未定」改為「不上傳（可重建、已結案）」，這次一併更正。
