#!/bin/bash
# mount_run.sh 與 extend_days.py --prev 的測試；輸出只到暫存區。用法：bash test_mount_run.sh <營收延伸檔> <處置延伸檔> <交易日延伸檔（止日 2026-12-24）>
D=$(cd "$(dirname "$0")" && pwd); M=$D/mount_run.sh; RS=$(cd $D/../../.. && pwd); W=$(mktemp -d); ok=0; bad=0; Z=$(printf '0%.0s' $(seq 64))
at() { echo "$1@$(sha256sum < "$1" | cut -c1-64)"; }
A=$(at "$1"); B=$(at "$2"); C=$(at "$3"); PD=$RS/raw/ext_ownership/trading_days.txt; PR=/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv
t() { # 名稱 預期結束碼 要出現的字 是否應執行(1/0) 指令…
  local name=$1 rc=$2 word=$3 run=$4; shift 4; rm -f $W/ran; local o; o=$("$@" 2>&1); local r=$?; local e=0; [ -e $W/ran ] && e=1
  if [ $r = $rc ] && [[ "$o" == *"$word"* ]] && [ $e = $run ]; then ok=$((ok+1)); echo "過 $name"; else bad=$((bad+1)); echo "不過 $name：結束碼 $r 執行 $e｜$o"; fi; }
T="touch $W/ran"
t 沒寫模式 90 模式 0 $M $A $B $C -- $T
t days_正常 0 "營收與處置名單沒有掛" 1 $M days $C -- bash -c "$T; tail -1 $PD | grep -q 2026-12-24 && sha256sum $PR | grep -q ^02657e7c4157"
t list_正常 0 "掛 3 個檔" 1 $M list $A $B $C -- bash -c "$T; tail -1 $PD | grep -q 2026-12-24 && tail -1 $PR | grep -q ^2026-11"
t list_漏一個檔 90 "要剛好 3 個檔" 0 $M list $A $C -- $T
t list_只給交易日 90 "要剛好 3 個檔" 0 $M list $C -- $T
t days_多給檔 90 "要剛好 1 個檔" 0 $M days $A $B $C -- $T
t 沒給雜湊 90 "全碼" 0 $M days "$3" -- $T
t 雜湊不符 93 "不同" 0 $M days "$3@$Z" -- $T
t 找不到檔 93 "找不到" 0 $M days "/nonexist@$Z" -- $T
t 營收給原檔 93 "給的是原檔" 0 $M list $(at $PR) $B $C -- $T
sed '1s/.*/2015-01-06/' "$3" > $W/x.txt; t 前段不同 93 "前段" 0 $M days $(at $W/x.txt) -- $T
t 順序放錯 93 "" 0 $M list $C $B $A -- $T
t 沒有指令 90 "缺少" 0 $M days $C
t 掛上後不能寫 0 "" 1 $M days $C -- bash -c "$T; ! (echo x >> $PD) 2>/dev/null"
t 指令結束碼照傳 7 "指令結束碼 7" 1 $M days $C -- bash -c "$T; exit 7"
t 指令回91也照傳 91 "指令結束碼 91" 1 $M days $C -- bash -c "$T; exit 91"
[ "$(tail -1 $PD)" = 2026-12-03 ] && { ok=$((ok+1)); echo 過 外面仍是原檔; } || { bad=$((bad+1)); echo 不過 外面仍是原檔; }
X="python3 -I -B $D/extend_days.py"
$X --end 2026-12-22 --out $W/d1.txt >/dev/null; t 第二份接在第一份後 0 "已寫入" 0 $X --end 2026-12-24 --out $W/d2.txt --prev $W/d1.txt
t 前一份不是前段 1 "不是新檔的前段" 0 $X --end 2026-12-24 --out $W/d3.txt --prev $W/x.txt
t 不覆蓋舊檔 1 "已存在" 0 $X --end 2026-12-24 --out $W/d2.txt
rm -rf $W; echo "$ok 過、$bad 不過"; [ $bad = 0 ]
