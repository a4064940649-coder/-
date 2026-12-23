#!/bin/bash
# 資料組 每日 OpenAPI 快照（D-283 ②；草稿，尚未排程，MON 看過後才併入每日時段）
# 抓：櫃買每日收盤行情、證交所上市個股日成交資訊、上市／上櫃月營收最新一期（mopsfin t187ap05）、櫃買除權息計算結果。
# 守則（照 agents/c4d/disp_openapi/snap.sh）：
#   - 請求間隔 4 秒；不跟隨轉址；任何非 HTTP 200 或內容不合法 → 立即停止，不重試、不換網路、不換 UA、不帶個人資料。
#   - 台北 08:00～08:50、18:15～19:10 不跑（避開 C4-D 例行抓取，D-278）。
#   - 原樣存檔；單檔 >5,000,000 位元組就 gzip -n -9（存檔 <5 MB，否則停）。
#   - MANIFEST.csv 每發一列：sha256_raw＝伺服器原始位元組；stored_* ＝實際存檔。
# 用法（在 research/tw_stock_selection 下）：bash agents/data_ops/openapi_daily_snap.sh [端點名 ...]
#   不給端點名＝全部五個；給了就只跑列出的（手動驗證用，例如某站停止後只驗其他站；不得用來重試已失敗的端點）。
# 結束碼：0 全部成功；3 某端點失敗而停止；4 在禁止時段；2 參數或環境錯誤。
set -u
cd "$(dirname "$0")/../.." || exit 2
TPE_DATE=$(TZ=Asia/Taipei date +%Y-%m-%d); HM=$(TZ=Asia/Taipei date +%H%M)
if { [ "$HM" -ge 0800 ] && [ "$HM" -lt 0850 ]; } || { [ "$HM" -ge 1815 ] && [ "$HM" -lt 1910 ]; }; then
  echo "STOP 禁止時段 台北 $HM"; exit 4; fi
D=raw/official/openapi_daily/$TPE_DATE; mkdir -p "$D" || exit 2
M=$D/MANIFEST.csv
[ -f "$M" ] || echo "utc,name,url,http,bytes_raw,sha256_raw,stored_file,stored_bytes,stored_sha256,valid,data_date,rows" > "$M"
TS=$(date -u +%Y%m%dT%H%M%SZ)
WANT=" $* "
fetch(){ # name kind(json|csv) url
  [ "$WANT" = "  " ] || [[ "$WANT" == *" $1 "* ]] || return 0
  local name=$1 kind=$2 url=$3 f="$D/${TS}_$1.$2"
  local code; code=$(curl -sS -m 300 -o "$f" -w '%{http_code}' -A "Mozilla/5.0 (research data snapshot)" "$url") || code="curl_$?"
  local n h; n=$(stat -c %s "$f" 2>/dev/null || echo 0); h=$(sha256sum "$f" 2>/dev/null | cut -c1-64)
  local info="invalid,,"
  [ "$code" = 200 ] && info=$(python3 -I -B -c '
import sys,json,csv,io
f,k=sys.argv[1],sys.argv[2]; b=open(f,"rb").read()
if b"FOR SECURITY REASONS" in b[:4000] or "因為安全性考量".encode() in b[:4000]: print("waf,,"); sys.exit()
try:
  if k=="json":
    d=json.loads(b); assert isinstance(d,list) and d
    ds=sorted({str(r.get("Date","")) for r in d}); print("ok,"+"|".join(ds)+","+str(len(d)))
  else:
    r=list(csv.reader(io.StringIO(b.decode("utf-8-sig")))); assert len(r)>1
    i=r[0].index("資料年月"); ds=sorted({x[i] for x in r[1:] if len(x)>i}); print("ok,"+"|".join(ds)+","+str(len(r)-1))
except Exception as e: print("invalid,,")
' "$f" "$kind")
  local valid=${info%%,*}
  local sf=$f
  if [ "$valid" = ok ] && [ "$n" -gt 5000000 ]; then gzip -n -9 "$f"; sf=$f.gz; fi
  local sn sh; sn=$(stat -c %s "$sf" 2>/dev/null || echo 0); sh=$(sha256sum "$sf" 2>/dev/null | cut -c1-64)
  [ "$valid" = ok ] && [ "$sn" -ge 5000000 ] && valid=too_big
  echo "$(date -u +%Y-%m-%dT%H:%M:%SZ),$name,$url,$code,$n,$h,$(basename "$sf"),$sn,$sh,$info" | sed "s/,ok,/,$valid,/" >> "$M"
  echo "$name http=$code bytes=$n stored=$sn $info"
  if [ "$valid" != ok ]; then
    if [ "$code" = 200 ]; then mv -f "$f" "$f.rejected"; else rm -f "$f"; fi   # 200 但內容不合法（WAF 頁等）：改名留證，不當資料用
    echo "STOP $name"; exit 3; fi
  sleep 4
}
fetch tpex_daily_close   json https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes
fetch tpex_exright_daily json https://www.tpex.org.tw/openapi/v1/tpex_exright_daily
fetch twse_stock_day_all json https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL
fetch mops_rev_twse      csv  https://mopsfin.twse.com.tw/opendata/t187ap05_L.csv
fetch mops_rev_tpex      csv  https://mopsfin.twse.com.tw/opendata/t187ap05_O.csv
echo "OK $TS $D"
