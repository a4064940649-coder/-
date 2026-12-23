#!/usr/bin/env bash
# 上線腳本（D-318；MON_SITE_PX_REVIEW.txt W1）。資料組只寫、不執行；由總監執行。
# 用法：bash xq_scripts/site/draft_20y/limits_20261224/GOLIVE.sh          ← 只檢查、不複製（預設）
#       bash xq_scripts/site/draft_20y/limits_20261224/GOLIVE.sh --apply  ← 檢查全過才複製，複製後跑 P2
# 步驟：
#   1. HASHES.txt 列的 8 個檔，線上原檔的 sha256 必須等於「線上原檔」欄；
#   2. 暫存新檔的 sha256 必須等於「暫存新檔」欄；
#   3. 兩關全過才逐檔複製，而且只複製這 8 個檔，不整個資料夾複製；
#   4. 跑 P2（check_limits_live.py），必須 54／54 通過；
#   任一步不符就停，結束碼非 0。
# 注意：網站內容存在網站資料庫（D-166）。本腳本只換本機檔；資料庫要另外以同一批更新 index.html 與 longrun，更新前先確認資料庫現版等於原檔雜湊，更新後取回比雜湊。
set -euo pipefail
ST="$(cd "$(dirname "$0")" && pwd)"
XQ="$(cd "$ST/../../.." && pwd)"          # xq_scripts/
APPLY=0; [ "${1:-}" = "--apply" ] && APPLY=1
n=0; bad=0
while IFS=$'\t' read -r rel old new; do
  [ "$rel" = "檔案" ] && continue
  n=$((n+1))
  live=$(sha256sum "$XQ/$rel" | cut -c1-64); stg=$(sha256sum "$ST/$rel" | cut -c1-64)
  if [ "$live" != "$old" ]; then echo "停：線上原檔 $rel 的 sha256 $live 不等於 $old"; bad=1; fi
  if [ "$stg" != "$new" ]; then echo "停：暫存新檔 $rel 的 sha256 $stg 不等於 $new"; bad=1; fi
done < "$ST/HASHES.txt"
[ "$n" -eq 8 ] || { echo "停：HASHES.txt 不是 8 個檔（$n）"; exit 2; }
[ "$bad" -eq 0 ] || exit 1
echo "8 個檔的線上原檔與暫存新檔雜湊全部相符。"
if [ "$APPLY" -ne 1 ]; then echo "只檢查（未加 --apply），沒有複製。"; exit 0; fi
while IFS=$'\t' read -r rel old new; do
  [ "$rel" = "檔案" ] && continue
  cp "$ST/$rel" "$XQ/$rel"; echo "已複製 $rel"
  [ "$(sha256sum "$XQ/$rel" | cut -c1-64)" = "$new" ] || { echo "停：複製後 $rel 雜湊不符"; exit 1; }
done < "$ST/HASHES.txt"
python3 -I -B "$XQ/site/draft_20y/check_limits_live.py" "$XQ/site/index.html" "$XQ/site/data/longrun.json" | tail -1
python3 -I -B "$XQ/site/draft_20y/check_limits_live.py" "$XQ/site/index.html" "$XQ/site/data/longrun.json" > /dev/null || { echo "停：P2 沒有 54／54 通過"; exit 1; }
echo "完成：8 個檔已換，P2 54／54 通過。網站資料庫要另行更新並取回核雜湊。"
