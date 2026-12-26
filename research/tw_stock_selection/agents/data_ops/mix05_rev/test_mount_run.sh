#!/bin/bash
# mount_run.sh 的測試；輸出只到暫存區。用法：bash test_mount_run.sh <營收延伸檔> <處置延伸檔>
D=$(cd "$(dirname "$0")" && pwd); M=$D/mount_run.sh; RS=$(cd $D/../../.. && pwd); W=$(mktemp -d); ok=0; bad=0; Z=$(printf '0%.0s' $(seq 64))
at() { echo "$1@$(sha256sum < "$1" | cut -c1-64)"; }
A=$(at "$1"); B=$(at "$2"); PD=$RS/raw/ext_ownership/trading_days.txt; PR=/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv; C=$(at $PD)
t() { # 名稱 預期結束碼 要出現的字 是否應執行(1/0) 指令…
  local name=$1 rc=$2 word=$3 run=$4; shift 4; rm -f $W/ran; local o; o=$("$@" 2>&1); local r=$?; local e=0; [ -e $W/ran ] && e=1
  if [ $r = $rc ] && [[ "$o" == *"$word"* ]] && [ $e = $run ]; then ok=$((ok+1)); echo "過 $name"; else bad=$((bad+1)); echo "不過 $name：結束碼 $r 執行 $e｜$o"; fi; }
T="touch $W/ran"
t 沒寫模式 90 list 0 $M $A $B -- $T
t days模式已取消 90 "不得掛載" 0 $M days $C -- $T
t 正常_交易日仍是原檔 0 "交易日清單沒有掛" 1 $M list $A $B -- bash -c "$T; tail -1 $PD | grep -q 2026-12-03 && tail -1 $PR | grep -q ^2026-11"
t 多給交易日清單 90 "要剛好 2 個檔" 0 $M list $A $B $C -- $T
t 漏一個檔 90 "要剛好 2 個檔" 0 $M list $A -- $T
t 沒給雜湊 90 "全碼" 0 $M list "$1" $B -- $T
t 雜湊不符 93 "不同" 0 $M list "$1@$Z" $B -- $T
t 找不到檔 93 "找不到" 0 $M list "/nonexist@$Z" $B -- $T
t 營收給原檔 93 "給的是原檔" 0 $M list $(at $PR) $B -- $T
sed '2s/.*/x/' "$1" > $W/x.csv; t 前段不同 93 "前段" 0 $M list $(at $W/x.csv) $B -- $T
t 順序放錯 93 "" 0 $M list $B $A -- $T
t 沒有指令 90 "缺少" 0 $M list $A $B
t 掛上後不能寫 0 "" 1 $M list $A $B -- bash -c "$T; ! (echo x >> $PR) 2>/dev/null"
t 指令結束碼照傳 7 "指令結束碼 7" 1 $M list $A $B -- bash -c "$T; exit 7"
tail -1 $PR | grep -q ^2026-09 && { ok=$((ok+1)); echo 過 外面仍是原檔; } || { bad=$((bad+1)); echo 不過 外面仍是原檔; }
rm -rf $W; echo "$ok 過、$bad 不過"; [ $bad = 0 ]
