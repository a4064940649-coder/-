#!/bin/bash
# 資料組 每日 OpenAPI 快照 v2（D-283 ②＋總監裁決 ①～⑤；尚未排程，MON 核可後才鎖定、排程）
# 抓：櫃買每日收盤行情、櫃買除權息計算結果、證交所上市個股日成交資訊、上市／上櫃月營收最新一期（mopsfin t187ap05）。
# 守則：
#   - 請求間隔 4 秒；不跟隨轉址；固定 UA；不帶個人資料；不換網路。
#   - 某端點失敗（非 200、curl 錯誤或逾時、WAF 頁、內容不合法、存檔 ≥5 MB）→ 只停「該主機」本次剩餘請求，
#     其他主機照抓；同一主機不重試（裁決 ①）。被跳過的端點也記一列 MANIFEST（valid＝skipped_host_stopped，未發請求）。
#   - 櫃買除權息回空陣列＝正常，記 0 列（裁決 ②）；其他 JSON 端點空陣列＝不合法。
#   - 月營收：原始內容 sha256 與該端點前一次成功紀錄相同 → 只記 MANIFEST（valid＝dup）、不存檔；
#     stored_file 寫「=<前次存檔的相對路徑>」（裁決 ③）。
#   - 台北 08:00～08:50、18:15～19:10 拒跑。
#   - 原樣存檔；單檔 >5,000,000 位元組就 gzip -n -9；壓縮後仍 ≥5 MB 記 too_big（該主機停）。
#   - 非 200 的回應檔刪除；200 但內容不合法的檔改名 .rejected 留證，不當資料用。MANIFEST 只追加、不改寫。
# MANIFEST 欄位：utc,name,url,http,bytes_raw,sha256_raw,stored_file,stored_bytes,stored_sha256,valid,data_date,rows
#   valid：ok｜dup｜invalid｜waf｜too_big｜skipped_host_stopped
# 用法（在 research/tw_stock_selection 下）：bash agents/data_ops/openapi_daily_snap.sh [端點名 ...]
#   不給端點名＝全部；給了就只跑列出的（手動驗證用；不得用來重試同日已失敗的主機）。
# 結束碼：0 全部 ok／dup；3 至少一個端點失敗或被跳過；4 禁止時段；2 環境錯誤。
set -u
VER=v2
cd "$(dirname "$0")/../.." || exit 2
TPE_DATE=$(TZ=Asia/Taipei date +%Y-%m-%d); HM=$(TZ=Asia/Taipei date +%H%M)
if { [ "$HM" -ge 0800 ] && [ "$HM" -lt 0850 ]; } || { [ "$HM" -ge 1815 ] && [ "$HM" -lt 1910 ]; }; then
  echo "STOP 禁止時段 台北 $HM"; exit 4; fi
ROOT=raw/official/openapi_daily
D=$ROOT/$TPE_DATE; mkdir -p "$D" || exit 2
M=$D/MANIFEST.csv
[ -f "$M" ] || echo "utc,name,url,http,bytes_raw,sha256_raw,stored_file,stored_bytes,stored_sha256,valid,data_date,rows" > "$M"
TS=$(date -u +%Y%m%dT%H%M%S%3NZ)   # 毫秒，避免同秒兩次執行撞檔名
WANT=" $* "; STOPPED=" "; RC=0; FIRST=1
row(){ echo "$(date -u +%Y-%m-%dT%H:%M:%SZ),$1" >> "$M"; }

# 該端點前一次 ok 紀錄的 sha256_raw 與存檔相對路徑（跨日期目錄，取最新）
prev_ok(){ # name -> "sha path"
  python3 -I -B - "$ROOT" "$1" <<'PY'
import sys,csv,glob,os
root,name=sys.argv[1],sys.argv[2]; best=None
for m in sorted(glob.glob(os.path.join(root,'*','MANIFEST.csv'))):
    d=os.path.basename(os.path.dirname(m))
    for r in csv.DictReader(open(m,encoding='utf-8')):
        if r['name']==name and r['valid']=='ok' and r['stored_file']:
            k=(r['utc'],d);
            if best is None or k>=best[0]: best=(k,r['sha256_raw'],d+'/'+r['stored_file'])
print(f"{best[1]} {best[2]}" if best else "- -")
PY
}

