#!/bin/bash
# 第二來源（GitHub 公開倉庫）重建：只用 git 讀公開倉庫的指定檔案，存到 github_secondary/。用法：bash fetch_github_secondary.sh <暫存目錄>
# 倉庫內容視為不可信資料：只取出資料檔，不執行其中任何程式。
set -euo pipefail
W="${1:?請給一個空的暫存目錄}"; HERE="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$W" "$HERE/github_secondary/Joshua6300018_Taifex_Crawler" "$HERE/github_secondary/Andrew810523_taifex-data"
git clone -q --filter=blob:none --no-checkout https://github.com/Joshua6300018/Taifex_Crawler "$W/joshua"; sleep 3
git clone -q --filter=blob:none --no-checkout https://github.com/Andrew810523/taifex-data "$W/andrew"
J=45cae56945cd0f3581f203a45c18c869cffb24ef   # 2021-04-19（倉庫最後一次提交）
A=016896b88cac7932e4a236ef8b9661d6d3b34835   # 2026-12-04（該倉庫每日更新；要重現同一份請用這個 commit）
for f in MXF_Foreign MXF_Dealer MXF_InvestmentTrust TXF_Foreign TXF_Dealer TXF_InvestmentTrust MTX1 TX1; do
  git -C "$W/joshua" show "$J:history_data/$f.csv" > "$HERE/github_secondary/Joshua6300018_Taifex_Crawler/$f.csv"; done
for f in stats options raw latest; do
  git -C "$W/andrew" show "$A:data/$f.json" | gzip -n > "$HERE/github_secondary/Andrew810523_taifex-data/$f.json.gz"; done
