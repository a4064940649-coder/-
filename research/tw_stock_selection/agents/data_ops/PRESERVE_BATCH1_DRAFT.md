# 雲端保全批次 1 打包清單草稿（D-363 ③，資料組，2026-12-24 台北晚上）

- 逐檔清單：PRESERVE_BATCH1_MANIFEST_DRAFT.tsv，131 檔。欄位是根目錄、相對路徑、位元組、sha256、放或不放、說明；今晚實測。
- **放：125 檔、86.6 MB**，全是自產結果：
  - R2008 獨立複核 k8、k8cmp、k8re；
  - R2008 演練 dry_keep 與 lists；
  - S158 試跑紀錄（含 mkrev.py）；
  - GOV07c 重播包的 PACK.json、PACK_MANIFEST、calendar.csv、daily_blobs.csv、期限例外與保險名單複本；
  - 7 組重播輸出 *_out；
  - n04 的執行紀錄（不含 cache/）。
- **不放：6 檔、31.9 MB**（倉庫公開，第三方或官方下載檔的複本不放；D-353、D-359）。雜湊都記在清單裡，可以從倉庫內的檔重建或核對：
  - REV_BASE.csv＝raw/ext_vendor/niklavsd 的現用營收檔（02657e7c4157）；
  - taiex_twii.csv＝raw/ext_vendor/jonatw（648adb5c8c60）；
  - etf_0050_tr.csv＝raw/e50_tr_official（ecfdd7538bec）；
  - reduce.csv＝raw/twse_reduce（9044fa822fdc）；
  - twt49u.csv（4ef7f12b661b）由 raw/twt49u 重組，重組方法待核；
  - s158_trial 的 rev_B_10hist.csv（f987fd8a9b2d）由同目錄 mkrev.py 從 raw/tsd_extra/revenue_raw 重建。
- 比總監估的 113 MB 少，因為排除了上面 6 檔。另外加進 C5_2023-06-30_out（< 1 MB，原本歸在小檔裡）。
- **明天白天的做法**（避開 R2008、F-CAP、S-SURV 重程式）：
  1. 放在 raw/ext_vendor/scratchpad_preserve_20261225/batch1/，每個來源目錄一個 tar（--sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner），再 gzip -n，切成 4.5 MB 分割檔。
  2. 附 MANIFEST.csv、SHA256SUMS、FILES.sha256（即本清單「放」的 125 列）、RESTORE.md。
  3. 在暫存區串回、解開，逐檔核 FILES.sha256；全對才 `git commit --only -- raw/ext_vendor/scratchpad_preserve_20261225/batch1`，再 git show --stat 核對。
- 打包前要再看一次：*_out 的 ENV.json、OVERRIDES.json 只有路徑與參數；若含帳戶金額或持股，就不放。
