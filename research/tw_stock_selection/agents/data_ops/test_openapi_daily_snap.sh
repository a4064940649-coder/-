#!/bin/bash
# openapi_daily_snap.sh（v3）的離線測試（不連網：用假 curl 回本機假資料；假 curl 每次被呼叫都記一行到 calls.log）。
# 用法：bash agents/data_ops/test_openapi_daily_snap.sh <暫存目錄>   （暫存目錄會被清空重建）
# 驗：①失敗只停該主機、其他主機照抓 ②櫃買除權息空陣列＝ok、0 列 ③月營收同內容＝dup、內容變了才存、前次存檔不在就不算 dup
#     ④200 的 WAF 頁、307＋WAF 頁、403 都改名 .rejected 留證、記 waf（W1）⑤curl 錯誤的殘檔刪除
#     ⑥沒有 Date 欄或 Date 不是 7 位數字 → invalid（W2）⑦同一台北日已停的主機，再跑也不發請求（執行鎖）
#     ⑫請求間隔 ≥3.2 秒（用未改間隔的原腳本實跑三發）
#     ⑧鎖被占用 → 結束碼 2、不發請求 ⑨端點名打錯 → 結束碼 2、不發請求 ⑩>5 MB 自動 gzip ⑪同名檔存在時拒跑、不刪既有檔
set -u
SRC=$(cd "$(dirname "$0")" && pwd)/openapi_daily_snap.sh
T=${1:?需要暫存目錄}; rm -rf "$T"; mkdir -p "$T/t/agents/data_ops" "$T/bin" "$T/fx" || exit 2
sed 's/sleep 4/sleep 0/' "$SRC" > "$T/t/agents/data_ops/openapi_daily_snap.sh"
export OPENAPI_SNAP_LOCK=$T/test.lock
good_fx(){
  echo '[{"Date":"1151222","SecuritiesCompanyCode":"1234"}]' > "$T/fx/tpex_mainboard_daily_close_quotes"
  echo '[]' > "$T/fx/tpex_exright_daily"
  echo '[{"Date":"1151222","Code":"2330"}]' > "$T/fx/STOCK_DAY_ALL"
  printf '\xef\xbb\xbf出表日期,資料年月,公司代號\n1151223,11511,1101\n' > "$T/fx/t187ap05_L.csv"
  printf '\xef\xbb\xbf出表日期,資料年月,公司代號\n1151223,11511,3105\n' > "$T/fx/t187ap05_O.csv"
}
good_fx
cat > "$T/bin/curl" <<'E'
#!/bin/bash
out=""; prev=""; for a in "$@"; do [ "$prev" = -o ] && out=$a; prev=$a; done; url="${@: -1}"; b=$(basename "$url")
echo "$(date +%s.%N) $url" >> "$CALLS"
mode=$(cat "$FXDIR/$b.mode" 2>/dev/null || echo 200)
case $mode in
  200) cp "$FXDIR/$b" "$out"; printf 200;;
  307waf) printf '<html>因為安全性考量，您所執行的頁面無法呈現 FOR SECURITY REASONS</html>' > "$out"; printf 307;;
  403) printf 'Forbidden' > "$out"; printf 403;;
  525) printf 'error code: 525' > "$out"; printf 525;;
  curlerr) printf 'partial' > "$out"; printf 000; exit 28;;
