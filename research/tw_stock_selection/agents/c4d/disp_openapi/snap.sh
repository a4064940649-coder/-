#!/bin/bash
# 補充快照（非 C4-D 已登記程序的一部分，見 DECISIONS D-170）：
# 由證交所、櫃買「官方開放資料 API」抓當時公布中的處置／注意名單，原樣存檔＋sha256。
# 規則：每次請求間隔 4 秒；任何一個非 HTTP 200 即停止、不重試、不換網路、不換 UA、不帶任何個人資料。
# 用法：bash agents/c4d/disp_openapi/snap.sh <標籤，如 2030>   （在 research/tw_stock_selection 下執行）
set -u
D=agents/c4d/disp_openapi; TS=$(date -u +%Y%m%dT%H%M%SZ); TAG=${1:-manual}
fetch(){ # name url
  f="$D/raw/${TS}_$1.json"
  code=$(curl -sS -m 60 -o "$f" -w '%{http_code}' "$2") || code="curl_$?"
  n=$(stat -c %s "$f" 2>/dev/null || echo 0); h=$(sha256sum "$f" 2>/dev/null | cut -c1-64)
  ok=0; [ "$code" = 200 ] && python3 -I -c "import json,sys;json.load(open(sys.argv[1]))" "$f" 2>/dev/null && ok=1
  echo "$TS,$TAG,$1,$2,$code,$n,$h,$ok" >> "$D/MANIFEST.csv"
  [ $ok = 1 ] || { echo "STOP $1 http=$code"; [ "$code" = 200 ] || rm -f "$f"; exit 3; }
  sleep 4
}
[ -f "$D/MANIFEST.csv" ] || echo "utc,tag,name,url,http,bytes,sha256,valid_json" > "$D/MANIFEST.csv"
fetch twse_punish    https://openapi.twse.com.tw/v1/announcement/punish
fetch twse_notetrans https://openapi.twse.com.tw/v1/announcement/notetrans
fetch twse_notice    https://openapi.twse.com.tw/v1/announcement/notice
fetch tpex_disposal  https://www.tpex.org.tw/openapi/v1/tpex_disposal_information
[ "$TAG" != 2130 ] || fetch twse_oddlot_afterhours https://openapi.twse.com.tw/v1/exchangeReport/TWT53U
echo "OK $TS"
