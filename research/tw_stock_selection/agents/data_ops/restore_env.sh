#!/usr/bin/env bash
# 轉接：還原程式的正本在研究中心根目錄 research/tw_stock_selection/restore_env.sh（D-433）；排程文字曾寫成這個路徑。
exec bash "$(cd "$(dirname "$0")/../.." && pwd)/restore_env.sh" "$@"
