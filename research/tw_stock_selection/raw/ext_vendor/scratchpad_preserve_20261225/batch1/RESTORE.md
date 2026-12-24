# 雲端保全批次 1：還原方法（資料組，2026-12-25）

內容：研究中心自己的產出 125 檔、86.6 MB，原在工作階段暫存區
/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/。

分 8 組：k8、k8cmp、k8re（R2008 獨立複核輸出）、r2008（演練結果 dry_keep 與名單 lists）、s158_trial、replay_pack（不含第三方與官方副本）、outs（7 組確認題重播輸出）、n04_logs。

不含：第三方或官方下載檔的副本，共 6 檔（見 agents/data_ops/PRESERVE_BATCH1_MANIFEST_DRAFT.tsv 的「不放」列）。要用時，依那裡的說明從倉庫內檔重建或核對。

還原步驟：
1. `sha256sum -c SHA256SUMS`（在本資料夾）。
2. 每組：`cat <組>.tar.gz.part* > <組>.tar.gz`，再用 MANIFEST.csv 的 tar_gz_sha256 核雜湊。
3. `mkdir -p <目標根目錄> && tar -xzf <組>.tar.gz -C <目標根目錄>`。原根目錄見 MANIFEST.csv 的 source_root；tar 內路徑相對於這個根。
4. 在目標根目錄跑 `sha256sum -c <本資料夾>/FILES.sha256`，125 列都要 OK。

製作方式：
- `tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner --format=gnu -cf - -T <清單> | gzip -n -9`，再 `split -b 4500000 -d -a 3`。
- 每個分割檔都 < 5 MB。
