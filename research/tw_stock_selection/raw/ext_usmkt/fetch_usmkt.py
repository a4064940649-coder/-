#!/usr/bin/env python3
"""美股與國際市場日資料抓取（S129 資料收集；2026-12-05）。
執行：python3 -I -B fetch_usmkt.py            （全部重抓，約 8～10 分鐘）
規則：只抓公開端點；每次請求間隔 >= 3.5 秒；用 curl 預設身分（不偽裝 User-Agent、不帶 cookie、不送任何個人資料）；
      任一主機回 403／429／驗證頁 → 該主機之後全部跳過（不重試、不換身分）；連線被重設也視為被擋。
輸出：raw_dl/<來源>/<檔名>（原始回應，不改內容）＋ fetch_manifest.json（網址、UTC 時間、HTTP 碼、大小、sha256）。
已試過但被擋、因此不在本程式內的來源見 SOURCE.txt。
"""
import hashlib, json, subprocess, sys, time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DL = HERE / 'raw_dl'
GAP = 3.5
blocked = {}
manifest = []
_last = [0.0]


def get(source, name, url, host=None):
    host = host or url.split('/')[2]
    out = DL / source / name
    out.parent.mkdir(parents=True, exist_ok=True)
    rec = {'source': source, 'file': f'raw_dl/{source}/{name}', 'url': url}
    if host in blocked:
        rec.update(status='skipped_host_blocked', reason=blocked[host]); manifest.append(rec); return None
    wait = GAP - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    tmp = out.with_suffix(out.suffix + '.part')
    p = subprocess.run(['curl', '-sS', '-L', '--max-redirs', '3', '-m', '90', '-o', str(tmp), '-w', '%{http_code}', url],
                       capture_output=True, text=True)
    _last[0] = time.time()
    code = p.stdout.strip()[-3:]
    rec['fetched_utc'] = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    rec['http'] = code
    if p.returncode != 0 or code != '200':
        rec.update(status='failed', curl_rc=p.returncode, err=p.stderr.strip()[:200])
        if code in ('403', '429') or p.returncode in (35, 52, 56, 92):
            blocked[host] = f'http={code} curl_rc={p.returncode}'
        if tmp.exists():
            tmp.unlink()
        manifest.append(rec); print('FAIL', source, name, code, p.returncode, flush=True); return None
    b = tmp.read_bytes()
    tmp.replace(out)
    rec.update(status='ok', bytes=len(b), sha256=hashlib.sha256(b).hexdigest())
    manifest.append(rec); print('ok  ', source, name, len(b), flush=True)
    return b


