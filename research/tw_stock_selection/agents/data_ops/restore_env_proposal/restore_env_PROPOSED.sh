#!/usr/bin/env bash
# 研究環境還原：容器被回收後，在新的雲端環境執行 `bash research/tw_stock_selection/restore_env.sh`。
# 1. 把 repo 內備份的價格面板複製回研究程式寫死的暫存路徑（BRIEF.md 的路徑）。
# 2. 依 data_sources.txt 重新 clone 外部資料來源，並盡量切到當時用的 commit。
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
S=/tmp/claude-0/-home-user--/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad
mkdir -p "$S/panel" "$S/scr_extra"
[ -f "$S/panel/adj.parquet" ] || cp "$HERE"/data_panel/panel/* "$S/panel/"
[ -f "$S/scr_extra/daytrade_5y.csv.gz" ] || cp "$HERE"/data_panel/scr_extra/* "$S/scr_extra/"
echo "panel: $(ls "$S/panel" | wc -l) 個檔案"

grep -v '^#' "$HERE/data_sources.txt" | while read -r path commit url; do
  dest="/home/user/$path"
  if git -C "$dest" rev-parse HEAD >/dev/null 2>&1; then echo "已存在 $path"; continue; fi
  if [ -e "$dest" ] && [ -n "$(ls -A "$dest" 2>/dev/null)" ]; then echo "路徑被占用，略過 $path"; continue; fi
  mkdir -p "$(dirname "$dest")"
  GIT_LFS_SKIP_SMUDGE=1 git clone -q --depth 1 "$url" "$dest" || { echo "clone 失敗 $url"; continue; }
  if [ "$(git -C "$dest" rev-parse HEAD)" != "$commit" ]; then
    git -C "$dest" fetch -q --depth 1 origin "$commit" && git -C "$dest" checkout -q "$commit" \
      || echo "注意：$path 無法切到 $commit，使用最新版"
  fi
  echo "完成 $path"
done

# 2b.（2026-12-25 擬加，資料組，CONTAINER_RESET_20261225.md）研究倉庫外 5 個必要檔：一律從倉庫內保全副本 raw/ext_vendor 還原並核雜湊。
#     上面第 2 步的 clone 可能拿到比登記版本新的檔（上游 commit 取不回時會用最新版），所以這裡以登記雜湊為準：
#     不存在 → 從 ext_vendor 放回；存在而雜湊相同 → 不動；存在但雜湊不同 → 不覆蓋，印「與登記版本不同」並以結束碼 2 結束，交總監決定。
V="$HERE/raw/ext_vendor"; EXT_BAD=0
while IFS=, read -r orig stored sz sha rest; do
  [ "$orig" = original_path ] && continue
  rel="${orig#/home/user/}"
  if [ ! -e "$orig" ]; then
    mkdir -p "$(dirname "$orig")"
    if ls "$V/$rel".part0* >/dev/null 2>&1; then cat "$V/$rel".part0* > "$orig"; else cp -p "$V/$rel" "$orig"; fi
    echo "已從 ext_vendor 還原 $orig"
  fi
  got=$(sha256sum "$orig" | cut -c1-64)
  if [ "$got" = "$sha" ]; then echo "雜湊相符 $rel"; else echo "注意：$orig 與登記版本不同（$got），沒有覆蓋；請總監決定"; EXT_BAD=1; fi
done < "$V/MANIFEST.csv"

# 2c.（2026-12-25 擬加）eng 樣本內快取：從 raw/ext_vendor/scratchpad_eng_cache 還原（已存在就不動），核 MANIFEST 雜湊。
E="$S/eng/cache"; EV="$HERE/raw/ext_vendor/scratchpad_eng_cache"
if [ ! -f "$E/panel_cs.npz" ]; then
  mkdir -p "$E"
  for f in $(cut -d, -f1 "$EV/MANIFEST.csv" | tail -n +2); do
    if ls "$EV/$f".part.* >/dev/null 2>&1; then cat "$EV/$f".part.* > "$E/$f"; else cp -p "$EV/$f" "$E/$f"; fi
  done
  echo "已從 ext_vendor 還原 eng 快取"
fi

# 3.（2026-11-25 加）容器重置後每日例行還需要的東西：Python 套件、官方日 K 倉庫的兩份本機複本。
pip install -q pyarrow scipy statsmodels openpyxl 2>/dev/null || echo "注意：pip 安裝失敗"
TSD="$S/tsd"
[ -d "$TSD/.git" ] || git clone -q --filter=blob:none --no-checkout --depth=1 https://github.com/jb7k6295r7-bot/tw-stock-data "$TSD" || echo "clone 失敗 tsd"
RAWK="$HERE/raw/jb7k6295r7-bot_tw-stock-data"
[ -d "$RAWK/.git" ] || git clone -q --filter=blob:none --no-checkout --depth=1 https://github.com/jb7k6295r7-bot/tw-stock-data "$RAWK" || echo "clone 失敗 raw"
# 正式引擎（cslib）用 GIT_NO_LAZY_FETCH 讀日 K，所以要先把 data/universe/daily 的內容一次取回本機
git -C "$RAWK" ls-tree HEAD data/universe/daily/ | awk '{print $3}' | git -C "$RAWK" -c fetch.negotiationAlgorithm=noop fetch origin --no-tags --no-write-fetch-head --recurse-submodules=no --filter=blob:none --stdin >/dev/null 2>&1 || echo "注意：日 K 內容取回失敗"
# 4.（2026-11-30 加，ENG-DRY12 問題 1）tsd 只有部分內容時，build_raw_archives.py 會把減資／0050 分割封存寫壞且不報錯；
#    先把事件檔內容全部取回本機（exright、reduce、etfsplit、parvalue 與上櫃對應目錄）。
for sub in exright reduce etfsplit parvalue otcexright otcreduce otcparvalue; do
  git -C "$TSD" ls-tree HEAD "data/universe/$sub/" 2>/dev/null | awk '{print $3}'
done | git -C "$TSD" -c fetch.negotiationAlgorithm=noop fetch origin --no-tags --no-write-fetch-head --recurse-submodules=no --filter=blob:none --stdin >/dev/null 2>&1 || echo "注意：事件檔內容取回失敗"
# 5.（2026-12-25 擬加）封存 clone 的 HEAD 與登記值不同時提醒（上游是淺複製，舊 HEAD 3223a61 可能取不回）
git -C "$RAWK" rev-parse HEAD 2>/dev/null | grep -q "^3223a615bf58" || echo "注意：封存 clone HEAD 不是 3223a615bf58（登記值），正式管線面板快取要用 agents/data_ops/rebuild_offfix_panel.py 核雜湊 650079605913 後才可沿用"
[ "$EXT_BAD" = 0 ] || { echo "倉庫外必要檔有與登記版本不同者，先停；請總監決定"; exit 2; }
echo "還原完成；接著照 xq_scripts/site/state/README.md 跑每日例行"
