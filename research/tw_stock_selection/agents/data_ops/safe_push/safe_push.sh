#!/bin/bash
# 推送被拒、工作目錄又有別人未提交（或本來就不提交）的檔時的備用做法（D-520；稽核部核過才可用）。
# 用法：bash safe_push.sh [--dry-run]        在倉庫裡任何資料夾執行。平常先直接 git push，被拒才用這支。
# 做什麼：
#   1. 抓遠端這個分支的最新版（只抓這一支）。
#   2. 在 git 的物件庫裡，把本機還沒推的提交一個一個接到遠端最新版後面。**不碰工作目錄、不碰暫存區、不用 stash**，所以不必另開資料夾。
#   3. 推上去（不用 force）。
#   4. 把本機分支移到同一版：git reset --keep，只更新遠端改過的檔；那些檔若有未提交的修改，git 會整個拒絕、一個檔都不動。
# 結束碼：0 全部完成；1 停，什麼都沒推、沒動（印原因）；2 推了 3 次還是被拒，本機沒動；3 已推上去，但本機分支還沒移，或移的瞬間有人提交（立刻報總監，照印的原因處理）。
set -u; export GIT_NO_LAZY_FETCH=1 LC_ALL=C.UTF-8
G="git -c gc.auto=0 -c maintenance.auto=false -c rebase.autoStash=false"; DRY=0; [ "${1:-}" = --dry-run ] && DRY=1
die(){ echo "停：$2"; exit "$1"; }
cd "$($G rev-parse --show-toplevel)" || exit 1
B=$($G symbolic-ref --short -q HEAD) || die 1 "現在不在分支上"
[ -e "$($G rev-parse --git-path rebase-merge)" ] || [ -e "$($G rev-parse --git-path rebase-apply)" ] || [ -e "$($G rev-parse --git-path MERGE_HEAD)" ] && die 1 "有做到一半的 rebase 或 merge"
SIGN=(); [ "$($G config --bool commit.gpgsign)" = true ] && SIGN=(-S)
for TRY in 1 2 3; do
  $G fetch -q --no-tags origin "+refs/heads/$B:refs/remotes/origin/$B" || die 1 "連不上遠端"
  OLD=$($G rev-parse HEAD); R=$($G rev-parse "refs/remotes/origin/$B")
  if [ "$OLD" = "$R" ]; then echo "已經和遠端相同，不用推"; exit 0; fi
  if $G merge-base --is-ancestor "$R" "$OLD"; then NEW=$OLD; echo "遠端沒有新東西，直接推"
  else
    BASE=$($G merge-base "$OLD" "$R") || die 1 "找不到共同的版本（歷史太短）"
    [ -z "$($G rev-list --merges "$BASE..$OLD")" ] || die 1 "本機有合併提交"
    NEW=$R; N=0; K=0
    for C in $($G rev-list --reverse "$BASE..$OLD"); do
      T=$($G merge-tree --write-tree --merge-base="$C^" "$NEW" "$C" 2>/dev/null) || die 1 "提交 ${C:0:9} 和遠端衝突，要人處理"
      T=${T%%$'\n'*}
      if [ "$T" = "$($G rev-parse "$NEW^{tree}")" ]; then K=$((K+1)); continue; fi      # 遠端已經有同樣內容
      NEW=$($G log -1 --format=%B "$C" | GIT_AUTHOR_NAME="$($G log -1 --format=%an "$C")" GIT_AUTHOR_EMAIL="$($G log -1 --format=%ae "$C")" GIT_AUTHOR_DATE="$($G log -1 --format=%aI "$C")" \
        $G commit-tree "$T" -p "$NEW" ${SIGN[@]+"${SIGN[@]}"}) || die 1 "建不出提交 ${C:0:9}"
      N=$((N+1))
    done
    echo "接好了：$N 個提交接到遠端 ${R:0:9} 後面，略過 $K 個遠端已有的"
  fi
  [ $DRY = 1 ] && { echo "只試不推：會推 ${NEW:0:9}"; exit 0; }
  if $G push -q origin "$NEW:refs/heads/$B" 2>/dev/null; then
    [ "$NEW" = "$OLD" ] && { echo "推送完成"; exit 0; }
    [ "$($G rev-parse HEAD)" = "$OLD" ] || die 3 "已推上去；剛好有人又提交，本機分支先不移，等一下再跑一次這支"
    while IFS= read -r -d "" F; do [ ! -e "$F" ] || die 3 "已推上去；遠端新增的 $F 本機已有同名檔（可能是被忽略的檔），本機分支沒有移、檔案沒有動"; done < <($G diff --no-renames --name-only -z --diff-filter=A "$OLD" "$NEW")
    E=$($G reset -q --keep "$NEW" 2>&1) || die 3 "已推上去；遠端改過的檔本機有未提交的修改，本機分支沒有移、檔案沒有動：$(echo "$E" | head -1 | cut -c1-160)"
    [ "$($G rev-parse ORIG_HEAD)" = "$OLD" ] || die 3 "已推上去；移本機分支的瞬間有人提交，那個提交 $($G rev-parse --short=9 ORIG_HEAD) 已不在分支上，檔案也退回了，立刻報總監救回"
    echo "推送完成，本機分支已移到 ${NEW:0:9}（移之前是 ${OLD:0:9}）"; exit 0
  fi
  echo "第 $TRY 次又被拒，重來"
done
die 2 "推了 3 次都被拒，本機沒有動"
