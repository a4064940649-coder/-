#!/bin/bash
# 只在這支程式眼中把三個延伸檔掛到原路徑（D-436 ③；做法＝agents/mon_gov07c/MON_MIX05_INPUT_PATH.txt 第三節）。原檔不動，其他程式看不到。
# 用法：mount_run.sh <營收延伸檔> <處置延伸檔> <交易日延伸檔> -- <指令…>
# 三個都掛上、雜湊等於延伸檔才會執行；跑完核原檔雜湊沒變。結束碼＝指令的結束碼；90＝參數錯、91＝掛載沒成功、92＝原檔變了。
set -u
[ $# -ge 5 ] && [ "$4" = "--" ] || { echo "用法：$0 營收 處置 交易日 -- 指令"; exit 90; }
R=/home/user/-/research/tw_stock_selection
export SRC1="$(readlink -f "$1")" SRC2="$(readlink -f "$2")" SRC3="$(readlink -f "$3")"; shift 4
export DST1=/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv DST2=$R/raw/ext_ownership/upstream_tsd/data/meta/disposal.csv.gz DST3=$R/raw/ext_ownership/trading_days.txt
before=$(sha256sum "$DST1" "$DST2" "$DST3") || exit 90
unshare -m bash -c '
  for i in 1 2 3; do s=SRC$i; d=DST$i
    mount --bind "${!s}" "${!d}" && mount -o remount,ro,bind "${!d}" || exit 91
    a=$(sha256sum < "${!s}"); b=$(sha256sum < "${!d}"); [ "$a" = "$b" ] || exit 91
    echo "[掛載] ${!d} ← ${b:0:12}"
  done
  exec "$@"' _ "$@"
rc=$?
[ "$before" = "$(sha256sum "$DST1" "$DST2" "$DST3")" ] || { echo "[錯] 原檔變了"; exit 92; }
echo "[原檔未變] $(echo "$before" | cut -c1-12 | tr '\n' ' ')；指令結束碼 $rc"; exit $rc
