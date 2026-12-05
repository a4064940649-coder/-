#!/bin/bash
# S131 資料收集：從既有上游倉庫（jb7k6295r7-bot/tw-stock-data 的 blob:none 部分複製）用 git show 讀出籌碼／持股相關檔，
# 原樣 gzip 存到 upstream_tsd/<上游路徑>.gz（parquet 不壓）。可重跑：已存在的檔跳過。只讀上游倉庫，不改它。
# 用法：bash fetch_upstream.sh <上游倉庫路徑>
set -u
T="${1:?上游倉庫路徑}"
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$HERE/upstream_tsd"
PAT='^data/meta/(foreign_holding|insider_holding|insider_monthly|insider_predeclare|seo_cb_events|placement_detail|takeover_events|mops_ezsearch)/|^data/meta/(attention|disposal|treasury_buyback|margin_membership|tdcc_level|tdcc_levels|_tdcc_weeks_low|_tdcc_probe|_sbl_probe|_broker_probe|_bsr_probe|stocks|delisted|suspend|suspend_twse|halt_spans|longhalt)\.(csv|txt)$|^data/mops/news/|^data/tdcc/|^data/tdcc_hist/|^data/stocks_margin/_(built\.json|index\.csv)$'
REV=$(git -C "$T" rev-parse HEAD)
echo "$REV" > "$HERE/upstream_HEAD.txt"
GIT_NO_LAZY_FETCH=1 git -C "$T" ls-tree -r --name-only HEAD | grep -E "$PAT" > "$HERE/upstream_filelist.txt"
n=0; fail=0
while IFS= read -r p; do
  case "$p" in *.parquet) o="$OUT/$p";; *) o="$OUT/$p.gz";; esac
  [ -s "$o" ] && continue
  mkdir -p "$(dirname "$o")"
  if [ "${p##*.}" = parquet ]; then
    git -C "$T" -c gc.auto=0 show "HEAD:$p" > "$o.tmp" 2>/dev/null
  else
    git -C "$T" -c gc.auto=0 show "HEAD:$p" 2>/dev/null | gzip -n > "$o.tmp"
  fi
  if [ "${PIPESTATUS[0]}" -ne 0 ]; then echo "FAIL $p"; fail=$((fail+1)); rm -f "$o.tmp"; continue; fi
  mv "$o.tmp" "$o"; n=$((n+1))
done < "$HERE/upstream_filelist.txt"
echo "new=$n fail=$fail total=$(wc -l < "$HERE/upstream_filelist.txt")"