esac
E
chmod +x "$T/bin/curl"
cd "$T/t" || exit 2
export CALLS=$T/calls.log; : > "$CALLS"
run(){ FXDIR=$T/fx PATH=$T/bin:$PATH bash agents/data_ops/openapi_daily_snap.sh "$@" >/dev/null 2>&1; echo $?; }
D=raw/official/openapi_daily/$(TZ=Asia/Taipei date +%Y-%m-%d); M=$D/MANIFEST.csv
PASS=0; FAIL=0; chk(){ if [ "$2" = "$3" ]; then PASS=$((PASS+1)); echo "PASS $1"; else FAIL=$((FAIL+1)); echo "FAIL $1：得 [$2] 應 [$3]"; fi; }
col(){ python3 -I -B -c "import csv,sys;rs=list(csv.DictReader(open(sys.argv[1])));print(rs[int(sys.argv[2])][sys.argv[3]])" "$M" "$1" "$2"; }
nrow(){ python3 -I -B -c "import csv,sys;print(len(list(csv.DictReader(open(sys.argv[1])))))" "$M"; }
calls(){ wc -l < "$CALLS" | tr -d ' '; }
reset_day(){ rm -rf raw; : > "$CALLS"; good_fx; rm -f "$T"/fx/*.mode; }

# A：全部正常
r=$(run); chk "A 全部正常 結束碼" "$r" 0
chk "A 櫃買收盤 ok／資料日" "$(col 0 valid)/$(col 0 data_date)" ok/1151222
chk "A 櫃買除權息空陣列 ok／0 列" "$(col 1 valid)/$(col 1 rows)" ok/0
chk "A 上市營收 ok" "$(col 3 valid)/$(col 3 data_date)" ok/11511
chk "A 五發請求" "$(calls)" 5

# B：同內容月營收 → dup、不存檔；前次存檔被移走 → 不算 dup
r=$(run mops_rev_twse); chk "B 營收同內容 dup" "$(col 5 valid)" dup
chk "B dup 未存檔" "$(ls $D | grep -c 'mops_rev_twse.csv$')" 1
mv "$D"/*_mops_rev_tpex.csv "$T/moved.csv"
r=$(run mops_rev_tpex); chk "B 前次存檔不在 → ok 並存檔" "$(col 6 valid)/$(ls $D | grep -c 'mops_rev_tpex.csv$')" ok/1
printf '\xef\xbb\xbf出表日期,資料年月,公司代號\n1151223,11512,1101\n' > "$T/fx/t187ap05_L.csv"
r=$(run mops_rev_twse); chk "B 營收內容變了 → ok／11512" "$(col 7 valid)/$(col 7 data_date)" ok/11512

# C：證交所 307＋WAF 頁 → 留證 .rejected、記 waf；同主機（mopsfin 不同主機）照抓；之後同日再跑不再請求證交所
reset_day; echo 307waf > "$T/fx/STOCK_DAY_ALL.mode"
r=$(run); chk "C 結束碼 3" "$r" 3
chk "C 證交所 307 記 waf" "$(col 2 valid)/$(col 2 http)" waf/307
chk "C 307 WAF 頁留證 .rejected" "$(ls $D | grep -c 'twse_stock_day_all.json.rejected$')" 1
chk "C 其他主機照抓（月營收 ok）" "$(col 3 valid)/$(col 4 valid)" ok/ok
chk "C STOPPED_HOSTS 記證交所" "$(cut -d' ' -f1 $D/STOPPED_HOSTS.txt)" openapi.twse.com.tw
rm -f "$T/fx/STOCK_DAY_ALL.mode"; n0=$(calls)
r=$(run twse_stock_day_all); chk "C 同日再跑 證交所跳過、結束碼 3" "$(col 5 valid)/$r" skipped_host_stopped/3
chk "C 同日再跑 沒有發請求" "$(calls)" "$n0"

# D：櫃買 403 → waf 留證；同主機除權息跳過
reset_day; echo 403 > "$T/fx/tpex_mainboard_daily_close_quotes.mode"
r=$(run tpex_daily_close tpex_exright_daily); chk "D 403 記 waf 並留證" "$(col 0 valid)/$(ls $D | grep -c 'tpex_daily_close.json.rejected$')" waf/1
chk "D 同主機跳過" "$(col 1 valid)" skipped_host_stopped
chk "D 只發 1 發" "$(calls)" 1

# E：525（非 WAF 狀態碼）→ invalid 但仍留證；curl 錯誤 → 殘檔刪除
reset_day; echo 525 > "$T/fx/tpex_mainboard_daily_close_quotes.mode"; echo curlerr > "$T/fx/STOCK_DAY_ALL.mode"
r=$(run tpex_daily_close twse_stock_day_all); chk "E 525 invalid 留證" "$(col 0 valid)/$(ls $D | grep -c 'tpex_daily_close.json.rejected$')" invalid/1
chk "E curl 錯誤 記 invalid、殘檔刪除" "$(col 1 valid)/$(col 1 http)/$(ls $D | grep -c twse_stock_day_all)" invalid/curl_28/0

# F：W2 沒有 Date 欄、Date 格式不對 → invalid
reset_day; echo '[{"Code":"2330","ClosingPrice":"1000"}]' > "$T/fx/STOCK_DAY_ALL"
echo '[{"Date":"2026-12-22","SecuritiesCompanyCode":"1234"}]' > "$T/fx/tpex_mainboard_daily_close_quotes"
r=$(run tpex_daily_close twse_stock_day_all); chk "F 證交所無 Date 欄 invalid" "$(col 1 valid)" invalid
chk "F 櫃買 Date 非 7 位數字 invalid" "$(col 0 valid)" invalid
reset_day; printf '\xef\xbb\xbf出表日期,資料年月,公司代號\n1151223,,1101\n' > "$T/fx/t187ap05_L.csv"
r=$(run mops_rev_twse); chk "F 月營收資料年月空白 invalid" "$(col 0 valid)" invalid

# G：鎖被占用、端點名打錯 → 結束碼 2、不發請求
reset_day; exec 8>"$OPENAPI_SNAP_LOCK"; flock -n 8
r=$(run); chk "G 鎖被占用 結束碼 2" "$r" 2
chk "G 鎖被占用 沒有發請求" "$(calls)" 0
flock -u 8; exec 8>&-
r=$(run twse_stock_dayall); chk "G 端點名打錯 結束碼 2" "$r" 2
chk "G 端點名打錯 沒有發請求" "$(calls)" 0

# H：>5 MB 自動 gzip；同名檔存在時拒跑
reset_day; python3 -I -B -c "import json;print(json.dumps([{'Date':'1151222','X':'y'*200}]*30000))" > "$T/fx/tpex_mainboard_daily_close_quotes"
r=$(run tpex_daily_close); chk "H >5 MB 結束碼 0" "$r" 0
chk "H >5 MB gzip 且 <5 MB" "$(col 0 stored_file | grep -c '\.gz$')/$( [ "$(col 0 stored_bytes)" -lt 5000000 ] && echo y)" 1/y
sed -i 's/^TS=.*/TS=COLLIDE/' agents/data_ops/openapi_daily_snap.sh; touch "$D/COLLIDE_tpex_daily_close.json"
r=$(run tpex_daily_close); chk "H 同名檔存在 拒跑" "$r" 2
chk "H 既有檔未被刪" "$(ls $D/COLLIDE_tpex_daily_close.json >/dev/null 2>&1 && echo y)" y
# I：請求間隔（原腳本，不改 sleep）
reset_day; cp "$SRC" agents/data_ops/openapi_daily_snap.sh
r=$(run tpex_daily_close twse_stock_day_all mops_rev_twse); chk "I 三發 結束碼 0" "$r" 0
chk "I 間隔都 ≥3.2 秒" "$(python3 -I -B -c "import sys;t=[float(l.split()[0]) for l in open(sys.argv[1])];print(all(b-a>=3.2 for a,b in zip(t,t[1:])) and len(t)==3)" "$CALLS")" True
echo "PASS $PASS FAIL $FAIL"; [ $FAIL = 0 ]
