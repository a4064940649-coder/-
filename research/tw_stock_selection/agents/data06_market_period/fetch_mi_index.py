#!/usr/bin/env python3
"""DATA-06 補抓：證交所「每日收盤行情（全部，不含權證、牛熊證）」MI_INDEX type=ALLBUT0999，逐交易日一發。
目的：補 asoul／data_panel 缺的 2007～2009 轉上市股上市行情（上游 Asoul/tsec 本來就沒有），並可獨立核對整份 asoul 長表。
規則（同資料部 DATA-03／S55 fetch_twse.py）：只打官網公開 JSON 端點；不登入、不帶 cookie、不帶個人資料；
  User-Agent「research-data-fetch/1.0 (python-urllib)」；每發間隔 ≥ 3.5 秒；同一時間只有本程式發請求；
  HTTP 非 200／非 JSON／stat 不是 OK（且不是「很抱歉，沒有符合條件的資料」）／回應日期不符 → 立刻停止（exit 2），不重試、不換端點。
原檔：raw/pre2015/twse_mi_index/<年>/<YYYYMMDD>.json.gz（官方回應逐位元 gzip，mtime=0）；已存在者跳過（可續抓）。
log：raw/pre2015/twse_mi_index/fetch_log.jsonl（每發一行）。
交易日曆：asoul 長表的日期（＝上市交易日；2007-07～2014-12 與上櫃日 K 日曆 1,870 日完全相同，見 ext_tpex_hist/COVERAGE.txt (b)）。
用法：python3 -I -B fetch_mi_index.py [--start 2007-01-02] [--end 2009-12-31] [--max-seconds 7000]
"""
import argparse, gzip, json, sys, time, urllib.request
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent
RS = HERE.parents[1]
OUT = RS / 'raw/pre2015/twse_mi_index'
URL = 'https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date={d}&type=ALLBUT0999&response=json'
UA = 'research-data-fetch/1.0 (python-urllib)'
ap = argparse.ArgumentParser()
ap.add_argument('--start', default='2007-01-02'); ap.add_argument('--end', default='2009-12-31')
ap.add_argument('--max-seconds', type=float, default=7000); ap.add_argument('--gap', type=float, default=3.5)
a = ap.parse_args()

cal = pd.read_csv(RS / 'raw/pre2015/asoul_twse_2007_2015H1.csv.gz', usecols=['date'])['date'].drop_duplicates().sort_values()
cal = [d for d in cal if a.start <= d <= a.end]
OUT.mkdir(parents=True, exist_ok=True)
log = open(OUT / 'fetch_log.jsonl', 'a', encoding='utf-8')
t0, last, n_new = time.time(), 0.0, 0
todo = [d for d in cal if not (OUT / d[:4] / (d.replace('-', '') + '.json.gz')).exists()]
print(f'trading days {len(cal)} | to fetch {len(todo)}', flush=True)
for d in todo:
    if time.time() - t0 > a.max_seconds:
        print('max-seconds reached, stop (resumable)', flush=True); break
    ymd = d.replace('-', ''); url = URL.format(d=ymd)
    wait = a.gap - (time.time() - last)
    if wait > 0: time.sleep(wait)
    last = time.time()
    rec = dict(t=time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime()), date=d, url=url)
    try:
        req = urllib.request.Request(url, headers={'User-Agent': UA})
        with urllib.request.urlopen(req, timeout=40) as r:
            code, body = r.status, r.read()
    except Exception as e:  # noqa: BLE001
        code, body = getattr(e, 'code', 0), b''; rec['err'] = repr(e)[:200]
    rec.update(http=code, bytes=len(body))
    try:
        js = json.loads(body.decode('utf-8'))
    except Exception:  # noqa: BLE001
        js = None
    rec['stat'] = js.get('stat') if isinstance(js, dict) else None
    rec['resp_date'] = js.get('date') if isinstance(js, dict) else None
    log.write(json.dumps(rec, ensure_ascii=False) + '\n'); log.flush()
    ok = code == 200 and isinstance(js, dict) and js.get('stat') == 'OK' and js.get('date') == ymd
    nodata = code == 200 and isinstance(js, dict) and '沒有符合' in str(js.get('stat'))
    if not (ok or nodata):
        print('STOP (blocked/abnormal):', rec, flush=True); sys.exit(2)
    p = OUT / d[:4] / (ymd + '.json.gz'); p.parent.mkdir(exist_ok=True)
    p.write_bytes(gzip.compress(body, mtime=0)); n_new += 1
    if n_new % 25 == 0: print(d, 'done', n_new, f'{time.time() - t0:.0f}s', flush=True)
print('finished', n_new, 'new files', f'{time.time() - t0:.0f}s', flush=True)