def main():
    # ---- 1. FRED（聖路易聯準銀行；fredgraph.csv 為公開下載端點；只有收盤值）
    for sid in ['NASDAQCOM', 'NASDAQ100', 'SP500', 'DJIA', 'VIXCLS', 'DGS10', 'DGS2', 'DEXTAUS', 'DTWEXBGS',
                'DCOILWTICO', 'DCOILBRENTEU', 'NIKKEI225']:
        get('fred', f'{sid}.csv', f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}')
    # ---- 2. 官方：CBOE VIX 歷史檔、美國財政部殖利率曲線、日經官方
    get('cboe', 'VIX_History.csv', 'https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv')
    for y in range(1999, 2027):
        get('ustreasury', f'par_yield_{y}.csv',
            f'https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{y}/all'
            f'?type=daily_treasury_yield_curve&field_tdr_date_value={y}&page&_format=csv')
    get('nikkei', 'nikkei_stock_average_daily_en.csv', 'https://indexes.nikkei.co.jp/nkave/historical/nikkei_stock_average_daily_en.csv')
    # ---- 3. 新浪財經（公開行情 JSON；美股／指數日 K、全球期貨、外匯、上證）
    for sym, nm in [('tsm', 'TSM'), ('.sox', 'SOX'), ('.ndx', 'NDX'), ('.inx', 'SPX'), ('.dji', 'DJI'), ('.ixic', 'IXIC')]:
        get('sina', f'us_{nm}.txt', f'https://stock.finance.sina.com.cn/usstock/api/jsonp_v2.php/var%20_x=/US_MinKService.getDailyK?symbol={sym}&___qn=3')
    for sym in ['GC', 'CL', 'OIL']:
        get('sina', f'fut_{sym}.txt', f'https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_x=/GlobalFuturesService.getGlobalFuturesDailyKLine?symbol={sym}')
    get('sina', 'cn_sh000001.json', 'https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData?symbol=sh000001&scale=240&ma=no&datalen=10000')
    for sym, nm in [('fx_sdiniw', 'DXY'), ('fx_susdtwd', 'USDTWD')]:
        get('sina', f'fx_{nm}.txt', f'https://vip.stock.finance.sina.com.cn/forex/api/jsonp.php/var%20_x=/NewForexService.getDayKLine?symbol={sym}')
    for sym in ['NKY', 'KOSPI', 'HSI']:
        get('sina', f'gi_{sym}.txt', f'https://stock.finance.sina.com.cn/usstock/api/jsonp_v2.php/var%20_x=/Global_IndexService.getDayLine?symbol={sym}&num=10000')
    # ---- 4. 騰訊（公開行情 JSON；一次最多 640 根，逐段往回）
    yrs = [(y, min(y + 1, 2026)) for y in range(1999, 2027, 2)]
    for sym in ['hkHSI', 'usTSM.N', 'us.SOX', 'usINX', 'usNDX', 'usDJI']:
        empty_recent = False
        for a, b in reversed(yrs):
            raw = get('tencent', f'{sym}_{a}_{b}.json',
                      f'https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={sym},day,{a}-01-01,{b}-12-31,640,')
            if raw is None:
                break
            try:
                n = len(json.loads(raw)['data'][sym].get('day', []))
            except Exception:
                n = 0
            if n == 0:
                if (a, b) == yrs[-1] or empty_recent:
                    break           # 最近一段就沒資料 → 這個代號沒有日 K；連兩段空 → 到頭了
                empty_recent = True
            else:
                empty_recent = False
    # ---- 5. 鉅亨網（圖表歷史端點；每次約回 5 年；from=較新時間、to=較舊時間）
    now = int(time.time())
    for sym, nm in [('GI:SOX:INDEX', 'SOX'), ('GI:NDX:INDEX', 'NDX'), ('GI:INX:INDEX', 'SPX'), ('GI:DJI:INDEX', 'DJI'),
                    ('GI:IXIC:INDEX', 'IXIC'), ('USS:TSM:STOCK', 'TSM'), ('FX:USDTWD:FOREX', 'USDTWD'), ('GI:DXY:INDEX', 'DXY'),
                    ('GF:GCCON:FUTURES', 'GOLD'), ('GI:NKY:INDEX', 'N225'), ('GI:KOSPI:INDEX', 'KOSPI'), ('GI:SSEC:INDEX', 'SSEC'),
                    ('GI:HSI:INDEX', 'HSI'), ('TWS:TSE01:INDEX', 'TAIEX'), ('TWS:2330:STOCK', 'TW2330'), ('TWS:0050:STOCK', 'TW0050')]:
        frm = now
        for k in range(8):
            raw = get('cnyes', f'{nm}_p{k}.json', f'https://ws.api.cnyes.com/ws/api/v1/charting/history?symbol={sym}&resolution=D&quote=1&from={frm}&to=0')
            if raw is None:
                break
            try:
                t = json.loads(raw)['data']['t']
            except Exception:
                t = []
            if not t or min(t) >= frm:
                break
            frm = min(t) - 86400
    (HERE / 'fetch_manifest.json').write_text(json.dumps({'run_utc': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
                                                         'gap_seconds': GAP, 'blocked_hosts': blocked, 'files': manifest},
                                                        ensure_ascii=False, indent=1))
    ok = sum(1 for m in manifest if m['status'] == 'ok')
    print(f'done ok={ok} total={len(manifest)} blocked={blocked}')


if __name__ == '__main__':
    sys.exit(main())
