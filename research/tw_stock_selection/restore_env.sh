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

# （2026-12-25 改，MON_RESTORE_ENV_REVIEW 必改 3）略過、clone 失敗、切不到登記 commit 的都記進 INCOMPLETE，最後列出。
#  用 done < <(...) 而不是管線，變數才留得住。
INCOMPLETE=(); PARTIAL=()
while read -r path commit url; do
  [ -z "$path" ] && continue
  dest="/home/user/$path"
  if git -C "$dest" rev-parse HEAD >/dev/null 2>&1; then echo "已存在 $path"; continue; fi
  if [ -e "$dest" ] && [ -n "$(ls -A "$dest" 2>/dev/null)" ]; then echo "路徑被占用，略過 $path"; INCOMPLETE+=("$path（資料夾已有檔但不是 git 倉庫，整個倉庫沒有抓）"); continue; fi
  mkdir -p "$(dirname "$dest")"
  GIT_LFS_SKIP_SMUDGE=1 git clone -q --depth 1 "$url" "$dest" || { echo "clone 失敗 $url"; INCOMPLETE+=("$path（clone 失敗）"); continue; }
  if [ "$(git -C "$dest" rev-parse HEAD)" != "$commit" ]; then
    git -C "$dest" fetch -q --depth 1 origin "$commit" && git -C "$dest" checkout -q "$commit" \
      || { echo "注意：$path 無法切到 $commit，使用最新版"; INCOMPLETE+=("$path（不是登記版本 ${commit:0:12}，用的是最新版）"); }
  fi
  echo "完成 $path"
done < <(grep -v '^#' "$HERE/data_sources.txt")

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

# 2c.（2026-12-25 擬加；同日依 MON_RESTORE_ENV_REVIEW 必改 1 改為逐檔核雜湊）eng 樣本內快取：從 raw/ext_vendor/scratchpad_eng_cache 還原。
#     三個檔逐一處理，做法同 2b：不在 → 先寫 .tmp，雜湊對了才改名；已在 → 核雜湊，不符就不覆蓋、記 EXT_BAD=1。
#     拷到一半的壞檔、少一個小檔都會被抓到。
E="$S/eng/cache"; EV="$HERE/raw/ext_vendor/scratchpad_eng_cache"; mkdir -p "$E"
while IFS=, read -r f bytes sha parts; do
  [ "$f" = file ] && continue
  if [ ! -e "$E/$f" ]; then
    if ls "$EV/$f".part.* >/dev/null 2>&1; then cat "$EV/$f".part.* > "$E/$f.tmp"; else cp -p "$EV/$f" "$E/$f.tmp"; fi
    if [ "$(sha256sum "$E/$f.tmp" | cut -c1-64)" = "$sha" ]; then mv "$E/$f.tmp" "$E/$f"; echo "已從 ext_vendor 還原 eng 快取 $f（雜湊相符）"
    else rm -f "$E/$f.tmp"; echo "注意：eng 快取 $f 還原後雜湊不符，沒有放回；請總監決定"; EXT_BAD=1; fi
  else
    got=$(sha256sum "$E/$f" | cut -c1-64)
    if [ "$got" = "$sha" ]; then echo "雜湊相符 eng/cache/$f"; else echo "注意：$E/$f 與登記雜湊不同（$got），沒有覆蓋；請總監決定"; EXT_BAD=1; fi
  fi
done < "$EV/MANIFEST.csv"

# 3.（2026-11-25 加）容器重置後每日例行還需要的東西：Python 套件、官方日 K 倉庫的兩份本機複本。
pip install -q pyarrow scipy statsmodels openpyxl 2>/dev/null || { echo "注意：pip 安裝失敗"; PARTIAL+=("pip 套件"); }
TSD="$S/tsd"
[ -d "$TSD/.git" ] || git clone -q --filter=blob:none --no-checkout --depth=1 https://github.com/jb7k6295r7-bot/tw-stock-data "$TSD" || { echo "clone 失敗 tsd"; PARTIAL+=("官方日 K 暫存 clone $TSD"); }
RAWK="$HERE/raw/jb7k6295r7-bot_tw-stock-data"
[ -d "$RAWK/.git" ] || git clone -q --filter=blob:none --no-checkout --depth=1 https://github.com/jb7k6295r7-bot/tw-stock-data "$RAWK" || { echo "clone 失敗 raw"; PARTIAL+=("封存 clone $RAWK"); }
# 正式引擎（cslib）用 GIT_NO_LAZY_FETCH 讀日 K，所以要先把 data/universe/daily 的內容一次取回本機
git -C "$RAWK" ls-tree HEAD data/universe/daily/ | awk '{print $3}' | git -C "$RAWK" -c fetch.negotiationAlgorithm=noop fetch origin --no-tags --no-write-fetch-head --recurse-submodules=no --filter=blob:none --stdin >/dev/null 2>&1 || { echo "注意：日 K 內容取回失敗"; PARTIAL+=("封存 clone 的日 K 內容"); }
# 4.（2026-11-30 加，ENG-DRY12 問題 1）tsd 只有部分內容時，build_raw_archives.py 會把減資／0050 分割封存寫壞且不報錯；
#    先把事件檔內容全部取回本機（exright、reduce、etfsplit、parvalue 與上櫃對應目錄）。
for sub in exright reduce etfsplit parvalue otcexright otcreduce otcparvalue; do
  git -C "$TSD" ls-tree HEAD "data/universe/$sub/" 2>/dev/null | awk '{print $3}'
