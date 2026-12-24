#!/bin/bash
# 資料組 D-363 ②：夜間空檔（台北 23:45～06:20）逐資料夾核對 SHA256SUMS。一次一個資料夾、nice 19、ionice 閒置級；只讀，不做 git 操作。
# 用法：bash night_verify_20261225.sh <輸出資料夾>（預設本工作階段 scratchpad/night_verify）；跑到 06:15 還沒完就停在當前資料夾之後。
set -u
RS=/home/user/-/research/tw_stock_selection
OUT=${1:-/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/night_verify}
mkdir -p "$OUT"
DIRS="raw/twse_reduce raw/twt49u raw/e50_tr_official raw/revenue_strategy raw/oddlot_intraday_twse raw/tsd_extra_rev raw/tsd_extra_inc
agents/data_ops/dataver agents/industry/delist_reason agents/c4d/disp_pipeline raw/official raw/ext_tpex_hist raw/tsd_extra_new
raw/ext_macro_vintage raw/tsd_extra raw/ext_ownership raw/ext_taifex"
for d in $DIRS; do
  hm=$(TZ=Asia/Taipei date +%H%M)
  if [ "$hm" -ge 0615 ] && [ "$hm" -lt 2345 ]; then echo "STOP $hm（超出夜間空檔）"; break; fi
  n=$(echo "$d" | tr '/' '_')
  echo "$(TZ=Asia/Taipei date +%H:%M:%S) $d"
  nice -n 19 ionice -c3 python3 -I -B "$RS/agents/data_ops/verify_sha256sums.py" "$RS/$d" "$OUT/$n.json"
  echo "rc=$?"
done 2>&1 | tee -a "$OUT/night_verify.log"
