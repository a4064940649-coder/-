#!/bin/bash
# 月份完成紀錄試跑（D-539 ③(c)）：在歷史完整的那一份倉庫跑，不加 --official，所以不寫鏈檔、不寫正式輸出。
# 畫面整個丟掉；輸出寫到暫存檔，由 show_status.py 只印起算月、異常記號、各月狀態，印完就刪。
# 用法：bash dry_run.sh [完整倉庫，預設 /home/user/g8_full/repo]。兩次之間隔 1 小時以上（GitHub 每小時有次數上限）。
set -u; umask 077; unset GIT_NO_LAZY_FETCH                    # 這一份不含檔案內容歷史，要能補抓
R=${1:-/home/user/g8_full/repo}; H=$(cd "$(dirname "$0")" && pwd); E=research/tw_stock_selection/agents/o_g8p2a_protocol_addendum
cd "$R" || exit 1
[ "$(git rev-parse --is-shallow-repository)" = false ] || { echo "停：倉庫歷史不完整"; exit 1; }
[ -z "$(git status --porcelain)" ] || { echo "停：這一份有改動"; exit 1; }
T=$(mktemp -d) || exit 1; trap 'rm -rf "$T"' EXIT
S=$(date +%s); python3 -I -B $E/g8_evaluate_v2a.py status --quiet --out "$T/o.json" >/dev/null 2>&1; echo "試跑程式結束碼 $?，$(( $(date +%s) - S )) 秒"
python3 -I -B "$H/show_status.py" "$T/o.json"; C=$?
[ -z "$(git status --porcelain)" ] && echo "倉庫沒有被改動" || { echo "停：試跑改動了倉庫"; C=1; }
exit $C