done | git -C "$TSD" -c fetch.negotiationAlgorithm=noop fetch origin --no-tags --no-write-fetch-head --recurse-submodules=no --filter=blob:none --stdin >/dev/null 2>&1 || { echo "注意：事件檔內容取回失敗"; PARTIAL+=("tsd 事件檔內容"); }
# 5.（2026-12-25 擬加；同日依 MON_RESTORE_ENV_REVIEW 必改 2 改寫）封存 clone 的舊 HEAD 3223a61 已取不回，所以這段**每次換機器一定會出現**，
#    不是異常提醒，而是每次換機器都要做的一步。
echo "必做（每次換機器都會出現）：封存 clone HEAD 現為 $(git -C "$RAWK" rev-parse --short=12 HEAD 2>/dev/null)，登記值 3223a615bf58 已取不回。"
echo "  請跑 python3 -I -B agents/data_ops/verify_offfix_panel_hash.py <新的輸出資料夾> 2026-11-24（資料夾必須還不存在），"
echo "  panel_cs.npz 650079605913、e50_ohlc.csv 2947eaebd94b 兩檔都相同（結束碼 0）才算歷史未變、正式管線面板快取可沿用。"
# 6.（2026-12-25 加，MON 建議 3）每日例行用哪一份日 K 倉庫
echo "每日例行（含 KY 示警）的 <tsd> 請用第 1 步更新過的那一份；本腳本建出的 $TSD 不含月營收補充檔（data/mops/revenue_hist），拿它跑 KY 示警會「檢查失敗」。"
# 7.（MON_RESTORE_ENV_REVIEW 必改 3）未完整還原的外部倉庫：明確列出，並列出引用它的舊研究資料夾（現在不補抓、不連網，由總監決定）
if [ ${#INCOMPLETE[@]} -gt 0 ]; then
  echo "未完整還原的外部倉庫（${#INCOMPLETE[@]} 個）："
  for x in "${INCOMPLETE[@]}"; do
    echo "  - $x"
    p="${x%%（*}"
    refs=$(grep -rl --include='*.py' --exclude-dir=live_tracking --exclude-dir=o_forward_infra_live --exclude-dir=forward --exclude-dir='NEW-06*' --exclude-dir=state -e "$p" "$HERE/agents" 2>/dev/null | sed "s|$HERE/agents/||" | cut -d/ -f1 | sort -u)
    nref=$(printf '%s\n' "$refs" | grep -c .)
    echo "    可能受影響的舊研究：程式引用此路徑的資料夾 $nref 個（含只讀第 2b 步已還原那幾個檔的，實際受影響的可能較少）；前 20 個："
    echo "      $(printf '%s\n' "$refs" | head -20 | tr '\n' ' ')"
  done
  echo "  正式管線與前推只用第 2b 步已核雜湊的 5 個檔，不受影響；重跑上列舊研究會失敗。要不要補抓請總監決定（要連網）。"
  PARTIAL+=("外部倉庫 ${#INCOMPLETE[@]} 個")
fi
[ "$EXT_BAD" = 0 ] || { echo "倉庫外必要檔或 eng 快取有與登記雜湊不同者，先停；請總監決定"; exit 2; }
if [ ${#PARTIAL[@]} -gt 0 ]; then echo "還原部分完成；未完成：${PARTIAL[*]}"; else echo "還原完成"; fi
# 8.（2026-12-26 加，D-430）帳戶檔不在版控裡，換機器後一定不見
echo "必做：帳戶檔（xq_scripts/site/state/owner/ 全部、data/guide.json、data/guide_orders.json）不在版控裡，先請總監從網站私人備份 private_backup/owner_state 還原並逐檔核 sha256。"
echo "  還原前不得跑 owner_orders.py、owner_fills.py、make_guide.py、make_monthly.py。這些檔不得提交（D-430）。"
echo "接著照 xq_scripts/site/state/README.md 跑每日例行"
