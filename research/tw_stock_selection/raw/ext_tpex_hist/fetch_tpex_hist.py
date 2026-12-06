#!/usr/bin/env python3
"""櫃買中心官網歷史資料逐日抓取（DATA-03）。只抓公開 JSON 端點，不登入、不帶 cookie。
kind=daily：上櫃股票每日收盤行情（所有證券，不含權證、牛熊證）
    https://www.tpex.org.tw/www/zh-tw/afterTrading/otc?date=YYYY/MM/DD&type=EW&response=json
    （官方最早 2007-07-02；2007-01-02～06-29 回 0 列）
kind=inst：上櫃三大法人買賣明細（個股，所有證券）
    https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect=EW&date=YYYY/MM/DD&response=json
存檔：raw_dl/<kind>/<年>/<YYYYMMDD>.json.gz（官方回應逐位元 gzip，mtime=0）；0 列的日子記在 raw_dl/<kind>/_empty.txt。
規則：每發間隔 ≥ GAP 秒（預設 3.5）；HTTP 非 200、不是 JSON、stat 不是 ok、回應日期≠請求日期 → 立刻停（exit 3），不重試。
      只有連線逾時／中斷可在 60 秒後重試 1 次，再失敗就停（exit 4）。已存在或已記為空的日子跳過（可重跑續抓）。
日曆：週一到週五（非交易日官方回 0 列，記入 _empty.txt）；或 --dates-file 指定日期清單。
用法：python3 -I -B fetch_tpex_hist.py --kind daily --start 2007-07-02 --end 2014-12-31 --max-seconds 7000"""
import argparse, datetime as dt, gzip, json, sys, time, urllib.request, urllib.error
from pathlib import Path
HERE = Path(__file__).resolve().parent
UA = 'research-data-fetch/1.0 (python-urllib)'
URL = {
    'daily': 'https://www.tpex.org.tw/www/zh-tw/afterTrading/otc?date={d:%Y/%m/%d}&type=EW&response=json',
    'inst': 'https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect=EW&date={d:%Y/%m/%d}&response=json',
}


def get(url):
    for k in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=40) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, b''
        except Exception as e:
            if k == 1:
                print('網路錯誤兩次，停', repr(e), flush=True); sys.exit(4)
            time.sleep(60)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--kind', required=True, choices=list(URL))
    ap.add_argument('--start'); ap.add_argument('--end'); ap.add_argument('--dates-file')
    ap.add_argument('--max-seconds', type=float, default=6000); ap.add_argument('--gap', type=float, default=3.5)
    a = ap.parse_args()
    assert a.gap >= 3.0
    out = HERE / 'raw_dl' / a.kind; out.mkdir(parents=True, exist_ok=True)
    ef = out / '_empty.txt'
    empty = set(ef.read_text().split()) if ef.exists() else set()
    if a.dates_file:
        ds = sorted({dt.date.fromisoformat(x) for x in Path(a.dates_file).read_text().split()})
    else:
        s, e = dt.date.fromisoformat(a.start), dt.date.fromisoformat(a.end)
        ds = [s + dt.timedelta(i) for i in range((e - s).days + 1)]
        ds = [d for d in ds if d.weekday() < 5]
    t0 = time.time(); n = 0; last = 0.0
    for d in ds:
        key = d.strftime('%Y%m%d'); p = out / str(d.year) / f'{key}.json.gz'
        if p.exists() or key in empty:
            continue
        if time.time() - t0 > a.max_seconds:
            print('到達 --max-seconds，停（可重跑續抓）', flush=True); break
        w = a.gap - (time.time() - last)
        if w > 0:
            time.sleep(w)
        last = time.time()
        st, body = get(URL[a.kind].format(d=d))
        if st != 200:
            print('HTTP', st, key, '→ 停', flush=True); sys.exit(3)
        try:
            j = json.loads(body)
        except Exception:
            print('不是 JSON（可能是擋阻頁）', key, body[:120], '→ 停', flush=True); sys.exit(3)
        if j.get('stat') != 'ok' or str(j.get('date')) != key:
            print('stat／日期不符', key, j.get('stat'), j.get('date'), '→ 停', flush=True); sys.exit(3)
        rows = sum(len(t.get('data') or []) for t in j.get('tables') or [])
        if not rows:
            empty.add(key); ef.write_text('\n'.join(sorted(empty)) + '\n')
        else:
            p.parent.mkdir(exist_ok=True)
            tmp = p.with_suffix('.tmp'); tmp.write_bytes(gzip.compress(body, mtime=0)); tmp.rename(p)
        n += 1
        if n % 50 == 0:
            print(n, key, rows, round(time.time() - t0), flush=True)
    print('done this run', n, 'elapsed', round(time.time() - t0), flush=True)


if __name__ == '__main__':
    main()
