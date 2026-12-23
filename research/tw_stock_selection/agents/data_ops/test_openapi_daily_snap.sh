#!/bin/bash
# openapi_daily_snap.sh v2 的離線測試（不連網：用假 curl 回本機假資料）。
# 用法：bash agents/data_ops/test_openapi_daily_snap.sh <暫存目錄>   （暫存目錄會被清空重建）
# 驗：①失敗只停該主機（其他主機照抓、被跳過的記 skipped_host_stopped）②櫃買除權息空陣列＝ok、0 列
#     ③月營收同內容＝dup、不存檔、內容變了才存 ④WAF 頁改名 .rejected ⑤>5 MB 自動 gzip ⑥同名檔存在時拒跑、不刪既有檔
set -u
SRC=$(cd "$(dirname "$0")" && pwd)/openapi_daily_snap.sh
T=${1:?需要暫存目錄}; rm -rf "$T"; mkdir -p "$T/t/agents/data_ops" "$T/bin" "$T/fx" || exit 2
sed 's/sleep 4/sleep 0/' "$SRC" > "$T/t/agents/data_ops/openapi_daily_snap.sh"
echo '[{"Date":"1151222","SecuritiesCompanyCode":"1234"}]' > "$T/fx/tpex_mainboard_daily_close_quotes"
echo '[]' > "$T/fx/tpex_exright_daily"
echo '[{"Date":"1151222","Code":"2330"}]' > "$T/fx/STOCK_DAY_ALL"
printf '\xef\xbb\xbf出表日期,資料年月,公司代號\n1151223,11511,1101\n' > "$T/fx/t187ap05_L.csv"
printf '<html>FOR SECURITY REASONS</html>' > "$T/fx/t187ap05_O.csv"
cat > "$T/bin/curl" <<'E'
#!/bin/bash
out=""; prev=""; for a in "$@"; do [ "$prev" = -o ] && out=$a; prev=$a; done; url="${@: -1}"; b=$(basename "$url")
if [ -n "${FAIL525:-}" ] && [[ "$b" == tpex_mainboard* ]]; then echo 525 > "$out"; printf 525; exit 0; fi
cp "$FXDIR/$b" "$out"; printf 200
E
chmod +x "$T/bin/curl"
cd "$T/t" || exit 2
run(){ FXDIR=$T/fx PATH=$T/bin:$PATH bash agents/data_ops/openapi_daily_snap.sh "$@" >/dev/null 2>&1; echo $?; }
D=raw/official/openapi_daily/$(TZ=Asia/Taipei date +%Y-%m-%d); M=$D/MANIFEST.csv
PASS=0; FAIL=0; chk(){ if [ "$2" = "$3" ]; then PASS=$((PASS+1)); echo "PASS $1"; else FAIL=$((FAIL+1)); echo "FAIL $1：得 [$2] 應 [$3]"; fi; }
col(){ python3 -I -B -c "import csv,sys;rs=list(csv.DictReader(open(sys.argv[1])));print(rs[int(sys.argv[2])][sys.argv[3]])" "$M" "$1" "$2"; }
r=$(run); chk "第1次 結束碼（mopsfin 上櫃營收 WAF）" "$r" 3
chk "櫃買收盤 ok" "$(col 0 valid)" ok
chk "櫃買除權息空陣列 ok" "$(col 1 valid)/$(col 1 rows)" ok/0
chk "上市營收 ok" "$(col 3 valid)" ok
chk "上櫃營收 WAF" "$(col 4 valid)" waf
chk "WAF 檔改名 .rejected" "$(ls $D/*mops_rev_tpex* | grep -c '\.rejected$')" 1
r=$(FAIL525=1 run tpex_daily_close tpex_exright_daily twse_stock_day_all mops_rev_twse); chk "第2次 結束碼" "$r" 3
chk "櫃買 525 invalid" "$(col 5 valid)" invalid
chk "同主機跳過" "$(col 6 valid)" skipped_host_stopped
chk "其他主機照抓" "$(col 7 valid)" ok
chk "營收同內容 dup" "$(col 8 valid)" dup
chk "dup 未存檔（上市營收檔仍 1 個）" "$(ls $D | grep -c 'mops_rev_twse.csv$')" 1
printf '\xef\xbb\xbf出表日期,資料年月,公司代號\n1151223,11512,1101\n' > "$T/fx/t187ap05_L.csv"
r=$(run mops_rev_twse); chk "營收內容變了 結束碼" "$r" 0
chk "營收內容變了 存檔" "$(col 9 valid)/$(col 9 data_date)" ok/11512
python3 -I -B -c "import json;print(json.dumps([{'Date':'1151222','X':'y'*200}]*30000))" > "$T/fx/tpex_mainboard_daily_close_quotes"
r=$(run tpex_daily_close); chk ">5 MB 結束碼" "$r" 0
chk ">5 MB 自動 gzip 且 <5 MB" "$(col 10 stored_file | grep -c '\.gz$')/$( [ "$(col 10 stored_bytes)" -lt 5000000 ] && echo y)" 1/y
# 同名衝突：用固定 TS 模擬
sed -i 's/^TS=.*/TS=COLLIDE/' agents/data_ops/openapi_daily_snap.sh; touch "$D/COLLIDE_tpex_daily_close.json"
r=$(run tpex_daily_close); chk "同名檔存在 拒跑" "$r" 2
chk "既有檔未被刪" "$(ls $D/COLLIDE_tpex_daily_close.json >/dev/null 2>&1 && echo y)" y
echo "PASS $PASS FAIL $FAIL"; [ $FAIL = 0 ]
