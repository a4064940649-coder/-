#!/usr/bin/env python3
"""【本次沒有執行、沒有測試過】上市逐日表抓取程式（外資持股 MI_QFIIS、當沖 TWTB4U、借券 TWT93U、融資融券 MI_MARGN）。
原因：2026-12-05 本次連線對 www.twse.com.tw 打了 3 發（約 10 秒內：MI_QFIIS 20261201 成功 169,916 bytes；MI_QFIIS 20150105、TWTB4U 20150105 兩發
回 947 bytes 的「因為安全性考量，您所執行的頁面無法呈現 FOR SECURITY REASONS…」擋阻頁）。依規則被擋就停、不重試、不換身分，所以整站停用。
留這支程式給之後的人在「沒有被擋」的連線上慢慢補（建議間隔 ≥ 5 秒、一次只跑一個工作）。停止條件與上櫃那支相同：
HTTP 非 200、不是 JSON、stat≠OK（非交易日的「很抱歉，沒有符合條件的資料」記為空）、回應日期≠請求日期 → 立刻停。
用法：python3 -I -B fetch_twse_daily_NOT_RUN.py --job qfii --start 2015-01-05 --end 2026-12-04 --max-seconds 6000"""
import argparse, datetime as dt, gzip, json, sys, time, urllib.request
from pathlib import Path
HERE = Path(__file__).resolve().parent
UA = 'research-data-fetch/1.0 (python-urllib)'
GAP = 5.0
JOBS = {'qfii': ('twse_qfii_daily', 'https://www.twse.com.tw/rwd/zh/fund/MI_QFIIS?date={d}&selectType=ALLBUT0999&response=json', '2004-02-11'),
        'daytrade': ('twse_daytrade_daily', 'https://www.twse.com.tw/rwd/zh/dayTrading/TWTB4U?date={d}&selectType=All&response=json', '2014-01-06'),
        'sbl': ('twse_sbl_daily', 'https://www.twse.com.tw/rwd/zh/marginTrading/TWT93U?date={d}&selectType=ALL&response=json', '2012-03-19'),
        'margin': ('twse_margin_daily', 'https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN?date={d}&selectType=ALL&response=json', '2001-01-02')}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--job', required=True, choices=list(JOBS)); ap.add_argument('--start'); ap.add_argument('--end', required=True)
    ap.add_argument('--max-seconds', type=float, default=6000)
    a = ap.parse_args(); sub, url, first = JOBS[a.job]
    OUT = HERE / sub; OUT.mkdir(exist_ok=True); ef = OUT / '_empty.txt'
    empty = set(ef.read_text().split()) if ef.exists() else set()
    d0 = dt.date.fromisoformat(a.start or first); d1 = dt.date.fromisoformat(a.end)
    cal = [dt.date.fromisoformat(x) for x in (HERE / 'trading_days.txt').read_text().split()]
    ds = [x for x in cal if d0 <= x <= d1]; d = d0
    while d < cal[0] and d <= d1:
        if d.weekday() < 5:
            ds.append(d)
        d += dt.timedelta(days=1)
    t0 = time.time()
    for d in sorted(set(ds), reverse=True):
        key = d.strftime('%Y%m%d'); p = OUT / str(d.year) / f'{key}.json.gz'
        if p.exists() or key in empty:
            continue
        if time.time() - t0 > a.max_seconds:
            break
        try:
            with urllib.request.urlopen(urllib.request.Request(url.format(d=key), headers={'User-Agent': UA}), timeout=40) as r:
                st, body = r.status, r.read()
        except urllib.error.HTTPError as e:
            print('HTTP', e.code, '→ 停'); sys.exit(3)
        try:
            j = json.loads(body)
        except Exception:
            print('不是 JSON（擋阻頁？）', key, body[:100], '→ 停'); sys.exit(3)
        if st != 200:
            print('HTTP', st, '→ 停'); sys.exit(3)
        if j.get('stat') != 'OK':
            if '沒有符合條件' in str(j.get('stat')):
                empty.add(key); ef.write_text('\n'.join(sorted(empty)) + '\n'); time.sleep(GAP); continue
            print('stat', j.get('stat'), '→ 停'); sys.exit(3)
        if str(j.get('date')) != key:
            print('回應日期不符', key, j.get('date'), '→ 停'); sys.exit(3)
        p.parent.mkdir(exist_ok=True); tmp = p.with_suffix('.tmp'); tmp.write_bytes(gzip.compress(body, mtime=0)); tmp.rename(p)
        time.sleep(GAP)


if __name__ == '__main__':
    main()
