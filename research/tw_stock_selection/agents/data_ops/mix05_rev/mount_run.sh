#!/bin/bash
# 只在這支程式眼中把延伸檔掛到原路徑（做法：agents/mon_gov07c/MON_MIX05_INPUT_PATH.txt 第三節；條件：governance/MIX05_MOUNT_OPINION.txt 第三節）。
# 原檔不動，其他程式看不到。ERRATA 寫入前只准用在測試模式。模式一定要寫明，檔案數與模式不符就停：
#   mount_run.sh days <交易日延伸檔>@<sha256 全碼> -- <指令…>                         只掛交易日清單（12-31 首判、01-04 執行列）
#   mount_run.sh list <營收>@<sha256> <處置>@<sha256> <交易日>@<sha256> -- <指令…>    三個都掛（名單的登錄、驗收、產生）
# 執行前核：原檔是登記雜湊、延伸檔是所給雜湊、營收與交易日清單的前段和原檔逐位元組相同、不是把原檔當延伸檔。跑完再核原檔。
# 結束碼＝指令的結束碼；90＝參數或模式錯、91＝掛載沒成功、92＝原檔不是登記值或跑完變了、93＝延伸檔雜湊或內容不符。後四種都沒有執行指令（92 在跑完才發現者除外，會寫明）。
set -u
R=/home/user/-/research/tw_stock_selection
P_REV=/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv; H_REV=02657e7c415783020f16255d42f66b0d40d69823fa294113557be6f4584a3898
P_DIS=$R/raw/ext_ownership/upstream_tsd/data/meta/disposal.csv.gz; H_DIS=448dd1dda4b7992d25672ed6974138f2bc424240f058cf81bc25067411e93e8d
P_DAY=$R/raw/ext_ownership/trading_days.txt; H_DAY=eb1b083c4bcda7b30398651bc9fd34e302c7095360e05ae7acdd6a14035e1738
die() { echo "[停] $2"; exit "$1"; }
h() { sha256sum < "$1" | cut -c1-64; }
orig() { [ "$(h $P_REV)" = $H_REV ] && [ "$(h $P_DIS)" = $H_DIS ] && [ "$(h $P_DAY)" = $H_DAY ]; }
mode=${1:-}; shift || true
case "$mode" in
  days) names=(交易日清單); dst=("$P_DAY"); reg=($H_DAY); pre=(1);;
  list) names=(營收 處置名單 交易日清單); dst=("$P_REV" "$P_DIS" "$P_DAY"); reg=($H_REV $H_DIS $H_DAY); pre=(1 0 1);;
  *) die 90 "第一個參數要寫模式：days（只掛交易日清單）或 list（三個都掛）";;
esac
n=${#names[@]}; files=()
while [ $# -gt 0 ] && [ "$1" != "--" ]; do files+=("$1"); shift; done
[ "${1:-}" = "--" ] && [ $# -ge 2 ] || die 90 "缺少 -- 或後面的指令"
shift
[ ${#files[@]} -eq $n ] || die 90 "$mode 模式要剛好 $n 個檔（${names[*]}），給了 ${#files[@]} 個"
orig || die 92 "原檔不是登記雜湊，沒有執行"
args=()
for i in $(seq 0 $((n - 1))); do
  f=${files[$i]%@*}; want=${files[$i]##*@}
  [[ "$want" =~ ^[0-9a-f]{64}$ ]] || die 90 "${names[$i]}：要寫成 檔案@sha256 全碼"
  [ -f "$f" ] || die 93 "${names[$i]}：找不到 $f"
  [ "$want" != "${reg[$i]}" ] || die 93 "${names[$i]}：給的是原檔，不是延伸檔"
  [ "$(h "$f")" = "$want" ] || die 93 "${names[$i]}：檔案雜湊和所給的不同"
  if [ "${pre[$i]}" = 1 ]; then cmp -s -n "$(stat -c %s "${dst[$i]}")" "$f" "${dst[$i]}" || die 93 "${names[$i]}：前段和原檔不同"; fi
  args+=("$(readlink -f "$f")" "${dst[$i]}" "$want" "${names[$i]}")
done
echo "[模式 $mode] 掛 $n 個檔：${names[*]}"; [ "$mode" = days ] && echo "[注意] 營收與處置名單沒有掛，程式讀到的是原檔"
flag=$(mktemp); rm -f "$flag"
unshare -m bash -c '
  n=$1; flag=$2; shift 2
  for i in $(seq 1 $n); do
    mount --bind "$1" "$2" && mount -o remount,ro,bind "$2" && [ "$(sha256sum < "$2" | cut -c1-64)" = "$3" ] || exit 91
    echo "[掛載] $4 ${3:0:12} → $2"; shift 4
  done
  : > "$flag"; exec "$@"' _ $n "$flag" "${args[@]}" "$@"
rc=$?
if [ -e "$flag" ]; then rm -f "$flag"; else die 91 "掛載沒成功，沒有執行"; fi
orig || die 92 "指令跑完後原檔變了（指令結束碼 $rc）"
echo "[原檔未變] ${H_REV:0:12} ${H_DIS:0:12} ${H_DAY:0:12}；指令結束碼 $rc"; exit $rc