fetch(){ # name kind(json|csv) allow_empty(0|1) dedup(0|1) url
  local name=$1 kind=$2 allow_empty=$3 dedup=$4 url=$5
  [ "$WANT" = "  " ] || [[ "$WANT" == *" $name "* ]] || return 0
  local host; host=$(echo "$url" | cut -d/ -f3)
  if [[ "$STOPPED" == *" $host "* ]]; then
    row "$name,$url,,,,,,,skipped_host_stopped,,"; echo "$name SKIP（$host 本次已停）"; RC=3; return 0; fi
  [ $FIRST = 1 ] || sleep 4; FIRST=0
  local f="$D/${TS}_$name.$kind"
  if ls "$f"* >/dev/null 2>&1; then echo "STOP 檔名已存在 $f"; exit 2; fi   # 絕不覆寫或刪除既有檔
  local code; code=$(curl -sS -m 300 -o "$f" -w '%{http_code}' -A "Mozilla/5.0 (research data snapshot)" "$url") || code="curl_$?"
  local n h; n=$(stat -c %s "$f" 2>/dev/null || echo 0); h=$(sha256sum "$f" 2>/dev/null | cut -c1-64)
  local info="invalid,,"
  [ "$code" = 200 ] && info=$(python3 -I -B - "$f" "$kind" "$allow_empty" <<'PY'
import sys,json,csv,io
f,k,ae=sys.argv[1],sys.argv[2],sys.argv[3]=='1'; b=open(f,'rb').read()
if b"FOR SECURITY REASONS" in b[:4000] or "因為安全性考量".encode() in b[:4000]: print("waf,,"); sys.exit()
try:
    if k=='json':
        d=json.loads(b); assert isinstance(d,list) and (d or ae)
        ds=sorted({str(r.get('Date','')) for r in d}); print("ok,"+"|".join(ds)+","+str(len(d)))
    else:
        r=list(csv.reader(io.StringIO(b.decode('utf-8-sig')))); assert len(r)>1
        i=r[0].index('資料年月'); ds=sorted({x[i] for x in r[1:] if len(x)>i}); print("ok,"+"|".join(ds)+","+str(len(r)-1))
except Exception: print("invalid,,")
PY
)
  local valid=${info%%,*} rest=${info#*,}
  local sf="" sn="" sh=""
  if [ "$valid" = ok ] && [ "$dedup" = 1 ]; then
    local p; p=$(prev_ok "$name")
    if [ "${p%% *}" = "$h" ]; then valid=dup; rm -f "$f"; sf="=${p#* }"; fi
  fi
  if [ "$valid" = ok ]; then
    sf=$f; if [ "$n" -gt 5000000 ]; then gzip -n -9 "$f"; sf=$f.gz; fi
    sn=$(stat -c %s "$sf"); sh=$(sha256sum "$sf" | cut -c1-64)
    if [ "$sn" -ge 5000000 ]; then valid=too_big; mv -f "$sf" "$sf.rejected"; sf=$sf.rejected; fi
    sf=$(basename "$sf")
  elif [ "$valid" != dup ]; then
    if [ "$code" = 200 ]; then mv -f "$f" "$f.rejected"; sf=$(basename "$f").rejected; sn=$n; sh=$h; else rm -f "$f"; fi
  fi
  row "$name,$url,$code,$n,$h,$sf,$sn,$sh,$valid,$rest"
  echo "$name http=$code bytes=$n $valid data_date=${rest%%,*} rows=${rest##*,} stored=$sf"
  if [ "$valid" != ok ] && [ "$valid" != dup ]; then STOPPED="$STOPPED$host "; RC=3; echo "STOP host $host"; fi
}
fetch tpex_daily_close   json 0 0 https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes
fetch tpex_exright_daily json 1 0 https://www.tpex.org.tw/openapi/v1/tpex_exright_daily
fetch twse_stock_day_all json 0 0 https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL
fetch mops_rev_twse      csv  0 1 https://mopsfin.twse.com.tw/opendata/t187ap05_L.csv
fetch mops_rev_tpex      csv  0 1 https://mopsfin.twse.com.tw/opendata/t187ap05_O.csv
echo "END $VER $TS rc=$RC $D"
exit $RC
